import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  Download,
  ShieldCheck,
  Upload,
  X,
  XCircle,
} from "lucide-react";
import { submitWorkProof, verifyWorkDecision } from "../api";
import type { CitizenComplaint } from "../types";
import { AiVerificationCard } from "./AiVerificationCard";

interface OfficerWorkProofModalProps {
  complaint: CitizenComplaint | null;
  onClose: () => void;
  onSuccess: () => void;
}

const OFFICER_TEST_PHOTOS = [
  { file: "varthur_weeds_after_geotagged.jpg", label: "Varthur Lake (Weeds Cleared) — After - Officer Proof" },
  { file: "chikkabellandur_sewage_after_geotagged.jpg", label: "Chikkabellandur Tank (Outlet Cleared) — After - Officer Proof" },
  { file: "bellandur_sewage_after_geotagged.jpg", label: "Bellandur Lake (Shoreline Restored) — After - Officer Proof" },
  { file: "no_gps_photo.jpg", label: "No GPS Test (Expect 422 Rejection)" },
];

export function OfficerWorkProofModal({
  complaint,
  onClose,
  onSuccess,
}: OfficerWorkProofModalProps) {
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const [proofPhoto, setProofPhoto] = useState<File | null>(null);
  const [proofNote, setProofNote] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (complaint && !dlg.open) {
      setProofPhoto(null);
      setProofNote("");
      setErrorMsg(null);
      dlg.showModal();
    } else if (!complaint && dlg.open) {
      dlg.close();
    }
  }, [complaint]);

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    const onDlgClose = () => {
      dlg.returnValue = "";
      onClose();
    };
    dlg.addEventListener("close", onDlgClose);
    return () => dlg.removeEventListener("close", onDlgClose);
  }, [onClose]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!complaint) return;
    if (!proofPhoto) {
      setErrorMsg("Geotagged completion photo is required.");
      return;
    }

    setSubmitting(true);
    setErrorMsg(null);
    const fd = new FormData();
    fd.append("proof_photo", proofPhoto);
    fd.append("proof_note", proofNote.trim() || "Field remediation verified on site.");

    try {
      await submitWorkProof(complaint.id, fd);
      onSuccess();
      dialogRef.current?.close();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Work proof upload failed.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <dialog
      ref={dialogRef}
      className="report-modal"
      aria-labelledby="work-proof-title"
      closedby="any"
    >
      <div className="modal-shell">
        <div className="modal-header">
          <div>
            <h1 id="work-proof-title">
              Upload Geotagged Completion Proof {complaint ? `· Ticket #${complaint.id}` : ""}
            </h1>
            <p className="panel-sub">
              {complaint
                ? `${complaint.lake_name} (${complaint.lake_id}) · ${complaint.category}`
                : ""}
            </p>
          </div>
          <button
            type="button"
            className="icon-close-btn"
            onClick={() => dialogRef.current?.close()}
            aria-label="Close proof upload modal"
          >
            <X size={18} />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="modal-form">
          <div className="info-banner-sky">
            <ShieldCheck size={16} />
            <div>
              <strong>EXIF Gate:</strong> Requires GPS &le; 500 m of {complaint?.lake_name ?? "lake"} and timestamp &ge; complaint date.
            </div>
          </div>

          <label className="field-label">
            Geotagged Work-Done Photo (Mandatory)
            <div className="file-picker">
              <Upload size={14} />
              <span>{proofPhoto ? proofPhoto.name : "Choose geotagged JPG / PNG proof..."}</span>
              <input
                type="file"
                accept="image/*"
                required
                onChange={(e) => {
                  setProofPhoto(e.target.files?.[0] ?? null);
                  setErrorMsg(null);
                }}
              />
            </div>
          </label>

          <label className="field-label">
            Completion Note
            <textarea
              rows={2}
              value={proofNote}
              onChange={(e) => setProofNote(e.target.value)}
              placeholder="Describe remediation completed (e.g., plugged sewage diversion line, cleared hyacinth mat)..."
            />
          </label>

          <details className="sample-evidence-box">
            <summary>
              <ChevronDown size={14} />
              <span>Download Sample Geotagged Test Photos</span>
            </summary>
            <ul className="sample-evidence-list">
              {OFFICER_TEST_PHOTOS.map((item) => (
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
              <div>{errorMsg}</div>
            </div>
          )}

          <div className="modal-footer">
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => dialogRef.current?.close()}
            >
              Cancel
            </button>
            <button type="submit" className="btn btn-primary" disabled={submitting}>
              {submitting ? "Verifying EXIF & Saving..." : "Submit Completion Proof"}
            </button>
          </div>
        </form>
      </div>
    </dialog>
  );
}

interface CitizenSupervisorVerifyModalProps {
  complaint: CitizenComplaint | null;
  onClose: () => void;
  onSuccess: () => void;
}

export function CitizenSupervisorVerifyModal({
  complaint,
  onClose,
  onSuccess,
}: CitizenSupervisorVerifyModalProps) {
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const [rejectReason, setRejectReason] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (complaint && !dlg.open) {
      setRejectReason("");
      setErrorMsg(null);
      dlg.showModal();
    } else if (!complaint && dlg.open) {
      dlg.close();
    }
  }, [complaint]);

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    const onDlgClose = () => {
      dlg.returnValue = "";
      onClose();
    };
    dlg.addEventListener("close", onDlgClose);
    return () => dlg.removeEventListener("close", onDlgClose);
  }, [onClose]);

  async function handleDecision(decision: "Approve" | "Reject") {
    if (!complaint) return;
    if (decision === "Reject" && !rejectReason.trim()) {
      setErrorMsg("Please enter a rejection reason before reopening the ticket.");
      return;
    }
    setSubmitting(true);
    setErrorMsg(null);
    try {
      await verifyWorkDecision(complaint.id, {
        decision,
        reason: rejectReason.trim(),
      });
      onSuccess();
      dialogRef.current?.close();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Verification action failed.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <dialog
      ref={dialogRef}
      className="report-modal modal-wide"
      aria-labelledby="verify-work-title"
      closedby="any"
    >
      <div className="modal-shell">
        <div className="modal-header">
          <div>
            <h1 id="verify-work-title">
              Verify Completion Proof {complaint ? `· Ticket #${complaint.id}` : ""}
            </h1>
            <p className="panel-sub">
              {complaint
                ? `${complaint.lake_name} (${complaint.lake_id}) · ${complaint.category}`
                : ""}
            </p>
          </div>
          <button
            type="button"
            className="icon-close-btn"
            onClick={() => dialogRef.current?.close()}
            aria-label="Close work verification modal"
          >
            <X size={18} />
          </button>
        </div>

        {complaint && (
          <div className="modal-form">
            {complaint.auto_verified && (
              <div className="feedback-msg is-ok">
                <CheckCircle2 size={16} />
                <div>
                  <strong>Auto-Verified GPS &amp; Timestamp:</strong> Officer photo verified{" "}
                  <strong>{complaint.proof_distance_m ?? 0} m</strong> from{" "}
                  {complaint.lake_name} shoreline ({complaint.proof_submitted_by}).
                </div>
              </div>
            )}

            <div className="verify-compare-grid">
              <div className="verify-pane">
                <h3>Citizen Reported Evidence</h3>
                {complaint.photo_url ? (
                  <img
                    src={complaint.photo_url}
                    alt="Citizen reported evidence"
                    className="verify-img"
                  />
                ) : (
                  <div className="verify-img-placeholder">Seeded EXIF Report (No JPEG attached)</div>
                )}
                <p className="verify-meta-line">
                  <strong>Reporter:</strong> {complaint.reporter_name} ·{" "}
                  {complaint.distance_m} m from shore
                </p>
                <p className="verify-note">{complaint.note}</p>
              </div>

              <div className="verify-pane">
                <h3>Officer Completion Proof</h3>
                {complaint.proof_photo_url ? (
                  <img
                    src={complaint.proof_photo_url}
                    alt="Officer completion proof"
                    className="verify-img"
                  />
                ) : (
                  <div className="verify-img-placeholder">No completion photo</div>
                )}
                <p className="verify-meta-line">
                  <strong>Submitted By:</strong> {complaint.proof_submitted_by ?? "—"} ·{" "}
                  {complaint.proof_distance_m ?? 0} m from shore
                </p>
                <p className="verify-note">{complaint.proof_note ?? "—"}</p>
              </div>
            </div>

            <AiVerificationCard
              verdict={complaint.ai_verdict}
              confidence={complaint.ai_confidence}
              summary={complaint.ai_summary}
              provider={complaint.ai_provider}
              checks={complaint.ai_checks}
            />

            <label className="field-label">
              Rejection Reason (required only if rejecting &amp; reopening)
              <textarea
                rows={2}
                value={rejectReason}
                onChange={(e) => setRejectReason(e.target.value)}
                placeholder="e.g., Sewage inflow still visible at east culvert; cleanup incomplete."
              />
            </label>

            {errorMsg && (
              <div className="feedback-msg is-err" role="alert">
                <AlertCircle size={16} />
                <div>{errorMsg}</div>
              </div>
            )}

            <div className="modal-footer verify-actions-row">
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => dialogRef.current?.close()}
              >
                Cancel
              </button>
              <button
                type="button"
                className="btn btn-danger"
                disabled={submitting}
                onClick={() => handleDecision("Reject")}
              >
                <XCircle size={15} />
                <span>Reject &amp; Reopen</span>
              </button>
              <button
                type="button"
                className="btn btn-emerald"
                disabled={submitting}
                onClick={() => handleDecision("Approve")}
              >
                <CheckCircle2 size={15} />
                <span>Approve &amp; Resolve</span>
              </button>
            </div>
          </div>
        )}
      </div>
    </dialog>
  );
}
