import { useMemo, useState } from "react";
import { Download, Search } from "lucide-react";
import type { LakeSummary } from "../types";
import type { QueueFilter } from "./HeaderKpiStrip";

interface PriorityQueueProps {
  lakes: LakeSummary[];
  activeFilter: QueueFilter;
  selectedLakeId: string | null;
  onChangeFilter: (filter: QueueFilter) => void;
  onSelectLake: (lakeId: string) => void;
}

const FILTER_OPTIONS: { id: QueueFilter; label: string }[] = [
  { id: "all", label: "All" },
  { id: "shrinking", label: "Shrinking" },
  { id: "weed_choked", label: "Weed-Choked" },
  { id: "shore_disturbance", label: "Shore Disturbance" },
  { id: "register_mismatch", label: "Register Mismatch" },
  { id: "awaiting_inspection", label: "Awaiting Inspection" },
];

function getThreatTier(score: number, status: LakeSummary["verification_status"]): string {
  if (status === "False Alarm") return "tier-slate";
  if (score >= 24) return "tier-red";
  if (score >= 14) return "tier-amber";
  return "tier-emerald";
}

export function PriorityQueue({
  lakes,
  activeFilter,
  selectedLakeId,
  onChangeFilter,
  onSelectLake,
}: PriorityQueueProps) {
  const [query, setQuery] = useState("");

  const filteredLakes = useMemo(() => {
    const q = query.trim().toLowerCase();
    return lakes.filter((lake) => {
      if (activeFilter === "shrinking" && !lake.flags.shrinking) return false;
      if (activeFilter === "weed_choked" && !lake.flags.weed_choked) return false;
      if (activeFilter === "shore_disturbance" && !lake.flags.shore_disturbance) return false;
      if (activeFilter === "register_mismatch" && !lake.flags.register_mismatch) return false;
      if (
        activeFilter === "awaiting_inspection" &&
        !(
          lake.verification_status === "Unverified" &&
          (lake.has_any_flag || lake.open_complaints > 0)
        )
      ) {
        return false;
      }

      if (!q) return true;
      return (
        lake.name.toLowerCase().includes(q) ||
        lake.lake_id.toLowerCase().includes(q) ||
        lake.zone.toLowerCase().includes(q)
      );
    });
  }, [lakes, activeFilter, query]);

  return (
    <section className="panel queue-panel" aria-label="Ranked Inspect First priority queue">
      <div className="panel-header">
        <div>
          <h2>&ldquo;Inspect First&rdquo; Priority Queue</h2>
          <p className="panel-sub">
            Ranked by water loss, weeds, shore NDBI, complaints &amp; survey age
          </p>
        </div>
        <div className="queue-header-tools">
          <div className="search-box">
            <Search size={14} className="search-icon" />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Filter name, ID, zone..."
              aria-label="Filter lakes by name, ID, or zone"
            />
          </div>
          <a
            className="btn-xs btn-xs-outline"
            href="/api/priority-queue/csv"
            download="hydrowatch_priority_queue.csv"
          >
            <Download size={12} />
            <span>CSV</span>
          </a>
        </div>
      </div>

      <div className="filter-pills" role="tablist" aria-label="Lake triage filters">
        {FILTER_OPTIONS.map((opt) => (
          <button
            key={opt.id}
            type="button"
            role="tab"
            aria-selected={activeFilter === opt.id}
            className={`filter-pill ${activeFilter === opt.id ? "is-active" : ""}`}
            onClick={() => onChangeFilter(opt.id)}
          >
            {opt.label}
          </button>
        ))}
      </div>

      <div className="table-scroll">
        <table className="priority-table">
          <thead>
            <tr>
              <th>#</th>
              <th>Waterbody</th>
              <th>Threat</th>
              <th>Flags</th>
              <th>Water / Reg</th>
              <th>Reports</th>
            </tr>
          </thead>
          <tbody>
            {filteredLakes.length === 0 ? (
              <tr>
                <td colSpan={6} className="empty-cell">
                  No waterbodies match the current filter.
                </td>
              </tr>
            ) : (
              filteredLakes.map((lake, idx) => {
                const isSelected = lake.lake_id === selectedLakeId;
                const tier = getThreatTier(lake.threat_score, lake.verification_status);
                return (
                  <tr
                    key={lake.lake_id}
                    className={isSelected ? "is-selected" : ""}
                    onClick={() => onSelectLake(lake.lake_id)}
                  >
                    <td className="rank-cell">#{idx + 1}</td>
                    <td>
                      <div className="lake-name-cell">{lake.name}</div>
                      <div className="lake-meta-cell">
                        {lake.lake_id} · {lake.zone}
                        {lake.verification_status !== "Unverified" && (
                          <span
                            className={`verify-mini ${
                              lake.verification_status === "Confirmed"
                                ? "verify-confirmed"
                                : "verify-false"
                            }`}
                          >
                            {lake.verification_status}
                          </span>
                        )}
                      </div>
                    </td>
                    <td>
                      <div className={`score-pill ${tier}`}>
                        {lake.threat_score.toFixed(1)}
                      </div>
                    </td>
                    <td>
                      <div className="flag-list">
                        {lake.flags.shrinking && (
                          <span className="tag tag-red">Shrinking</span>
                        )}
                        {lake.flags.shore_disturbance && (
                          <span
                            className="tag tag-red"
                            title="Suspected Encroachment / Bare-Ground Disturbance (Requires Verification)"
                          >
                            Shore Disturbance
                          </span>
                        )}
                        {lake.flags.weed_choked && (
                          <span className="tag tag-amber">Weed-Choked</span>
                        )}
                        {lake.flags.register_mismatch && (
                          <span className="tag tag-amber">Reg Mismatch</span>
                        )}
                        {!lake.has_any_flag && (
                          <span className="tag tag-emerald">Healthy</span>
                        )}
                      </div>
                    </td>
                    <td className="num-cell">
                      <div>
                        <strong>{lake.current_water_ha.toFixed(1)}</strong> ha
                      </div>
                      <div className="muted-sub">of {lake.register_area_ha.toFixed(1)} ha</div>
                    </td>
                    <td className="num-cell">
                      <span
                        className={`complaint-badge ${
                          lake.open_complaints > 0 ? "has-open" : ""
                        }`}
                      >
                        {lake.open_complaints}
                      </span>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}
