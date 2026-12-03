import { useEffect, useState, type FormEvent } from "react";
import {
  AlertTriangle,
  ArrowRightLeft,
  Calendar,
  CheckCircle2,
  MapPin,
  ShieldAlert,
  ShieldCheck,
  Upload,
  X,
} from "lucide-react";
import { fetchLakeDetail, submitOfficerInspection, updateComplaintStatus } from "../api";
import type { CitizenComplaint, LakeDetail, UserAccount } from "../types";
import { AiVerificationCard } from "./AiVerificationCard";
import { BeforeAfterViewer } from "./BeforeAfterViewer";
import { LakeTrendChart } from "./LakeTrendChart";

interface LakeDetailDrawerProps {
  user: UserAccount;
  lake: LakeDetail | null;
  loading: boolean;
  isDark: boolean;
  onClose: () => void;
  onUpdated: (updatedLake: LakeDetail) => void;
  onOpenWorkProofModal: (complaint: CitizenComplaint) => void;
  onOpenVerifyModal: (complaint: CitizenComplaint) => void;
}

export function LakeDetailDrawer({
  user,
  lake,
  loading,
  isDark,
  onClose,
  onUpdated,
  onOpenWorkProofModal,
  onOpenVerifyModal,
}: LakeDetailDrawerProps) {
  const [outcome, setOutcome] = useState<"Confirmed" | "False Alarm">("Confirmed");
  const [officerName, setOfficerName] = useState(user.name);
  const [inspectNote, setInspectNote] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [updatingId, setUpdatingId] = useState<number | null>(null);
  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  useEffect(() => {
    if (lake) {
      setOutcome(lake.verification_status === "False Alarm" ? "False Alarm" : "Confirmed");
      setOfficerName(user.name);
      setInspectNote("");
      setFeedback(null);
    }
  }, [lake?.lake_id, user.name]);

  if (!lake && !loading) return null;

  const obs2020 = lake?.observations.find((o) => o.year === 2020) ?? lake?.observations[0];
  const obs2026 = lake?.observations.find((o) => o.year === 2026) ?? lake?.observations.at(-1);

  const canInspectLake = user.role === "Officer" || user.role === "Supervisor";

  async function handleAcknowledge(complaintId: number, nextStatus: "Open" | "Assigned") {
    if (!lake) return;
    setUpdatingId(complaintId);
    setFeedback(null);
    try {
      await updateComplaintStatus(complaintId, nextStatus);
      const refreshed = await fetchLakeDetail(lake.lake_id);
      onUpdated(refreshed);
    } catch (err) {
      setFeedback({
        type: "err",
        text: err instanceof Error ? err.message : "Failed to update complaint status.",
      });
    } finally {
      setUpdatingId(null);
    }
  }

  async function handleInspectSubmit(e: FormEvent) {
    e.preventDefault();
    if (!lake) return;
    setSubmitting(true);
    setFeedback(null);
    try {
      const updated = await submitOfficerInspection(lake.lake_id, {
        outcome,
        officer_name: officerName.trim() || user.name,
        note: inspectNote.trim(),
      });
      setInspectNote("");
      setFeedback({
        type: "ok",
        text: `Saved field inspection as "${outcome}". Registry & Threat Score updated.`,
      });
      onUpdated(updated);
    } catch (err) {
      setFeedback({
        type: "err",
        text: err instanceof Error ? err.message : "Failed to save officer inspection.",
      });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <aside
      className="detail-drawer"
      role="region"
      aria-labelledby="drawer-lake-title"
    >
      <div className="drawer-header">
        <div>
          <div className="drawer-eyebrow">
            <span>{lake?.lake_id ?? "Loading..."}</span>
            {lake && <span>· {lake.zone} Zone</span>}
            {lake && (
              <span
                className={`verify-badge verify-${lake.verification_status
                  .toLowerCase()
                  .replace(" ", "-")}`}
              >
                {lake.verification_status}
              </span>
            )}
          </div>
          <h2 id="drawer-lake-title">{lake ? lake.name : "Loading waterbody..."}</h2>
        </div>

        <div className="drawer-header-right">
          {lake && (
            <div
              className={`score-badge-lg ${
                lake.verification_status === "False Alarm"
                  ? "tier-slate"
                  : lake.threat_score >= 24
                    ? "tier-red"
                    : lake.threat_score >= 14
                      ? "tier-amber"
                      : "tier-emerald"
              }`}
            >
              <span className="score-num">{lake.threat_score.toFixed(1)}</span>
              <span className="score-cap">THREAT</span>
            </div>
          )}
          <button
            type="button"
            className="icon-close-btn"
            onClick={onClose}
            aria-label="Close lake details"
          >
            <X size={18} />
          </button>
        </div>
      </div>

      {loading && !lake ? (
        <div className="drawer-loading">Loading satellite &amp; registry telemetry...</div>
      ) : lake ? (
        <div className="drawer-body">
          <div className="drawer-flags">
            {lake.flag_labels.length === 0 ? (
              <span className="tag tag-emerald">
                <CheckCircle2 size={13} /> Healthy Baseline (No Anomalies Flagged)
              </span>
            ) : (
              lake.flag_labels.map((label) => (
                <span
                  key={label}
                  className={`tag ${
                    label.includes("Shrinking") || label.includes("Suspected")
                      ? "tag-red"
                      : "tag-amber"
                  }`}
                >
                  <AlertTriangle size={12} /> {label}
                </span>
              ))
            )}
          </div>

          {lake.flags.shore_disturbance && (
            <div className="caveat-banner">
              <ShieldAlert size={16} />
              <div>
                <strong>
                  Suspected Encroachment / Bare-Ground Disturbance (Requires Verification)
                </strong>
                <p>
                  100 m shore-buffer NDBI rose by +{lake.ndbi_delta.toFixed(3)} since 2020.
                  Because SWIR/NIR NDBI also responds to bare dry soil or desilting mounds, field
                  verification is required before enforcement.
                </p>
              </div>
            </div>
          )}

          {lake.verification_status === "False Alarm" && (
            <div className="false-alarm-banner">
              <CheckCircle2 size={15} />
              <span>
                Marked <strong>False Alarm</strong> — Threat Score dampened by 50%.
              </span>
            </div>
          )}

          <div className="drawer-card">
            <div className="card-header-row">
              <div>
                <h3>Register vs. Satellite Comparison</h3>
                <p className="card-sub">{lake.register_source}</p>
              </div>
              <span className="survey-pill">
                <Calendar size={12} /> Last Survey: {lake.last_survey_date}
              </span>
            </div>

            <div className="stat-grid-3">
              <div className="mini-stat">
                <span className="mini-stat-label">Official Register</span>
                <strong className="mini-stat-val">{lake.register_area_ha.toFixed(1)} ha</strong>
              </div>
              <div className="mini-stat">
                <span className="mini-stat-label">
                  {obs2026?.year ?? 2026} Open Water
                </span>
                <strong
                  className={`mini-stat-val ${
                    lake.current_water_ha === 0 ? "text-red" : "text-sky"
                  }`}
                >
                  {lake.current_water_ha.toFixed(1)} ha
                </strong>
              </div>
              <div className="mini-stat">
                <span className="mini-stat-label">Register Mismatch</span>
                <strong
                  className={`mini-stat-val ${
                    lake.flags.register_mismatch ? "text-red" : "text-emerald"
                  }`}
                >
                  -{lake.register_mismatch_pct.toFixed(1)}%
                </strong>
              </div>
            </div>
          </div>

          {obs2020 && obs2026 && (
            <BeforeAfterViewer
              beforeUrl={lake.before_img_url}
              afterUrl={lake.after_img_url}
              spectralUrl={lake.spectral_img_url}
              imagerySource={lake.imagery_source}
              lakeName={lake.name}
              water2020={obs2020.mndwi_water_ha}
              water2026={obs2026.mndwi_water_ha}
              ndbiDelta={lake.ndbi_delta}
              recentYear={obs2026.year}
            />
          )}

          <LakeTrendChart observations={lake.observations} isDark={isDark} />

          {/* Citizen Complaints Timeline */}
          <div className="drawer-card">
            <div className="card-header-row">
              <div>
                <h3>Citizen Reports &amp; SLA Routing ({lake.complaints.length})</h3>
                <p className="card-sub">
                  Geotagged EXIF evidence (≤ 500 m) · Auto-escalates at 7 days
                </p>
              </div>
            </div>

            {lake.complaints.length === 0 ? (
              <p className="empty-note">No citizen complaints linked to this waterbody yet.</p>
            ) : (
              <ul className="complaint-list">
                {lake.complaints.map((c) => {
                  const canOfficerAct =
                    user.role === "Officer" &&
                    (c.primary_department === user.department ||
                      c.forwarded_department === user.department) &&
                    c.status !== "Resolved" &&
                    c.status !== "Pending Verification";

                  const canAck =
                    (user.role === "Supervisor" ||
                      (user.role === "Officer" &&
                        (c.primary_department === user.department ||
                          c.forwarded_department === user.department))) &&
                    (c.status === "Open" || c.status === "Escalated");

                  const canVerify =
                    c.status === "Pending Verification" &&
                    (user.role === "Supervisor" ||
                      (user.role === "Citizen" && c.reporter_user_id === user.id));

                  return (
                    <li key={c.id} className="complaint-item">
                      <div className="complaint-top">
                        <div className="complaint-tags-row">
                          <span className="cat-pill">{c.category}</span>
                          <span className="dept-tag">{c.primary_department}</span>
                          {c.forwarded_department && (
                            <span className="tag tag-amber">
                              <ArrowRightLeft size={10} /> {c.forwarded_department}
                            </span>
                          )}
                        </div>
                        <span
                          className={`tag ${
                            c.status === "Resolved"
                              ? "tag-emerald"
                              : c.status === "Pending Verification"
                                ? "tag-sky"
                                : c.status === "Escalated"
                                  ? "tag-red"
                                  : c.status === "Assigned"
                                    ? "tag-amber"
                                    : "tag-slate"
                          }`}
                        >
                          {c.status}
                        </span>
                      </div>

                      <div className="coord-chip">
                        <MapPin size={11} />
                        EXIF GPS · {c.distance_m === 0 ? "Inside OSM polygon" : `${c.distance_m} m`}{" "}
                        · Age: {c.age_days.toFixed(1)}d
                        {(c.escalated_to_supervisor || c.escalated_to_ngo) && (
                          <strong className="text-red"> · Escalated (Supervisor + NGO)</strong>
                        )}
                      </div>

                      <p className="complaint-note">{c.note}</p>

                      {(c.photo_url || c.proof_photo_url) && (
                        <div className="drawer-evidence-pair">
                          {c.photo_url && (
                            <figure className="mini-ev">
                              <img src={c.photo_url} alt={`Citizen evidence #${c.id}`} />
                              <figcaption>Citizen Photo</figcaption>
                            </figure>
                          )}
                          {c.proof_photo_url && (
                            <figure className="mini-ev">
                              <img src={c.proof_photo_url} alt={`Officer proof #${c.id}`} />
                              <figcaption>
                                Officer Proof ({c.proof_distance_m ?? 0} m)
                              </figcaption>
                            </figure>
                          )}
                        </div>
                      )}

                      <div className="row-actions">
                        {canAck && (
                          <button
                            type="button"
                            className="btn-xs btn-xs-outline"
                            disabled={updatingId === c.id}
                            onClick={() => handleAcknowledge(c.id, "Assigned")}
                          >
                            Acknowledge
                          </button>
                        )}
                        {canOfficerAct && (
                          <button
                            type="button"
                            className="btn-xs btn-xs-primary"
                            onClick={() => onOpenWorkProofModal(c)}
                          >
                            <Upload size={12} />
                            <span>Upload Work Proof</span>
                          </button>
                        )}
                        {canVerify && (
                          <button
                            type="button"
                            className="btn-xs btn-xs-emerald"
                            onClick={() => onOpenVerifyModal(c)}
                          >
                            <ShieldCheck size={12} />
                            <span>Review &amp; Verify Work</span>
                          </button>
                        )}
                      </div>

                      <div className="complaint-date">
                        Ticket #{c.id} · By {c.reporter_name} ·{" "}
                        {new Date(c.created_at).toLocaleString()}
                      </div>

                      {c.ai_verdict && (
                        <AiVerificationCard
                          verdict={c.ai_verdict}
                          confidence={c.ai_confidence}
                          summary={c.ai_summary}
                          provider={c.ai_provider}
                          checks={c.ai_checks}
                        />
                      )}
                    </li>
                  );
                })}
              </ul>
            )}
          </div>

          {/* Officer / Supervisor Lake-Level Inspection Form */}
          {canInspectLake && (
            <div className="drawer-card">
              <div className="card-header-row">
                <div>
                  <h3>Officer / Supervisor Satellite Verification</h3>
                  <p className="card-sub">
                    Confirm satellite flags or mark False Alarm (dampens Threat Score by 50%)
                  </p>
                </div>
              </div>

              <form onSubmit={handleInspectSubmit} className="inspect-form">
                <div className="outcome-radios" role="radiogroup" aria-label="Inspection outcome">
                  <label className={`radio-pill ${outcome === "Confirmed" ? "is-checked-red" : ""}`}>
                    <input
                      type="radio"
                      name="outcome"
                      value="Confirmed"
                      checked={outcome === "Confirmed"}
                      onChange={() => setOutcome("Confirmed")}
                    />
                    <span>Confirmed Issue</span>
                  </label>
                  <label
                    className={`radio-pill ${outcome === "False Alarm" ? "is-checked-slate" : ""}`}
                  >
                    <input
                      type="radio"
                      name="outcome"
                      value="False Alarm"
                      checked={outcome === "False Alarm"}
                      onChange={() => setOutcome("False Alarm")}
                    />
                    <span>False Alarm (Dampen 50%)</span>
                  </label>
                </div>

                <label className="field-label">
                  Inspecting Officer
                  <input
                    type="text"
                    required
                    value={officerName}
                    onChange={(e) => setOfficerName(e.target.value)}
                    placeholder="Officer name"
                  />
                </label>

                <label className="field-label">
                  Field Observation Note
                  <textarea
                    rows={2}
                    value={inspectNote}
                    onChange={(e) => setInspectNote(e.target.value)}
                    placeholder="e.g., Confirmed bund encroachment on SW edge; or False Alarm — routine BBMP desilting silt mound."
                  />
                </label>

                {feedback && (
                  <div className={`feedback-msg ${feedback.type === "ok" ? "is-ok" : "is-err"}`}>
                    {feedback.text}
                  </div>
                )}

                <button type="submit" className="btn btn-primary full-width" disabled={submitting}>
                  {submitting ? "Saving Verification..." : "Submit Field Verification"}
                </button>
              </form>

              {lake.inspections.length > 0 && (
                <div className="history-block">
                  <h4>Inspection History</h4>
                  <ul className="history-list">
                    {lake.inspections.map((insp) => (
                      <li key={insp.id} className="history-item-card">
                        <div>
                          <strong>{insp.outcome}</strong> by {insp.officer_name} ·{" "}
                          <span>{new Date(insp.inspected_at).toLocaleDateString()}</span>
                        </div>
                        <p>{insp.note}</p>
                        {insp.ai_verdict && (
                          <AiVerificationCard
                            title="AI Satellite Consistency"
                            verdict={insp.ai_verdict}
                            confidence={insp.ai_confidence}
                            summary={insp.ai_summary}
                            provider={insp.ai_provider}
                          />
                        )}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>
      ) : null}
    </aside>
  );
}
