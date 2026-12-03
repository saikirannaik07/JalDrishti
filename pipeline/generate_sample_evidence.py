"""Prepare real lake Before/After sample photos with verified EXIF GPS (<500 m to OSM polygons)
and timestamps using Pillow, piexif, exifread, and Shapely/PyProj.
"""

from __future__ import annotations

import io
import json
import math
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import exifread
import numpy as np
import piexif
from PIL import Image, ImageOps
from shapely.geometry import MultiPolygon, Point, Polygon, shape

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
LAKES_JSON_PATH = DATA_DIR / "lakes_data.json"
OUT_DIR = DATA_DIR / "sample_evidence"
RAW_DIR = OUT_DIR / "raw"

OBSOLETE_SAMPLE_FILES = [
    "bellandur_sewage_geotagged.jpg",
    "bellandur_weeds_geotagged.jpg",
    "bellandur_work_done_geotagged.jpg",
    "sankey_fence_geotagged.jpg",
    "varthur_encroachment_geotagged.jpg",
    "varthur_work_done_geotagged.jpg",
]

BELLANDUR_PHOTO_COORDS = (12.936857, 77.671951)


def _to_piexif_dms(value: float) -> tuple[tuple[int, int], tuple[int, int], tuple[int, int]]:
    av = abs(value)
    deg = int(av)
    min_float = (av - deg) * 60.0
    minutes = int(min_float)
    sec_num = int(round((min_float - minutes) * 60.0 * 1000))
    return ((deg, 1), (minutes, 1), (sec_num, 1000))


def _distance_to_osm_polygon_m(lat: float, lng: float, geometry: dict[str, Any]) -> float:
    """Metric distance in meters from (lat, lng) to real OSM Polygon/MultiPolygon (0.0 if inside)."""
    ref_lat = 12.9716
    m_lat = 110_600.0
    m_lng = 111_320.0 * math.cos(math.radians(ref_lat))

    def _conv(coords: list[list[float]]) -> list[tuple[float, float]]:
        return [((c[0] - 77.5946) * m_lng, (c[1] - ref_lat) * m_lat) for c in coords]

    gtype = geometry.get("type", "Polygon")
    coords = geometry.get("coordinates", [])
    if gtype == "Polygon":
        poly: Polygon | MultiPolygon = Polygon(_conv(coords[0]), [_conv(r) for r in coords[1:]])
    else:
        poly = MultiPolygon([Polygon(_conv(pc[0]), [_conv(r) for r in pc[1:]]) for pc in coords])

    pt = Point((lng - 77.5946) * m_lng, (lat - ref_lat) * m_lat)
    if poly.contains(pt) or poly.touches(pt):
        return 0.0
    return float(poly.distance(pt))


def _representative_point(lake_record: dict[str, Any]) -> tuple[float, float]:
    geom = shape(lake_record["geometry"])
    if isinstance(geom, MultiPolygon):
        geom = max(geom.geoms, key=lambda p: p.area)
    pt = geom.representative_point()
    return (round(float(pt.y), 6), round(float(pt.x), 6))


def crop_banner_and_red_frame(img: Image.Image) -> Image.Image:
    """Remove baked-in top/bottom dark banners (~14%) and thin red side borders."""
    arr = np.array(img.convert("RGB"))
    h, w, _ = arr.shape

    # Measure brightness in the central horizontal band; find the inner dark navy banner edges
    center_band = arr[:, 24 : w - 24]
    row_lum = center_band.mean(axis=(1, 2))
    row_rb = (center_band[:, :, 2].astype(int) - center_band[:, :, 0].astype(int)).mean(axis=1)

    search_top_end = int(h * 0.22)
    dark_top = np.where(row_lum[:search_top_end] < 65)[0]
    y_top = (int(dark_top[-1]) + 2) if len(dark_top) else int(h * 0.14)

    search_bot_start = int(h * 0.78)
    dark_bot = np.where(row_lum[search_bot_start:] < 65)[0]
    y_bot = (
        search_bot_start + int(dark_bot[0]) - 2
        if len(dark_bot)
        else int(h * 0.86)
    )

    # Detect thin vertical red border lines on left/right edges
    mid_strip = arr[y_top:y_bot, :, :]
    red_excess = (mid_strip[:, :, 0].astype(int) - mid_strip[:, :, 1].astype(int)).mean(axis=0)
    left_red = np.where(red_excess[:24] > 35)[0]
    right_red = np.where(red_excess[w - 24 :] > 35)[0]

    x_left = (int(left_red[-1]) + 3) if len(left_red) else 10
    x_right = (w - 24 + int(right_red[0]) - 3) if len(right_red) else (w - 10)

    return img.crop((max(0, x_left), max(0, y_top), min(w, x_right), min(h, y_bot)))


def save_geotagged_jpeg(
    raw_path: Path,
    out_path: Path,
    *,
    lat: float | None,
    lng: float | None,
    dt_str: str | None,
    strip_banner: bool = False,
) -> tuple[int, int]:
    """Load source image, optionally crop banners, write clean JPEG with or without piexif GPS/EXIF."""
    img = ImageOps.exif_transpose(Image.open(raw_path)).convert("RGB")
    if strip_banner:
        img = crop_banner_and_red_frame(img)

    if lat is None or lng is None or dt_str is None:
        img.save(out_path, format="JPEG", quality=92)
        return img.size

    exif_dict: dict[str, Any] = {
        "0th": {},
        "Exif": {
            piexif.ExifIFD.DateTimeOriginal: dt_str.encode("ascii"),
            piexif.ExifIFD.DateTimeDigitized: dt_str.encode("ascii"),
        },
        "GPS": {
            piexif.GPSIFD.GPSVersionID: (2, 3, 0, 0),
            piexif.GPSIFD.GPSLatitudeRef: b"N" if lat >= 0 else b"S",
            piexif.GPSIFD.GPSLatitude: _to_piexif_dms(lat),
            piexif.GPSIFD.GPSLongitudeRef: b"E" if lng >= 0 else b"W",
            piexif.GPSIFD.GPSLongitude: _to_piexif_dms(lng),
        },
        "1st": {},
        "thumbnail": None,
    }
    exif_bytes = piexif.dump(exif_dict)
    img.save(out_path, format="JPEG", quality=92, exif=exif_bytes)
    return img.size


def _dms_to_decimal(values: list[Any], ref: str) -> float:
    def _ratio(v: Any) -> float:
        return float(v.num) / float(v.den) if getattr(v, "den", 1) else float(v.num)

    d, m, s = (_ratio(values[0]), _ratio(values[1]), _ratio(values[2]))
    dec = d + m / 60.0 + s / 3600.0
    return -dec if ref.upper() in ("S", "W") else dec


def verify_with_exifread(
    out_path: Path,
    lake_id: str | None,
    lakes_by_id: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    raw_bytes = out_path.read_bytes()
    tags = exifread.process_file(io.BytesIO(raw_bytes), details=False)
    lat_tag = tags.get("GPS GPSLatitude")
    lat_ref = tags.get("GPS GPSLatitudeRef")
    lng_tag = tags.get("GPS GPSLongitude")
    lng_ref = tags.get("GPS GPSLongitudeRef")
    dt_tag = tags.get("EXIF DateTimeOriginal")

    if lat_tag and lat_ref and lng_tag and lng_ref:
        lat_val = round(_dms_to_decimal(lat_tag.values, str(lat_ref)), 6)
        lng_val = round(_dms_to_decimal(lng_tag.values, str(lng_ref)), 6)
        dist_m = (
            round(_distance_to_osm_polygon_m(lat_val, lng_val, lakes_by_id[lake_id]["geometry"]), 1)
            if lake_id
            else None
        )
    else:
        lat_val, lng_val, dist_m = None, None, None

    return {
        "file": out_path.name,
        "lake_id": lake_id or "None",
        "lat": lat_val,
        "lng": lng_val,
        "dist_m": dist_m,
        "dt": str(dt_tag) if dt_tag else "None",
    }


def main() -> None:
    if not LAKES_JSON_PATH.exists():
        raise FileNotFoundError(f"Missing {LAKES_JSON_PATH}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for stale_name in OBSOLETE_SAMPLE_FILES:
        stale_path = OUT_DIR / stale_name
        if stale_path.exists():
            stale_path.unlink()

    with LAKES_JSON_PATH.open("r", encoding="utf-8") as f:
        lakes_by_id = {lk["lake_id"]: lk for lk in json.load(f)}

    now_local = datetime.now()
    dt_before = (now_local - timedelta(days=2)).strftime("%Y:%m:%d %H:%M:%S")
    dt_after = now_local.strftime("%Y:%m:%d %H:%M:%S")

    varthur_lat, varthur_lng = _representative_point(lakes_by_id["BLR_002"])
    chikka_lat, chikka_lng = _representative_point(lakes_by_id["BLR_012"])

    bel_lat, bel_lng = BELLANDUR_PHOTO_COORDS
    bel_dist = _distance_to_osm_polygon_m(bel_lat, bel_lng, lakes_by_id["BLR_001"]["geometry"])
    if bel_dist >= 500.0:
        bel_lat, bel_lng = _representative_point(lakes_by_id["BLR_001"])

    jobs = [
        # Pair 1 — Varthur Lake (BLR_002) Weed Choking
        ("varthur_weeds_before_raw.jpg", "varthur_weeds_before_geotagged.jpg", "BLR_002", varthur_lat, varthur_lng, dt_before, False),
        ("varthur_weeds_after_raw.jpg", "varthur_weeds_after_geotagged.jpg", "BLR_002", varthur_lat, varthur_lng, dt_after, False),
        # Pair 2 — Chikkabellandur Tank (BLR_012) Outlet Sewage & Garbage
        ("chikkabellandur_sewage_before_raw.jpg", "chikkabellandur_sewage_before_geotagged.jpg", "BLR_012", chikka_lat, chikka_lng, dt_before, False),
        ("chikkabellandur_sewage_after_raw.jpg", "chikkabellandur_sewage_after_geotagged.jpg", "BLR_012", chikka_lat, chikka_lng, dt_after, False),
        # Pair 3 — Bellandur Lake (BLR_001) Storm Drain Sewage (crop dark banners & red borders)
        ("bellandur_sewage_before_raw.jpg", "bellandur_sewage_before_geotagged.jpg", "BLR_001", bel_lat, bel_lng, dt_before, True),
        ("bellandur_sewage_after_raw.jpg", "bellandur_sewage_after_geotagged.jpg", "BLR_001", bel_lat, bel_lng, dt_after, True),
        # Negative test — Stripped EXIF
        ("varthur_weeds_before_raw.jpg", "no_gps_photo.jpg", None, None, None, None, False),
    ]

    print(f"{'File':<42} {'Size':<11} {'Lake':<8} {'GPS':<22} {'Dist(m)':<8} {'EXIF DateTimeOriginal'}")
    print("-" * 116)
    for raw_name, out_name, lake_id, lat, lng, dt_str, crop in jobs:
        raw_path = RAW_DIR / raw_name
        if not raw_path.exists():
            raise FileNotFoundError(f"Missing raw asset {raw_path}")
        out_path = OUT_DIR / out_name
        size = save_geotagged_jpeg(
            raw_path,
            out_path,
            lat=lat,
            lng=lng,
            dt_str=dt_str,
            strip_banner=crop,
        )
        ver = verify_with_exifread(out_path, lake_id, lakes_by_id)
        if lake_id is not None:
            assert ver["dist_m"] is not None and ver["dist_m"] < 500.0, f"{out_name} outside 500 m!"
            assert ver["dt"] != "None", f"{out_name} missing DateTimeOriginal!"
        else:
            assert ver["lat"] is None and ver["lng"] is None, "no_gps_photo.jpg must have zero GPS tags!"

        gps_txt = f"{ver['lat']}, {ver['lng']}" if ver["lat"] is not None else "STRIPPED (None)"
        dist_txt = f"{ver['dist_m']:.1f}" if ver["dist_m"] is not None else "N/A"
        print(f"{ver['file']:<42} {str(size):<11} {ver['lake_id']:<8} {gps_txt:<22} {dist_txt:<8} {ver['dt']}")


if __name__ == "__main__":
    main()
