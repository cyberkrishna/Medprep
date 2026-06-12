import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import type { AttemptSummary } from "../types";

export default function Dashboard() {
  const { user } = useAuth();
  const [attempts, setAttempts] = useState<AttemptSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.listAttempts().then(setAttempts).catch((e) => setError(e.message));
  }, []);

  const last = attempts?.[0];

  return (
    <div className="space-y-8">
      <div>
        <h1 className="font-display text-3xl font-semibold">
          Welcome back, {user?.name?.split(" ")[0] ?? "doctor-to-be"}
        </h1>
        <p className="text-ink/60 text-sm mt-1">
          {last
            ? `Last attempt: ${Math.round(last.accuracy * 100)}% accuracy on ${last.exam_type}.`
            : "Take your first mock test to start building your performance profile."}
        </p>
      </div>

      <div className="flex gap-3">
        <Link to="/create-test" className="btn-primary">
          Start a new test
        </Link>
        <Link to="/analytics" className="btn-ghost">
          View analytics
        </Link>
      </div>

      <section>
        <h2 className="label">Attempt history</h2>
        {error && <p className="text-alert text-sm">{error}</p>}
        {attempts && attempts.length === 0 && (
          <div className="card p-8 text-center text-ink/50 text-sm">
            No attempts yet. Your scored tests will appear here.
          </div>
        )}
        {attempts && attempts.length > 0 && (
          <div className="card divide-y divide-ink/5">
            {attempts.map((a) => (
              <Link
                key={a.attempt_id}
                to={`/results/${a.attempt_id}`}
                className="flex items-center gap-4 px-4 py-3 hover:bg-ink/[0.02] transition-colors"
              >
                <span className="font-mono text-xs bg-clinic/10 text-clinicdark px-2 py-1 rounded">
                  {a.exam_type}
                </span>
                <span className="text-sm">
                  {a.score} / {a.total_questions}
                </span>
                <span
                  className={`text-sm font-medium ${
                    a.accuracy >= 0.6 ? "text-clinicdark" : "text-alert"
                  }`}
                >
                  {Math.round(a.accuracy * 100)}% accuracy
                </span>
                {a.auto_submitted && (
                  <span className="text-xs text-amber">auto-submitted</span>
                )}
                <span className="ml-auto text-xs text-ink/40">
                  {new Date(a.submitted_at).toLocaleString()}
                </span>
              </Link>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
