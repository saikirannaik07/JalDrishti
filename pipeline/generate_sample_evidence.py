"""Generate genuine EXIF-geotagged JPEG sample test photos (plus a stripped no-GPS JPEG)
using real OSM polygon coordinates from data/lakes_data.json.
"""

from __future__ import annotations

import io
import json
import struct
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont
from shapely.geometry import MultiPolygon, Polygon, shape

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
LAKES_JSON_PATH = DATA_DIR / "lakes_data.json"
OUT_DIR = DATA_DIR / "sample_evidence"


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


def _to_dms(val: float) -> list[tuple[int, int]]:
    av = abs(val)
    d = int(av)
    m_float = (av - d) * 60.0
    m = int(m_float)
    s_num = int(round((m_float - m) * 60.0 * 1000))
    return [(d, 1), (m, 1), (s_num, 1000)]


def _build_exif_app1(lat: float | None, lng: float | None, dt_str: str | None) -> bytes:
    """Build a standard big-endian TIFF APP1 EXIF segment readable by exifread."""
    if lat is None and lng is None and dt_str is None:
        return b""

    # Layout:
    # TIFF Header: 8 bytes ('MM', 42, IFD0 offset=8)
    # IFD0: 2 + N*12 + 4 bytes
    # Followed by Exif SubIFD (if dt_str) and/or GPS IFD (if lat/lng) and their data blocks
    ifd0_entries: list[tuple[int, int, int, int]] = []
    include_exif = dt_str is not None
    include_gps = lat is not None and lng is not None

    n_ifd0 = (1 if include_exif else 0) + (1 if include_gps else 0)
    ifd0_size = 2 + n_ifd0 * 12 + 4
    cursor = 8 + ifd0_size

    exif_ifd_bytes = b""
    exif_data_bytes = b""
    if include_exif and dt_str is not None:
        exif_offset = cursor
        ifd0_entries.append((0x8769, 4, 1, exif_offset))  # ExifOffset
        dt_bytes = (dt_str[:19] + "\x00").encode("ascii")  # 20 bytes
        exif_ifd_size = 2 + 1 * 12 + 4
        dt_val_offset = exif_offset + exif_ifd_size
        exif_ifd_bytes = (
            struct.pack(">H", 1)
            + struct.pack(">HHII", 0x9003, 2, len(dt_bytes), dt_val_offset)  # DateTimeOriginal
            + struct.pack(">I", 0)
        )
        exif_data_bytes = dt_bytes
        cursor += exif_ifd_size + len(exif_data_bytes)

    gps_ifd_bytes = b""
    gps_data_bytes = b""
    if include_gps and lat is not None and lng is not None:
        gps_offset = cursor
        ifd0_entries.append((0x8825, 4, 1, gps_offset))  # GPSInfo
        lat_dms = _to_dms(lat)
        lng_dms = _to_dms(lng)
        lat_ref = b"N\x00\x00\x00" if lat >= 0 else b"S\x00\x00\x00"
        lng_ref = b"E\x00\x00\x00" if lng >= 0 else b"W\x00\x00\x00"

        gps_ifd_size = 2 + 4 * 12 + 4
        lat_val_offset = gps_offset + gps_ifd_size
        lng_val_offset = lat_val_offset + 24

        gps_ifd_bytes = (
            struct.pack(">H", 4)
            + struct.pack(">HHI4s", 0x0001, 2, 2, lat_ref)
            + struct.pack(">HHII", 0x0002, 5, 3, lat_val_offset)
            + struct.pack(">HHI4s", 0x0003, 2, 2, lng_ref)
            + struct.pack(">HHII", 0x0004, 5, 3, lng_val_offset)
            + struct.pack(">I", 0)
        )
        buf = bytearray()
        for num, den in lat_dms + lng_dms:
            buf += struct.pack(">II", num, den)
        gps_data_bytes = bytes(buf)

    ifd0_bytes = bytearray()
    ifd0_bytes += struct.pack(">H", len(ifd0_entries))
    for tag, typ, cnt, val in sorted(ifd0_entries, key=lambda x: x[0]):
        ifd0_bytes += struct.pack(">HHII", tag, typ, cnt, val)
    ifd0_bytes += struct.pack(">I", 0)

    tiff = (
        b"MM"
        + struct.pack(">HI", 42, 8)
        + bytes(ifd0_bytes)
        + exif_ifd_bytes
        + exif_data_bytes
        + gps_ifd_bytes
        + gps_data_bytes
    )
    payload = b"Exif\x00\x00" + tiff
    return b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload


def _render_evidence_jpeg(
    title: str,
    subtitle: str,
    accent: tuple[int, int, int],
    lat: float | None,
    lng: float | None,
    dt_str: str | None,
    out_path: Path,
) -> None:
    w, h = 800, 540
    img = Image.new("RGB", (w, h), (22, 33, 46))
    draw = ImageDraw.Draw(img)

    # Stylized shoreline / field scene backdrop
    draw.rectangle([(0, 0), (w, 260)], fill=(38, 60, 82))
    draw.rectangle([(0, 260), (w, h)], fill=(21, 56, 79))
    draw.polygon([(0, 260), (240, 225), (560, 245), (w, 215), (w, 275), (0, 275)], fill=(65, 84, 62))

    # Card overlay
    draw.rectangle([(36, 36), (w - 36, h - 36)], outline=accent, width=3)
    draw.rectangle([(36, 36), (w - 36, 130)], fill=(15, 23, 42))

    f_title = _load_font(24, bold=True)
    f_sub = _load_font(16, bold=False)
    f_meta = _load_font(15, bold=True)

    draw.text((58, 52), title, fill=(248, 250, 252), font=f_title)
    draw.text((58, 90), subtitle, fill=(203, 213, 225), font=f_sub)

    gps_line = (
        f"EXIF GPS: {lat:.6f}, {lng:.6f}"
        if lat is not None and lng is not None
        else "EXIF GPS: STRIPPED (No Location Tags)"
    )
    time_line = f"EXIF DateTimeOriginal: {dt_str}" if dt_str else "EXIF DateTimeOriginal: None"

    draw.rectangle([(36, h - 115), (w - 36, h - 36)], fill=(15, 23, 42))
    draw.text((58, h - 100), gps_line, fill=accent, font=f_meta)
    draw.text((58, h - 70), time_line, fill=(148, 163, 184), font=f_sub)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    raw_jpg = buf.getvalue()

    app1 = _build_exif_app1(lat, lng, dt_str)
    final_bytes = raw_jpg[:2] + app1 + raw_jpg[2:] if app1 else raw_jpg
    out_path.write_bytes(final_bytes)


def _point_inside_lake(lake_record: dict[str, Any], offset_lng: float = 0.0, offset_lat: float = 0.0) -> tuple[float, float]:
    geom = shape(lake_record["geometry"])
    if isinstance(geom, MultiPolygon):
        largest = max(geom.geoms, key=lambda p: p.area)
        pt = largest.representative_point()
    elif isinstance(geom, Polygon):
        pt = geom.representative_point()
    else:
        pt = geom.centroid

    candidate = (pt.y + offset_lat, pt.x + offset_lng)
    # Only apply small visual offset if it still lies strictly inside the real OSM polygon
    from shapely.geometry import Point

    if geom.contains(Point(candidate[1], candidate[0])):
        return candidate
    return (pt.y, pt.x)


def main() -> None:
    if not LAKES_JSON_PATH.exists():
        raise FileNotFoundError(f"Missing {LAKES_JSON_PATH}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with LAKES_JSON_PATH.open("r", encoding="utf-8") as f:
        lakes_by_id = {lk["lake_id"]: lk for lk in json.load(f)}

    bellandur_pt1 = _point_inside_lake(lakes_by_id["BLR_001"])
    bellandur_pt2 = _point_inside_lake(lakes_by_id["BLR_001"], offset_lng=0.0012, offset_lat=-0.0005)
    varthur_pt = _point_inside_lake(lakes_by_id["BLR_002"])
    sankey_pt = _point_inside_lake(lakes_by_id["BLR_004"])

    now_local = datetime.now()
    citizen_dt = (now_local - timedelta(days=1)).strftime("%Y:%m:%d %H:%M:%S")
    work_done_dt = now_local.strftime("%Y:%m:%d %H:%M:%S")

    specs = [
        (
            "bellandur_sewage_geotagged.jpg",
            "Citizen Evidence · Bellandur Lake (BLR_001)",
            "Category: Sewage Inflow · Storm Drain Discharge",
            (239, 68, 68),
            bellandur_pt1[0],
            bellandur_pt1[1],
            citizen_dt,
        ),
        (
            "bellandur_weeds_geotagged.jpg",
            "Citizen Evidence · Bellandur Lake (BLR_001)",
            "Category: Weed Choking · Hyacinth Mat Along Shore",
            (245, 158, 11),
            bellandur_pt2[0],
            bellandur_pt2[1],
            citizen_dt,
        ),
        (
            "varthur_encroachment_geotagged.jpg",
            "Citizen Evidence · Varthur Lake (BLR_002)",
            "Category: Suspected Encroachment · Shore Debris Dumping",
            (239, 68, 68),
            varthur_pt[0],
            varthur_pt[1],
            citizen_dt,
        ),
        (
            "sankey_fence_geotagged.jpg",
            "Citizen Evidence · Sankey Tank (BLR_004)",
            "Category: Broken Fence · Perimeter Gate Damage",
            (14, 165, 233),
            sankey_pt[0],
            sankey_pt[1],
            citizen_dt,
        ),
        (
            "no_gps_photo.jpg",
            "Non-Geotagged Test Photo (EXIF Stripped)",
            "Expected Behavior: Rejected with HTTP 422 NO_GPS_EXIF",
            (148, 163, 184),
            None,
            None,
            None,
        ),
        (
            "bellandur_work_done_geotagged.jpg",
            "Officer Completion Proof · Bellandur Lake (BLR_001)",
            "Post-Remediation Verification Photo (BWSSB / BBMP)",
            (16, 185, 129),
            bellandur_pt1[0],
            bellandur_pt1[1],
            work_done_dt,
        ),
        (
            "varthur_work_done_geotagged.jpg",
            "Officer Completion Proof · Varthur Lake (BLR_002)",
            "Post-Remediation Verification Photo (Revenue / BBMP)",
            (16, 185, 129),
            varthur_pt[0],
            varthur_pt[1],
            work_done_dt,
        ),
    ]

    for fname, title, sub, color, lat, lng, dt_str in specs:
        out_path = OUT_DIR / fname
        _render_evidence_jpeg(title, sub, color, lat, lng, dt_str, out_path)
        print(f"Generated {out_path.name:<34} GPS=({lat}, {lng}) DT={dt_str}")


if __name__ == "__main__":
    main()
