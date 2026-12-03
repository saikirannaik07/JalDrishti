"""SQLite persistence layer: 4-role auth, SLA escalation, department routing & dual verification."""

from __future__ import annotations

import json
import secrets
import shutil
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from werkzeug.security import check_password_hash, generate_password_hash

from geo_utils import (
    ACTIVE_COMPLAINT_STATUSES,
    SLA_DAYS,
    compute_lake_metrics_and_flags,
    representative_wgs84_point,
    route_departments,
)

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_JSON_PATH = ROOT_DIR / "data" / "lakes_data.json"
SAMPLE_EVIDENCE_DIR = ROOT_DIR / "data" / "sample_evidence"
UPLOADS_DIR = Path(__file__).resolve().parent / "uploads"
DB_PATH = Path(__file__).resolve().parent / "registry.db"

DEMO_ACCOUNTS = [
    ("citizen@hydrowatch.in", "demo123", "Ananya Rao", "Citizen", None),
    ("officer.bbmp@hydrowatch.in", "demo123", "Officer R. Karthik", "Officer", "BBMP Lakes"),
    ("officer.bwssb@hydrowatch.in", "demo123", "Officer M. Deepa", "Officer", "BWSSB"),
    ("officer.revenue@hydrowatch.in", "demo123", "Officer S. Prasad", "Officer", "Revenue Dept"),
    ("officer.kspcb@hydrowatch.in", "demo123", "Officer V. Nair", "Officer", "KSPCB"),
    ("supervisor@hydrowatch.in", "demo123", "Chief Lake Commissioner", "Supervisor", None),
    ("ngo@hydrowatch.in", "demo123", "Bengaluru Lake Watch", "NGO", None),
]


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso_z(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso_utc(value: str) -> datetime:
    return datetime.strptime(value[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db() -> None:
    """Create tables if needed, seed accounts/lakes/complaints, and run SLA escalation check."""
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                name TEXT NOT NULL,
                role TEXT NOT NULL,
                department TEXT
            );

            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS lakes (
                lake_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                zone TEXT NOT NULL,
                register_area_ha REAL NOT NULL,
                register_source TEXT NOT NULL,
                last_survey_date TEXT NOT NULL,
                verification_status TEXT NOT NULL DEFAULT 'Unverified',
                geometry_json TEXT NOT NULL,
                observations_json TEXT NOT NULL,
                before_img TEXT NOT NULL,
                after_img TEXT NOT NULL,
                spectral_img TEXT NOT NULL DEFAULT '',
                imagery_source TEXT NOT NULL DEFAULT 'Sentinel-2'
            );

            CREATE TABLE IF NOT EXISTS complaints (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lake_id TEXT NOT NULL,
                reporter_user_id INTEGER,
                reporter_name TEXT NOT NULL DEFAULT 'Ananya Rao',
                category TEXT NOT NULL,
                note TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Open',
                primary_department TEXT NOT NULL,
                backup_department TEXT NOT NULL,
                forwarded_department TEXT,
                escalated_to_supervisor INTEGER NOT NULL DEFAULT 0,
                escalated_to_ngo INTEGER NOT NULL DEFAULT 0,
                escalated_at TEXT,
                lat REAL NOT NULL,
                lng REAL NOT NULL,
                distance_m REAL NOT NULL,
                coord_source TEXT NOT NULL DEFAULT 'exif',
                photo_filename TEXT,
                proof_photo_filename TEXT,
                proof_lat REAL,
                proof_lng REAL,
                proof_distance_m REAL,
                proof_note TEXT,
                proof_submitted_by TEXT,
                proof_submitted_at TEXT,
                auto_verified INTEGER NOT NULL DEFAULT 0,
                ai_verdict TEXT,
                ai_confidence INTEGER,
                ai_summary TEXT,
                ai_checks_json TEXT,
                ai_provider TEXT,
                verified_by_name TEXT,
                verified_by_role TEXT,
                verified_at TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (lake_id) REFERENCES lakes(lake_id),
                FOREIGN KEY (reporter_user_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS complaint_audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                complaint_id INTEGER NOT NULL,
                action TEXT NOT NULL,
                actor_name TEXT NOT NULL,
                actor_role TEXT NOT NULL,
                detail TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (complaint_id) REFERENCES complaints(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS inspections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lake_id TEXT NOT NULL,
                outcome TEXT NOT NULL,
                officer_name TEXT NOT NULL,
                note TEXT NOT NULL,
                ai_verdict TEXT,
                ai_confidence INTEGER,
                ai_summary TEXT,
                ai_provider TEXT,
                inspected_at TEXT NOT NULL,
                FOREIGN KEY (lake_id) REFERENCES lakes(lake_id)
            );
            """
        )

        user_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if user_count == 0:
            _seed_users(conn)

        lake_count = conn.execute("SELECT COUNT(*) FROM lakes").fetchone()[0]
        if lake_count == 0:
            _seed_lakes_and_complaints(conn)

    evaluate_sla_escalations()


def _seed_users(conn: sqlite3.Connection) -> None:
    for email, pwd, name, role, dept in DEMO_ACCOUNTS:
        conn.execute(
            """
            INSERT INTO users (email, password_hash, name, role, department)
            VALUES (?, ?, ?, ?, ?)
            """,
            (email, generate_password_hash(pwd), name, role, dept),
        )
    conn.commit()


def _copy_seed_photo(src_name: str | None, dest_name: str | None) -> str | None:
    if not src_name or not dest_name:
        return None
    src_path = SAMPLE_EVIDENCE_DIR / src_name
    if not src_path.exists():
        return None
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src_path, UPLOADS_DIR / dest_name)
    return dest_name


def _seed_lakes_and_complaints(conn: sqlite3.Connection) -> None:
    if not DATA_JSON_PATH.exists():
        raise FileNotFoundError(
            f"Seed dataset missing at {DATA_JSON_PATH}. Run pipeline/fetch_osm_polygons.py & fetch_sentinel.py first."
        )

    with DATA_JSON_PATH.open("r", encoding="utf-8") as f:
        lakes = json.load(f)

    lakes_by_id: dict[str, dict[str, Any]] = {}
    for lake in lakes:
        lakes_by_id[lake["lake_id"]] = lake
        spectral = lake.get("spectral_img", f"{lake['lake_id']}_gee_spectral.png")
        img_source = lake.get("imagery_source", "Sentinel-2 L2A")
        conn.execute(
            """
            INSERT INTO lakes (
                lake_id, name, zone, register_area_ha, register_source,
                last_survey_date, verification_status, geometry_json,
                observations_json, before_img, after_img, spectral_img, imagery_source
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                lake["lake_id"],
                lake["name"],
                lake["zone"],
                float(lake["register_area_ha"]),
                lake["register_source"],
                lake["last_survey_date"],
                lake.get("verification_status", "Unverified"),
                json.dumps(lake["geometry"]),
                json.dumps(lake["observations"]),
                lake["before_img"],
                lake["after_img"],
                spectral,
                img_source,
            ),
        )

    citizen_row = conn.execute(
        "SELECT id, name FROM users WHERE email = ?", ("citizen@hydrowatch.in",)
    ).fetchone()
    citizen_id = int(citizen_row["id"]) if citizen_row else None
    citizen_name = str(citizen_row["name"]) if citizen_row else "Ananya Rao"

    now = _utc_now()

    seed_specs = [
        # Pair 1: Varthur Lake (BLR_002) — Pending Verification with Before + After photos ready for sign-off
        {
            "lake_id": "BLR_002",
            "category": "Weed Choking",
            "note": "Dense water hyacinth mat and plastic trash accumulating near Varthur shoreline.",
            "status": "Pending Verification",
            "days_ago": 3,
            "before_src": "varthur_weeds_before_geotagged.jpg",
            "before_dest": "seed_varthur_weeds_before.jpg",
            "after_src": "varthur_weeds_after_geotagged.jpg",
            "after_dest": "seed_varthur_weeds_after.jpg",
            "proof_submitted_by": "Officer R. Karthik",
            "proof_note": "Cleared floating hyacinth mats and removed shoreline plastic debris along Varthur Lake.",
            "ai_verdict": "Verified",
            "ai_confidence": 92,
            "ai_summary": "Visual comparison confirms dense water hyacinth mats and bank plastics were removed along the Varthur Lake edge, leaving open water clear.",
            "ai_checks": [
                {"label": "Visual Remediation Detected", "passed": True, "detail": "Hyacinth cover and foreground litter absent in completion proof."},
                {"label": "Location/Scene Consistency", "passed": True, "detail": "Background skyline, shoreline rock slope, and trees match original complaint."},
                {"label": "Photo Authenticity / Not Duplicate", "passed": True, "detail": "Distinct timestamped EXIF JPEG within 0.0 m of BLR_002 polygon."},
            ],
        },
        # Pair 2: Chikkabellandur Tank (BLR_012) — Open sewage + garbage issue ready for BWSSB proof upload
        {
            "lake_id": "BLR_012",
            "category": "Sewage Inflow",
            "note": "Heavy white sewage foam and dumped waste along Chikkabellandur Tank outlet weir.",
            "status": "Open",
            "days_ago": 2,
            "before_src": "chikkabellandur_sewage_before_geotagged.jpg",
            "before_dest": "seed_chikkabellandur_sewage_before.jpg",
        },
        # Pair 3: Bellandur Lake (BLR_001) — Resolved storm drain repair (keeps BLR_001 + Sewage Inflow open for live Citizen demo)
        {
            "lake_id": "BLR_001",
            "category": "Sewage Inflow",
            "note": "Untreated storm drain pipe discharging sewage and foam into Bellandur eastern edge.",
            "status": "Resolved",
            "days_ago": 6,
            "before_src": "bellandur_sewage_before_geotagged.jpg",
            "before_dest": "seed_bellandur_sewage_before.jpg",
            "after_src": "bellandur_sewage_after_geotagged.jpg",
            "after_dest": "seed_bellandur_sewage_after.jpg",
            "proof_submitted_by": "Officer M. Deepa",
            "proof_note": "Sealed unauthorized storm drain pipe and skimmed surface sewage foam along Bellandur shore.",
            "verified_by_name": citizen_name,
            "verified_by_role": "Citizen",
            "ai_verdict": "Verified",
            "ai_confidence": 94,
            "ai_summary": "Discharge pipe and surface foam visible in the original evidence are removed, showing clear shoreline water in the verified proof.",
            "ai_checks": [
                {"label": "Visual Remediation Detected", "passed": True, "detail": "Sewage plume and active pipe inflow eliminated."},
                {"label": "Location/Scene Consistency", "passed": True, "detail": "Opposite skyline and green bank contour match Bellandur east edge."},
                {"label": "Photo Authenticity / Not Duplicate", "passed": True, "detail": "Verified EXIF GPS 12.936857, 77.671951 inside BLR_001."},
            ],
        },
        {
            "lake_id": "BLR_010",
            "category": "Suspected Encroachment",
            "note": "Earthmoving trucks and fresh mud leveling observed along Panathur Lake western bund.",
            "status": "Assigned",
            "days_ago": 4,
        },
        # Two 9-10 day old unactioned Open complaints -> immediately auto-escalated on first run
        {
            "lake_id": "BLR_011",
            "category": "Sewage Inflow",
            "note": "Untreated residential wastewater seeping into Doddakannelli Lake northern feeder drain (unactioned > 9 days).",
            "status": "Open",
            "days_ago": 9,
        },
        {
            "lake_id": "BLR_014",
            "category": "Suspected Encroachment",
            "note": "Temporary fencing and debris backfill encroaching into peripheral tank buffer (unactioned > 10 days).",
            "status": "Open",
            "days_ago": 10,
        },
    ]

    for spec in seed_specs:
        lake_id = spec["lake_id"]
        category = spec["category"]
        note = spec["note"]
        status = spec["status"]
        days_ago = spec["days_ago"]
        lake_obj = lakes_by_id[lake_id]
        lat, lng = representative_wgs84_point(lake_obj["geometry"])
        primary_dept, backup_dept = route_departments(category)
        created_dt = now - timedelta(days=days_ago)
        created_iso = _iso_z(created_dt)

        photo_filename = _copy_seed_photo(spec.get("before_src"), spec.get("before_dest"))
        proof_filename = _copy_seed_photo(spec.get("after_src"), spec.get("after_dest"))
        has_proof = proof_filename is not None
        proof_submitted_iso = _iso_z(now - timedelta(days=max(0, days_ago - 2), hours=4)) if has_proof else None
        verified_iso = _iso_z(now - timedelta(days=max(0, days_ago - 3))) if status == "Resolved" else None

        cursor = conn.execute(
            """
            INSERT INTO complaints (
                lake_id, reporter_user_id, reporter_name, category, note, status,
                primary_department, backup_department, forwarded_department,
                lat, lng, distance_m, coord_source, photo_filename,
                proof_photo_filename, proof_lat, proof_lng, proof_distance_m,
                proof_note, proof_submitted_by, proof_submitted_at, auto_verified,
                ai_verdict, ai_confidence, ai_summary, ai_checks_json, ai_provider,
                verified_by_name, verified_by_role, verified_at, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, 0.0, 'exif', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                lake_id,
                citizen_id,
                citizen_name,
                category,
                note,
                status,
                primary_dept,
                backup_dept,
                lat,
                lng,
                photo_filename,
                proof_filename,
                lat if has_proof else None,
                lng if has_proof else None,
                0.0 if has_proof else None,
                spec.get("proof_note"),
                spec.get("proof_submitted_by"),
                proof_submitted_iso,
                1 if has_proof else 0,
                spec.get("ai_verdict"),
                spec.get("ai_confidence"),
                spec.get("ai_summary"),
                json.dumps(spec["ai_checks"]) if spec.get("ai_checks") else None,
                "local-fallback" if has_proof else None,
                spec.get("verified_by_name"),
                spec.get("verified_by_role"),
                verified_iso,
                created_iso,
            ),
        )
        cid = cursor.lastrowid
        conn.execute(
            """
            INSERT INTO complaint_audit_logs (complaint_id, action, actor_name, actor_role, detail, created_at)
            VALUES (?, 'CREATED', ?, 'Citizen', ?, ?)
            """,
            (
                cid,
                citizen_name,
                f"Submitted geotagged '{category}' report -> routed to {primary_dept} (backup: {backup_dept}).",
                created_iso,
            ),
        )
        if has_proof:
            conn.execute(
                """
                INSERT INTO complaint_audit_logs (complaint_id, action, actor_name, actor_role, detail, created_at)
                VALUES (?, 'WORK_SUBMITTED', ?, 'Officer', ?, ?)
                """,
                (
                    cid,
                    str(spec.get("proof_submitted_by") or primary_dept),
                    f"Uploaded EXIF-verified completion proof (0.0 m from shore). AI verdict: {spec.get('ai_verdict')} ({spec.get('ai_confidence')}%).",
                    proof_submitted_iso,
                ),
            )
        if status == "Resolved":
            conn.execute(
                """
                INSERT INTO complaint_audit_logs (complaint_id, action, actor_name, actor_role, detail, created_at)
                VALUES (?, 'RESOLVED', ?, 'Citizen', ?, ?)
                """,
                (
                    cid,
                    str(spec.get("verified_by_name") or citizen_name),
                    "Verified cleanup proof photos and closed complaint.",
                    verified_iso,
                ),
            )

    conn.commit()


# ---------------------------------------------------------------------------
# Authentication Helpers
# ---------------------------------------------------------------------------

def _user_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "email": row["email"],
        "name": row["name"],
        "role": row["role"],
        "department": row["department"],
    }


def list_demo_accounts() -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute("SELECT id, email, name, role, department FROM users ORDER BY id ASC").fetchall()
        return [_user_dict(r) for r in rows]


def authenticate_user(email: str, password: str) -> tuple[str, dict[str, Any]] | None:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM users WHERE LOWER(email) = LOWER(?)", (email.strip(),)).fetchone()
        if not row or not check_password_hash(row["password_hash"], password):
            return None
        token = secrets.token_urlsafe(32)
        conn.execute(
            "INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)",
            (token, row["id"], _iso_z(_utc_now())),
        )
        conn.commit()
        return token, _user_dict(row)


def get_user_by_token(token: str) -> dict[str, Any] | None:
    if not token:
        return None
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT u.id, u.email, u.name, u.role, u.department
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token = ?
            """,
            (token,),
        ).fetchone()
        return _user_dict(row) if row else None


def revoke_token(token: str) -> None:
    if not token:
        return
    with get_connection() as conn:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        conn.commit()


# ---------------------------------------------------------------------------
# 7-Day SLA Auto-Escalation Engine
# ---------------------------------------------------------------------------

def evaluate_sla_escalations() -> list[int]:
    """Escalate any Open complaint >= SLA_DAYS old to Supervisor, NGO, and Backup Dept."""
    now = _utc_now()
    now_iso = _iso_z(now)
    escalated_ids: list[int] = []

    with get_connection() as conn:
        open_rows = conn.execute(
            "SELECT * FROM complaints WHERE status = 'Open'"
        ).fetchall()

        for row in open_rows:
            created_dt = parse_iso_utc(row["created_at"])
            age_days = (now - created_dt).total_seconds() / 86400.0
            if age_days >= SLA_DAYS:
                cid = int(row["id"])
                backup = row["backup_department"]
                conn.execute(
                    """
                    UPDATE complaints
                    SET status = 'Escalated',
                        escalated_to_supervisor = 1,
                        escalated_to_ngo = 1,
                        forwarded_department = ?,
                        escalated_at = ?
                    WHERE id = ?
                    """,
                    (backup, now_iso, cid),
                )
                conn.execute(
                    """
                    INSERT INTO complaint_audit_logs (complaint_id, action, actor_name, actor_role, detail, created_at)
                    VALUES (?, 'SLA_ESCALATED', 'SLA Engine', 'System', ?, ?)
                    """,
                    (
                        cid,
                        f"Unactioned for {age_days:.1f} days (>= {SLA_DAYS}-day SLA). Escalated to Supervisor & NGO; cross-forwarded from {row['primary_department']} to {backup}.",
                        now_iso,
                    ),
                )
                escalated_ids.append(cid)

        if escalated_ids:
            conn.commit()

    return escalated_ids


def simulate_sla_aging(complaint_id: int | None = None, actor_name: str = "Supervisor") -> list[int]:
    """Age an Open ticket (or earliest Open ticket) by 8 days and trigger live SLA escalation."""
    aged_iso = _iso_z(_utc_now() - timedelta(days=SLA_DAYS + 1))
    with get_connection() as conn:
        if complaint_id is not None:
            target = conn.execute(
                "SELECT id, status FROM complaints WHERE id = ?", (complaint_id,)
            ).fetchone()
        else:
            target = conn.execute(
                "SELECT id, status FROM complaints WHERE status = 'Open' ORDER BY id ASC LIMIT 1"
            ).fetchone()

        if not target:
            return []

        cid = int(target["id"])
        conn.execute(
            "UPDATE complaints SET status = 'Open', created_at = ? WHERE id = ?",
            (aged_iso, cid),
        )
        conn.execute(
            """
            INSERT INTO complaint_audit_logs (complaint_id, action, actor_name, actor_role, detail, created_at)
            VALUES (?, 'SLA_SIMULATED', ?, 'Supervisor', ?, ?)
            """,
            (
                cid,
                actor_name,
                f"Simulated +{SLA_DAYS + 1} days ticket age for live SLA escalation check.",
                _iso_z(_utc_now()),
            ),
        )
        conn.commit()

    return evaluate_sla_escalations()


# ---------------------------------------------------------------------------
# Row Serialization & Queries
# ---------------------------------------------------------------------------

def _row_to_lake_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "lake_id": row["lake_id"],
        "name": row["name"],
        "zone": row["zone"],
        "register_area_ha": float(row["register_area_ha"]),
        "register_source": row["register_source"],
        "last_survey_date": row["last_survey_date"],
        "verification_status": row["verification_status"],
        "geometry": json.loads(row["geometry_json"]),
        "observations": json.loads(row["observations_json"]),
        "before_img": row["before_img"],
        "after_img": row["after_img"],
        "spectral_img": row["spectral_img"] or f"{row['lake_id']}_gee_spectral.png",
        "imagery_source": row["imagery_source"] or "Sentinel-2 L2A",
    }


def _row_to_complaint_dict(
    row: sqlite3.Row,
    lake_name_map: dict[str, str] | None = None,
    audit_logs: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    photo = row["photo_filename"]
    proof_photo = row["proof_photo_filename"]
    created_dt = parse_iso_utc(row["created_at"])
    age_days = round(max(0.0, (_utc_now() - created_dt).total_seconds() / 86400.0), 1)
    lid = row["lake_id"]
    return {
        "id": int(row["id"]),
        "lake_id": lid,
        "lake_name": (lake_name_map or {}).get(lid, lid),
        "reporter_user_id": row["reporter_user_id"],
        "reporter_name": row["reporter_name"],
        "category": row["category"],
        "note": row["note"],
        "status": row["status"],
        "primary_department": row["primary_department"],
        "backup_department": row["backup_department"],
        "forwarded_department": row["forwarded_department"],
        "escalated_to_supervisor": bool(row["escalated_to_supervisor"]),
        "escalated_to_ngo": bool(row["escalated_to_ngo"]),
        "escalated_at": row["escalated_at"],
        "lat": float(row["lat"]),
        "lng": float(row["lng"]),
        "distance_m": float(row["distance_m"]),
        "coord_source": row["coord_source"],
        "photo_filename": photo,
        "photo_url": f"/media/uploads/{photo}" if photo else None,
        "proof_photo_filename": proof_photo,
        "proof_photo_url": f"/media/uploads/{proof_photo}" if proof_photo else None,
        "proof_lat": float(row["proof_lat"]) if row["proof_lat"] is not None else None,
        "proof_lng": float(row["proof_lng"]) if row["proof_lng"] is not None else None,
        "proof_distance_m": float(row["proof_distance_m"]) if row["proof_distance_m"] is not None else None,
        "proof_note": row["proof_note"],
        "proof_submitted_by": row["proof_submitted_by"],
        "proof_submitted_at": row["proof_submitted_at"],
        "auto_verified": bool(row["auto_verified"]),
        "ai_verdict": row["ai_verdict"],
        "ai_confidence": int(row["ai_confidence"]) if row["ai_confidence"] is not None else None,
        "ai_summary": row["ai_summary"],
        "ai_checks": json.loads(row["ai_checks_json"]) if row["ai_checks_json"] else [],
        "ai_provider": row["ai_provider"],
        "verified_by_name": row["verified_by_name"],
        "verified_by_role": row["verified_by_role"],
        "verified_at": row["verified_at"],
        "created_at": row["created_at"],
        "age_days": age_days,
        "audit_logs": audit_logs or [],
    }


def _row_to_inspection_dict(
    row: sqlite3.Row,
    lake_name_map: dict[str, str] | None = None,
) -> dict[str, Any]:
    lid = row["lake_id"]
    return {
        "id": int(row["id"]),
        "lake_id": lid,
        "lake_name": (lake_name_map or {}).get(lid, lid),
        "outcome": row["outcome"],
        "officer_name": row["officer_name"],
        "note": row["note"],
        "ai_verdict": row["ai_verdict"],
        "ai_confidence": int(row["ai_confidence"]) if row["ai_confidence"] is not None else None,
        "ai_summary": row["ai_summary"],
        "ai_provider": row["ai_provider"],
        "inspected_at": row["inspected_at"],
    }


def list_recent_inspections(limit: int = 12) -> list[dict[str, Any]]:
    with get_connection() as conn:
        lake_name_map = {
            r["lake_id"]: r["name"]
            for r in conn.execute("SELECT lake_id, name FROM lakes").fetchall()
        }
        rows = conn.execute(
            "SELECT * FROM inspections ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [_row_to_inspection_dict(r, lake_name_map) for r in rows]


def _fetch_audit_map(conn: sqlite3.Connection) -> dict[int, list[dict[str, Any]]]:
    logs_by_cid: dict[int, list[dict[str, Any]]] = {}
    rows = conn.execute(
        "SELECT * FROM complaint_audit_logs ORDER BY id ASC"
    ).fetchall()
    for r in rows:
        cid = int(r["complaint_id"])
        logs_by_cid.setdefault(cid, []).append(
            {
                "id": int(r["id"]),
                "action": r["action"],
                "actor_name": r["actor_name"],
                "actor_role": r["actor_role"],
                "detail": r["detail"],
                "created_at": r["created_at"],
            }
        )
    return logs_by_cid


def list_all_lakes_raw() -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM lakes ORDER BY lake_id ASC").fetchall()
        return [_row_to_lake_dict(r) for r in rows]


def list_lakes_enriched() -> list[dict[str, Any]]:
    """Return all lakes enriched with flags, threat_score, and active complaint counts, sorted desc."""
    evaluate_sla_escalations()
    with get_connection() as conn:
        lake_rows = conn.execute("SELECT * FROM lakes ORDER BY lake_id ASC").fetchall()
        complaint_counts = {
            r["lake_id"]: int(r["cnt"])
            for r in conn.execute(
                "SELECT lake_id, COUNT(*) AS cnt FROM complaints WHERE status != 'Resolved' GROUP BY lake_id"
            ).fetchall()
        }
        total_counts = {
            r["lake_id"]: int(r["cnt"])
            for r in conn.execute(
                "SELECT lake_id, COUNT(*) AS cnt FROM complaints GROUP BY lake_id"
            ).fetchall()
        }

    enriched: list[dict[str, Any]] = []
    for row in lake_rows:
        lake = _row_to_lake_dict(row)
        open_cnt = complaint_counts.get(lake["lake_id"], 0)
        computed = compute_lake_metrics_and_flags(lake, open_complaints_count=open_cnt)
        lake.update(computed)
        lake["open_complaints"] = open_cnt
        lake["total_complaints"] = total_counts.get(lake["lake_id"], 0)
        lake["before_img_url"] = f"/media/thumbnails/{lake['before_img']}"
        lake["after_img_url"] = f"/media/thumbnails/{lake['after_img']}"
        lake["spectral_img_url"] = f"/media/thumbnails/{lake['spectral_img']}"
        enriched.append(lake)

    enriched.sort(key=lambda item: (-item["threat_score"], item["lake_id"]))
    return enriched


def get_lake_detail(lake_id: str) -> dict[str, Any] | None:
    evaluate_sla_escalations()
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM lakes WHERE lake_id = ?", (lake_id,)).fetchone()
        if not row:
            return None
        lake = _row_to_lake_dict(row)
        complaint_rows = conn.execute(
            "SELECT * FROM complaints WHERE lake_id = ? ORDER BY id DESC", (lake_id,)
        ).fetchall()
        inspection_rows = conn.execute(
            "SELECT * FROM inspections WHERE lake_id = ? ORDER BY id DESC", (lake_id,)
        ).fetchall()
        audit_map = _fetch_audit_map(conn)

    lake_name_map = {lake["lake_id"]: lake["name"]}
    complaints = [
        _row_to_complaint_dict(r, lake_name_map, audit_map.get(int(r["id"]), []))
        for r in complaint_rows
    ]
    inspections = [_row_to_inspection_dict(r) for r in inspection_rows]
    open_cnt = sum(1 for c in complaints if c["status"] != "Resolved")

    computed = compute_lake_metrics_and_flags(lake, open_complaints_count=open_cnt)
    lake.update(computed)
    lake["open_complaints"] = open_cnt
    lake["total_complaints"] = len(complaints)
    lake["before_img_url"] = f"/media/thumbnails/{lake['before_img']}"
    lake["after_img_url"] = f"/media/thumbnails/{lake['after_img']}"
    lake["spectral_img_url"] = f"/media/thumbnails/{lake['spectral_img']}"
    lake["complaints"] = complaints
    lake["inspections"] = inspections
    return lake


def list_all_complaints() -> list[dict[str, Any]]:
    evaluate_sla_escalations()
    with get_connection() as conn:
        lake_name_map = {
            r["lake_id"]: r["name"]
            for r in conn.execute("SELECT lake_id, name FROM lakes").fetchall()
        }
        rows = conn.execute("SELECT * FROM complaints ORDER BY id DESC").fetchall()
        audit_map = _fetch_audit_map(conn)
        return [
            _row_to_complaint_dict(r, lake_name_map, audit_map.get(int(r["id"]), []))
            for r in rows
        ]


def get_complaint_by_id(complaint_id: int) -> dict[str, Any] | None:
    evaluate_sla_escalations()
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
        if not row:
            return None
        lake_row = conn.execute(
            "SELECT name FROM lakes WHERE lake_id = ?", (row["lake_id"],)
        ).fetchone()
        lake_name_map = {row["lake_id"]: lake_row["name"] if lake_row else row["lake_id"]}
        audit_map = _fetch_audit_map(conn)
        return _row_to_complaint_dict(row, lake_name_map, audit_map.get(int(row["id"]), []))


def has_duplicate_active_complaint(
    reporter_user_id: int,
    lake_id: str,
    category: str,
) -> dict[str, Any] | None:
    """Return existing active complaint if same citizen already has an active issue of same category on same lake."""
    placeholders = ", ".join("?" for _ in ACTIVE_COMPLAINT_STATUSES)
    with get_connection() as conn:
        row = conn.execute(
            f"""
            SELECT * FROM complaints
            WHERE reporter_user_id = ?
              AND lake_id = ?
              AND category = ?
              AND status IN ({placeholders})
            LIMIT 1
            """,
            (reporter_user_id, lake_id, category, *tuple(ACTIVE_COMPLAINT_STATUSES)),
        ).fetchone()
        if not row:
            return None
        return _row_to_complaint_dict(row)


def create_complaint(
    lake_id: str,
    reporter_user_id: int,
    reporter_name: str,
    category: str,
    note: str,
    lat: float,
    lng: float,
    distance_m: float,
    coord_source: str,
    photo_filename: str | None,
) -> dict[str, Any]:
    now_iso = _iso_z(_utc_now())
    primary_dept, backup_dept = route_departments(category)

    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO complaints (
                lake_id, reporter_user_id, reporter_name, category, note, status,
                primary_department, backup_department, forwarded_department,
                lat, lng, distance_m, coord_source, photo_filename, created_at
            ) VALUES (?, ?, ?, ?, ?, 'Open', ?, ?, NULL, ?, ?, ?, ?, ?, ?)
            """,
            (
                lake_id,
                reporter_user_id,
                reporter_name,
                category,
                note,
                primary_dept,
                backup_dept,
                lat,
                lng,
                distance_m,
                coord_source,
                photo_filename,
                now_iso,
            ),
        )
        cid = int(cursor.lastrowid)
        conn.execute(
            """
            INSERT INTO complaint_audit_logs (complaint_id, action, actor_name, actor_role, detail, created_at)
            VALUES (?, 'CREATED', ?, 'Citizen', ?, ?)
            """,
            (
                cid,
                reporter_name,
                f"Submitted EXIF-geotagged '{category}' report ({distance_m} m from shoreline) -> assigned to {primary_dept}.",
                now_iso,
            ),
        )
        conn.commit()
    return get_complaint_by_id(cid)  # type: ignore[return-value]


def update_complaint_status(
    complaint_id: int,
    status: str,
    actor_name: str,
    actor_role: str,
) -> dict[str, Any] | None:
    now_iso = _iso_z(_utc_now())
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
        if not row:
            return None
        conn.execute("UPDATE complaints SET status = ? WHERE id = ?", (status, complaint_id))
        conn.execute(
            """
            INSERT INTO complaint_audit_logs (complaint_id, action, actor_name, actor_role, detail, created_at)
            VALUES (?, 'STATUS_UPDATED', ?, ?, ?, ?)
            """,
            (
                complaint_id,
                actor_name,
                actor_role,
                f"Updated status from '{row['status']}' to '{status}'.",
                now_iso,
            ),
        )
        conn.commit()
    return get_complaint_by_id(complaint_id)


def submit_work_proof(
    complaint_id: int,
    proof_photo_filename: str,
    proof_lat: float,
    proof_lng: float,
    proof_distance_m: float,
    proof_note: str,
    officer_name: str,
    officer_dept: str,
    ai_result: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    now_iso = _iso_z(_utc_now())
    ai_verdict = ai_result.get("verdict") if ai_result else None
    ai_confidence = ai_result.get("confidence") if ai_result else None
    ai_summary = ai_result.get("summary") if ai_result else None
    ai_checks_json = json.dumps(ai_result.get("checks", [])) if ai_result else None
    ai_provider = ai_result.get("provider") if ai_result else None

    with get_connection() as conn:
        row = conn.execute("SELECT id FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
        if not row:
            return None
        conn.execute(
            """
            UPDATE complaints
            SET status = 'Pending Verification',
                proof_photo_filename = ?,
                proof_lat = ?,
                proof_lng = ?,
                proof_distance_m = ?,
                proof_note = ?,
                proof_submitted_by = ?,
                proof_submitted_at = ?,
                auto_verified = 1,
                ai_verdict = ?,
                ai_confidence = ?,
                ai_summary = ?,
                ai_checks_json = ?,
                ai_provider = ?
            WHERE id = ?
            """,
            (
                proof_photo_filename,
                proof_lat,
                proof_lng,
                proof_distance_m,
                proof_note,
                f"{officer_name} ({officer_dept})",
                now_iso,
                ai_verdict,
                ai_confidence,
                ai_summary,
                ai_checks_json,
                ai_provider,
                complaint_id,
            ),
        )
        ai_tag = f" AI: {ai_verdict} ({ai_confidence}% via {ai_provider})." if ai_verdict else ""
        conn.execute(
            """
            INSERT INTO complaint_audit_logs (complaint_id, action, actor_name, actor_role, detail, created_at)
            VALUES (?, 'WORK_SUBMITTED', ?, 'Officer', ?, ?)
            """,
            (
                complaint_id,
                f"{officer_name} ({officer_dept})",
                f"Uploaded geotagged completion proof ({proof_distance_m} m from lake; auto-verified GPS & timestamp).{ai_tag} Status -> Pending Verification. Note: {proof_note}",
                now_iso,
            ),
        )
        conn.commit()
    return get_complaint_by_id(complaint_id)


def verify_work_decision(
    complaint_id: int,
    decision: str,
    reason: str,
    verifier_name: str,
    verifier_role: str,
) -> dict[str, Any] | None:
    now_iso = _iso_z(_utc_now())
    with get_connection() as conn:
        row = conn.execute("SELECT id FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
        if not row:
            return None

        if decision == "Approve":
            conn.execute(
                """
                UPDATE complaints
                SET status = 'Resolved',
                    verified_by_name = ?,
                    verified_by_role = ?,
                    verified_at = ?
                WHERE id = ?
                """,
                (verifier_name, verifier_role, now_iso, complaint_id),
            )
            conn.execute(
                """
                INSERT INTO complaint_audit_logs (complaint_id, action, actor_name, actor_role, detail, created_at)
                VALUES (?, 'WORK_APPROVED', ?, ?, ?, ?)
                """,
                (
                    complaint_id,
                    verifier_name,
                    verifier_role,
                    f"Approved completion proof and marked ticket Resolved. {reason}".strip(),
                    now_iso,
                ),
            )
        else:
            conn.execute(
                """
                UPDATE complaints
                SET status = 'Open',
                    verified_by_name = ?,
                    verified_by_role = ?,
                    verified_at = ?
                WHERE id = ?
                """,
                (verifier_name, verifier_role, now_iso, complaint_id),
            )
            conn.execute(
                """
                INSERT INTO complaint_audit_logs (complaint_id, action, actor_name, actor_role, detail, created_at)
                VALUES (?, 'WORK_REJECTED', ?, ?, ?, ?)
                """,
                (
                    complaint_id,
                    verifier_name,
                    verifier_role,
                    f"Rejected completion proof and reopened ticket. Reason: {reason}",
                    now_iso,
                ),
            )
        conn.commit()
    return get_complaint_by_id(complaint_id)


def record_inspection(
    lake_id: str,
    outcome: str,
    officer_name: str,
    note: str,
    ai_result: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    now_iso = _iso_z(_utc_now())
    today_str = _utc_now().strftime("%Y-%m-%d")
    ai_verdict = ai_result.get("verdict") if ai_result else None
    ai_confidence = ai_result.get("confidence") if ai_result else None
    ai_summary = ai_result.get("summary") if ai_result else None
    ai_provider = ai_result.get("provider") if ai_result else None

    with get_connection() as conn:
        lake_row = conn.execute("SELECT lake_id FROM lakes WHERE lake_id = ?", (lake_id,)).fetchone()
        if not lake_row:
            return None

        conn.execute(
            """
            UPDATE lakes
            SET verification_status = ?, last_survey_date = ?
            WHERE lake_id = ?
            """,
            (outcome, today_str, lake_id),
        )
        conn.execute(
            """
            INSERT INTO inspections (
                lake_id, outcome, officer_name, note,
                ai_verdict, ai_confidence, ai_summary, ai_provider, inspected_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                lake_id,
                outcome,
                officer_name,
                note,
                ai_verdict,
                ai_confidence,
                ai_summary,
                ai_provider,
                now_iso,
            ),
        )
        conn.commit()

    return get_lake_detail(lake_id)
