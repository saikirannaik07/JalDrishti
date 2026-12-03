import { useState, type FormEvent } from "react";
import { Building2, Eye, KeyRound, ShieldCheck, User, Waves } from "lucide-react";
import { loginAccount } from "../api";
import type { ThemePreference, UserAccount } from "../types";

interface LoginScreenProps {
  demoAccounts: UserAccount[];
  themePref: ThemePreference;
  onChangeTheme: (next: ThemePreference) => void;
  onAuthenticated: (user: UserAccount) => void;
}

const ROLE_ICON: Record<string, typeof User> = {
  Citizen: User,
  Officer: Building2,
  Supervisor: ShieldCheck,
  NGO: Eye,
};

export function LoginScreen({
  demoAccounts,
  themePref,
  onChangeTheme,
  onAuthenticated,
}: LoginScreenProps) {
  const [email, setEmail] = useState("citizen@jaldrishti.in");
  const [password, setPassword] = useState("demo123");
  const [loadingEmail, setLoadingEmail] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function doLogin(targetEmail: string, targetPwd: string) {
    setError(null);
    setLoadingEmail(targetEmail);
    try {
      const res = await loginAccount(targetEmail, targetPwd);
      onAuthenticated(res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed.");
    } finally {
      setLoadingEmail(null);
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    doLogin(email, password);
  }

  return (
    <div className="login-page">
      <div className="login-top-bar">
        <div className="brand-block">
          <div className="brand-icon" aria-hidden="true">
            <Waves size={22} />
          </div>
          <div>
            <h1 className="brand-title">
              JalDrishti — Digital Waterbody Registry &amp; Triage (Bengaluru Pilot)
            </h1>
            <p className="brand-subtitle">
              Real OSM Shorelines · Google Earth Engine (jaldrishti-gee) · 4-Role Civic Accountability
            </p>
          </div>
        </div>

        <div className="segmented-control" role="group" aria-label="Display theme">
          {(["system", "light", "dark"] as ThemePreference[]).map((opt) => (
            <button
              key={opt}
              type="button"
              className={themePref === opt ? "is-active" : ""}
              onClick={() => onChangeTheme(opt)}
            >
              {opt[0].toUpperCase() + opt.slice(1)}
            </button>
          ))}
        </div>
      </div>

      <div className="login-grid">
        <section className="panel login-card" aria-labelledby="login-heading">
          <div className="panel-header">
            <div>
              <h2 id="login-heading">Sign In to JalDrishti</h2>
              <p className="panel-sub">
                Authenticate with email &amp; password or choose a demo role below
              </p>
            </div>
            <KeyRound size={18} className="icon-sky" />
          </div>

          <form onSubmit={handleSubmit} className="login-form">
            <label className="field-label">
              Email Address
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="citizen@jaldrishti.in"
              />
            </label>

            <label className="field-label">
              Password
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="demo123"
              />
            </label>

            {error && (
              <div className="feedback-msg is-err" role="alert">
                {error}
              </div>
            )}

            <button
              type="submit"
              className="btn btn-primary full-width"
              disabled={loadingEmail !== null}
            >
              {loadingEmail === email ? "Signing In..." : "Sign In"}
            </button>
          </form>
        </section>

        <section className="panel login-card" aria-labelledby="demo-roles-heading">
          <div className="panel-header">
            <div>
              <h2 id="demo-roles-heading">One-Click Demo Role Login</h2>
              <p className="panel-sub">
                Demo password for all seeded accounts: <code>demo123</code>
              </p>
            </div>
          </div>

          <div className="demo-role-grid">
            {demoAccounts.map((acc) => {
              const Icon = ROLE_ICON[acc.role] ?? User;
              return (
                <button
                  key={acc.email}
                  type="button"
                  className="demo-role-btn"
                  disabled={loadingEmail !== null}
                  onClick={() => doLogin(acc.email, "demo123")}
                >
                  <div className="demo-role-head">
                    <span className={`role-pill role-${acc.role.toLowerCase()}`}>
                      <Icon size={12} />
                      <span>
                        {acc.role}
                        {acc.department ? ` · ${acc.department}` : ""}
                      </span>
                    </span>
                    <span className="demo-login-cta">
                      {loadingEmail === acc.email ? "Loading..." : "Enter →"}
                    </span>
                  </div>
                  <div className="demo-role-name">{acc.name}</div>
                  <div className="demo-role-email">{acc.email}</div>
                </button>
              );
            })}
          </div>
        </section>
      </div>
    </div>
  );
}
