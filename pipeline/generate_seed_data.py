"""Generate offline seed dataset (data/lakes_data.json, data/lakes.geojson)
and schematic Sentinel-2 mask thumbnails (data/thumbnails/*.png) for 18 Bengaluru lakes.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
THUMB_DIR = DATA_DIR / "thumbnails"

# Approximate meters per degree at Bengaluru's latitude (~12.97 deg N)
METERS_PER_DEG_LAT = 110_600.0
METERS_PER_DEG_LNG = 111_320.0 * math.cos(math.radians(12.97))


def _organic_polygon(
    center_lng: float,
    center_lat: float,
    target_area_ha: float,
    aspect: float = 1.4,
    rotation_deg: float = 15.0,
    seed: int = 1,
    vertices: int = 16,
) -> list[list[float]]:
    """Build a realistic non-overlapping organic lake polygon whose area matches target_area_ha."""
    rot = math.radians(rotation_deg)
    cos_r, sin_r = math.cos(rot), math.sin(rot)

    # Deterministic radial perturbations for realistic shoreline bays/peninsulas
    unit_pts: list[tuple[float, float]] = []
    for i in range(vertices):
        theta = (2.0 * math.pi * i) / vertices
        wobble = (
            1.0
            + 0.16 * math.sin(2 * theta + seed * 0.7)
            + 0.09 * math.cos(3 * theta - seed * 1.3)
            + 0.05 * math.sin(5 * theta + seed * 2.1)
        )
        ux = aspect * wobble * math.cos(theta)
        uy = (1.0 / aspect) * wobble * math.sin(theta)
        rx = ux * cos_r - uy * sin_r
        ry = ux * sin_r + uy * cos_r
        unit_pts.append((rx, ry))

    # Shoelace area in unit coordinates
    shoelace = 0.0
    for i in range(vertices):
        x1, y1 = unit_pts[i]
        x2, y2 = unit_pts[(i + 1) % vertices]
        shoelace += x1 * y2 - x2 * y1
    unit_area = abs(shoelace) * 0.5

    target_area_m2 = target_area_ha * 10_000.0
    scale_m = math.sqrt(target_area_m2 / unit_area)

    ring: list[list[float]] = []
    for rx, ry in unit_pts:
        dx_m = rx * scale_m
        dy_m = ry * scale_m
        lng = round(center_lng + dx_m / METERS_PER_DEG_LNG, 6)
        lat = round(center_lat + dy_m / METERS_PER_DEG_LAT, 6)
        ring.append([lng, lat])
    ring.append(ring[0])
    return ring


LAKE_SPECS: list[dict[str, Any]] = [
    # --- Weed-Choked / Eutrophic Lakes ---
    {
        "lake_id": "BLR_001",
        "name": "Bellandur Lake",
        "zone": "Mahadevapura",
        "register_area_ha": 361.0,
        "last_survey_date": "2019-06-14",
        "center": (77.6695, 12.9365),
        "aspect": 1.65,
        "rotation": 12.0,
        "observations": [
            {"year": 2020, "season": "Jan-Feb", "mndwi_water_ha": 240.5, "ndvi_weed_pct": 28.0, "ndbi_buffer_mean": 0.08},
            {"year": 2023, "season": "Jan-Feb", "mndwi_water_ha": 212.0, "ndvi_weed_pct": 39.5, "ndbi_buffer_mean": 0.12},
            {"year": 2026, "season": "Jan-Feb", "mndwi_water_ha": 185.2, "ndvi_weed_pct": 47.0, "ndbi_buffer_mean": 0.17},
        ],
    },
    {
        "lake_id": "BLR_002",
        "name": "Varthur Lake",
        "zone": "Mahadevapura",
        "register_area_ha": 180.4,
        "last_survey_date": "2019-11-08",
        "center": (77.7375, 12.9425),
        "aspect": 1.45,
        "rotation": -68.0,
        "observations": [
            {"year": 2020, "season": "Jan-Feb", "mndwi_water_ha": 134.0, "ndvi_weed_pct": 31.0, "ndbi_buffer_mean": 0.09},
            {"year": 2023, "season": "Jan-Feb", "mndwi_water_ha": 116.5, "ndvi_weed_pct": 43.0, "ndbi_buffer_mean": 0.13},
            {"year": 2026, "season": "Jan-Feb", "mndwi_water_ha": 98.4, "ndvi_weed_pct": 54.5, "ndbi_buffer_mean": 0.16},
        ],
    },
    {
        "lake_id": "BLR_003",
        "name": "Madivala Lake",
        "zone": "Bommanahalli",
        "register_area_ha": 114.2,
        "last_survey_date": "2020-02-19",
        "center": (77.6175, 12.9055),
        "aspect": 1.32,
        "rotation": 28.0,
        "observations": [
            {"year": 2020, "season": "Jan-Feb", "mndwi_water_ha": 96.5, "ndvi_weed_pct": 18.0, "ndbi_buffer_mean": 0.06},
            {"year": 2023, "season": "Jan-Feb", "mndwi_water_ha": 88.2, "ndvi_weed_pct": 29.0, "ndbi_buffer_mean": 0.08},
            {"year": 2026, "season": "Jan-Feb", "mndwi_water_ha": 83.0, "ndvi_weed_pct": 38.5, "ndbi_buffer_mean": 0.09},
        ],
    },
    # --- Healthy Baselines ---
    {
        "lake_id": "BLR_004",
        "name": "Sankey Tank",
        "zone": "West",
        "register_area_ha": 15.0,
        "last_survey_date": "2024-08-22",
        "center": (77.5735, 13.0102),
        "aspect": 1.28,
        "rotation": -18.0,
        "observations": [
            {"year": 2020, "season": "Jan-Feb", "mndwi_water_ha": 14.1, "ndvi_weed_pct": 6.5, "ndbi_buffer_mean": 0.04},
            {"year": 2023, "season": "Jan-Feb", "mndwi_water_ha": 14.3, "ndvi_weed_pct": 5.8, "ndbi_buffer_mean": 0.04},
            {"year": 2026, "season": "Jan-Feb", "mndwi_water_ha": 14.0, "ndvi_weed_pct": 6.0, "ndbi_buffer_mean": 0.05},
        ],
    },
    {
        "lake_id": "BLR_005",
        "name": "Jakkur Lake",
        "zone": "Yelahanka",
        "register_area_ha": 64.5,
        "last_survey_date": "2024-03-11",
        "center": (77.6065, 13.0805),
        "aspect": 1.50,
        "rotation": 34.0,
        "observations": [
            {"year": 2020, "season": "Jan-Feb", "mndwi_water_ha": 58.2, "ndvi_weed_pct": 9.0, "ndbi_buffer_mean": 0.05},
            {"year": 2023, "season": "Jan-Feb", "mndwi_water_ha": 59.4, "ndvi_weed_pct": 10.2, "ndbi_buffer_mean": 0.06},
            {"year": 2026, "season": "Jan-Feb", "mndwi_water_ha": 57.6, "ndvi_weed_pct": 11.5, "ndbi_buffer_mean": 0.06},
        ],
    },
    {
        "lake_id": "BLR_006",
        "name": "Ulsoor Lake",
        "zone": "East",
        "register_area_ha": 50.0,
        "last_survey_date": "2023-11-05",
        "center": (77.6285, 12.9825),
        "aspect": 1.62,
        "rotation": 42.0,
        "observations": [
            {"year": 2020, "season": "Jan-Feb", "mndwi_water_ha": 45.8, "ndvi_weed_pct": 12.0, "ndbi_buffer_mean": 0.07},
            {"year": 2023, "season": "Jan-Feb", "mndwi_water_ha": 44.6, "ndvi_weed_pct": 15.0, "ndbi_buffer_mean": 0.07},
            {"year": 2026, "season": "Jan-Feb", "mndwi_water_ha": 43.9, "ndvi_weed_pct": 16.5, "ndbi_buffer_mean": 0.08},
        ],
    },
    {
        "lake_id": "BLR_007",
        "name": "Hebbal Lake",
        "zone": "Yelahanka",
        "register_area_ha": 75.2,
        "last_survey_date": "2024-01-18",
        "center": (77.5865, 13.0460),
        "aspect": 1.48,
        "rotation": -25.0,
        "observations": [
            {"year": 2020, "season": "Jan-Feb", "mndwi_water_ha": 67.5, "ndvi_weed_pct": 11.0, "ndbi_buffer_mean": 0.06},
            {"year": 2023, "season": "Jan-Feb", "mndwi_water_ha": 66.0, "ndvi_weed_pct": 13.5, "ndbi_buffer_mean": 0.07},
            {"year": 2026, "season": "Jan-Feb", "mndwi_water_ha": 64.8, "ndvi_weed_pct": 14.0, "ndbi_buffer_mean": 0.08},
        ],
    },
    {
        "lake_id": "BLR_008",
        "name": "Kaikondrahalli Lake",
        "zone": "Mahadevapura",
        "register_area_ha": 19.6,
        "last_survey_date": "2024-09-02",
        "center": (77.6745, 12.9150),
        "aspect": 1.30,
        "rotation": -45.0,
        "observations": [
            {"year": 2020, "season": "Jan-Feb", "mndwi_water_ha": 17.8, "ndvi_weed_pct": 8.0, "ndbi_buffer_mean": 0.05},
            {"year": 2023, "season": "Jan-Feb", "mndwi_water_ha": 17.4, "ndvi_weed_pct": 9.5, "ndbi_buffer_mean": 0.06},
            {"year": 2026, "season": "Jan-Feb", "mndwi_water_ha": 16.9, "ndvi_weed_pct": 10.0, "ndbi_buffer_mean": 0.07},
        ],
    },
    {
        "lake_id": "BLR_009",
        "name": "Agara Lake",
        "zone": "Bommanahalli",
        "register_area_ha": 39.8,
        "last_survey_date": "2024-05-16",
        "center": (77.6435, 12.9225),
        "aspect": 1.42,
        "rotation": 8.0,
        "observations": [
            {"year": 2020, "season": "Jan-Feb", "mndwi_water_ha": 35.6, "ndvi_weed_pct": 10.5, "ndbi_buffer_mean": 0.05},
            {"year": 2023, "season": "Jan-Feb", "mndwi_water_ha": 34.8, "ndvi_weed_pct": 12.0, "ndbi_buffer_mean": 0.06},
            {"year": 2026, "season": "Jan-Feb", "mndwi_water_ha": 33.9, "ndvi_weed_pct": 13.5, "ndbi_buffer_mean": 0.07},
        ],
    },
    # --- Shrinking / Suspected Shore-Disturbance Peripheral Tanks ---
    {
        "lake_id": "BLR_010",
        "name": "Panathur Lake",
        "zone": "Mahadevapura",
        "register_area_ha": 28.0,
        "last_survey_date": "2018-04-10",
        "center": (77.7055, 12.9380),
        "aspect": 1.38,
        "rotation": -14.0,
        "observations": [
            {"year": 2020, "season": "Jan-Feb", "mndwi_water_ha": 19.4, "ndvi_weed_pct": 21.0, "ndbi_buffer_mean": 0.10},
            {"year": 2023, "season": "Jan-Feb", "mndwi_water_ha": 13.2, "ndvi_weed_pct": 26.5, "ndbi_buffer_mean": 0.16},
            {"year": 2026, "season": "Jan-Feb", "mndwi_water_ha": 7.8, "ndvi_weed_pct": 33.0, "ndbi_buffer_mean": 0.22},
        ],
    },
    {
        "lake_id": "BLR_011",
        "name": "Doddakannelli Lake",
        "zone": "Mahadevapura",
        "register_area_ha": 24.5,
        "last_survey_date": "2018-08-21",
        "center": (77.6945, 12.9060),
        "aspect": 1.25,
        "rotation": 50.0,
        "observations": [
            {"year": 2020, "season": "Jan-Feb", "mndwi_water_ha": 16.5, "ndvi_weed_pct": 16.0, "ndbi_buffer_mean": 0.08},
            {"year": 2023, "season": "Jan-Feb", "mndwi_water_ha": 9.8, "ndvi_weed_pct": 19.0, "ndbi_buffer_mean": 0.14},
            {"year": 2026, "season": "Jan-Feb", "mndwi_water_ha": 3.4, "ndvi_weed_pct": 22.0, "ndbi_buffer_mean": 0.20},
        ],
    },
    {
        "lake_id": "BLR_012",
        "name": "Chikkabellandur Tank",
        "zone": "Mahadevapura",
        "register_area_ha": 18.5,
        "last_survey_date": "2017-12-03",
        "center": (77.6915, 12.9195),
        "aspect": 1.22,
        "rotation": -32.0,
        "observations": [
            {"year": 2020, "season": "Jan-Feb", "mndwi_water_ha": 11.2, "ndvi_weed_pct": 19.5, "ndbi_buffer_mean": 0.11},
            {"year": 2023, "season": "Jan-Feb", "mndwi_water_ha": 4.1, "ndvi_weed_pct": 24.0, "ndbi_buffer_mean": 0.18},
            {"year": 2026, "season": "Jan-Feb", "mndwi_water_ha": 0.0, "ndvi_weed_pct": 14.0, "ndbi_buffer_mean": 0.25},
        ],
    },
    {
        "lake_id": "BLR_013",
        "name": "Kaggadasapura Lake",
        "zone": "East",
        "register_area_ha": 17.4,
        "last_survey_date": "2019-03-27",
        "center": (77.6780, 12.9840),
        "aspect": 1.35,
        "rotation": 20.0,
        "observations": [
            {"year": 2020, "season": "Jan-Feb", "mndwi_water_ha": 13.5, "ndvi_weed_pct": 24.0, "ndbi_buffer_mean": 0.09},
            {"year": 2023, "season": "Jan-Feb", "mndwi_water_ha": 10.6, "ndvi_weed_pct": 31.0, "ndbi_buffer_mean": 0.13},
            {"year": 2026, "season": "Jan-Feb", "mndwi_water_ha": 8.1, "ndvi_weed_pct": 36.0, "ndbi_buffer_mean": 0.16},
        ],
    },
    {
        "lake_id": "BLR_014",
        "name": "Rampura Lake",
        "zone": "East",
        "register_area_ha": 72.0,
        "last_survey_date": "2018-09-12",
        "center": (77.7165, 13.0285),
        "aspect": 1.55,
        "rotation": -55.0,
        "observations": [
            {"year": 2020, "season": "Jan-Feb", "mndwi_water_ha": 52.0, "ndvi_weed_pct": 15.0, "ndbi_buffer_mean": 0.07},
            {"year": 2023, "season": "Jan-Feb", "mndwi_water_ha": 39.5, "ndvi_weed_pct": 22.0, "ndbi_buffer_mean": 0.12},
            {"year": 2026, "season": "Jan-Feb", "mndwi_water_ha": 28.4, "ndvi_weed_pct": 27.5, "ndbi_buffer_mean": 0.17},
        ],
    },
    {
        "lake_id": "BLR_015",
        "name": "Horamavu Agara Lake",
        "zone": "East",
        "register_area_ha": 22.0,
        "last_survey_date": "2019-01-30",
        "center": (77.6590, 13.0265),
        "aspect": 1.36,
        "rotation": 62.0,
        "observations": [
            {"year": 2020, "season": "Jan-Feb", "mndwi_water_ha": 16.0, "ndvi_weed_pct": 14.0, "ndbi_buffer_mean": 0.08},
            {"year": 2023, "season": "Jan-Feb", "mndwi_water_ha": 11.4, "ndvi_weed_pct": 20.0, "ndbi_buffer_mean": 0.12},
            {"year": 2026, "season": "Jan-Feb", "mndwi_water_ha": 7.6, "ndvi_weed_pct": 25.0, "ndbi_buffer_mean": 0.15},
        ],
    },
    {
        "lake_id": "BLR_016",
        "name": "Rachenahalli Lake",
        "zone": "Yelahanka",
        "register_area_ha": 52.4,
        "last_survey_date": "2020-07-15",
        "center": (77.6190, 13.0630),
        "aspect": 1.44,
        "rotation": -10.0,
        "observations": [
            {"year": 2020, "season": "Jan-Feb", "mndwi_water_ha": 43.2, "ndvi_weed_pct": 11.0, "ndbi_buffer_mean": 0.06},
            {"year": 2023, "season": "Jan-Feb", "mndwi_water_ha": 38.0, "ndvi_weed_pct": 14.5, "ndbi_buffer_mean": 0.10},
            {"year": 2026, "season": "Jan-Feb", "mndwi_water_ha": 33.1, "ndvi_weed_pct": 17.5, "ndbi_buffer_mean": 0.13},
        ],
    },
    {
        "lake_id": "BLR_017",
        "name": "Puttenahalli Lake",
        "zone": "South",
        "register_area_ha": 13.2,
        "last_survey_date": "2018-02-09",
        "center": (77.5845, 12.8905),
        "aspect": 1.26,
        "rotation": 18.0,
        "observations": [
            {"year": 2020, "season": "Jan-Feb", "mndwi_water_ha": 8.9, "ndvi_weed_pct": 18.0, "ndbi_buffer_mean": 0.09},
            {"year": 2023, "season": "Jan-Feb", "mndwi_water_ha": 4.3, "ndvi_weed_pct": 21.0, "ndbi_buffer_mean": 0.13},
            {"year": 2026, "season": "Jan-Feb", "mndwi_water_ha": 0.0, "ndvi_weed_pct": 12.0, "ndbi_buffer_mean": 0.16},
        ],
    },
    {
        "lake_id": "BLR_018",
        "name": "Nagawara Lake",
        "zone": "East",
        "register_area_ha": 31.0,
        "last_survey_date": "2019-10-18",
        "center": (77.6120, 13.0445),
        "aspect": 1.40,
        "rotation": 35.0,
        "observations": [
            {"year": 2020, "season": "Jan-Feb", "mndwi_water_ha": 24.8, "ndvi_weed_pct": 17.0, "ndbi_buffer_mean": 0.07},
            {"year": 2023, "season": "Jan-Feb", "mndwi_water_ha": 20.5, "ndvi_weed_pct": 24.0, "ndbi_buffer_mean": 0.11},
            {"year": 2026, "season": "Jan-Feb", "mndwi_water_ha": 17.2, "ndvi_weed_pct": 32.0, "ndbi_buffer_mean": 0.15},
        ],
    },
]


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


def _to_canvas_points(
    ring: list[list[float]],
    cx: float,
    cy: float,
    scale_px: float,
    canvas_w: int,
    canvas_h: int,
    shrink_factor: float = 1.0,
) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    for lng, lat in ring:
        dx = (lng - cx) * shrink_factor
        dy = (lat - cy) * shrink_factor
        px = canvas_w * 0.5 + dx * scale_px
        py = canvas_h * 0.52 - dy * scale_px
        pts.append((px, py))
    return pts


def render_thumbnail(
    lake: dict[str, Any],
    obs: dict[str, Any],
    baseline_obs: dict[str, Any],
    out_path: Path,
) -> None:
    """Render a crisp 640x480 schematic Sentinel-2 mask PNG aligned across years."""
    w, h = 640, 480
    img = Image.new("RGBA", (w, h), (15, 23, 42, 255))
    draw = ImageDraw.Draw(img, "RGBA")

    # Subtle map grid
    for gx in range(40, w, 40):
        draw.line([(gx, 48), (gx, h - 42)], fill=(30, 41, 59, 170), width=1)
    for gy in range(60, h - 42, 40):
        draw.line([(0, gy), (w, gy)], fill=(30, 41, 59, 170), width=1)

    ring = lake["geometry"]["coordinates"][0]
    lngs = [p[0] for p in ring]
    lats = [p[1] for p in ring]
    cx = (min(lngs) + max(lngs)) * 0.5
    cy = (min(lats) + max(lats)) * 0.5
    span = max(max(lngs) - min(lngs), max(lats) - min(lats), 1e-4)
    scale_px = min(w * 0.54, h * 0.50) / span

    # 1. 100 m shore-buffer disturbance ring (outer halo)
    ndbi = obs["ndbi_buffer_mean"]
    ndbi_delta = ndbi - baseline_obs["ndbi_buffer_mean"]
    if ndbi_delta >= 0.05 or ndbi >= 0.15:
        ring_fill = (239, 68, 68, 125)
        ring_outline = (248, 113, 113, 235)
    elif ndbi >= 0.10 or ndbi_delta >= 0.02:
        ring_fill = (249, 115, 22, 105)
        ring_outline = (251, 146, 60, 220)
    else:
        ring_fill = (71, 85, 105, 85)
        ring_outline = (148, 163, 184, 170)

    outer_pts = _to_canvas_points(ring, cx, cy, scale_px, w, h, shrink_factor=1.24)
    draw.polygon(outer_pts, fill=ring_fill, outline=ring_outline)

    # 2. Official BBMP/KSRSAC lake bed (exposed dry silt/encroached bed beneath water)
    reg_pts = _to_canvas_points(ring, cx, cy, scale_px, w, h, shrink_factor=1.0)
    draw.polygon(reg_pts, fill=(100, 92, 82, 225), outline=(226, 232, 240, 230))

    # 3. Open water MNDWI polygon scaled by square root of water-area ratio
    water_ratio = max(0.0, min(1.0, obs["mndwi_water_ha"] / lake["register_area_ha"]))
    if water_ratio > 0.005:
        water_scale = math.sqrt(water_ratio)
        water_pts = _to_canvas_points(ring, cx, cy, scale_px, w, h, shrink_factor=water_scale)
        draw.polygon(water_pts, fill=(14, 165, 233, 235), outline=(125, 211, 252, 255))

        # 4. In-lake NDVI weed cover patches inside water footprint
        weed_pct = obs["ndvi_weed_pct"]
        if weed_pct > 2.0:
            weed_count = max(3, int(weed_pct / 4.0))
            seed_base = int(lake["lake_id"].split("_")[1]) * 31 + obs["year"]
            min_wx = min(p[0] for p in water_pts)
            max_wx = max(p[0] for p in water_pts)
            min_wy = min(p[1] for p in water_pts)
            max_wy = max(p[1] for p in water_pts)
            rx_span = max(8.0, (max_wx - min_wx) * 0.35)
            ry_span = max(8.0, (max_wy - min_wy) * 0.35)
            for idx in range(weed_count):
                ang = (idx * 2.39996) + seed_base * 0.17
                dist = 0.25 + 0.65 * ((idx % 5) / 4.0)
                px = w * 0.5 + math.cos(ang) * rx_span * dist
                py = h * 0.52 + math.sin(ang) * ry_span * dist
                rad = 8 + (weed_pct / 100.0) * 18 + (idx % 3) * 3
                draw.ellipse(
                    (px - rad * 1.2, py - rad * 0.85, px + rad * 1.2, py + rad * 0.85),
                    fill=(34, 197, 94, 195),
                    outline=(134, 239, 172, 220),
                )
    else:
        # Dry / silted basin label
        font_warn = _load_font(16, bold=True)
        draw.text((w * 0.5 - 78, h * 0.51 - 10), "DRY / SILTED BASIN", fill=(254, 202, 202, 240), font=font_warn)

    # Top header HUD
    draw.rectangle([(0, 0), (w, 54)], fill=(15, 23, 42, 240))
    draw.line([(0, 54), (w, 54)], fill=(51, 65, 85, 255), width=1)

    font_title = _load_font(16, bold=True)
    font_sub = _load_font(13, bold=False)
    font_legend = _load_font(11, bold=False)

    draw.text(
        (16, 8),
        f"{lake['lake_id']} · {lake['name']}  |  {obs['year']} ({obs['season']})",
        fill=(248, 250, 252, 255),
        font=font_title,
    )
    draw.text(
        (16, 31),
        f"MNDWI Water: {obs['mndwi_water_ha']:.1f} ha (Reg: {lake['register_area_ha']:.1f} ha)  |  NDVI Weeds: {obs['ndvi_weed_pct']:.1f}%  |  100m NDBI: {obs['ndbi_buffer_mean']:.2f}",
        fill=(148, 163, 184, 255),
        font=font_sub,
    )

    # Bottom legend strip
    draw.rectangle([(0, h - 38), (w, h)], fill=(15, 23, 42, 240))
    draw.line([(0, h - 38), (w, h - 38)], fill=(51, 65, 85, 255), width=1)

    legend_items = [
        ((14, 165, 233, 255), "MNDWI Water"),
        ((34, 197, 94, 255), "NDVI Weeds"),
        ((239, 68, 68, 255), "100m NDBI Buffer"),
        ((100, 92, 82, 255), "Exposed Register Bed"),
    ]
    lx = 16
    for color, label in legend_items:
        draw.rectangle([(lx, h - 25), (lx + 12, h - 13)], fill=color, outline=(226, 232, 240, 200))
        draw.text((lx + 18, h - 26), label, fill=(203, 213, 225, 255), font=font_legend)
        lx += 145

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out_path, format="PNG")


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    THUMB_DIR.mkdir(parents=True, exist_ok=True)

    lakes_output: list[dict[str, Any]] = []
    geojson_features: list[dict[str, Any]] = []

    for idx, spec in enumerate(LAKE_SPECS, start=1):
        ring = _organic_polygon(
            center_lng=spec["center"][0],
            center_lat=spec["center"][1],
            target_area_ha=spec["register_area_ha"],
            aspect=spec["aspect"],
            rotation_deg=spec["rotation"],
            seed=idx,
        )
        lake_id = spec["lake_id"]
        before_img = f"{lake_id}_2020.png"
        after_img = f"{lake_id}_2026.png"

        lake_record = {
            "lake_id": lake_id,
            "name": spec["name"],
            "zone": spec["zone"],
            "register_area_ha": spec["register_area_ha"],
            "register_source": "BBMP/KSRSAC Reference Record",
            "last_survey_date": spec["last_survey_date"],
            "verification_status": "Unverified",
            "geometry": {
                "type": "Polygon",
                "coordinates": [ring],
            },
            "observations": spec["observations"],
            "before_img": before_img,
            "after_img": after_img,
        }
        lakes_output.append(lake_record)

        geojson_features.append(
            {
                "type": "Feature",
                "properties": {
                    "lake_id": lake_id,
                    "name": spec["name"],
                    "zone": spec["zone"],
                    "register_area_ha": spec["register_area_ha"],
                    "register_source": "BBMP/KSRSAC Reference Record",
                    "last_survey_date": spec["last_survey_date"],
                },
                "geometry": lake_record["geometry"],
            }
        )

        obs_by_year = {o["year"]: o for o in spec["observations"]}
        render_thumbnail(lake_record, obs_by_year[2020], obs_by_year[2020], THUMB_DIR / before_img)
        render_thumbnail(lake_record, obs_by_year[2026], obs_by_year[2020], THUMB_DIR / after_img)

    lakes_json_path = DATA_DIR / "lakes_data.json"
    with lakes_json_path.open("w", encoding="utf-8") as f:
        json.dump(lakes_output, f, indent=2)

    lakes_geojson_path = DATA_DIR / "lakes.geojson"
    with lakes_geojson_path.open("w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "features": geojson_features}, f, indent=2)

    print(f"Generated {len(lakes_output)} lakes in {lakes_json_path}")
    print(f"Generated GeoJSON features in {lakes_geojson_path}")
    print(f"Generated {len(lakes_output) * 2} thumbnail PNGs in {THUMB_DIR}")


if __name__ == "__main__":
    main()
