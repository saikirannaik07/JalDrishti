import { useState, type FormEvent } from "react";
import {
  AlertCircle,
  Eye,
  EyeOff,
  Loader2,
  Lock,
  Mail,
  Monitor,
  Moon,
  Sun,
} from "lucide-react";
import { loginAccount } from "../api";
import type { ThemePreference, UserAccount } from "../types";

interface LoginScreenProps {
  themePref: ThemePreference;
  onChangeTheme: (next: ThemePreference) => void;
  onAuthenticated: (user: UserAccount) => void;
}

export function LoginScreen({
  themePref,
  onChangeTheme,
  onAuthenticated,
}: LoginScreenProps) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await loginAccount(email.trim(), password);
      onAuthenticated(res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid email or password.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="login-split-page">
      {/* Left Brand Panel: Dark gradient + contours + white-pill HydroWatch logo + short headline */}
      <aside className="login-brand-panel" aria-label="HydroWatch">
        <svg
          className="login-topo-mesh"
          viewBox="0 0 800 900"
          preserveAspectRatio="xMidYMid slice"
          aria-hidden="true"
        >
          <g fill="none" stroke="currentColor" strokeWidth="1.2">
            <path d="M-60 150 C 120 90, 260 220, 440 160 C 600 110, 710 40, 860 120" />
            <path d="M-60 210 C 110 140, 270 280, 460 215 C 620 160, 730 110, 860 185" />
            <path d="M-60 280 C 130 205, 290 350, 480 280 C 640 220, 750 185, 860 250" />
            <path d="M180 420 C 260 330, 460 320, 560 405 C 655 485, 580 610, 440 620 C 280 630, 110 510, 180 420 Z" />
            <path d="M130 410 C 235 295, 495 280, 610 390 C 725 500, 620 660, 445 675 C 240 692, 40 520, 130 410 Z" />
            <path d="M80 400 C 210 255, 530 235, 665 375 C 795 510, 665 715, 450 732 C 195 752, -25 535, 80 400 Z" />
            <path d="M-50 760 C 140 680, 310 830, 510 780 C 670 740, 760 660, 870 720" />
            <path d="M-50 830 C 150 755, 320 885, 525 840 C 685 805, 770 730, 870 790" />
            <circle cx="420" cy="480" r="145" strokeDasharray="6 8" opacity="0.55" />
            <circle cx="420" cy="480" r="225" strokeDasharray="4 10" opacity="0.4" />
          </g>
        </svg>

        <div className="login-brand-inner login-brand-inner-clean">
          <div className="login-brand-top">
            <div className="brand-logo-pill">
              <img
                src="/hydrowatch-logo.png"
                alt="HydroWatch"
                className="login-brand-logo-img"
              />
            </div>
          </div>

          <div className="login-hero-block">
            <h1 className="login-hero-headline">Protect every urban lake.</h1>
          </div>
        </div>
      </aside>

      {/* Right Sign-In Panel */}
      <main className="login-form-panel">
        <div className="login-theme-corner">
          <div className="segmented-control" role="group" aria-label="Display theme">
            <button
              type="button"
              className={themePref === "system" ? "is-active" : ""}
              onClick={() => onChangeTheme("system")}
              aria-pressed={themePref === "system"}
            >
              <Monitor size={13} />
              <span>System</span>
            </button>
            <button
              type="button"
              className={themePref === "light" ? "is-active" : ""}
              onClick={() => onChangeTheme("light")}
              aria-pressed={themePref === "light"}
            >
              <Sun size={13} />
              <span>Light</span>
            </button>
            <button
              type="button"
              className={themePref === "dark" ? "is-active" : ""}
              onClick={() => onChangeTheme("dark")}
              aria-pressed={themePref === "dark"}
            >
              <Moon size={13} />
              <span>Dark</span>
            </button>
          </div>
        </div>

        <div className="login-form-center">
          <section className="login-auth-card" aria-labelledby="login-heading">
            <header className="login-auth-head">
              <h2 id="login-heading">Welcome back</h2>
            </header>

            <form onSubmit={handleSubmit} className="login-auth-form">
              <div className="login-field">
                <label htmlFor="login-email">Email</label>
                <div className="login-input-wrap">
                  <Mail size={16} className="login-leading-icon" aria-hidden="true" />
                  <input
                    id="login-email"
                    name="email"
                    type="email"
                    required
                    spellCheck={false}
                    autoComplete="email"
                    enterKeyHint="next"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="name@hydrowatch.in"
                  />
                </div>
              </div>

              <div className="login-field">
                <label htmlFor="login-password">Password</label>
                <div className="login-input-wrap has-trailing-action">
                  <Lock size={16} className="login-leading-icon" aria-hidden="true" />
                  <input
                    id="login-password"
                    name="password"
                    type={showPassword ? "text" : "password"}
                    required
                    autoComplete="current-password"
                    enterKeyHint="done"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Enter your password"
                  />
                  <button
                    type="button"
                    className="login-visibility-btn"
                    onClick={() => setShowPassword((prev) => !prev)}
                    aria-label={showPassword ? "Hide password" : "Show password"}
                    aria-pressed={showPassword}
                  >
                    {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                  </button>
                </div>
              </div>

              {error && (
                <div className="feedback-msg is-err" role="alert">
                  <AlertCircle size={16} aria-hidden="true" />
                  <span>{error}</span>
                </div>
              )}

              <button
                type="submit"
                className="login-submit-btn"
                disabled={loading}
              >
                {loading && <Loader2 size={16} className="spin-icon" aria-hidden="true" />}
                <span>{loading ? "Signing in..." : "Sign In"}</span>
              </button>
            </form>
          </section>
        </div>
      </main>
    </div>
  );
}
