import { useCallback, useEffect, useState } from "react";
import {
  fetchCurrentUser,
  fetchDashboard,
  fetchDemoAccounts,
  fetchLakeDetail,
  fetchLakes,
  fetchSummary,
  getStoredToken,
  logoutAccount,
  setStoredToken,
} from "./api";
import { CitizenReportModal } from "./components/CitizenReportModal";
import { HeaderKpiStrip, type QueueFilter } from "./components/HeaderKpiStrip";
import { LakeDetailDrawer } from "./components/LakeDetailDrawer";
import { LakeMap } from "./components/LakeMap";
import { LoginScreen } from "./components/LoginScreen";
import { PriorityQueue } from "./components/PriorityQueue";
import { RoleDashboard } from "./components/RoleDashboard";
import {
  CitizenSupervisorVerifyModal,
  OfficerWorkProofModal,
} from "./components/WorkVerificationModals";
import type {
  CitizenComplaint,
  DashboardSummary,
  LakeDetail,
  LakeSummary,
  RoleDashboardResponse,
  ThemePreference,
  UserAccount,
} from "./types";

const THEME_STORAGE_KEY = "jaldrishti_theme_pref";

function readInitialThemePref(): ThemePreference {
  const saved = localStorage.getItem(THEME_STORAGE_KEY);
  if (saved === "light" || saved === "dark" || saved === "system") return saved;
  return "system";
}

export function App() {
  const [themePref, setThemePref] = useState<ThemePreference>(readInitialThemePref);
  const [systemDark, setSystemDark] = useState<boolean>(
    () => window.matchMedia?.("(prefers-color-scheme: dark)").matches ?? false
  );

  const [user, setUser] = useState<UserAccount | null>(null);
  const [authReady, setAuthReady] = useState(false);
  const [demoAccounts, setDemoAccounts] = useState<UserAccount[]>([]);

  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [roleDashboard, setRoleDashboard] = useState<RoleDashboardResponse | null>(null);
  const [lakes, setLakes] = useState<LakeSummary[]>([]);
  const [complaints, setComplaints] = useState<CitizenComplaint[]>([]);
  const [activeFilter, setActiveFilter] = useState<QueueFilter>("all");
  const [selectedLakeId, setSelectedLakeId] = useState<string | null>(null);
  const [zoomTrigger, setZoomTrigger] = useState(0);
  const [selectedDetail, setSelectedDetail] = useState<LakeDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [reportModalOpen, setReportModalOpen] = useState(false);
  const [workProofTarget, setWorkProofTarget] = useState<CitizenComplaint | null>(null);
  const [verifyTarget, setVerifyTarget] = useState<CitizenComplaint | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  const resolvedDark = themePref === "dark" || (themePref === "system" && systemDark);

  // Listen to OS/browser prefers-color-scheme changes live
  useEffect(() => {
    const mq = window.matchMedia?.("(prefers-color-scheme: dark)");
    if (!mq) return;
    const onChange = (e: MediaQueryListEvent) => setSystemDark(e.matches);
    setSystemDark(mq.matches);
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);

  // Apply theme attribute to root document element
  useEffect(() => {
    localStorage.setItem(THEME_STORAGE_KEY, themePref);
    const root = document.documentElement;
    if (themePref === "system") {
      root.removeAttribute("data-theme");
    } else {
      root.setAttribute("data-theme", themePref);
    }
  }, [themePref]);

  // Bootstrap session + demo account list
  useEffect(() => {
    async function bootstrapAuth() {
      try {
        const accounts = await fetchDemoAccounts();
        setDemoAccounts(accounts);
      } catch (err) {
        console.error("Failed to load demo accounts:", err);
      }

      if (getStoredToken()) {
        try {
          const me = await fetchCurrentUser();
          setUser(me);
        } catch {
          setStoredToken(null);
        }
      }
      setAuthReady(true);
    }
    bootstrapAuth();
  }, []);

  const loadAll = useCallback(async () => {
    if (!user) return;
    try {
      const [sumData, lakesData, dashData] = await Promise.all([
        fetchSummary(),
        fetchLakes(),
        fetchDashboard(),
      ]);
      setSummary(sumData);
      setLakes(lakesData.lakes);
      setComplaints(lakesData.complaints);
      setRoleDashboard(dashData);
      setLoadError(null);
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : "Failed to load waterbody registry.");
    }
  }, [user]);

  const loadLake = useCallback(async (lakeId: string) => {
    setDetailLoading(true);
    try {
      const detail = await fetchLakeDetail(lakeId);
      setSelectedDetail(detail);
    } catch (err) {
      console.error("Failed to fetch lake detail:", err);
    } finally {
      setDetailLoading(false);
    }
  }, []);

  useEffect(() => {
    if (user) {
      loadAll();
    }
  }, [user, loadAll]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (
        e.key === "Escape" &&
        !reportModalOpen &&
        !workProofTarget &&
        !verifyTarget &&
        selectedLakeId
      ) {
        setSelectedLakeId(null);
        setSelectedDetail(null);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [reportModalOpen, workProofTarget, verifyTarget, selectedLakeId]);

  const handleSelectLake = useCallback(
    (lakeId: string) => {
      setSelectedLakeId(lakeId);
      setZoomTrigger((n) => n + 1);
      loadLake(lakeId);
    },
    [loadLake]
  );

  const handleRefreshAll = useCallback(async () => {
    await loadAll();
    if (selectedLakeId) {
      await loadLake(selectedLakeId);
    }
  }, [loadAll, loadLake, selectedLakeId]);

  const handleDrawerUpdated = useCallback(
    async (updatedLake: LakeDetail) => {
      setSelectedDetail(updatedLake);
      await loadAll();
    },
    [loadAll]
  );

  const handleComplaintSubmitted = useCallback(
    async (matchedLakeId: string) => {
      await loadAll();
      if (selectedLakeId === matchedLakeId) {
        await loadLake(matchedLakeId);
      }
    },
    [loadAll, loadLake, selectedLakeId]
  );

  async function handleSignOut() {
    await logoutAccount();
    setUser(null);
    setSelectedLakeId(null);
    setSelectedDetail(null);
    setRoleDashboard(null);
  }

  if (!authReady) {
    return <div className="boot-loading">Loading JalDrishti Registry...</div>;
  }

  if (!user) {
    return (
      <LoginScreen
        demoAccounts={demoAccounts}
        themePref={themePref}
        onChangeTheme={setThemePref}
        onAuthenticated={(loggedIn) => setUser(loggedIn)}
      />
    );
  }

  return (
    <div className="app-shell">
      <HeaderKpiStrip
        user={user}
        summary={summary}
        activeFilter={activeFilter}
        themePref={themePref}
        onChangeTheme={setThemePref}
        onSelectFilter={setActiveFilter}
        onOpenReportModal={() => setReportModalOpen(true)}
        onSignOut={handleSignOut}
      />

      {loadError && (
        <div className="global-error" role="alert">
          Could not connect to JalDrishti backend: {loadError}
        </div>
      )}

      <RoleDashboard
        user={user}
        dashboard={roleDashboard}
        onSelectLake={handleSelectLake}
        onOpenReportModal={() => setReportModalOpen(true)}
        onOpenWorkProofModal={(c) => setWorkProofTarget(c)}
        onOpenVerifyModal={(c) => setVerifyTarget(c)}
        onRefreshAll={handleRefreshAll}
      />

      <main className="workspace-grid">
        <LakeMap
          lakes={lakes}
          complaints={complaints}
          selectedLakeId={selectedLakeId}
          zoomTrigger={zoomTrigger}
          onSelectLake={handleSelectLake}
        />

        <PriorityQueue
          lakes={lakes}
          activeFilter={activeFilter}
          selectedLakeId={selectedLakeId}
          onChangeFilter={setActiveFilter}
          onSelectLake={handleSelectLake}
        />
      </main>

      <LakeDetailDrawer
        user={user}
        lake={selectedDetail}
        loading={detailLoading}
        isDark={resolvedDark}
        onClose={() => {
          setSelectedLakeId(null);
          setSelectedDetail(null);
        }}
        onUpdated={handleDrawerUpdated}
        onOpenWorkProofModal={(c) => setWorkProofTarget(c)}
        onOpenVerifyModal={(c) => setVerifyTarget(c)}
      />

      <CitizenReportModal
        open={reportModalOpen}
        onClose={() => setReportModalOpen(false)}
        onSubmitted={handleComplaintSubmitted}
      />

      <OfficerWorkProofModal
        complaint={workProofTarget}
        onClose={() => setWorkProofTarget(null)}
        onSuccess={handleRefreshAll}
      />

      <CitizenSupervisorVerifyModal
        complaint={verifyTarget}
        onClose={() => setVerifyTarget(null)}
        onSuccess={handleRefreshAll}
      />
    </div>
  );
}

export default App;
