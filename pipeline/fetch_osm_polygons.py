"""Fetch real OpenStreetMap waterbody polygons for Bengaluru via Overpass API
and replace synthetic geometries in data/lakes_data.json and data/lakes.geojson.
"""

from __future__ import annotations

import json
import math
import re
import time
from pathlib import Path
from typing import Any

import requests
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, mapping, shape
from shapely.ops import polygonize, unary_union
from shapely.validation import make_valid

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
LAKES_JSON_PATH = DATA_DIR / "lakes_data.json"
LAKES_GEOJSON_PATH = DATA_DIR / "lakes.geojson"

OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]

# Bengaluru bounding box: south, west, north, east
BBOX = "12.78,77.42,13.18,77.82"

OVERPASS_QUERY = f"""
[out:json][timeout:90];
(
  way["natural"="water"]({BBOX});
  way["water"~"^(lake|pond|reservoir)$"]({BBOX});
  relation["natural"="water"]({BBOX});
  relation["water"~"^(lake|pond|reservoir)$"]({BBOX});
);
out body;
>;
out skel qt;
""".strip()

# Known Bengaluru lake reference centroids (lat, lng) & OSM spelling variants
LAKE_ALIASES: dict[str, dict[str, Any]] = {
    "BLR_001": {
        "ref": (12.9365, 77.6695),
        "aliases": ["bellandur lake", "bellandur kere", "bellanduru lake", "bellanduru kere"],
    },
    "BLR_002": {
        "ref": (12.9425, 77.7375),
        "aliases": ["varthur lake", "varthur kere", "varthuru lake", "varthuru kere"],
    },
    "BLR_003": {
        "ref": (12.9055, 77.6175),
        "aliases": ["madivala lake", "madiwala lake", "madivala kere", "madiwala kere"],
    },
    "BLR_004": {
        "ref": (13.0102, 77.5735),
        "aliases": ["sankey tank", "sankey lake", "sankey kere"],
    },
    "BLR_005": {
        "ref": (13.0805, 77.6065),
        "aliases": ["jakkur lake", "jakkur kere", "jakkuru lake"],
    },
    "BLR_006": {
        "ref": (12.9825, 77.6285),
        "aliases": ["ulsoor lake", "halasuru lake", "halasuru kere", "ulsoor kere"],
    },
    "BLR_007": {
        "ref": (13.0460, 77.5865),
        "aliases": ["hebbal lake", "hebbala lake", "hebbal kere"],
    },
    "BLR_008": {
        "ref": (12.9150, 77.6745),
        "aliases": ["kaikondrahalli lake", "kaikondrahalli kere", "kaikondanahalli lake"],
    },
    "BLR_009": {
        "ref": (12.9225, 77.6435),
        "aliases": ["agara lake", "agara kere"],
    },
    "BLR_010": {
        "ref": (12.9380, 77.7055),
        "aliases": ["panathur lake", "panathuru lake", "panathur kere", "panathuru kere"],
    },
    "BLR_011": {
        "ref": (12.9060, 77.6945),
        "aliases": [
            "doddakannelli lake",
            "doddakannalli lake",
            "doddakanahalli lake",
            "doddakannelli kere",
            "doddakannalli kere",
        ],
    },
    "BLR_012": {
        "ref": (12.9195, 77.6915),
        "aliases": [
            "chikkabellandur tank",
            "chikkabellandur lake",
            "chikkabellanduru lake",
            "chikkabellandur kere",
            "chikka bellandur lake",
        ],
    },
    "BLR_013": {
        "ref": (12.9840, 77.6780),
        "aliases": ["kaggadasapura lake", "kaggadasapura kere", "kaggadaspura lake"],
    },
    "BLR_014": {
        "ref": (13.0285, 77.7165),
        "aliases": ["rampura lake", "rampura kere"],
    },
    "BLR_015": {
        "ref": (13.0265, 77.6590),
        "aliases": ["horamavu agara lake", "horamavu agara kere", "horamavu lake"],
    },
    "BLR_016": {
        "ref": (13.0630, 77.6190),
        "aliases": ["rachenahalli lake", "rachenahalli kere"],
    },
    "BLR_017": {
        "ref": (12.8905, 77.5845),
        "aliases": ["puttenahalli lake", "puttenahalli kere"],
    },
    "BLR_018": {
        "ref": (13.0445, 77.6120),
        "aliases": ["nagawara lake", "nagavara lake", "nagawara kere", "nagavara kere"],
    },
}


def _norm_name(name: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", " ", name.lower())).strip()


def _haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _approx_area_ha(geom: Polygon | MultiPolygon) -> float:
    """Rough area in hectares for ranking candidate waterbodies at ~12.97 deg N."""
    m_per_lat = 110_600.0
    m_per_lng = 111_320.0 * math.cos(math.radians(12.97))
    return float(geom.area) * m_per_lat * m_per_lng / 10_000.0


def _extract_polygonal(geom: Any) -> Polygon | MultiPolygon | None:
    if geom is None or geom.is_empty:
        return None
    if not geom.is_valid:
        geom = make_valid(geom)
    if isinstance(geom, (Polygon, MultiPolygon)):
        return geom
    if hasattr(geom, "geoms"):
        polys = [g for g in geom.geoms if isinstance(g, (Polygon, MultiPolygon)) and not g.is_empty]
        if not polys:
            return None
        merged = unary_union(polys)
        if isinstance(merged, (Polygon, MultiPolygon)):
            return merged
    return None


def _count_vertices(geom: Polygon | MultiPolygon) -> int:
    if isinstance(geom, Polygon):
        total = len(geom.exterior.coords)
        for interior in geom.interiors:
            total += len(interior.coords)
        return total
    return sum(_count_vertices(p) for p in geom.geoms)


def _fetch_overpass_json() -> dict[str, Any]:
    last_err: Exception | None = None
    for attempt in range(3):
        for endpoint in OVERPASS_ENDPOINTS:
            try:
                print(f"Querying Overpass API (attempt {attempt + 1}): {endpoint} ...")
                resp = requests.post(
                    endpoint,
                    data={"data": OVERPASS_QUERY},
                    headers={"User-Agent": "JalDrishti-Bengaluru-Pilot/1.0"},
                    timeout=120,
                )
                resp.raise_for_status()
                data = resp.json()
                if data.get("elements"):
                    print(f"Received {len(data['elements'])} OSM elements from {endpoint}")
                    return data
            except Exception as exc:
                last_err = exc
                print(f"Overpass endpoint failed ({endpoint}): {exc}")
                time.sleep(3)
    raise RuntimeError(f"All Overpass API endpoints failed: {last_err}")


def _build_osm_candidates(osm_data: dict[str, Any]) -> list[dict[str, Any]]:
    nodes: dict[int, tuple[float, float]] = {}
    ways: dict[int, list[tuple[float, float]]] = {}
    candidates: list[dict[str, Any]] = []

    elements = osm_data.get("elements", [])
    for el in elements:
        if el.get("type") == "node":
            nodes[el["id"]] = (float(el["lon"]), float(el["lat"]))

    for el in elements:
        if el.get("type") == "way":
            coords = [nodes[nid] for nid in el.get("nodes", []) if nid in nodes]
            ways[el["id"]] = coords
            tags = el.get("tags", {})
            if tags.get("natural") == "water" or tags.get("water") in {"lake", "pond", "reservoir"}:
                if len(coords) >= 4 and coords[0] == coords[-1]:
                    poly = _extract_polygonal(Polygon(coords))
                    if poly is not None and _approx_area_ha(poly) > 0.05:
                        candidates.append(
                            {
                                "osm_id": f"way/{el['id']}",
                                "name": tags.get("name", ""),
                                "alt_name": tags.get("alt_name", ""),
                                "geom": poly,
                            }
                        )

    for el in elements:
        if el.get("type") != "relation":
            continue
        tags = el.get("tags", {})
        if not (tags.get("natural") == "water" or tags.get("water") in {"lake", "pond", "reservoir"}):
            continue

        outer_lines: list[LineString] = []
        inner_lines: list[LineString] = []
        for member in el.get("members", []):
            if member.get("type") != "way":
                continue
            coords = ways.get(member["ref"])
            if not coords or len(coords) < 2:
                continue
            line = LineString(coords)
            role = (member.get("role") or "").strip().lower()
            if role == "inner":
                inner_lines.append(line)
            else:
                outer_lines.append(line)

        if not outer_lines:
            continue

        outer_polys = list(polygonize(unary_union(outer_lines)))
        if not outer_polys:
            continue

        outer_geom = unary_union(outer_polys)
        if inner_lines:
            inner_polys = list(polygonize(unary_union(inner_lines)))
            if inner_polys:
                outer_geom = outer_geom.difference(unary_union(inner_polys))

        poly = _extract_polygonal(outer_geom)
        if poly is not None and _approx_area_ha(poly) > 0.05:
            candidates.append(
                {
                    "osm_id": f"relation/{el['id']}",
                    "name": tags.get("name", ""),
                    "alt_name": tags.get("alt_name", ""),
                    "geom": poly,
                }
            )

    return candidates


def _match_lake(
    lake_id: str,
    lake_name: str,
    candidates: list[dict[str, Any]],
    used_osm_ids: set[str],
) -> tuple[dict[str, Any], str]:
    meta = LAKE_ALIASES[lake_id]
    ref_lat, ref_lng = meta["ref"]
    alias_norms = {_norm_name(lake_name)} | {_norm_name(a) for a in meta["aliases"]}
    # Extract primary distinctive first word(s) without generic suffix (lake/tank/kere)
    alias_stems = {
        re.sub(r"\b(lake|tank|kere)\b", "", a).strip()
        for a in alias_norms
    } - {""}

    available = [c for c in candidates if c["osm_id"] not in used_osm_ids]

    # 1. Exact or stem match constrained within 6 km of expected Bengaluru position
    exact_matches: list[tuple[float, dict[str, Any]]] = []
    stem_matches: list[tuple[float, dict[str, Any]]] = []

    for cand in available:
        c_names = {_norm_name(cand["name"]), _norm_name(cand["alt_name"])} - {""}
        if not c_names:
            continue
        centroid = cand["geom"].centroid
        dist = _haversine_m(ref_lat, ref_lng, centroid.y, centroid.x)
        if dist > 6000.0:
            continue

        if c_names & alias_norms:
            exact_matches.append((dist, cand))
        else:
            c_stems = {
                re.sub(r"\b(lake|tank|kere|reservoir|bird reserve)\b", "", cn).strip()
                for cn in c_names
            } - {""}
            if c_stems & alias_stems:
                stem_matches.append((dist, cand))

    if exact_matches:
        exact_matches.sort(key=lambda pair: (-_approx_area_ha(pair[1]["geom"]), pair[0]))
        return exact_matches[0][1], "exact-name"

    if stem_matches:
        stem_matches.sort(key=lambda pair: (pair[0], -_approx_area_ha(pair[1]["geom"])))
        return stem_matches[0][1], "stem-match"

    # 2. Nearest real OSM waterbody polygon >= 0.8 ha within 3 km
    nearby: list[tuple[float, dict[str, Any]]] = []
    for cand in available:
        centroid = cand["geom"].centroid
        dist = _haversine_m(ref_lat, ref_lng, centroid.y, centroid.x)
        if dist <= 3000.0 and _approx_area_ha(cand["geom"]) >= 0.8:
            nearby.append((dist, cand))

    if not nearby:
        for cand in available:
            centroid = cand["geom"].centroid
            dist = _haversine_m(ref_lat, ref_lng, centroid.y, centroid.x)
            nearby.append((dist, cand))

    nearby.sort(key=lambda pair: pair[0])
    return nearby[0][1], f"nearest-osm ({nearby[0][0]:.0f}m)"


def main() -> None:
    if not LAKES_JSON_PATH.exists():
        raise FileNotFoundError(f"Missing {LAKES_JSON_PATH}")

    osm_data = _fetch_overpass_json()
    candidates = _build_osm_candidates(osm_data)
    print(f"Built {len(candidates)} valid polygonal OSM water candidates across Bengaluru.\n")
    if not candidates:
        raise RuntimeError("No valid polygonal water geometries returned by Overpass API.")

    with LAKES_JSON_PATH.open("r", encoding="utf-8") as f:
        lakes = json.load(f)

    geojson_features: list[dict[str, Any]] = []
    used_osm_ids: set[str] = set()

    print(
        f"{'ID':<8} {'Lake Name':<23} {'Match Type':<19} {'OSM Name':<24} {'OSM Source':<16} {'Verts':>5} {'Centroid (lat, lng)':<22}"
    )
    print("-" * 122)

    for lake in lakes:
        lake_id = lake["lake_id"]
        matched, match_type = _match_lake(lake_id, lake["name"], candidates, used_osm_ids)
        used_osm_ids.add(matched["osm_id"])

        geom = matched["geom"].simplify(0.00005, preserve_topology=True)
        geom = _extract_polygonal(geom) or matched["geom"]
        geojson_geom = mapping(geom)

        # Convert tuples from shapely mapping() to pure JSON lists
        lake["geometry"] = json.loads(json.dumps(geojson_geom))

        centroid = geom.centroid
        verts = _count_vertices(geom)
        osm_name = (matched["name"] or "(unnamed water)")[:22]
        print(
            f"{lake_id:<8} {lake['name']:<23} {match_type:<19} {osm_name:<24} {matched['osm_id']:<16} {verts:>5} {centroid.y:>9.5f}, {centroid.x:<9.5f}"
        )

        geojson_features.append(
            {
                "type": "Feature",
                "properties": {
                    "lake_id": lake_id,
                    "name": lake["name"],
                    "zone": lake["zone"],
                    "register_area_ha": lake["register_area_ha"],
                    "register_source": lake["register_source"],
                    "last_survey_date": lake["last_survey_date"],
                    "osm_source": matched["osm_id"],
                },
                "geometry": lake["geometry"],
            }
        )

    with LAKES_JSON_PATH.open("w", encoding="utf-8") as f:
        json.dump(lakes, f, indent=2)

    with LAKES_GEOJSON_PATH.open("w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "features": geojson_features}, f, indent=2)

    print(f"\nUpdated geometries in {LAKES_JSON_PATH} and {LAKES_GEOJSON_PATH}")


if __name__ == "__main__":
    main()
