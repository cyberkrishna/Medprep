import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";

export default function Login() {
  const { user, loginPassword } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (user) navigate("/", { replace: true });
  }, [user, navigate]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await loginPassword(email.trim(), password);
      navigate("/", { replace: true });
    } catch (err: any) {
      setError(err.message ?? "Sign-in failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen grid place-items-center px-4">
      <div className="w-full max-w-sm text-center">
        <p className="font-mono text-xs uppercase tracking-[0.2em] text-clinic mb-3">
          Assessment intelligence
        </p>
        <h1 className="font-display text-4xl font-semibold mb-2">MedPrep Analytics</h1>
        <p className="text-ink/60 text-sm mb-8">
          Mock tests and performance analytics for NEET, INI-CET, NEXT, AIIMS, USMLE and PLAB.
        </p>
        <form onSubmit={submit} className="card p-8 flex flex-col gap-4 text-left">
          <div className="space-y-3">
            <div>
              <label className="label mb-1 block">Email</label>
              <input
                className="input w-full"
                type="email"
                autoComplete="email"
                required
                placeholder="you@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>
            <div>
              <label className="label mb-1 block">Password</label>
              <input
                className="input w-full"
                type="password"
                autoComplete="current-password"
                required
                placeholder="••••••••"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>
          </div>
          {error && (
            <p className="text-alert text-sm text-center">{error}</p>
          )}
          <button className="btn-primary w-full" type="submit" disabled={loading}>
            {loading ? "Signing in…" : "Sign in"}
          </button>
        </form>
      </div>
    </div>
  );
}
