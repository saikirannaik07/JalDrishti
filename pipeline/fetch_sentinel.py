"""Real Sentinel-2 satellite telemetry & imagery pipeline for JalDrishti.

Primary backend: Google Earth Engine (GEE_PROJECT_ID=jaldrishti-gee)
  - Collection: COPERNICUS/S2_SR_HARMONIZED joined with GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED
  - Cloud mask: cs_cdf >= 0.60
  - Same-season windows: Jan 1 - Feb 28 in 2020, 2023, and 2026 (2025 fallback if 2026 obscured)

Automatic fallback (when GEE auth is absent or a scene fails):
  - Microsoft Planetary Computer STAC (sentinel-2-l2a) via pystac-client + planetary-computer + rasterio
  - Downloads real Sentinel-2 RGB imagery & computes MNDWI, NDVI, and 100 m shore-buffer NDBI

IMPORTANT TECHNICAL CAVEATS:
- Sentinel-2 SWIR band B11 has a native 20 m spatial resolution (400 m^2/pixel), which limits
  sub-hectare precision on micro-ponds under ~2 ha due to mixed shoreline pixels.
- NDBI responds to both built-up concrete encroachment AND dry bare soil or desilting mounds;
  elevated NDBI deltas must be treated strictly as "Suspected Encroachment / Bare-Ground
  Disturbance (Requires Verification)".
"""

from __future__ import annotations

import io
import json
import math
import os
from pathlib import Path
from typing import Any

import ee
import numpy as np
import planetary_computer
import pystac_client
import rasterio
import requests
from PIL import Image, ImageDraw, ImageFont
from pyproj import Transformer
from rasterio.features import geometry_mask
from rasterio.transform import from_bounds
from rasterio.warp import Resampling, reproject, transform_bounds
from rasterio.windows import from_bounds as window_from_bounds
from shapely.geometry import MultiPolygon, Polygon, box, mapping, shape
from shapely.ops import transform as shapely_transform

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
GEOJSON_PATH = DATA_DIR / "lakes.geojson"
LAKES_JSON_PATH = DATA_DIR / "lakes_data.json"
THUMB_DIR = DATA_DIR / "thumbnails"

TARGET_YEARS = [2020, 2023, 2026]
SEASON_LABEL = "Jan-Feb"
CLOUD_CLEAR_THRESHOLD = 0.60
SHORE_BUFFER_METERS = 100.0
PAD_METERS = 250.0
THUMB_W, THUMB_H = 640, 480

# Bengaluru UTM Zone 43N for exact metric buffers & pixel areas
TO_UTM = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True).transform
TO_WGS84 = Transformer.from_crs("EPSG:32643", "EPSG:4326", always_xy=True).transform

_PC_CATALOG: pystac_client.Client | None = None


def _get_pc_catalog() -> pystac_client.Client:
    global _PC_CATALOG
    if _PC_CATALOG is None:
        _PC_CATALOG = pystac_client.Client.open(
            "https://planetarycomputer.microsoft.com/api/stac/v1",
            modifier=planetary_computer.sign_inplace,
        )
    return _PC_CATALOG


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        ["arialbd.ttf", "DejaVuSans-Bold.ttf", "SegoeUI-Bold.ttf"]
        if bold
        else ["arial.ttf", "DejaVuSans.ttf", "SegoeUI.ttf"]
    )
    for name in candidates:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _padded_bbox_4_3(geom_wgs: Polygon | MultiPolygon) -> tuple[float, float, float, float]:
    """Compute a 4:3 aspect-preserving EPSG:4326 bounding box with >=250 m padding."""
    geom_utm = shapely_transform(TO_UTM, geom_wgs)
    minx, miny, maxx, maxy = geom_utm.bounds
    minx -= PAD_METERS
    miny -= PAD_METERS
    maxx += PAD_METERS
    maxy += PAD_METERS

    w = maxx - minx
    h = maxy - miny
    target_ratio = THUMB_W / THUMB_H
    if w / h < target_ratio:
        new_w = h * target_ratio
        cx = (minx + maxx) * 0.5
        minx, maxx = cx - new_w * 0.5, cx + new_w * 0.5
    else:
        new_h = w / target_ratio
        cy = (miny + maxy) * 0.5
        miny, maxy = cy - new_h * 0.5, cy + new_h * 0.5

    bbox_wgs = shapely_transform(TO_WGS84, box(minx, miny, maxx, maxy))
    return bbox_wgs.bounds  # (min_lng, min_lat, max_lng, max_lat)


def _draw_shoreline_and_badge(
    img: Image.Image,
    geom_wgs: Polygon | MultiPolygon,
    bbox: tuple[float, float, float, float],
    title_line: str,
    stats_line: str,
    source_tag: str,
    is_spectral: bool = False,
) -> Image.Image:
    """Overlay crisp OSM lake shoreline + readable year/area/source HUD onto real satellite PNG."""
    base = img.convert("RGBA").resize((THUMB_W, THUMB_H), Image.Resampling.BILINEAR)
    overlay = Image.new("RGBA", (THUMB_W, THUMB_H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay, "RGBA")

    min_lng, min_lat, max_lng, max_lat = bbox
    span_lng = max(max_lng - min_lng, 1e-6)
    span_lat = max(max_lat - min_lat, 1e-6)

    def _ring_to_px(coords: Any) -> list[tuple[float, float]]:
        return [
            (
                (lng - min_lng) / span_lng * THUMB_W,
                (max_lat - lat) / span_lat * THUMB_H,
            )
            for lng, lat in coords
        ]

    polys = [geom_wgs] if isinstance(geom_wgs, Polygon) else list(geom_wgs.geoms)
    outline_color = (248, 250, 252, 235) if is_spectral else (56, 189, 248, 230)

    for poly in polys:
        ext_pts = _ring_to_px(poly.exterior.coords)
        draw.line(ext_pts, fill=outline_color, width=2)
        for interior in poly.interiors:
            int_pts = _ring_to_px(interior.coords)
            draw.line(int_pts, fill=(251, 191, 36, 210), width=1)

    # Top compact HUD strip
    draw.rectangle([(0, 0), (THUMB_W, 48)], fill=(15, 23, 42, 210))
    font_title = _load_font(14, bold=True)
    font_sub = _load_font(12, bold=False)
    font_tag = _load_font(10, bold=True)

    draw.text((12, 6), title_line, fill=(248, 250, 252, 255), font=font_title)
    draw.text((12, 26), stats_line, fill=(203, 213, 225, 255), font=font_sub)

    # Bottom right source pill
    tag_w = max(140, len(source_tag) * 6 + 18)
    draw.rounded_rectangle(
        [(THUMB_W - tag_w - 10, THUMB_H - 26), (THUMB_W - 10, THUMB_H - 8)],
        radius=4,
        fill=(15, 23, 42, 215),
    )
    draw.text((THUMB_W - tag_w - 2, THUMB_H - 23), source_tag, fill=(125, 211, 252, 255), font=font_tag)

    if is_spectral:
        draw.rectangle([(10, THUMB_H - 28), (370, THUMB_H - 8)], fill=(15, 23, 42, 215))
        legend = [
            ((14, 165, 233, 255), "MNDWI Water"),
            ((34, 197, 94, 255), "NDVI Weeds"),
            ((239, 68, 68, 255), "100m NDBI"),
        ]
        lx = 16
        for color, lbl in legend:
            draw.rectangle([(lx, THUMB_H - 23), (lx + 10, THUMB_H - 13)], fill=color)
            draw.text((lx + 14, THUMB_H - 24), lbl, fill=(226, 232, 240, 255), font=font_tag)
            lx += 116

    return Image.alpha_composite(base, overlay).convert("RGB")


# ---------------------------------------------------------------------------
# Google Earth Engine Backend
# ---------------------------------------------------------------------------

def _gee_mask_cs_plus(img: ee.Image) -> ee.Image:
    qa = img.select("cs_cdf")
    return img.updateMask(qa.gte(CLOUD_CLEAR_THRESHOLD))


def _gee_same_season_composite(ee_geom: ee.Geometry, year: int) -> tuple[ee.Image, int]:
    start = f"{year}-01-01"
    end = f"{year}-03-01"
    s2 = (
        ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
        .filterBounds(ee_geom)
        .filterDate(start, end)
    )
    count = s2.size().getInfo()
    if count == 0:
        raise ValueError(f"No GEE S2 scenes for {year} Jan-Feb")
    cs_plus = ee.ImageCollection("GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED")
    linked = s2.linkCollection(cs_plus, ["cs_cdf"]).map(_gee_mask_cs_plus)
    return linked.median(), int(count)


def _gee_metrics_and_composite(
    ee_geom: ee.Geometry,
    year: int,
) -> tuple[dict[str, Any], ee.Image]:
    composite, _ = _gee_same_season_composite(ee_geom, year)
    mndwi = composite.normalizedDifference(["B3", "B11"]).rename("MNDWI")
    ndvi = composite.normalizedDifference(["B8", "B4"]).rename("NDVI")
    ndbi = composite.normalizedDifference(["B11", "B8"]).rename("NDBI")

    pixel_ha = ee.Image.pixelArea().divide(10_000.0)
    water_mask = mndwi.gt(0.0)
    weed_mask = ndvi.gt(0.35)

    valid_px = (
        mndwi.reduceRegion(
            reducer=ee.Reducer.count(),
            geometry=ee_geom,
            scale=10,
            maxPixels=1e8,
        ).getInfo()
    )
    if not valid_px or (valid_px.get("MNDWI") or 0) == 0:
        raise ValueError(f"Cloud-obscured composite inside polygon for {year}")

    water_area_stats = (
        pixel_ha.updateMask(water_mask)
        .reduceRegion(
            reducer=ee.Reducer.sum(),
            geometry=ee_geom,
            scale=10,
            maxPixels=1e8,
        )
        .getInfo()
    )
    weed_pct_stats = (
        weed_mask.multiply(100.0)
        .reduceRegion(
            reducer=ee.Reducer.mean(),
            geometry=ee_geom,
            scale=10,
            maxPixels=1e8,
        )
        .getInfo()
    )

    outer_ring = ee_geom.buffer(SHORE_BUFFER_METERS).difference(ee_geom)
    ndbi_stats = (
        ndbi.reduceRegion(
            reducer=ee.Reducer.mean(),
            geometry=outer_ring,
            scale=20,
            maxPixels=1e8,
        )
        .getInfo()
    )

    obs = {
        "year": year,
        "season": SEASON_LABEL,
        "mndwi_water_ha": round(float(water_area_stats.get("area") or 0.0), 2),
        "ndvi_weed_pct": round(float(weed_pct_stats.get("NDVI") or 0.0), 1),
        "ndbi_buffer_mean": round(float(ndbi_stats.get("NDBI") or 0.0), 3),
    }
    return obs, composite


def _gee_fetch_rgb_image(
    composite: ee.Image,
    bbox: tuple[float, float, float, float],
) -> Image.Image:
    min_lng, min_lat, max_lng, max_lat = bbox
    region = ee.Geometry.Rectangle([min_lng, min_lat, max_lng, max_lat], proj="EPSG:4326", geodesic=False)
    url = composite.getThumbURL(
        {
            "bands": ["B4", "B3", "B2"],
            "min": 0,
            "max": 3000,
            "gamma": 1.2,
            "dimensions": f"{THUMB_W}x{THUMB_H}",
            "crs": "EPSG:4326",
            "region": region.getInfo(),
            "format": "png",
        }
    )
    resp = requests.get(url, timeout=90)
    resp.raise_for_status()
    return Image.open(io.BytesIO(resp.content)).convert("RGB")


def _gee_fetch_spectral_image(
    composite: ee.Image,
    ee_geom: ee.Geometry,
    bbox: tuple[float, float, float, float],
) -> Image.Image:
    min_lng, min_lat, max_lng, max_lat = bbox
    region = ee.Geometry.Rectangle([min_lng, min_lat, max_lng, max_lat], proj="EPSG:4326", geodesic=False)

    rgb_vis = composite.visualize(bands=["B4", "B3", "B2"], min=0, max=3000, gamma=1.2)
    mndwi = composite.normalizedDifference(["B3", "B11"])
    ndvi = composite.normalizedDifference(["B8", "B4"])
    ndbi = composite.normalizedDifference(["B11", "B8"])

    outer_ring = ee_geom.buffer(SHORE_BUFFER_METERS).difference(ee_geom)
    water_vis = mndwi.gt(0.0).selfMask().clip(ee_geom).visualize(palette=["0ea5e9"], opacity=0.65)
    weed_vis = ndvi.gt(0.35).selfMask().clip(ee_geom).visualize(palette=["22c55e"], opacity=0.72)
    shore_vis = ndbi.gt(0.05).selfMask().clip(outer_ring).visualize(palette=["ef4444"], opacity=0.58)

    blended = ee.ImageCollection([rgb_vis, shore_vis, water_vis, weed_vis]).mosaic()
    url = blended.getThumbURL(
        {
            "dimensions": f"{THUMB_W}x{THUMB_H}",
            "crs": "EPSG:4326",
            "region": region.getInfo(),
            "format": "png",
        }
    )
    resp = requests.get(url, timeout=90)
    resp.raise_for_status()
    return Image.open(io.BytesIO(resp.content)).convert("RGB")


# ---------------------------------------------------------------------------
# Microsoft Planetary Computer Fallback (Zero-Login Sentinel-2 L2A)
# ---------------------------------------------------------------------------

def _pc_reproject_band(
    href: str,
    bbox: tuple[float, float, float, float],
    resampling: Resampling = Resampling.bilinear,
) -> np.ndarray:
    min_lng, min_lat, max_lng, max_lat = bbox
    dst_transform = from_bounds(min_lng, min_lat, max_lng, max_lat, THUMB_W, THUMB_H)
    dst = np.zeros((THUMB_H, THUMB_W), dtype=np.float32)
    with rasterio.open(href) as src:
        s_minx, s_miny, s_maxx, s_maxy = transform_bounds("EPSG:4326", src.crs, min_lng, min_lat, max_lng, max_lat, densify_pts=8)
        # Pad source bounds slightly to avoid edge artifacts during reprojection
        pad = 120.0
        win = window_from_bounds(
            s_minx - pad,
            s_miny - pad,
            s_maxx + pad,
            s_maxy + pad,
            transform=src.transform,
        ).round_offsets().round_lengths()
        win = win.intersection(rasterio.windows.Window(0, 0, src.width, src.height))
        src_arr = src.read(1, window=win).astype(np.float32)
        src_transform = src.window_transform(win)
        reproject(
            source=src_arr,
            destination=dst,
            src_transform=src_transform,
            src_crs=src.crs,
            dst_transform=dst_transform,
            dst_crs="EPSG:4326",
            resampling=resampling,
        )
    return dst


def _pc_fetch_year_arrays(
    geom_wgs: Polygon | MultiPolygon,
    bbox: tuple[float, float, float, float],
    year: int,
) -> dict[str, np.ndarray]:
    catalog = _get_pc_catalog()
    search = catalog.search(
        collections=["sentinel-2-l2a"],
        bbox=list(bbox),
        datetime=f"{year}-01-01/{year}-02-28",
        query={"eo:cloud_cover": {"lt": 35}},
        max_items=8,
    )
    items = sorted(search.items(), key=lambda it: it.properties.get("eo:cloud_cover", 100))
    if not items:
        raise ValueError(f"No clear Planetary Computer Sentinel-2 L2A scenes for {year} Jan-Feb")

    # Use up to top 3 lowest-cloud scenes and take cloud-masked median via SCL band
    stacks: dict[str, list[np.ndarray]] = {b: [] for b in ("B02", "B03", "B04", "B08", "B11")}
    for item in items[:3]:
        scl = _pc_reproject_band(item.assets["SCL"].href, bbox, Resampling.nearest)
        # Keep clear vegetated/not-vegetated/water/unclassified pixels (exclude cloud shadow=3, clouds=8,9,10, no-data=0,1)
        valid = np.isin(scl, [2, 4, 5, 6, 7, 11])
        if np.mean(valid) < 0.25:
            continue
        for b in stacks:
            arr = _pc_reproject_band(item.assets[b].href, bbox, Resampling.bilinear)
            arr = np.where(valid, arr, np.nan)
            stacks[b].append(arr)

    if not stacks["B04"]:
        # Fall back to single lowest-cloud scene without strict SCL filter
        item = items[0]
        return {b: _pc_reproject_band(item.assets[b].href, bbox) for b in stacks}

    return {b: np.nanmedian(np.stack(arrs, axis=0), axis=0) for b, arrs in stacks.items()}


def _pc_compute_metrics_and_images(
    geom_wgs: Polygon | MultiPolygon,
    bbox: tuple[float, float, float, float],
    year: int,
) -> tuple[dict[str, Any], Image.Image, Image.Image]:
    arrays = _pc_fetch_year_arrays(geom_wgs, bbox, year)
    b02, b03, b04, b08, b11 = arrays["B02"], arrays["B03"], arrays["B04"], arrays["B08"], arrays["B11"]

    min_lng, min_lat, max_lng, max_lat = bbox
    dst_transform = from_bounds(min_lng, min_lat, max_lng, max_lat, THUMB_W, THUMB_H)

    # Pixel area in hectares for this 640x480 EPSG:4326 grid
    geom_utm = shapely_transform(TO_UTM, geom_wgs)
    outer_ring_utm = geom_utm.buffer(SHORE_BUFFER_METERS).difference(geom_utm)
    outer_ring_wgs = shapely_transform(TO_WGS84, outer_ring_utm)

    bbox_utm = shapely_transform(TO_UTM, box(min_lng, min_lat, max_lng, max_lat))
    pixel_area_ha = (bbox_utm.area / (THUMB_W * THUMB_H)) / 10_000.0

    in_lake_mask = geometry_mask([mapping(geom_wgs)], out_shape=(THUMB_H, THUMB_W), transform=dst_transform, invert=True)
    shore_ring_mask = geometry_mask([mapping(outer_ring_wgs)], out_shape=(THUMB_H, THUMB_W), transform=dst_transform, invert=True)

    eps = 1e-6
    mndwi = (b03 - b11) / np.where(np.abs(b03 + b11) > eps, b03 + b11, np.nan)
    ndvi = (b08 - b04) / np.where(np.abs(b08 + b04) > eps, b08 + b04, np.nan)
    ndbi = (b11 - b08) / np.where(np.abs(b11 + b08) > eps, b11 + b08, np.nan)

    lake_valid = in_lake_mask & np.isfinite(mndwi) & np.isfinite(ndvi)
    water_pixels = np.sum(lake_valid & (mndwi > 0.0))
    weed_pixels = np.sum(lake_valid & (ndvi > 0.35))
    lake_total = max(1, int(np.sum(lake_valid)))

    shore_valid = shore_ring_mask & np.isfinite(ndbi)
    ndbi_mean = float(np.nanmean(ndbi[shore_valid])) if np.any(shore_valid) else 0.0

    obs = {
        "year": year,
        "season": SEASON_LABEL,
        "mndwi_water_ha": round(float(water_pixels * pixel_area_ha), 2),
        "ndvi_weed_pct": round(float(weed_pixels / lake_total * 100.0), 1),
        "ndbi_buffer_mean": round(ndbi_mean, 3),
    }

    # True-color RGB (B4, B3, B2) min=0, max=3000, gamma=1.2
    rgb_stack = np.stack([b04, b03, b02], axis=-1)
    rgb_norm = np.clip(np.nan_to_num(rgb_stack, nan=0.0) / 3000.0, 0.0, 1.0)
    rgb_gamma = np.power(rgb_norm, 1.0 / 1.2)
    rgb_u8 = (rgb_gamma * 255.0).astype(np.uint8)
    rgb_img = Image.fromarray(rgb_u8, mode="RGB")

    # Spectral overlay composite
    spec_rgba = Image.fromarray(rgb_u8, mode="RGB").convert("RGBA")
    overlay_arr = np.zeros((THUMB_H, THUMB_W, 4), dtype=np.uint8)
    water_hl = in_lake_mask & (mndwi > 0.0)
    weed_hl = in_lake_mask & (ndvi > 0.35)
    shore_hl = shore_ring_mask & (ndbi > 0.05)

    overlay_arr[shore_hl] = [239, 68, 68, 145]
    overlay_arr[water_hl] = [14, 165, 233, 165]
    overlay_arr[weed_hl] = [34, 197, 94, 185]

    spec_img = Image.alpha_composite(spec_rgba, Image.fromarray(overlay_arr, mode="RGBA")).convert("RGB")
    return obs, rgb_img, spec_img


# ---------------------------------------------------------------------------
# Unified Per-Lake Runner
# ---------------------------------------------------------------------------

def _process_lake(
    lake: dict[str, Any],
    gee_available: bool,
    project_id: str,
) -> dict[str, Any]:
    lake_id = lake["lake_id"]
    name = lake["name"]
    geom_wgs = shape(lake["geometry"])
    bbox = _padded_bbox_4_3(geom_wgs)
    ee_geom = ee.Geometry(lake["geometry"]) if gee_available else None

    observations: list[dict[str, Any]] = []
    rgb_2020_raw: Image.Image | None = None
    rgb_2026_raw: Image.Image | None = None
    spec_2026_raw: Image.Image | None = None
    actual_recent_year = 2026
    source_used = "GEE"

    # Years: 2020, 2023, and 2026 (fallback 2025 if 2026 fails/clouded)
    for target_year in TARGET_YEARS:
        candidate_years = [2026, 2025] if target_year == 2026 else [target_year]
        year_done = False

        for yr in candidate_years:
            if gee_available and ee_geom is not None:
                try:
                    obs, comp = _gee_metrics_and_composite(ee_geom, yr)
                    observations.append(obs)
                    if target_year == 2020:
                        rgb_2020_raw = _gee_fetch_rgb_image(comp, bbox)
                    elif target_year == 2026:
                        actual_recent_year = yr
                        rgb_2026_raw = _gee_fetch_rgb_image(comp, bbox)
                        spec_2026_raw = _gee_fetch_spectral_image(comp, ee_geom, bbox)
                    year_done = True
                    break
                except Exception as exc:
                    print(f"  [{lake_id}] GEE {yr} skipped ({exc}); trying fallback...")

            # Planetary Computer fallback for this year
            try:
                obs, rgb_img, spec_img = _pc_compute_metrics_and_images(geom_wgs, bbox, yr)
                observations.append(obs)
                source_used = "Planetary Computer S2"
                if target_year == 2020:
                    rgb_2020_raw = rgb_img
                elif target_year == 2026:
                    actual_recent_year = yr
                    rgb_2026_raw = rgb_img
                    spec_2026_raw = spec_img
                year_done = True
                break
            except Exception as pc_exc:
                print(f"  [{lake_id}] PC fallback {yr} skipped ({pc_exc})")

        if not year_done:
            raise RuntimeError(f"Failed to fetch Sentinel-2 metrics/imagery for {lake_id} ({target_year})")

    obs_by_yr = {o["year"]: o for o in observations}
    obs_2020 = obs_by_yr[2020]
    obs_recent = obs_by_yr[actual_recent_year]

    before_name = f"{lake_id}_2020.png"
    after_name = f"{lake_id}_2026.png"
    spectral_name = f"{lake_id}_gee_spectral.png"

    source_badge = f"GEE ({project_id})" if source_used == "GEE" else "Planetary Computer S2-L2A"

    if rgb_2020_raw is not None:
        img_2020 = _draw_shoreline_and_badge(
            rgb_2020_raw,
            geom_wgs,
            bbox,
            f"{lake_id} · {name} | 2020 (Jan–Feb)",
            f"MNDWI Water: {obs_2020['mndwi_water_ha']:.1f} ha | NDVI Weeds: {obs_2020['ndvi_weed_pct']:.1f}%",
            source_badge,
            is_spectral=False,
        )
        img_2020.save(THUMB_DIR / before_name, format="PNG")

    if rgb_2026_raw is not None:
        img_2026 = _draw_shoreline_and_badge(
            rgb_2026_raw,
            geom_wgs,
            bbox,
            f"{lake_id} · {name} | {actual_recent_year} (Jan–Feb)",
            f"MNDWI Water: {obs_recent['mndwi_water_ha']:.1f} ha | NDVI Weeds: {obs_recent['ndvi_weed_pct']:.1f}%",
            source_badge,
            is_spectral=False,
        )
        img_2026.save(THUMB_DIR / after_name, format="PNG")

    if spec_2026_raw is not None:
        img_spec = _draw_shoreline_and_badge(
            spec_2026_raw,
            geom_wgs,
            bbox,
            f"{lake_id} · {name} | Spectral Mask ({actual_recent_year})",
            f"Water: {obs_recent['mndwi_water_ha']:.1f} ha | Weeds: {obs_recent['ndvi_weed_pct']:.1f}% | NDBI: {obs_recent['ndbi_buffer_mean']:.3f}",
            source_badge,
            is_spectral=True,
        )
        img_spec.save(THUMB_DIR / spectral_name, format="PNG")

    updated = dict(lake)
    updated["observations"] = observations
    updated["before_img"] = before_name
    updated["after_img"] = after_name
    updated["spectral_img"] = spectral_name
    updated["imagery_source"] = source_badge
    return updated


def main() -> None:
    if not LAKES_JSON_PATH.exists():
        raise FileNotFoundError(f"Missing {LAKES_JSON_PATH}. Run fetch_osm_polygons.py first.")

    THUMB_DIR.mkdir(parents=True, exist_ok=True)
    project_id = os.environ.get("GEE_PROJECT_ID", "jaldrishti-gee").strip() or "jaldrishti-gee"

    gee_available = False
    try:
        ee.Initialize(project=project_id)
        # Quick smoke check to verify credentials actually authorize
        ee.Number(1).getInfo()
        gee_available = True
        print(f"Google Earth Engine initialized cleanly with project='{project_id}'.")
    except Exception as exc:
        print(
            f"GEE unavailable for project='{project_id}' ({exc}).\n"
            "Activating automatic zero-login Microsoft Planetary Computer Sentinel-2 L2A fallback..."
        )

    with LAKES_JSON_PATH.open("r", encoding="utf-8") as f:
        lakes = json.load(f)

    updated_lakes: list[dict[str, Any]] = []
    for lake in lakes:
        print(f"Processing {lake['lake_id']} ({lake['name']})...")
        updated = _process_lake(lake, gee_available=gee_available, project_id=project_id)
        updated_lakes.append(updated)
        obs_str = ", ".join(
            f"{o['year']}: {o['mndwi_water_ha']}ha / {o['ndvi_weed_pct']}%w / {o['ndbi_buffer_mean']}ndbi"
            for o in updated["observations"]
        )
        print(f"  -> {updated['imagery_source']} | {obs_str}")

    with LAKES_JSON_PATH.open("w", encoding="utf-8") as f:
        json.dump(updated_lakes, f, indent=2)

    print(f"\nUpdated {len(updated_lakes)} lakes in {LAKES_JSON_PATH} and real satellite PNGs in {THUMB_DIR}")


if __name__ == "__main__":
    main()
