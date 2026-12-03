"""Flask API server for HydroWatch — Digital Waterbody Registry, Auth, SLA Routing & Verification."""

from __future__ import annotations

import csv
import io
import re
import uuid
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path
from typing import Any, Callable

from flask import Flask, Response, g, jsonify, request, send_from_directory
from flask_cors import CORS
from PIL import Image

from ai_verifier import verify_lake_inspection, verify_work_completion
from db import (
    authenticate_user,
    create_complaint,
    evaluate_sla_escalations,
    get_complaint_by_id,
    get_lake_detail,
    get_user_by_token,
    has_duplicate_active_complaint,
    init_db,
    list_all_complaints,
    list_all_lakes_raw,
    list_lakes_enriched,
    list_recent_inspections,
    parse_iso_utc,
    record_inspection,
    revoke_token,
    simulate_sla_aging,
    submit_work_proof,
    update_complaint_status,
    verify_work_decision,
)
from geo_utils import (
    ACTIVE_COMPLAINT_STATUSES,
    DEPARTMENTS,
    MAX_MATCH_RADIUS_METERS,
    SLA_DAYS,
    distance_to_lake_meters,
    extract_exif_datetime,
    extract_exif_gps,
    find_nearest_lake,
)

ROOT_DIR = Path(__file__).resolve().parent.parent
THUMBNAILS_DIR = ROOT_DIR / "data" / "thumbnails"
SAMPLE_EVIDENCE_DIR = ROOT_DIR / "data" / "sample_evidence"
UPLOADS_DIR = Path(__file__).resolve().parent / "uploads"

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
VALID_CATEGORIES = {
    "Sewage Inflow",
    "Suspected Encroachment",
    "Weed Choking",
    "Garbage Dumping",
    "Broken Fence",
}
VALID_INSPECTION_OUTCOMES = {"Confirmed", "False Alarm"}

NO_GPS_EXIF_MSG = (
    "Geotagged photo evidence is mandatory. Upload an original photo with location/GPS tags enabled."
)
NO_NEARBY_LAKE_MSG = (
    "Photo GPS is more than 500m from any monitored Bengaluru lake."
)


def _extract_bearer_token() -> str:
    auth_hdr = request.headers.get("Authorization", "")
    if auth_hdr.lower().startswith("bearer "):
        return auth_hdr[7:].strip()
    return ""


def require_auth(roles: set[str] | None = None) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            token = _extract_bearer_token()
            user = get_user_by_token(token)
            if not user:
                return (
                    jsonify({"error": "UNAUTHORIZED", "message": "Authentication required."}),
                    401,
                )
            if roles and user["role"] not in roles:
                return (
                    jsonify(
                        {
                            "error": "FORBIDDEN",
                            "message": f"This action requires role: {', '.join(sorted(roles))}.",
                        }
                    ),
                    403,
                )
            g.current_user = user
            g.auth_token = token
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def _validate_and_read_image(file_storage: Any) -> tuple[bytes, str] | tuple[None, tuple[Any, int]]:
    if not file_storage or not getattr(file_storage, "filename", ""):
        return None, (
            jsonify({"error": "PHOTO_REQUIRED", "message": NO_GPS_EXIF_MSG}),
            400,
        )
    ext = Path(file_storage.filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        return None, (
            jsonify(
                {
                    "error": "INVALID_FILE_TYPE",
                    "message": "Please upload a valid image file (JPG, PNG, WEBP, GIF).",
                }
            ),
            400,
        )
    raw = file_storage.read()
    if not raw:
        return None, (
            jsonify({"error": "PHOTO_REQUIRED", "message": NO_GPS_EXIF_MSG}),
            400,
        )
    try:
        with Image.open(io.BytesIO(raw)) as img:
            img.verify()
    except Exception:
        return None, (
            jsonify(
                {
                    "error": "INVALID_IMAGE",
                    "message": "Uploaded file could not be decoded as a valid image.",
                }
            ),
            400,
        )
    return raw, ext


def create_app() -> Flask:
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 12 * 1024 * 1024
    CORS(app)

    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    init_db()

    @app.get("/api/health")
    def health() -> Any:
        return jsonify({"status": "ok", "service": "hydrowatch-backend", "sla_days": SLA_DAYS})

    # -----------------------------------------------------------------------
    # Authentication Endpoints
    # -----------------------------------------------------------------------

    @app.post("/api/auth/login")
    def api_login() -> Any:
        payload = request.get_json(silent=True) or {}
        email = str(payload.get("email", "")).strip()
        password = str(payload.get("password", ""))
        result = authenticate_user(email, password)
        if not result:
            return (
                jsonify({"error": "INVALID_CREDENTIALS", "message": "Invalid email or password."}),
                401,
            )
        token, user = result
        return jsonify({"token": token, "user": user})

    @app.post("/api/auth/logout")
    @require_auth()
    def api_logout() -> Any:
        revoke_token(g.auth_token)
        return jsonify({"ok": True})

    @app.get("/api/auth/me")
    @require_auth()
    def api_me() -> Any:
        return jsonify({"user": g.current_user})

    # -----------------------------------------------------------------------
    # Registry, Map & Role Dashboards
    # -----------------------------------------------------------------------

    @app.get("/api/summary")
    def api_summary() -> Any:
        lakes = list_lakes_enriched()
        total_lakes = len(lakes)
        holding_water = sum(1 for lk in lakes if lk["holding_water"])
        flagged_shrinking = sum(1 for lk in lakes if lk["flags"]["shrinking"])
        flagged_weeds = sum(1 for lk in lakes if lk["flags"]["weed_choked"])
        flagged_shore = sum(1 for lk in lakes if lk["flags"]["shore_disturbance"])
        register_mismatch = sum(1 for lk in lakes if lk["flags"]["register_mismatch"])
        awaiting_inspection = sum(
            1
            for lk in lakes
            if lk["verification_status"] == "Unverified"
            and (lk["has_any_flag"] or lk["open_complaints"] > 0)
        )

        total_open_water_ha = round(sum(lk["current_water_ha"] for lk in lakes), 1)
        total_register_area_ha = round(sum(lk["register_area_ha"] for lk in lakes), 1)
        stormwater_retention_ml = round(total_open_water_ha * 15.0, 1)

        critical_tier = sum(
            1
            for lk in lakes
            if lk["threat_score"] >= 18.0 and lk["verification_status"] != "False Alarm"
        )
        workload_reduction_pct = (
            round((1.0 - (critical_tier / total_lakes)) * 100.0, 1)
            if total_lakes > 0
            else 0.0
        )

        return jsonify(
            {
                "total_lakes": total_lakes,
                "holding_water": holding_water,
                "flagged_shrinking": flagged_shrinking,
                "flagged_weeds": flagged_weeds,
                "flagged_shore_disturbance": flagged_shore,
                "register_mismatch": register_mismatch,
                "awaiting_inspection": awaiting_inspection,
                "total_open_water_ha": total_open_water_ha,
                "total_register_area_ha": total_register_area_ha,
                "stormwater_retention_ml": stormwater_retention_ml,
                "survey_workload_reduction_pct": workload_reduction_pct,
                "critical_priority_count": critical_tier,
                "sla_days": SLA_DAYS,
            }
        )

    @app.get("/api/dashboard")
    @require_auth()
    def api_dashboard() -> Any:
        user = g.current_user
        role = user["role"]
        dept = user["department"]
        complaints = list_all_complaints()
        lakes = list_lakes_enriched()

        if role == "Citizen":
            mine = [c for c in complaints if c["reporter_user_id"] == user["id"]]
            stats = {
                "my_total_reports": len(mine),
                "pending_officer_action": sum(
                    1 for c in mine if c["status"] in {"Open", "Assigned", "Escalated"}
                ),
                "pending_my_verification": sum(
                    1 for c in mine if c["status"] == "Pending Verification"
                ),
                "escalated_count": sum(1 for c in mine if c["escalated_to_supervisor"]),
                "resolved_count": sum(1 for c in mine if c["status"] == "Resolved"),
            }
            return jsonify({"role": role, "stats": stats, "complaints": mine, "sla_days": SLA_DAYS})

        if role == "Officer":
            dept_tickets = [
                c
                for c in complaints
                if c["primary_department"] == dept or c["forwarded_department"] == dept
            ]
            stats = {
                "department": dept,
                "my_dept_pending": sum(
                    1
                    for c in dept_tickets
                    if c["primary_department"] == dept
                    and c["status"] in {"Open", "Assigned", "Escalated"}
                ),
                "cross_dept_forwarded": sum(
                    1
                    for c in dept_tickets
                    if c["forwarded_department"] == dept and c["status"] != "Resolved"
                ),
                "pending_verification": sum(
                    1 for c in dept_tickets if c["status"] == "Pending Verification"
                ),
                "resolved_count": sum(1 for c in dept_tickets if c["status"] == "Resolved"),
            }
            return jsonify(
                {"role": role, "stats": stats, "complaints": dept_tickets, "sla_days": SLA_DAYS}
            )

        if role == "Supervisor":
            dept_breakdown = {
                d: sum(
                    1
                    for c in complaints
                    if c["status"] in ACTIVE_COMPLAINT_STATUSES
                    and (c["primary_department"] == d or c["forwarded_department"] == d)
                )
                for d in DEPARTMENTS
            }
            stats = {
                "total_pending_citywide": sum(
                    1 for c in complaints if c["status"] in ACTIVE_COMPLAINT_STATUSES
                ),
                "escalated_count": sum(
                    1
                    for c in complaints
                    if c["escalated_to_supervisor"] and c["status"] != "Resolved"
                ),
                "cross_dept_forwarded": sum(
                    1
                    for c in complaints
                    if c["forwarded_department"] and c["status"] != "Resolved"
                ),
                "pending_verification": sum(
                    1 for c in complaints if c["status"] == "Pending Verification"
                ),
                "resolved_count": sum(1 for c in complaints if c["status"] == "Resolved"),
                "department_breakdown": dept_breakdown,
            }
            return jsonify(
                {
                    "role": role,
                    "stats": stats,
                    "complaints": complaints,
                    "recent_inspections": list_recent_inspections(),
                    "sla_days": SLA_DAYS,
                }
            )

        # NGO public accountability dashboard
        escalated_or_delayed = [
            c
            for c in complaints
            if c["escalated_to_ngo"] or c["forwarded_department"] or c["status"] != "Resolved"
        ]
        stats = {
            "escalated_count": sum(
                1 for c in complaints if c["escalated_to_ngo"] and c["status"] != "Resolved"
            ),
            "cross_dept_delays": sum(
                1
                for c in complaints
                if c["forwarded_department"] and c["status"] != "Resolved"
            ),
            "high_threat_unverified_lakes": sum(
                1
                for lk in lakes
                if lk["threat_score"] >= 18.0 and lk["verification_status"] == "Unverified"
            ),
            "resolved_count": sum(1 for c in complaints if c["status"] == "Resolved"),
        }
        return jsonify(
            {
                "role": role,
                "stats": stats,
                "complaints": escalated_or_delayed,
                "sla_days": SLA_DAYS,
            }
        )

    @app.get("/api/lakes")
    def api_lakes() -> Any:
        lakes = list_lakes_enriched()
        complaints = list_all_complaints()
        return jsonify({"lakes": lakes, "complaints": complaints})

    @app.get("/api/lakes/<lake_id>")
    def api_lake_detail(lake_id: str) -> Any:
        detail = get_lake_detail(lake_id)
        if not detail:
            return jsonify({"error": "NOT_FOUND", "message": f"Lake {lake_id} not found"}), 404
        return jsonify(detail)

    @app.get("/api/complaints")
    def api_complaints() -> Any:
        return jsonify({"complaints": list_all_complaints()})

    @app.get("/api/priority-queue/csv")
    def api_priority_queue_csv() -> Response:
        lakes = list_lakes_enriched()
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "rank",
                "lake_id",
                "name",
                "zone",
                "threat_score",
                "flags",
                "register_area_ha",
                "current_water_ha",
                "open_complaints",
                "last_survey_date",
                "verification_status",
            ]
        )
        for rank, lk in enumerate(lakes, start=1):
            writer.writerow(
                [
                    rank,
                    lk["lake_id"],
                    lk["name"],
                    lk["zone"],
                    lk["threat_score"],
                    "; ".join(lk["flag_labels"]) if lk["flag_labels"] else "Healthy",
                    lk["register_area_ha"],
                    lk["current_water_ha"],
                    lk["open_complaints"],
                    lk["last_survey_date"],
                    lk["verification_status"],
                ]
            )

        return Response(
            buf.getvalue(),
            mimetype="text/csv",
            headers={"Content-Disposition": "attachment; filename=hydrowatch_priority_queue.csv"},
        )

    # -----------------------------------------------------------------------
    # Strict Citizen Submission (Geotagged Photo ONLY + 1 Issue/Submission)
    # -----------------------------------------------------------------------

    @app.post("/api/complaints")
    @require_auth({"Citizen"})
    def api_create_complaint() -> Any:
        user = g.current_user
        category = str(request.form.get("category", "")).strip()
        note = str(request.form.get("note", "")).strip()

        if category not in VALID_CATEGORIES:
            return (
                jsonify(
                    {
                        "error": "INVALID_CATEGORY",
                        "message": f"Select exactly one valid issue category: {', '.join(sorted(VALID_CATEGORIES))}.",
                    }
                ),
                400,
            )

        photo_file = request.files.get("photo")
        photo_bytes, ext_or_err = _validate_and_read_image(photo_file)
        if photo_bytes is None:
            return ext_or_err

        ext = str(ext_or_err)
        exif_coords = extract_exif_gps(photo_bytes)
        if exif_coords is None:
            return (
                jsonify({"error": "NO_GPS_EXIF", "message": NO_GPS_EXIF_MSG}),
                422,
            )

        lat, lng = exif_coords
        lakes_raw = list_all_lakes_raw()
        matched_lake, dist_m = find_nearest_lake(lat, lng, lakes_raw, MAX_MATCH_RADIUS_METERS)
        if matched_lake is None or dist_m is None:
            return (
                jsonify(
                    {
                        "error": "NO_NEARBY_LAKE",
                        "message": NO_NEARBY_LAKE_MSG,
                        "nearest_distance_m": dist_m,
                    }
                ),
                422,
            )

        dup = has_duplicate_active_complaint(user["id"], matched_lake["lake_id"], category)
        if dup is not None:
            return (
                jsonify(
                    {
                        "error": "DUPLICATE_ACTIVE_ISSUE",
                        "message": (
                            f"You already have an active '{category}' complaint on "
                            f"{matched_lake['name']} (Ticket #{dup['id']}, Status: {dup['status']})."
                        ),
                    }
                ),
                409,
            )

        saved_filename = f"{uuid.uuid4().hex}{ext}"
        (UPLOADS_DIR / saved_filename).write_bytes(photo_bytes)

        complaint = create_complaint(
            lake_id=matched_lake["lake_id"],
            reporter_user_id=user["id"],
            reporter_name=user["name"],
            category=category,
            note=note or f"Citizen report submitted ({category}).",
            lat=lat,
            lng=lng,
            distance_m=dist_m,
            coord_source="exif",
            photo_filename=saved_filename,
        )

        updated_lake = get_lake_detail(matched_lake["lake_id"])
        return (
            jsonify(
                {
                    "complaint": complaint,
                    "matched_lake": {
                        "lake_id": matched_lake["lake_id"],
                        "name": matched_lake["name"],
                        "zone": matched_lake["zone"],
                        "distance_m": dist_m,
                        "threat_score": updated_lake["threat_score"] if updated_lake else None,
                    },
                }
            ),
            201,
        )

    # -----------------------------------------------------------------------
    # Status Acknowledge & Dual Officer Work-Done Verification
    # -----------------------------------------------------------------------

    @app.patch("/api/complaints/<int:complaint_id>")
    @require_auth({"Officer", "Supervisor"})
    def api_update_complaint(complaint_id: int) -> Any:
        user = g.current_user
        complaint = get_complaint_by_id(complaint_id)
        if not complaint:
            return jsonify({"error": "NOT_FOUND", "message": "Complaint not found"}), 404

        if user["role"] == "Officer" and user["department"] not in {
            complaint["primary_department"],
            complaint["forwarded_department"],
        }:
            return (
                jsonify(
                    {
                        "error": "FORBIDDEN",
                        "message": f"Ticket #{complaint_id} belongs to {complaint['primary_department']}.",
                    }
                ),
                403,
            )

        payload = request.get_json(silent=True) or {}
        new_status = str(payload.get("status", "")).strip()
        if new_status == "Resolved":
            return (
                jsonify(
                    {
                        "error": "VERIFICATION_REQUIRED",
                        "message": "Direct resolution is disabled. Officer must upload geotagged completion proof and obtain Citizen/Supervisor verification.",
                    }
                ),
                400,
            )
        if new_status not in {"Open", "Assigned"}:
            return (
                jsonify(
                    {
                        "error": "INVALID_STATUS",
                        "message": "PATCH status transition supports 'Open' or 'Assigned'.",
                    }
                ),
                400,
            )

        updated = update_complaint_status(complaint_id, new_status, user["name"], user["role"])
        lake_detail = get_lake_detail(complaint["lake_id"])
        return jsonify(
            {
                "complaint": updated,
                "threat_score": lake_detail["threat_score"] if lake_detail else None,
                "open_complaints": lake_detail["open_complaints"] if lake_detail else None,
            }
        )

    @app.post("/api/complaints/<int:complaint_id>/submit-work")
    @require_auth({"Officer"})
    def api_submit_work_proof(complaint_id: int) -> Any:
        user = g.current_user
        complaint = get_complaint_by_id(complaint_id)
        if not complaint:
            return jsonify({"error": "NOT_FOUND", "message": "Complaint not found"}), 404

        if user["department"] not in {
            complaint["primary_department"],
            complaint["forwarded_department"],
        }:
            return (
                jsonify(
                    {
                        "error": "FORBIDDEN",
                        "message": (
                            f"Only officers in {complaint['primary_department']}"
                            + (
                                f" or forwarded {complaint['forwarded_department']}"
                                if complaint["forwarded_department"]
                                else ""
                            )
                            + " can submit completion proof for this ticket."
                        ),
                    }
                ),
                403,
            )

        if complaint["status"] in {"Resolved", "Pending Verification"}:
            return (
                jsonify(
                    {
                        "error": "INVALID_STATE",
                        "message": f"Ticket is already '{complaint['status']}'.",
                    }
                ),
                400,
            )

        proof_note = str(request.form.get("proof_note", "")).strip() or "Field remediation completed."
        proof_file = request.files.get("proof_photo")
        proof_bytes, ext_or_err = _validate_and_read_image(proof_file)
        if proof_bytes is None:
            return ext_or_err
        ext = str(ext_or_err)

        # Automated Check 1: EXIF GPS presence
        gps_coords = extract_exif_gps(proof_bytes)
        if gps_coords is None:
            return (
                jsonify(
                    {
                        "error": "MISSING_GPS_EXIF",
                        "message": "Completion proof photo lacks EXIF GPS coordinates.",
                    }
                ),
                422,
            )

        plat, plng = gps_coords
        target_lake = get_lake_detail(complaint["lake_id"])
        if not target_lake:
            return jsonify({"error": "NOT_FOUND", "message": "Target lake missing"}), 404

        # Automated Check 2: Within 500 m of the exact ticket's lake polygon
        dist_m = round(distance_to_lake_meters(plat, plng, target_lake["geometry"]), 1)
        if dist_m > MAX_MATCH_RADIUS_METERS:
            return (
                jsonify(
                    {
                        "error": "LOCATION_MISMATCH",
                        "message": (
                            f"Completion photo GPS is {dist_m} m from {target_lake['name']} "
                            f"(must be within {int(MAX_MATCH_RADIUS_METERS)} m)."
                        ),
                        "distance_m": dist_m,
                    }
                ),
                422,
            )

        # Automated Check 3: EXIF DateTimeOriginal (when present) >= original complaint created_at
        exif_dt = extract_exif_datetime(proof_bytes)
        if exif_dt is not None:
            # Standard EXIF DateTimeOriginal has no timezone; interpret in local timezone -> UTC
            exif_dt_utc = exif_dt.astimezone().astimezone(timezone.utc)
            created_dt_utc = parse_iso_utc(complaint["created_at"])
            if exif_dt_utc < created_dt_utc:
                return (
                    jsonify(
                        {
                            "error": "INVALID_TIMESTAMP",
                            "message": (
                                f"Completion photo timestamp ({exif_dt.strftime('%Y-%m-%d %H:%M')}) "
                                f"is earlier than the citizen complaint."
                            ),
                        }
                    ),
                    422,
                )

        # Automated Check 4: AI Multimodal Verification (with safe offline Pillow fallback)
        citizen_photo_bytes: bytes | None = None
        if complaint.get("photo_filename"):
            cit_path = UPLOADS_DIR / str(complaint["photo_filename"])
            if cit_path.exists():
                citizen_photo_bytes = cit_path.read_bytes()

        ai_result = verify_work_completion(
            category=complaint["category"],
            citizen_note=complaint["note"],
            officer_note=proof_note,
            proof_photo_bytes=proof_bytes,
            citizen_photo_bytes=citizen_photo_bytes,
            lake_name=target_lake["name"],
            proof_distance_m=dist_m,
        )

        saved_proof_name = f"proof_{uuid.uuid4().hex}{ext}"
        (UPLOADS_DIR / saved_proof_name).write_bytes(proof_bytes)

        updated = submit_work_proof(
            complaint_id=complaint_id,
            proof_photo_filename=saved_proof_name,
            proof_lat=plat,
            proof_lng=plng,
            proof_distance_m=dist_m,
            proof_note=proof_note,
            officer_name=user["name"],
            officer_dept=user["department"],
            ai_result=ai_result,
        )
        return jsonify({"complaint": updated})

    @app.post("/api/complaints/<int:complaint_id>/verify-work")
    @require_auth({"Citizen", "Supervisor"})
    def api_verify_work(complaint_id: int) -> Any:
        user = g.current_user
        complaint = get_complaint_by_id(complaint_id)
        if not complaint:
            return jsonify({"error": "NOT_FOUND", "message": "Complaint not found"}), 404

        if user["role"] == "Citizen" and complaint["reporter_user_id"] != user["id"]:
            return (
                jsonify(
                    {
                        "error": "FORBIDDEN",
                        "message": "Only the filing citizen or a Supervisor can verify this work.",
                    }
                ),
                403,
            )

        if complaint["status"] != "Pending Verification":
            return (
                jsonify(
                    {
                        "error": "INVALID_STATE",
                        "message": "Complaint is not awaiting verification.",
                    }
                ),
                400,
            )

        payload = request.get_json(silent=True) or {}
        decision = str(payload.get("decision", "")).strip()
        reason = str(payload.get("reason", "")).strip()

        if decision not in {"Approve", "Reject"}:
            return (
                jsonify(
                    {
                        "error": "INVALID_DECISION",
                        "message": "Decision must be 'Approve' or 'Reject'.",
                    }
                ),
                400,
            )
        if decision == "Reject" and not reason:
            return (
                jsonify(
                    {
                        "error": "REASON_REQUIRED",
                        "message": "Please provide a clear reason when rejecting completion proof.",
                    }
                ),
                400,
            )

        updated = verify_work_decision(
            complaint_id=complaint_id,
            decision=decision,
            reason=reason,
            verifier_name=user["name"],
            verifier_role=user["role"],
        )
        lake_detail = get_lake_detail(complaint["lake_id"])
        return jsonify(
            {
                "complaint": updated,
                "threat_score": lake_detail["threat_score"] if lake_detail else None,
            }
        )

    # -----------------------------------------------------------------------
    # SLA Evaluation & Lake-Level Satellite Inspection
    # -----------------------------------------------------------------------

    @app.post("/api/admin/evaluate-sla")
    @require_auth({"Supervisor"})
    def api_evaluate_sla() -> Any:
        payload = request.get_json(silent=True) or {}
        simulate = bool(payload.get("simulate", False))
        sim_id = payload.get("simulate_complaint_id")
        if simulate or sim_id is not None:
            escalated_ids = simulate_sla_aging(
                complaint_id=int(sim_id) if sim_id is not None else None,
                actor_name=g.current_user["name"],
            )
        else:
            escalated_ids = evaluate_sla_escalations()

        return jsonify({"escalated_ids": escalated_ids, "sla_days": SLA_DAYS})

    @app.post("/api/lakes/<lake_id>/inspect")
    @require_auth({"Officer", "Supervisor"})
    def api_inspect_lake(lake_id: str) -> Any:
        payload = request.get_json(silent=True) or {}
        outcome = str(payload.get("outcome", "")).strip()
        officer_name = str(payload.get("officer_name", "")).strip() or g.current_user["name"]
        note = str(payload.get("note", "")).strip()

        if outcome not in VALID_INSPECTION_OUTCOMES:
            return (
                jsonify(
                    {
                        "error": "INVALID_OUTCOME",
                        "message": "Outcome must be 'Confirmed' or 'False Alarm'.",
                    }
                ),
                400,
            )

        current_lake = get_lake_detail(lake_id)
        if not current_lake:
            return jsonify({"error": "NOT_FOUND", "message": f"Lake {lake_id} not found"}), 404

        effective_note = note or f"Field verification logged as {outcome}."
        ai_result = verify_lake_inspection(
            lake_name=current_lake["name"],
            outcome=outcome,
            officer_note=effective_note,
            water_loss_pct=current_lake["water_loss_pct"],
            current_weed_pct=current_lake["current_weed_pct"],
            ndbi_delta=current_lake["ndbi_delta"],
            register_mismatch_pct=current_lake["register_mismatch_pct"],
            open_complaints=current_lake["open_complaints"],
        )

        updated = record_inspection(
            lake_id=lake_id,
            outcome=outcome,
            officer_name=officer_name,
            note=effective_note,
            ai_result=ai_result,
        )
        if not updated:
            return jsonify({"error": "NOT_FOUND", "message": f"Lake {lake_id} not found"}), 404

        return jsonify(updated)

    # -----------------------------------------------------------------------
    # Static Media Endpoints
    # -----------------------------------------------------------------------

    @app.get("/media/thumbnails/<path:filename>")
    def serve_thumbnail(filename: str) -> Any:
        return send_from_directory(THUMBNAILS_DIR, filename)

    @app.get("/media/uploads/<path:filename>")
    def serve_upload(filename: str) -> Any:
        return send_from_directory(UPLOADS_DIR, filename)

    @app.get("/media/sample-evidence/<path:filename>")
    def serve_sample_evidence(filename: str) -> Any:
        target_path = SAMPLE_EVIDENCE_DIR / Path(filename).name
        if not target_path.exists():
            return jsonify({"error": "NOT_FOUND", "message": "Sample file not found"}), 404

        after_samples = {
            "varthur_weeds_after_geotagged.jpg",
            "chikkabellandur_sewage_after_geotagged.jpg",
            "bellandur_sewage_after_geotagged.jpg",
        }
        if target_path.name in after_samples:
            raw = target_path.read_bytes()
            now_dt_bytes = datetime.now().strftime("%Y:%m:%d %H:%M:%S").encode("ascii") + b"\x00"
            head = raw[:1024]
            updated_head = re.sub(
                rb"\d{4}:\d{2}:\d{2} \d{2}:\d{2}:\d{2}\x00",
                now_dt_bytes,
                head,
                count=0,
            )
            resp = Response(updated_head + raw[1024:], mimetype="image/jpeg")
            resp.headers["Content-Disposition"] = f'attachment; filename="{target_path.name}"'
            resp.headers["Cache-Control"] = "no-store"
            return resp

        resp = send_from_directory(SAMPLE_EVIDENCE_DIR, target_path.name)
        resp.headers["Cache-Control"] = "no-store"
        return resp

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
