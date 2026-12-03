import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  AlertCircle,
  Camera,
  CheckCircle2,
  ChevronDown,
  Download,
  ShieldCheck,
  Upload,
  X,
} from "lucide-react";
import { submitCitizenComplaint } from "../api";
import type { CreateComplaintResponse } from "../types";

interface CitizenReportModalProps {
  open: boolean;
  onClose: () => void;
  onSubmitted: (matchedLakeId: string) => void;
}

const CATEGORIES = [
  "Sewage Inflow",
  "Suspected Encroachment",
  "Weed Choking",
  "Garbage Dumping",
  "Broken Fence",
];

const SAMPLE_CITIZEN_EVIDENCE = [
  { file: "bellandur_sewage_geotagged.jpg", label: "Bellandur Lake — Sewage Inflow (EXIF GPS)" },
  { file: "bellandur_weeds_geotagged.jpg", label: "Bellandur Lake — Weed Choking (2nd Issue)" },
  { file: "varthur_encroachment_geotagged.jpg", label: "Varthur Lake — Encroachment (EXIF GPS)" },
  { file: "sankey_fence_geotagged.jpg", label: "Sankey Tank — Broken Fence (EXIF GPS)" },
  { file: "no_gps_photo.jpg", label: "No-GPS Test Photo (Expect 422 Rejection)" },
];

export function CitizenReportModal({
  open,
  onClose,
  onSubmitted,
}: CitizenReportModalProps) {
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [photo, setPhoto] = useState<File | null>(null);
  const [category, setCategory] = useState(CATEGORIES[0]);
  const [note, setNote] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [nearestDist, setNearestDist] = useState<number | null>(null);
  const [successInfo, setSuccessInfo] = useState<CreateComplaintResponse | null>(null);

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;

    if (open && !dlg.open) {
      setErrorMsg(null);
      setNearestDist(null);
      setSuccessInfo(null);
      dlg.showModal();
    } else if (!open && dlg.open) {
      dlg.close();
    }
  }, [open]);

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;

    const handleClose = () => {
      dlg.returnValue = "";
      onClose();
    };
    dlg.addEventListener("close", handleClose);

    if (!("closedBy" in HTMLDialogElement.prototype)) {
      const outside = (e: PointerEvent) => {
        const r = dlg.getBoundingClientRect();
        return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
      };
      let pressedOutside = false;
      const onDown = (e: PointerEvent) => {
        pressedOutside = outside(e);
      };
      const onUp = (e: PointerEvent) => {
        if (pressedOutside && outside(e)) dlg.close();
      };
      dlg.addEventListener("pointerdown", onDown);
      dlg.addEventListener("pointerup", onUp);
      return () => {
        dlg.removeEventListener("close", handleClose);
        dlg.removeEventListener("pointerdown", onDown);
        dlg.removeEventListener("pointerup", onUp);
      };
    }

    return () => {
      dlg.removeEventListener("close", handleClose);
    };
  }, [onClose]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setErrorMsg(null);
    setNearestDist(null);
    setSuccessInfo(null);

    if (!photo) {
      setErrorMsg(
        "Geotagged photo evidence is mandatory. Upload an original photo with location/GPS tags enabled."
      );
      return;
    }

    setSubmitting(true);
    const formData = new FormData();
    formData.append("category", category);
    formData.append("note", note.trim() || `${category} reported via geotagged field photo.`);
    formData.append("photo", photo);

    try {
      const resp = await submitCitizenComplaint(formData);
      setSuccessInfo(resp);
      setPhoto(null);
      setNote("");
      if (fileInputRef.current) fileInputRef.current.value = "";
      onSubmitted(resp.matched_lake.lake_id);
    } catch (err) {
      const e2 = err as Error & { nearest_distance_m?: number | null };
      setErrorMsg(e2.message);
      setNearestDist(e2.nearest_distance_m ?? null);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <dialog
      ref={dialogRef}
      className="report-modal"
      aria-labelledby="report-modal-title"
      closedby="any"
    >
      <div className="modal-shell">
        <div className="modal-header">
          <div>
            <h1 id="report-modal-title">Report Citizen Waterbody Issue</h1>
            <p className="panel-sub">
              One problem category per submission · Strict EXIF GPS matching within 500 m
            </p>
          </div>
          <button
            type="button"
            className="icon-close-btn"
            onClick={() => dialogRef.current?.close()}
            aria-label="Close citizen report dialog"
          >
            <X size={18} />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="modal-form">
          <div className="info-banner-sky">
            <ShieldCheck size={16} />
            <div>
              <strong>Geotagged Evidence Only:</strong> Manual coordinate entry is disabled to
              prevent spoofed reports. GPS is extracted automatically from your photo&apos;s EXIF
              metadata and routed to the responsible department (7-day SLA). Multiple distinct
              issue categories can be submitted for the same lake.
            </div>
          </div>

          <div className="form-row-2">
            <label className="field-label">
              Single Issue Category (Required)
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                autoFocus
              >
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </label>

            <label className="field-label">
              Geotagged Photo Evidence (Mandatory)
              <div className="file-picker">
                <Camera size={14} />
                <span>{photo ? photo.name : "Upload geotagged JPG / PNG..."}</span>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept="image/*"
                  required
                  onChange={(e) => {
                    setPhoto(e.target.files?.[0] ?? null);
                    setErrorMsg(null);
                    setSuccessInfo(null);
                  }}
                />
              </div>
            </label>
          </div>

          <label className="field-label">
            Observation Note
            <textarea
              rows={2}
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="Describe the exact problem observed (e.g., sewage pipe discharge at east inlet, weed mat blocking outlet)..."
            />
          </label>

          <details className="sample-evidence-box">
            <summary>
              <ChevronDown size={14} />
              <span>Download Sample Geotagged Test Photos</span>
            </summary>
            <ul className="sample-evidence-list">
              {SAMPLE_CITIZEN_EVIDENCE.map((item) => (
                <li key={item.file}>
                  <span>{item.label}</span>
                  <a
                    href={`/media/sample-evidence/${item.file}`}
                    download={item.file}
                    className="sample-dl-link"
                  >
                    <Download size={12} /> {item.file}
                  </a>
                </li>
              ))}
            </ul>
          </details>

          {errorMsg && (
            <div className="feedback-msg is-err" role="alert">
              <AlertCircle size={16} />
              <div>
                <strong>Submission Blocked:</strong> {errorMsg}
                {nearestDist !== null && (
                  <div className="nearest-note">
                    Nearest monitored lake edge is{" "}
                    <strong>{nearestDist.toLocaleString()} m</strong> away (limit: 500 m).
                  </div>
                )}
              </div>
            </div>
          )}

          {successInfo && (
            <div className="feedback-msg is-ok" role="status">
              <CheckCircle2 size={16} />
              <div>
                <strong>
                  Ticket #{successInfo.complaint.id} linked to {successInfo.matched_lake.name} (
                  {successInfo.matched_lake.lake_id})!
                </strong>
                <div>
                  Routed to <strong>{successInfo.complaint.primary_department}</strong> · Distance:{" "}
                  {successInfo.matched_lake.distance_m} m · Updated Threat Score:{" "}
                  <strong>{successInfo.matched_lake.threat_score?.toFixed(1)}</strong>
                </div>
              </div>
            </div>
          )}

          <div className="modal-footer">
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => dialogRef.current?.close()}
            >
              Close
            </button>
            <button type="submit" className="btn btn-primary" disabled={submitting}>
              <Upload size={14} />
              <span>{submitting ? "Validating EXIF & Matching..." : "Submit Geotagged Report"}</span>
            </button>
          </div>
        </form>
      </div>
    </dialog>
  );
}
