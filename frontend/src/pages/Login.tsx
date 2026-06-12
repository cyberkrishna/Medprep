import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";

declare global {
  interface Window {
    google?: any;
  }
}

export default function Login() {
  const { user, loginWithGoogleCredential, loginDev } = useAuth();
  const navigate = useNavigate();
  const buttonRef = useRef<HTMLDivElement>(null);
  const [error, setError] = useState<string | null>(null);
  const [devEmail, setDevEmail] = useState("");
  const [devName, setDevName] = useState("");
  const [signingIn, setSigningIn] = useState(false);

  const devAuth = import.meta.env.VITE_DEV_AUTH === "true";

  useEffect(() => {
    if (user) navigate("/", { replace: true });
  }, [user, navigate]);

  useEffect(() => {
    const clientId = import.meta.env.VITE_GOOGLE_CLIENT_ID as string | undefined;
    if (!clientId) {
      if (!devAuth) {
        setError("VITE_GOOGLE_CLIENT_ID is not set — see frontend/.env.example.");
      }
      return;
    }
    const init = () => {
      if (!window.google || !buttonRef.current) return false;
      window.google.accounts.id.initialize({
        client_id: clientId,
        callback: async (response: { credential: string }) => {
          try {
            await loginWithGoogleCredential(response.credential);
            navigate("/", { replace: true });
          } catch (e: any) {
            setError(e.message ?? "Sign-in failed.");
          }
        },
      });
      window.google.accounts.id.renderButton(buttonRef.current, {
        theme: "outline",
        size: "large",
        width: 280,
      });
      return true;
    };
    if (!init()) {
      const id = setInterval(() => init() && clearInterval(id), 250);
      return () => clearInterval(id);
    }
  }, [loginWithGoogleCredential, navigate, devAuth]);

  async function submitDevLogin(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSigningIn(true);
    try {
      await loginDev(devEmail, devName);
      navigate("/", { replace: true });
    } catch (err: any) {
      setError(err.message ?? "Sign-in failed.");
    } finally {
      setSigningIn(false);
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
        <div className="card p-8 flex flex-col items-center gap-4">
          <div ref={buttonRef} />
          {devAuth && (
            <form onSubmit={submitDevLogin} className="w-full space-y-3 text-left">
              <p className="font-mono text-[10px] uppercase tracking-wider text-amber text-center">
                Dev sign-in (no Google)
              </p>
              <input
                className="input w-full"
                type="email"
                required
                placeholder="Email"
                value={devEmail}
                onChange={(e) => setDevEmail(e.target.value)}
              />
              <input
                className="input w-full"
                placeholder="Name (optional)"
                value={devName}
                onChange={(e) => setDevName(e.target.value)}
              />
              <button className="btn-primary w-full" type="submit" disabled={signingIn}>
                {signingIn ? "Signing in…" : "Sign in"}
              </button>
            </form>
          )}
          {error && <p className="text-alert text-sm">{error}</p>}
        </div>
      </div>
    </div>
  );
}
