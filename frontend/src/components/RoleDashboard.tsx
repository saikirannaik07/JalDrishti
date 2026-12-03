import { useState } from "react";
import {
  AlertTriangle,
  ArrowRightLeft,
  CheckCircle2,
  Clock,
  Cpu,
  Download,
  History,
  Megaphone,
  ShieldCheck,
  Upload,
} from "lucide-react";
import { evaluateSlaEscalation, updateComplaintStatus } from "../api";
import type { CitizenComplaint, RoleDashboardResponse, UserAccount } from "../types";
import { AiVerificationCard } from "./AiVerificationCard";

interface RoleDashboardProps {
  user: UserAccount;
  dashboard: RoleDashboardResponse | null;
  onSelectLake: (lakeId: string) => void;
  onOpenReportModal: () => void;
  onOpenWorkProofModal: (complaint: CitizenComplaint) => void;
  onOpenVerifyModal: (complaint: CitizenComplaint) => void;
  onRefreshAll: () => Promise<void>;
}

function StatusBadge({ status }: { status: CitizenComplaint["status"] }) {
  const cls =
    status === "Resolved"
      ? "tag-emerald"
      : status === "Pending Verification"
        ? "tag-sky"
        : status === "Escalated"
          ? "tag-red"
          : status === "Assigned"
            ? "tag-amber"
            : "tag-slate";
  return <span className={`tag ${cls}`}>{status}</span>;
}

export function RoleDashboard({
  user,
  dashboard,
  onSelectLake,
  onOpenReportModal,
  onOpenWorkProofModal,
  onOpenVerifyModal,
  onRefreshAll,
}: RoleDashboardProps) {
  const [expandedAuditId, setExpandedAuditId] = useState<number | null>(null);
  const [slaMessage, setSlaMessage] = useState<string | null>(null);
  const [simulating, setSimulating] = useState(false);
  const [ackingId, setAckingId] = useState<number | null>(null);

  if (!dashboard) return null;
  const { stats, complaints, sla_days } = dashboard;

  async function handleSimulateSla() {
    setSimulating(true);
    setSlaMessage(null);
    try {
      const res = await evaluateSlaEscalation({ simulate: true });
      await onRefreshAll();
      if (res.escalated_ids.length > 0) {
        setSlaMessage(
          `SLA check escalated Ticket #${res.escalated_ids.join(", #")} (> ${res.sla_days} days) to Supervisor, NGO, and Backup Department.`
        );
      } else {
        setSlaMessage("No remaining Open tickets eligible to simulate +7 days SLA escalation.");
      }
    } catch (err) {
      setSlaMessage(err instanceof Error ? err.message : "Failed to run SLA simulation.");
    } finally {
      setSimulating(false);
    }
  }

  async function handleAcknowledge(complaintId: number) {
    setAckingId(complaintId);
    try {
      await updateComplaintStatus(complaintId, "Assigned");
      await onRefreshAll();
    } finally {
      setAckingId(null);
    }
  }

  return (
    <section className="panel role-dashboard" aria-label={`${user.role} operational dashboard`}>
      <div className="panel-header">
        <div>
          <h2>
            {user.role === "Citizen" && "Citizen Dashboard"}
            {user.role === "Officer" && `Officer Queue — ${user.department}`}
            {user.role === "Supervisor" && "Supervisor Command — SLA & Dept Routing"}
            {user.role === "NGO" && "NGO Oversight — SLA Watch"}
          </h2>
          <p className="panel-sub">
            {user.name} · <strong>{sla_days}-day SLA</strong>
          </p>
        </div>

        <div className="role-header-actions">
          {user.role === "Citizen" && (
            <button type="button" className="btn btn-primary" onClick={onOpenReportModal}>
              <Megaphone size={15} />
              <span>Report New Lake Issue</span>
            </button>
          )}
          {user.role === "Supervisor" && (
            <button
              type="button"
              className="btn btn-primary"
              disabled={simulating}
              onClick={handleSimulateSla}
            >
              <Clock size={15} />
              <span>{simulating ? "Running SLA Check..." : "Simulate +7 Days SLA Check"}</span>
            </button>
          )}
          {user.role === "NGO" && (
            <a
              className="btn btn-secondary"
              href="/api/priority-queue/csv"
              download="hydrowatch_priority_queue.csv"
            >
              <Download size={15} />
              <span>Export Inspect-First CSV</span>
            </a>
          )}
        </div>
      </div>

      {/* Role Summary Cards */}
      <div className="role-stats-row">
        {user.role === "Citizen" && (
          <>
            <div className="role-stat">
              <span>My Total Reports</span>
              <strong>{stats.my_total_reports ?? 0}</strong>
            </div>
            <div className="role-stat">
              <span>Pending Officer Action</span>
              <strong>{stats.pending_officer_action ?? 0}</strong>
            </div>
            <div className="role-stat stat-sky">
              <span>Pending My Verification</span>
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
          </>
        )}

        {user.role === "Officer" && (
          <>
            <div className="role-stat">
              <span>My Dept Pending</span>
              <strong>{stats.my_dept_pending ?? 0}</strong>
            </div>
            <div className="role-stat stat-amber">
              <span>Cross-Dept Forwarded to Us</span>
              <strong>{stats.cross_dept_forwarded ?? 0}</strong>
            </div>
            <div className="role-stat stat-sky">
              <span>Pending Verification</span>
              <strong>{stats.pending_verification ?? 0}</strong>
            </div>
            <div className="role-stat stat-emerald">
              <span>Resolved</span>
              <strong>{stats.resolved_count ?? 0}</strong>
            </div>
          </>
        )}

        {user.role === "Supervisor" && (
          <>
            <div className="role-stat">
              <span>Total Pending Citywide</span>
              <strong>{stats.total_pending_citywide ?? 0}</strong>
            </div>
            <div className="role-stat stat-red">
              <span>Escalated (&gt;7 Days)</span>
              <strong>{stats.escalated_count ?? 0}</strong>
            </div>
            <div className="role-stat stat-amber">
              <span>Cross-Dept Forwarded</span>
              <strong>{stats.cross_dept_forwarded ?? 0}</strong>
            </div>
            <div className="role-stat stat-sky">
              <span>Pending Verification</span>
              <strong>{stats.pending_verification ?? 0}</strong>
            </div>
            <div className="role-stat stat-emerald">
              <span>Resolved</span>
              <strong>{stats.resolved_count ?? 0}</strong>
            </div>
          </>
        )}

        {user.role === "NGO" && (
          <>
            <div className="role-stat stat-red">
              <span>Escalated (&gt;7 Days)</span>
              <strong>{stats.escalated_count ?? 0}</strong>
            </div>
            <div className="role-stat stat-amber">
              <span>Cross-Dept Delays</span>
              <strong>{stats.cross_dept_delays ?? 0}</strong>
            </div>
            <div className="role-stat stat-red">
              <span>High-Threat Unverified Lakes</span>
              <strong>{stats.high_threat_unverified_lakes ?? 0}</strong>
            </div>
            <div className="role-stat stat-emerald">
              <span>Resolved</span>
              <strong>{stats.resolved_count ?? 0}</strong>
            </div>
          </>
        )}
      </div>

      {/* Supervisor Per-Department Pending Breakdown */}
      {user.role === "Supervisor" && stats.department_breakdown && (
        <div className="dept-breakdown-bar">
          <span className="dept-label">Department Active Queues:</span>
          {Object.entries(stats.department_breakdown as Record<string, number>).map(
            ([deptName, cnt]) => (
              <span key={deptName} className="dept-chip">
                {deptName}: <strong>{cnt}</strong>
              </span>
            )
          )}
        </div>
      )}

      {slaMessage && (
        <div className="sla-toast" role="status">
          <AlertTriangle size={15} />
          <span>{slaMessage}</span>
        </div>
      )}

      {/* Role Complaints Table */}
      <div className="role-table-wrap">
        <table className="priority-table role-table">
          <thead>
            <tr>
              <th>Ticket</th>
              <th>Lake &amp; Category</th>
              <th>Department Routing</th>
              <th>Age / SLA</th>
              <th>Status</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {complaints.length === 0 ? (
              <tr>
                <td colSpan={6} className="empty-cell">
                  No tickets in this queue.
                </td>
              </tr>
            ) : (
              complaints.map((c) => {
                const isExpanded = expandedAuditId === c.id;
                const canOfficerAct =
                  user.role === "Officer" &&
                  (c.primary_department === user.department ||
                    c.forwarded_department === user.department) &&
                  c.status !== "Resolved" &&
                  c.status !== "Pending Verification";

                const canVerify =
                  c.status === "Pending Verification" &&
                  (user.role === "Supervisor" ||
                    (user.role === "Citizen" && c.reporter_user_id === user.id));

                return (
                  <tr key={c.id} className="role-row">
                    <td className="rank-cell">#{c.id}</td>
                    <td>
                      <button
                        type="button"
                        className="lake-link-btn"
                        onClick={() => onSelectLake(c.lake_id)}
                      >
                        {c.lake_name} ({c.lake_id})
                      </button>
                      <div className="lake-meta-cell">
                        <strong>{c.category}</strong> · {c.note.slice(0, 65)}
                        {c.note.length > 65 ? "…" : ""}
                      </div>
                      {isExpanded && c.audit_logs.length > 0 && (
                        <ul className="audit-inline-list">
                          {c.audit_logs.map((log) => (
                            <li key={log.id}>
                              <strong>[{log.action}]</strong> {log.actor_name}: {log.detail}
                            </li>
                          ))}
                        </ul>
                      )}
                    </td>
                    <td>
                      <div className="dept-route-cell">
                        <span className="dept-tag">{c.primary_department}</span>
                        {c.forwarded_department && (
                          <span className="tag tag-amber">
                            <ArrowRightLeft size={11} /> Forwarded → {c.forwarded_department}
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="num-cell">
                      <div>{c.age_days.toFixed(1)}d</div>
                      {(c.escalated_to_supervisor || c.escalated_to_ngo) && (
                        <span className="tag tag-red">Supervisor + NGO</span>
                      )}
                    </td>
                    <td>
                      <StatusBadge status={c.status} />
                      {c.auto_verified && c.status === "Pending Verification" && (
                        <div className="muted-sub">GPS Verified ({c.proof_distance_m} m)</div>
                      )}
                      {c.ai_verdict && (
                        <div className="ai-mini-chip" title={c.ai_summary ?? ""}>
                          <Cpu size={10} />
                          <span>
                            AI: {c.ai_verdict} ({c.ai_confidence ?? 0}%)
                          </span>
                        </div>
                      )}
                    </td>
                    <td>
                      <div className="row-actions">
                        {canOfficerAct && (c.status === "Open" || c.status === "Escalated") && (
                          <button
                            type="button"
                            className="btn-xs btn-xs-outline"
                            disabled={ackingId === c.id}
                            onClick={() => handleAcknowledge(c.id)}
                          >
                            {ackingId === c.id ? "..." : "Acknowledge"}
                          </button>
                        )}
                        {canOfficerAct && (
                          <button
                            type="button"
                            className="btn-xs btn-xs-primary"
                            onClick={() => onOpenWorkProofModal(c)}
                          >
                            <Upload size={12} />
                            <span>Work Proof</span>
                          </button>
                        )}
                        {canVerify && (
                          <button
                            type="button"
                            className="btn-xs btn-xs-emerald"
                            onClick={() => onOpenVerifyModal(c)}
                          >
                            <ShieldCheck size={12} />
                            <span>Review &amp; Verify</span>
                          </button>
                        )}
                        {c.status === "Resolved" && (
                          <span className="verified-by-chip">
                            <CheckCircle2 size={12} /> {c.verified_by_role ?? "Verified"}
                          </span>
                        )}
                        <button
                          type="button"
                          className="btn-xs btn-xs-ghost"
                          onClick={() => setExpandedAuditId(isExpanded ? null : c.id)}
                        >
                          <History size={12} />
                          <span>{isExpanded ? "Hide Log" : "Audit"}</span>
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      {user.role === "Supervisor" &&
        dashboard.recent_inspections &&
        dashboard.recent_inspections.length > 0 && (
          <div className="supervisor-inspections-strip">
            <div className="sup-insp-header">
              <Cpu size={14} className="icon-sky" />
              <strong>Recent Lake Inspections &amp; AI Satellite Consistency</strong>
            </div>
            <div className="sup-insp-grid">
              {dashboard.recent_inspections.slice(0, 4).map((insp) => (
                <div key={insp.id} className="sup-insp-card">
                  <div className="sup-insp-top">
                    <button
                      type="button"
                      className="lake-link-btn"
                      onClick={() => onSelectLake(insp.lake_id)}
                    >
                      {insp.lake_name ?? insp.lake_id} ({insp.lake_id})
                    </button>
                    <span
                      className={`tag ${
                        insp.outcome === "Confirmed" ? "tag-red" : "tag-slate"
                      }`}
                    >
                      {insp.outcome}
                    </span>
                  </div>
                  <div className="muted-sub">
                    By {insp.officer_name} · {new Date(insp.inspected_at).toLocaleDateString()}
                  </div>
                  <p className="sup-insp-note">{insp.note}</p>
                  <AiVerificationCard
                    title="AI Satellite Check"
                    verdict={insp.ai_verdict}
                    confidence={insp.ai_confidence}
                    summary={insp.ai_summary}
                    provider={insp.ai_provider}
                  />
                </div>
              ))}
            </div>
          </div>
        )}
    </section>
  );
}
