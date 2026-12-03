export type UserRole = "Citizen" | "Officer" | "Supervisor" | "NGO";
export type ThemePreference = "system" | "light" | "dark";
export type VerificationStatus = "Unverified" | "Confirmed" | "False Alarm";
export type ComplaintStatus =
  | "Open"
  | "Assigned"
  | "Escalated"
  | "Pending Verification"
  | "Resolved";

export interface UserAccount {
  id: number;
  email: string;
  name: string;
  role: UserRole;
  department: string | null;
}

export interface LakeObservation {
  year: number;
  season: string;
  mndwi_water_ha: number;
  ndvi_weed_pct: number;
  ndbi_buffer_mean: number;
}

export interface LakeFlags {
  shrinking: boolean;
  register_mismatch: boolean;
  weed_choked: boolean;
  shore_disturbance: boolean;
}

export interface ScoreBreakdown {
  water_loss: number;
  shore_ndbi: number;
  weed_cover: number;
  complaints: number;
  survey_age: number;
  dampened: boolean;
}

export interface GeoJsonPolygon {
  type: "Polygon";
  coordinates: number[][][];
}

export interface GeoJsonMultiPolygon {
  type: "MultiPolygon";
  coordinates: number[][][][];
}

export type LakeGeometry = GeoJsonPolygon | GeoJsonMultiPolygon;

export interface LakeSummary {
  lake_id: string;
  name: string;
  zone: string;
  register_area_ha: number;
  register_source: string;
  last_survey_date: string;
  verification_status: VerificationStatus;
  geometry: LakeGeometry;
  observations: LakeObservation[];
  before_img: string;
  after_img: string;
  spectral_img: string;
  imagery_source: string;
  before_img_url: string;
  after_img_url: string;
  spectral_img_url: string;
  current_water_ha: number;
  baseline_2020_water_ha: number;
  water_loss_pct: number;
  register_mismatch_pct: number;
  current_weed_pct: number;
  current_ndbi_mean: number;
  ndbi_delta: number;
  days_since_survey: number;
  holding_water: boolean;
  flags: LakeFlags;
  flag_labels: string[];
  has_any_flag: boolean;
  threat_score: number;
  score_breakdown: ScoreBreakdown;
  open_complaints: number;
  total_complaints: number;
}

export interface AuditLogEntry {
  id: number;
  action: string;
  actor_name: string;
  actor_role: string;
  detail: string;
  created_at: string;
}

export interface AICheckItem {
  label: string;
  passed: boolean;
  detail: string;
}

export interface CitizenComplaint {
  id: number;
  lake_id: string;
  lake_name: string;
  reporter_user_id: number | null;
  reporter_name: string;
  category: string;
  note: string;
  status: ComplaintStatus;
  primary_department: string;
  backup_department: string;
  forwarded_department: string | null;
  escalated_to_supervisor: boolean;
  escalated_to_ngo: boolean;
  escalated_at: string | null;
  lat: number;
  lng: number;
  distance_m: number;
  coord_source: "exif" | "manual";
  photo_filename: string | null;
  photo_url: string | null;
  proof_photo_filename: string | null;
  proof_photo_url: string | null;
  proof_lat: number | null;
  proof_lng: number | null;
  proof_distance_m: number | null;
  proof_note: string | null;
  proof_submitted_by: string | null;
  proof_submitted_at: string | null;
  auto_verified: boolean;
  ai_verdict: "Verified" | "Needs Manual Review" | "Flagged Mismatch" | null;
  ai_confidence: number | null;
  ai_summary: string | null;
  ai_checks: AICheckItem[];
  ai_provider: string | null;
  verified_by_name: string | null;
  verified_by_role: string | null;
  verified_at: string | null;
  created_at: string;
  age_days: number;
  audit_logs: AuditLogEntry[];
}

export interface OfficerInspection {
  id: number;
  lake_id: string;
  lake_name?: string;
  outcome: "Confirmed" | "False Alarm";
  officer_name: string;
  note: string;
  ai_verdict: "Consistent" | "Needs Clarification" | "Contradicts Satellite Data" | null;
  ai_confidence: number | null;
  ai_summary: string | null;
  ai_provider: string | null;
  inspected_at: string;
}

export interface LakeDetail extends LakeSummary {
  complaints: CitizenComplaint[];
  inspections: OfficerInspection[];
}

export interface DashboardSummary {
  total_lakes: number;
  holding_water: number;
  flagged_shrinking: number;
  flagged_weeds: number;
  flagged_shore_disturbance: number;
  register_mismatch: number;
  awaiting_inspection: number;
  total_open_water_ha: number;
  total_register_area_ha: number;
  stormwater_retention_ml: number;
  survey_workload_reduction_pct: number;
  critical_priority_count: number;
  sla_days: number;
}

export interface RoleDashboardResponse {
  role: UserRole;
  sla_days: number;
  stats: Record<string, any>;
  complaints: CitizenComplaint[];
  recent_inspections?: OfficerInspection[];
}

export interface LakesListResponse {
  lakes: LakeSummary[];
  complaints: CitizenComplaint[];
}

export interface CreateComplaintResponse {
  complaint: CitizenComplaint;
  matched_lake: {
    lake_id: string;
    name: string;
    zone: string;
    distance_m: number;
    threat_score: number | null;
  };
}
