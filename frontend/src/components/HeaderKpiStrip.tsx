import {
  AlertTriangle,
  Building2,
  ClipboardCheck,
  Download,
  Droplets,
  Leaf,
  LogOut,
  Megaphone,
  Monitor,
  Moon,
  ShieldAlert,
  Sun,
  Waves,
} from "lucide-react";
import type { DashboardSummary, ThemePreference, UserAccount } from "../types";

export type QueueFilter =
  | "all"
  | "shrinking"
  | "weed_choked"
  | "shore_disturbance"
  | "register_mismatch"
  | "awaiting_inspection";

interface HeaderKpiStripProps {
  user: UserAccount;
  summary: DashboardSummary | null;
  activeFilter: QueueFilter;
  themePref: ThemePreference;
  onChangeTheme: (next: ThemePreference) => void;
  onSelectFilter: (filter: QueueFilter) => void;
  onOpenReportModal: () => void;
  onSignOut: () => void;
}

export function HeaderKpiStrip({
  user,
  summary,
  activeFilter,
  themePref,
  onChangeTheme,
  onSelectFilter,
  onOpenReportModal,
  onSignOut,
}: HeaderKpiStripProps) {
  const toggleFilter = (target: QueueFilter) => {
    onSelectFilter(activeFilter === target ? "all" : target);
  };

  return (
    <header className="top-shell">
      <div className="top-bar">
        <div className="brand-block">
          <div className="brand-icon" aria-hidden="true">
            <Waves size={22} />
          </div>
          <div>
            <h1 className="brand-title">
              JalDrishti — Digital Waterbody Registry &amp; Triage (Bengaluru Pilot)
            </h1>
            <p className="brand-subtitle">
              Real OSM Shorelines · Google Earth Engine (jaldrishti-gee) · BBMP/KSRSAC Baseline
            </p>
          </div>
        </div>

        <div className="header-actions">
          <div className="user-chip" title={user.email}>
            <span className={`role-pill role-${user.role.toLowerCase()}`}>
              {user.role}
              {user.department ? ` · ${user.department}` : ""}
            </span>
            <span className="user-chip-name">{user.name}</span>
          </div>

          <div className="segmented-control" role="group" aria-label="Theme switcher">
            <button
              type="button"
              className={themePref === "system" ? "is-active" : ""}
              onClick={() => onChangeTheme("system")}
              title="System display theme"
            >
              <Monitor size={13} />
              <span>System</span>
            </button>
            <button
              type="button"
              className={themePref === "light" ? "is-active" : ""}
              onClick={() => onChangeTheme("light")}
              title="Light theme"
            >
              <Sun size={13} />
              <span>Light</span>
            </button>
            <button
              type="button"
              className={themePref === "dark" ? "is-active" : ""}
              onClick={() => onChangeTheme("dark")}
              title="Dark theme"
            >
              <Moon size={13} />
              <span>Dark</span>
            </button>
          </div>

          {user.role === "Citizen" && (
            <button
              type="button"
              className="btn btn-primary"
              onClick={onOpenReportModal}
            >
              <Megaphone size={16} />
              <span>Report Citizen Issue</span>
            </button>
          )}

          <a
            className="btn btn-secondary"
            href="/api/priority-queue/csv"
            download="jaldrishti_priority_queue.csv"
          >
            <Download size={16} />
            <span>Export CSV</span>
          </a>

          <button
            type="button"
            className="btn btn-secondary"
            onClick={onSignOut}
          >
            <LogOut size={15} />
            <span>Switch Role</span>
          </button>
        </div>
      </div>

      <div className="kpi-grid" role="region" aria-label="City waterbody summary metrics">
        <button
          type="button"
          className={`kpi-card ${activeFilter === "all" ? "is-selected" : ""}`}
          onClick={() => onSelectFilter("all")}
        >
          <div className="kpi-label">
            <Droplets size={15} className="icon-slate" />
            <span>Total Lakes</span>
          </div>
          <div className="kpi-value">{summary ? summary.total_lakes : "—"}</div>
          <div className="kpi-meta">Real OSM + BBMP Registry</div>
        </button>

        <div className="kpi-card kpi-emerald">
          <div className="kpi-label">
            <Waves size={15} className="icon-emerald" />
            <span>Holding Water</span>
          </div>
          <div className="kpi-value">
            {summary ? `${summary.holding_water} / ${summary.total_lakes}` : "—"}
          </div>
          <div className="kpi-meta">Sentinel-2 MNDWI &gt; 0 ha</div>
        </div>

        <button
          type="button"
          className={`kpi-card kpi-red ${activeFilter === "shrinking" ? "is-selected" : ""}`}
          onClick={() => toggleFilter("shrinking")}
        >
          <div className="kpi-label">
            <AlertTriangle size={15} className="icon-red" />
            <span>Flagged Shrinking</span>
          </div>
          <div className="kpi-value">{summary ? summary.flagged_shrinking : "—"}</div>
          <div className="kpi-meta">&gt;15% loss vs 2020 Jan–Feb</div>
        </button>

        <button
          type="button"
          className={`kpi-card kpi-amber ${activeFilter === "weed_choked" ? "is-selected" : ""}`}
          onClick={() => toggleFilter("weed_choked")}
        >
          <div className="kpi-label">
            <Leaf size={15} className="icon-amber" />
            <span>Weed-Choked</span>
          </div>
          <div className="kpi-value">{summary ? summary.flagged_weeds : "—"}</div>
          <div className="kpi-meta">In-lake NDVI ≥ 30%</div>
        </button>

        <button
          type="button"
          className={`kpi-card kpi-red ${activeFilter === "shore_disturbance" ? "is-selected" : ""}`}
          onClick={() => toggleFilter("shore_disturbance")}
        >
          <div className="kpi-label">
            <Building2 size={15} className="icon-red" />
            <span>Suspected Shore Disturbance</span>
          </div>
          <div className="kpi-value">
            {summary ? summary.flagged_shore_disturbance : "—"}
          </div>
          <div className="kpi-meta">100 m NDBI Δ ≥ +0.05 (Verify)</div>
        </button>

        <button
          type="button"
          className={`kpi-card kpi-indigo ${activeFilter === "awaiting_inspection" ? "is-selected" : ""}`}
          onClick={() => toggleFilter("awaiting_inspection")}
        >
          <div className="kpi-label">
            <ClipboardCheck size={15} className="icon-indigo" />
            <span>Awaiting Inspection</span>
          </div>
          <div className="kpi-value">{summary ? summary.awaiting_inspection : "—"}</div>
          <div className="kpi-meta">Unverified flagged basins</div>
        </button>
      </div>

      <div className="impact-strip">
        <div className="impact-item">
          <Waves size={15} className="icon-emerald" />
          <span>
            <strong>{summary ? summary.total_open_water_ha.toLocaleString() : "—"} ha</strong> open
            water monitored{" "}
            <span className="muted-inline">
              (vs {summary ? summary.total_register_area_ha.toLocaleString() : "—"} ha on paper)
            </span>
          </span>
        </div>
        <div className="impact-item">
          <Droplets size={15} className="icon-sky" />
          <span>
            <strong>
              {summary ? summary.stormwater_retention_ml.toLocaleString() : "—"} Million Liters
            </strong>{" "}
            est. stormwater retention <span className="muted-inline">(at 1.5 m avg depth)</span>
          </span>
        </div>
        <div className="impact-item">
          <ShieldAlert size={15} className="icon-amber" />
          <span>
            <strong>~{summary ? Math.round(summary.survey_workload_reduction_pct) : 80}%</strong>{" "}
            survey workload reduction{" "}
            <span className="muted-inline">
              by triaging top {summary ? summary.critical_priority_count : "—"} critical lakes first
            </span>
          </span>
        </div>
      </div>
    </header>
  );
}
