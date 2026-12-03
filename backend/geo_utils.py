"""Geospatial matching, EXIF GPS/DateTime extraction, department routing, flags & Threat Score."""

from __future__ import annotations

import io
import math
from datetime import date, datetime
from typing import Any

import exifread
from shapely.geometry import MultiPolygon, Point, Polygon
from shapely.ops import unary_union

MAX_MATCH_RADIUS_METERS = 500.0
SLA_DAYS = 7

# Local metric projection origin centered on Bengaluru (~12.97 deg N, 77.59 deg E)
REF_LAT_DEG = 12.9716
REF_LNG_DEG = 77.5946
METERS_PER_DEG_LAT = 110_600.0
METERS_PER_DEG_LNG = 111_320.0 * math.cos(math.radians(REF_LAT_DEG))

SHORE_DISTURBANCE_LABEL = "Suspected Encroachment / Bare-Ground Disturbance (Requires Verification)"

DEPARTMENTS = ["BBMP Lakes", "BWSSB", "Revenue Dept", "KSPCB"]

CATEGORY_DEPARTMENT_ROUTING: dict[str, tuple[str, str]] = {
    "Sewage Inflow": ("BWSSB", "KSPCB"),
    "Suspected Encroachment": ("Revenue Dept", "BBMP Lakes"),
    "Weed Choking": ("BBMP Lakes", "KSPCB"),
    "Garbage Dumping": ("BBMP Lakes", "KSPCB"),
    "Broken Fence": ("BBMP Lakes", "KSPCB"),
}

ACTIVE_COMPLAINT_STATUSES = {
    "Open",
    "Assigned",
    "Escalated",
    "Pending Verification",
}


def route_departments(category: str) -> tuple[str, str]:
    """Return (primary_department, backup_department) for a citizen complaint category."""
    return CATEGORY_DEPARTMENT_ROUTING.get(category, ("BBMP Lakes", "KSPCB"))


def _to_local_meters(lng: float, lat: float) -> tuple[float, float]:
    """Convert WGS84 (lng, lat) to local planar meters relative to Bengaluru center."""
    return (
        (lng - REF_LNG_DEG) * METERS_PER_DEG_LNG,
        (lat - REF_LAT_DEG) * METERS_PER_DEG_LAT,
    )


def _ring_to_local_meters(ring: list[list[float]]) -> list[tuple[float, float]]:
    return [_to_local_meters(pt[0], pt[1]) for pt in ring]


def polygon_from_geojson(geometry: dict[str, Any]) -> Polygon | MultiPolygon:
    """Build a Shapely Polygon/MultiPolygon in local Bengaluru meters from GeoJSON."""
    gtype = geometry.get("type", "Polygon")
    coords = geometry.get("coordinates", [])
    if not coords:
        raise ValueError("Empty polygon coordinates")

    if gtype == "Polygon":
        exterior = _ring_to_local_meters(coords[0])
        holes = [_ring_to_local_meters(r) for r in coords[1:]]
        return Polygon(exterior, holes)

    if gtype == "MultiPolygon":
        polys = []
        for poly_coords in coords:
            if not poly_coords:
                continue
            exterior = _ring_to_local_meters(poly_coords[0])
            holes = [_ring_to_local_meters(r) for r in poly_coords[1:]]
            polys.append(Polygon(exterior, holes))
        if not polys:
            raise ValueError("Empty MultiPolygon coordinates")
        return unary_union(polys)

    raise ValueError(f"Unsupported geometry type: {gtype}")


def representative_wgs84_point(geometry: dict[str, Any]) -> tuple[float, float]:
    """Return (lat, lng) strictly inside a GeoJSON Polygon/MultiPolygon."""
    gtype = geometry.get("type", "Polygon")
    coords = geometry.get("coordinates", [])
    if gtype == "Polygon":
        poly = Polygon(coords[0], coords[1:])
    else:
        polys = [Polygon(pc[0], pc[1:]) for pc in coords if pc]
        poly = max(polys, key=lambda p: p.area)
    pt = poly.representative_point()
    return (round(float(pt.y), 6), round(float(pt.x), 6))


def distance_to_lake_meters(lat: float, lng: float, geometry: dict[str, Any]) -> float:
    """Return 0.0 if (lat, lng) lies inside the lake polygon, else edge distance in meters."""
    pt = Point(*_to_local_meters(lng, lat))
    poly = polygon_from_geojson(geometry)
    if poly.contains(pt) or poly.touches(pt):
        return 0.0
    return float(poly.distance(pt))


def find_nearest_lake(
    lat: float,
    lng: float,
    lakes: list[dict[str, Any]],
    max_radius_m: float = MAX_MATCH_RADIUS_METERS,
) -> tuple[dict[str, Any] | None, float | None]:
    """Find the closest lake within max_radius_m; returns (lake, dist_m) or (None, nearest_dist_m)."""
    best_lake: dict[str, Any] | None = None
    best_dist: float | None = None

    for lake in lakes:
        dist = distance_to_lake_meters(lat, lng, lake["geometry"])
        if best_dist is None or dist < best_dist:
            best_dist = dist
            best_lake = lake

    if best_lake is not None and best_dist is not None and best_dist <= max_radius_m:
        return best_lake, round(best_dist, 1)
    return None, (round(best_dist, 1) if best_dist is not None else None)


def _dms_to_decimal(dms_values: list[Any], ref: str) -> float:
    """Convert EXIF GPS degrees/minutes/seconds rationals to signed decimal degrees."""
    def _ratio_to_float(val: Any) -> float:
        return float(val.num) / float(val.den) if getattr(val, "den", 1) else float(val.num)

    deg = _ratio_to_float(dms_values[0])
    minutes = _ratio_to_float(dms_values[1])
    seconds = _ratio_to_float(dms_values[2])
    decimal = deg + (minutes / 60.0) + (seconds / 3600.0)
    if ref.upper() in ("S", "W"):
        decimal = -decimal
    return decimal


def extract_exif_gps(image_bytes: bytes) -> tuple[float, float] | None:
    """Extract (lat, lng) decimal degrees from image EXIF GPS tags via exifread."""
    if not image_bytes:
        return None
    try:
        tags = exifread.process_file(io.BytesIO(image_bytes), details=False)
    except Exception:
        return None

    lat_tag = tags.get("GPS GPSLatitude")
    lat_ref = tags.get("GPS GPSLatitudeRef")
    lng_tag = tags.get("GPS GPSLongitude")
    lng_ref = tags.get("GPS GPSLongitudeRef")

    if not (lat_tag and lat_ref and lng_tag and lng_ref):
        return None

    try:
        lat = _dms_to_decimal(lat_tag.values, str(lat_ref.values))
        lng = _dms_to_decimal(lng_tag.values, str(lng_ref.values))
        if -90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0:
            return (round(lat, 6), round(lng, 6))
    except Exception:
        return None
    return None


def extract_exif_datetime(image_bytes: bytes) -> datetime | None:
    """Extract EXIF DateTimeOriginal (or DateTimeDigitized) as a naive datetime, if present."""
    if not image_bytes:
        return None
    try:
        tags = exifread.process_file(io.BytesIO(image_bytes), details=False)
    except Exception:
        return None

    dt_tag = tags.get("EXIF DateTimeOriginal") or tags.get("EXIF DateTimeDigitized")
    if not dt_tag:
        return None

    raw = str(dt_tag.values).strip()
    for fmt in ("%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y:%m:%d %H:%M"):
        try:
            return datetime.strptime(raw[:19], fmt)
        except ValueError:
            continue
    return None


def compute_lake_metrics_and_flags(
    lake: dict[str, Any],
    open_complaints_count: int,
    reference_date: date | None = None,
) -> dict[str, Any]:
    """Compute dynamic monitoring flags, deltas, and weighted 0-100 Threat Score."""
    today = reference_date or date.today()
    obs_by_year = {int(o["year"]): o for o in lake.get("observations", [])}
    sorted_years = sorted(obs_by_year.keys())
    obs_2020 = obs_by_year.get(2020) or obs_by_year[sorted_years[0]]
    obs_2026 = obs_by_year.get(2026) or obs_by_year[sorted_years[-1]]

    water_2020 = float(obs_2020["mndwi_water_ha"])
    water_2026 = float(obs_2026["mndwi_water_ha"])
    weed_2026 = float(obs_2026["ndvi_weed_pct"])
    ndbi_2020 = float(obs_2020["ndbi_buffer_mean"])
    ndbi_2026 = float(obs_2026["ndbi_buffer_mean"])
    register_area_ha = float(lake["register_area_ha"])

    # 1. Seasonality-guarded shrinkage flag (> 15% water drop from 2020 to recent window)
    water_loss_pct = (
        max(0.0, ((water_2020 - water_2026) / water_2020) * 100.0)
        if water_2020 > 0
        else 0.0
    )
    flag_shrinking = water_loss_pct > 15.0

    # 2. Register mismatch flag (> 25% below official BBMP/KSRSAC register_area_ha)
    register_mismatch_pct = (
        max(0.0, ((register_area_ha - water_2026) / register_area_ha) * 100.0)
        if register_area_ha > 0
        else 0.0
    )
    flag_register_mismatch = register_mismatch_pct > 25.0

    # 3. Weed-choked flag (recent in-lake NDVI >= 30%)
    flag_weed_choked = weed_2026 >= 30.0

    # 4. Suspected shore disturbance / encroachment flag (NDBI increase >= 0.05)
    ndbi_delta = round(ndbi_2026 - ndbi_2020, 4)
    flag_shore_disturbance = ndbi_delta >= 0.05

    comp_water_loss = min(100.0, max(0.0, water_loss_pct))
    comp_ndbi = min(100.0, max(0.0, (ndbi_delta / 0.15) * 100.0))
    comp_weed = min(100.0, max(0.0, weed_2026))
    comp_complaints = min(100.0, (max(0, open_complaints_count) / 5.0) * 100.0)

    try:
        survey_dt = datetime.strptime(lake["last_survey_date"], "%Y-%m-%d").date()
        days_since_survey = max(0, (today - survey_dt).days)
    except Exception:
        days_since_survey = 2557
    comp_survey = min(100.0, (days_since_survey / (7.0 * 365.25)) * 100.0)

    raw_score = (
        0.40 * comp_water_loss
        + 0.30 * comp_ndbi
        + 0.15 * comp_weed
        + 0.10 * comp_complaints
        + 0.05 * comp_survey
    )

    verification_status = lake.get("verification_status", "Unverified")
    if verification_status == "False Alarm":
        threat_score = round(raw_score * 0.5, 1)
    else:
        threat_score = round(min(100.0, raw_score), 1)

    flag_labels: list[str] = []
    if flag_shrinking:
        flag_labels.append("Shrinking (>15% Water Loss)")
    if flag_weed_choked:
        flag_labels.append("Weed-Choked (NDVI >=30%)")
    if flag_shore_disturbance:
        flag_labels.append(SHORE_DISTURBANCE_LABEL)
    if flag_register_mismatch:
        flag_labels.append("Register Mismatch (>25%)")

    return {
        "current_water_ha": round(water_2026, 2),
        "baseline_2020_water_ha": round(water_2020, 2),
        "water_loss_pct": round(water_loss_pct, 1),
        "register_mismatch_pct": round(register_mismatch_pct, 1),
        "current_weed_pct": round(weed_2026, 1),
        "current_ndbi_mean": round(ndbi_2026, 3),
        "ndbi_delta": round(ndbi_delta, 3),
        "days_since_survey": days_since_survey,
        "holding_water": water_2026 > 0.0,
        "flags": {
            "shrinking": flag_shrinking,
            "register_mismatch": flag_register_mismatch,
            "weed_choked": flag_weed_choked,
            "shore_disturbance": flag_shore_disturbance,
        },
        "flag_labels": flag_labels,
        "has_any_flag": bool(flag_labels),
        "threat_score": threat_score,
        "score_breakdown": {
            "water_loss": round(0.40 * comp_water_loss, 1),
            "shore_ndbi": round(0.30 * comp_ndbi, 1),
            "weed_cover": round(0.15 * comp_weed, 1),
            "complaints": round(0.10 * comp_complaints, 1),
            "survey_age": round(0.05 * comp_survey, 1),
            "dampened": verification_status == "False Alarm",
        },
    }
