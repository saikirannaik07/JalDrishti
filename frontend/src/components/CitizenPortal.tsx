import { useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  ArrowRightLeft,
  CheckCircle2,
  MapPin,
  Megaphone,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { verifyWorkDecision } from "../api";
import type { CitizenComplaint, RoleDashboardResponse, UserAccount } from "../types";

interface CitizenPortalProps {
  user: UserAccount;
  dashboard: RoleDashboardResponse | null;
  onOpenReportModal: () => void;
  onRefresh: () => Promise<void>;
}

function getStepIndex(status: CitizenComplaint["status"]): number {
  if (status === "Resolved") return 3;
  if (status === "Assigned" || status === "Escalated" || status === "Pending Verification") {
    return 2;
  }
  return 1;
}

const PROGRESS_STEPS = [
  "Reported",
  "Dept Assigned",
  "Resolved",
];

export function CitizenPortal({
  user,
  dashboard,
  onOpenReportModal,
  onRefresh,
}: CitizenPortalProps) {
  const [rejectingId, setRejectingId] = useState<number | null>(null);
  const [rejectReasons, setRejectReasons] = useState<Record<number, string>>({});
  const [busyId, setBusyId] = useState<number | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const stats = dashboard?.stats ?? {};
  const complaints = dashboard?.complaints ?? [];

  async function handleVerify(complaintId: number, decision: "Approve" | "Reject") {
    const reason = (rejectReasons[complaintId] ?? "").trim();
    if (decision === "Reject" && !reason) {
      setRejectingId(complaintId);
      setErrorMsg(`Please provide a clear rejection reason for Ticket #${complaintId}.`);
      return;
    }

    setBusyId(complaintId);
    setErrorMsg(null);
    try {
      await verifyWorkDecision(complaintId, { decision, reason });
      setRejectingId(null);
      await onRefresh();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to submit verification.");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <main className="citizen-portal" aria-label="Citizen Waterbody Reporting Portal">
      <section className="panel citizen-hero">
        <div className="panel-header">
          <div>
            <h2>Citizen Portal · {user.name}</h2>
            <p className="panel-sub">
              EXIF-geotagged lake reports (&le; 500 m) &amp; completion verification
            </p>
          </div>
          <button
            type="button"
            className="btn btn-primary"
            onClick={onOpenReportModal}
          >
            <Megaphone size={16} />
            <span>Report Lake Issue</span>
          </button>
        </div>

        <div className="role-stats-row">
          <div className="role-stat">
            <span>My Total Reports</span>
            <strong>{stats.my_total_reports ?? 0}</strong>
          </div>
          <div className="role-stat">
            <span>Pending Officer Action</span>
            <strong>{stats.pending_officer_action ?? 0}</strong>
          </div>
          <div className="role-stat stat-sky">
            <span>Awaiting My Verification</span>
            <strong>{stats.pending_my_verification ?? 0}</strong>
          </div>
          <div className="role-stat stat-red">
            <span>Escalated (&gt;7 Days)</span>
            <strong>{stats.escalated_count ?? 0}</strong>
          </div>
          <div className="role-stat stat-emerald">
            <span>Resolved</span>
            <strong>{stats.resolved_count ?? 0}</strong>
          </div>
        </div>
      </section>

      {errorMsg && (
        <div className="feedback-msg is-err" role="alert">
          <AlertCircle size={16} />
          <span>{errorMsg}</span>
        </div>
      )}

      <section className="panel" aria-label="My Submitted Complaints">
        <div className="panel-header">
          <div>
            <h2>My Submitted Complaints ({complaints.length})</h2>
            <p className="panel-sub">
              3-stage tracking · 7-day SLA escalation
            </p>
          </div>
        </div>

        <div className="citizen-complaints-list">
          {complaints.length === 0 ? (
            <div className="empty-cell">
              You have not filed any complaints yet. Click &ldquo;Report Lake Issue&rdquo; to
              upload a geotagged photo.
            </div>
          ) : (
            complaints.map((c) => {
              const stepIdx = getStepIndex(c.status);
              const isPendingVerify = c.status === "Pending Verification";
              return (
                <article key={c.id} className="citizen-ticket-card">
                  <div className="citizen-ticket-top">
                    <div className="citizen-ticket-title-row">
                      <span className="ticket-id-badge">Ticket #{c.id}</span>
                      <h3>
                        {c.lake_name} ({c.lake_id})
                      </h3>
                      <span className="cat-pill">{c.category}</span>
                      <span className="dept-tag">{c.primary_department}</span>
                      {c.forwarded_department && (
                        <span className="tag tag-amber">
                          <ArrowRightLeft size={11} /> Forwarded → {c.forwarded_department}
                        </span>
                      )}
                      {(c.escalated_to_supervisor || c.escalated_to_ngo) && (
                        <span className="tag tag-red">
                          <AlertTriangle size={11} /> Escalated (&gt;7d SLA)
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

                  {/* 3-step Progress Stepper */}
                  <ol className="stepper" aria-label={`Progress for ticket ${c.id}`}>
                    {PROGRESS_STEPS.map((label, idx) => {
                      const num = idx + 1;
                      const done = stepIdx >= num;
                      return (
                        <li
                          key={label}
                          className={`stepper-item ${done ? "is-done" : ""}`}
                        >
                          <span className="stepper-dot">{done ? "✓" : num}</span>
                          <span className="stepper-label">{label}</span>
                        </li>
                      );
                    })}
                  </ol>

                  <p className="complaint-note">{c.note}</p>

                  <div className="coord-chip">
                    <MapPin size={12} />
                    <span>
                      Matched {c.distance_m} m from shoreline · Age: {c.age_days.toFixed(1)}d ·{" "}
                      {new Date(c.created_at).toLocaleString()}
                    </span>
                  </div>

                  {/* Before/After Evidence Comparison */}
                  {(c.photo_url || c.proof_photo_url) && (
                    <div className="citizen-proof-block">
                      <div className="verify-compare-grid">
                        <div className="verify-pane">
                          <h4>Citizen Evidence</h4>
                          {c.photo_url ? (
                            <img
                              src={c.photo_url}
                              alt={`Citizen evidence for ticket ${c.id}`}
                              className="verify-img"
                            />
                          ) : (
                            <div className="verify-img-placeholder">
                              Seeded EXIF Report (No photo attached)
                            </div>
                          )}
                        </div>

                        <div className="verify-pane">
                          <h4>Officer Completion Proof</h4>
                          {c.proof_photo_url ? (
                            <>
                              <img
                                src={c.proof_photo_url}
                                alt={`Officer completion proof for ticket ${c.id}`}
                                className="verify-img"
                              />
                              <p className="verify-meta-line">
                                {c.proof_submitted_by} · GPS {c.proof_distance_m ?? 0} m from
                                shoreline
                              </p>
                              {c.proof_note && <p className="verify-note">{c.proof_note}</p>}
                            </>
                          ) : (
                            <div className="verify-img-placeholder">
                              Awaiting department remediation proof
                            </div>
                          )}
                        </div>
                      </div>
                    </div>
                  )}

                  {/* Inline Citizen Approve / Reject Actions */}
                  {isPendingVerify && (
                    <div className="citizen-verify-box">
                      <div className="citizen-verify-head">
                        <ShieldCheck size={16} className="icon-sky" />
                        <strong>Action Required: Review Officer Completion Proof</strong>
                      </div>

                      {rejectingId === c.id && (
                        <label className="field-label">
                          Reason for Rejection (Reopens ticket to department)
                          <textarea
                            rows={2}
                            value={rejectReasons[c.id] ?? ""}
                            onChange={(e) =>
                              setRejectReasons((prev) => ({
                                ...prev,
                                [c.id]: e.target.value,
                              }))
                            }
                            placeholder="Explain why the issue is not resolved..."
                          />
                        </label>
                      )}

                      <div className="row-actions">
                        <button
                          type="button"
                          className="btn btn-emerald"
                          disabled={busyId === c.id}
                          onClick={() => handleVerify(c.id, "Approve")}
                        >
                          <CheckCircle2 size={15} />
                          <span>Approve &amp; Resolve</span>
                        </button>
                        <button
                          type="button"
                          className="btn btn-danger"
                          disabled={busyId === c.id}
                          onClick={() => {
                            if (rejectingId !== c.id) {
                              setRejectingId(c.id);
                            } else {
                              handleVerify(c.id, "Reject");
                            }
                          }}
                        >
                          <XCircle size={15} />
                          <span>
                            {rejectingId === c.id
                              ? "Confirm Reject & Reopen"
                              : "Reject & Reopen"}
                          </span>
                        </button>
                      </div>
                    </div>
                  )}
                </article>
              );
            })
          )}
        </div>
      </section>
    </main>
  );
}
