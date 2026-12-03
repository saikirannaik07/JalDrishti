import type {
  CitizenComplaint,
  CreateComplaintResponse,
  DashboardSummary,
  LakeDetail,
  LakesListResponse,
  RoleDashboardResponse,
  UserAccount,
} from "./types";

const TOKEN_KEY = "jaldrishti_auth_token";

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

function authHeaders(extra?: Record<string, string>): Record<string, string> {
  const token = getStoredToken();
  const headers: Record<string, string> = { ...(extra ?? {}) };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  return headers;
}

async function parseJson<T>(res: Response): Promise<T> {
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error((data && data.message) || `Request failed (${res.status})`) as Error & {
      code?: string;
      status?: number;
      nearest_distance_m?: number | null;
      distance_m?: number | null;
    };
    err.code = data?.error;
    err.status = res.status;
    err.nearest_distance_m = data?.nearest_distance_m ?? null;
    err.distance_m = data?.distance_m ?? null;
    throw err;
  }
  return data as T;
}

export async function fetchDemoAccounts(): Promise<UserAccount[]> {
  const res = await fetch("/api/auth/demo-accounts");
  const data = await parseJson<{ accounts: UserAccount[] }>(res);
  return data.accounts;
}

export async function loginAccount(
  email: string,
  password: string
): Promise<{ token: string; user: UserAccount }> {
  const res = await fetch("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  const data = await parseJson<{ token: string; user: UserAccount }>(res);
  setStoredToken(data.token);
  return data;
}

export async function logoutAccount(): Promise<void> {
  try {
    await fetch("/api/auth/logout", {
      method: "POST",
      headers: authHeaders(),
    });
  } finally {
    setStoredToken(null);
  }
}

export async function fetchCurrentUser(): Promise<UserAccount> {
  const res = await fetch("/api/auth/me", { headers: authHeaders() });
  const data = await parseJson<{ user: UserAccount }>(res);
  return data.user;
}

export async function fetchSummary(): Promise<DashboardSummary> {
  const res = await fetch("/api/summary");
  return parseJson<DashboardSummary>(res);
}

export async function fetchDashboard(): Promise<RoleDashboardResponse> {
  const res = await fetch("/api/dashboard", { headers: authHeaders() });
  return parseJson<RoleDashboardResponse>(res);
}

export async function fetchLakes(): Promise<LakesListResponse> {
  const res = await fetch("/api/lakes");
  return parseJson<LakesListResponse>(res);
}

export async function fetchLakeDetail(lakeId: string): Promise<LakeDetail> {
  const res = await fetch(`/api/lakes/${encodeURIComponent(lakeId)}`);
  return parseJson<LakeDetail>(res);
}

export async function submitCitizenComplaint(formData: FormData): Promise<CreateComplaintResponse> {
  const res = await fetch("/api/complaints", {
    method: "POST",
    headers: authHeaders(),
    body: formData,
  });
  return parseJson<CreateComplaintResponse>(res);
}

export async function updateComplaintStatus(
  complaintId: number,
  status: "Open" | "Assigned"
): Promise<{ complaint: CitizenComplaint }> {
  const res = await fetch(`/api/complaints/${complaintId}`, {
    method: "PATCH",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ status }),
  });
  return parseJson<{ complaint: CitizenComplaint }>(res);
}

export async function submitWorkProof(
  complaintId: number,
  formData: FormData
): Promise<{ complaint: CitizenComplaint }> {
  const res = await fetch(`/api/complaints/${complaintId}/submit-work`, {
    method: "POST",
    headers: authHeaders(),
    body: formData,
  });
  return parseJson<{ complaint: CitizenComplaint }>(res);
}

export async function verifyWorkDecision(
  complaintId: number,
  payload: { decision: "Approve" | "Reject"; reason: string }
): Promise<{ complaint: CitizenComplaint; threat_score: number | null }> {
  const res = await fetch(`/api/complaints/${complaintId}/verify-work`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(payload),
  });
  return parseJson<{ complaint: CitizenComplaint; threat_score: number | null }>(res);
}

export async function evaluateSlaEscalation(payload?: {
  simulate?: boolean;
  simulate_complaint_id?: number;
}): Promise<{ escalated_ids: number[]; sla_days: number }> {
  const res = await fetch("/api/admin/evaluate-sla", {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(payload ?? {}),
  });
  return parseJson<{ escalated_ids: number[]; sla_days: number }>(res);
}

export async function submitOfficerInspection(
  lakeId: string,
  payload: { outcome: "Confirmed" | "False Alarm"; officer_name: string; note: string }
): Promise<LakeDetail> {
  const res = await fetch(`/api/lakes/${encodeURIComponent(lakeId)}/inspect`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(payload),
  });
  return parseJson<LakeDetail>(res);
}
