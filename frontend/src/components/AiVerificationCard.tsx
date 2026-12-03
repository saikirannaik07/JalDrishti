import { AlertTriangle, CheckCircle2, Cpu, ShieldAlert, XCircle } from "lucide-react";
import type { AICheckItem } from "../types";

interface AiVerificationCardProps {
  title?: string;
  verdict: string | null;
  confidence: number | null;
  summary: string | null;
  provider: string | null;
  checks?: AICheckItem[];
}

function getVerdictStyle(verdict: string | null): string {
  if (verdict === "Verified" || verdict === "Consistent") return "tag-emerald";
  if (verdict === "Flagged Mismatch" || verdict === "Contradicts Satellite Data") return "tag-red";
  return "tag-amber";
}

export function AiVerificationCard({
  title = "AI Verification Report",
  verdict,
  confidence,
  summary,
  provider,
  checks = [],
}: AiVerificationCardProps) {
  if (!verdict) return null;

  const badgeCls = getVerdictStyle(verdict);

  return (
    <div className="ai-report-card" role="region" aria-label={title}>
      <div className="ai-report-head">
        <div className="ai-report-title">
          <Cpu size={14} className="icon-sky" />
          <span>{title}</span>
        </div>
        <div className="ai-report-badges">
          <span className={`tag ${badgeCls}`}>
            {verdict === "Verified" || verdict === "Consistent" ? (
              <CheckCircle2 size={11} />
            ) : verdict === "Flagged Mismatch" || verdict === "Contradicts Satellite Data" ? (
              <ShieldAlert size={11} />
            ) : (
              <AlertTriangle size={11} />
            )}
            <span>
              {verdict}
              {confidence !== null ? ` (${confidence}%)` : ""}
            </span>
          </span>
          {provider && <span className="ai-provider-pill">{provider}</span>}
        </div>
      </div>

      {summary && <p className="ai-summary-text">{summary}</p>}

      {checks.length > 0 && (
        <ul className="ai-checks-list">
          {checks.map((chk, idx) => (
            <li key={`${chk.label}-${idx}`} className="ai-check-item">
              {chk.passed ? (
                <CheckCircle2 size={13} className="icon-emerald" />
              ) : (
                <XCircle size={13} className="icon-red" />
              )}
              <div>
                <strong>{chk.label}:</strong> <span>{chk.detail}</span>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
