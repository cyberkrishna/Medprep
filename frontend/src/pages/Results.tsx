import { useEffect, useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { api } from "../api/client";
import type { PerQuestionResult, TestResult } from "../types";

type Filter = "all" | "incorrect" | "skipped";

function ResultCard({ r, index }: { r: PerQuestionResult; index: number }) {
  const status = r.skipped ? "Skipped" : r.is_correct ? "Correct" : "Incorrect";
  const statusCls = r.skipped
    ? "bg-ink/10 text-ink/60"
    : r.is_correct
      ? "bg-clinic/10 text-clinicdark"
      : "bg-alert/10 text-alert";

  return (
    <div className="card p-5">
      <div className="flex items-center gap-3 mb-3">
        <span className="font-mono text-xs text-ink/40">Q{index + 1}</span>
        <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${statusCls}`}>
          {status}
        </span>
        <span className="text-xs text-ink/40">
          {r.subject} · {r.topic} · {r.difficulty}
          {r.year ? ` · NEET ${r.year}` : ""}
        </span>
      </div>

      {r.assertion && r.reason ? (
        <div className="space-y-1 mb-3 text-sm">
          <p>
            <strong>Assertion:</strong> {r.assertion}
          </p>
          <p>
            <strong>Reason:</strong> {r.reason}
          </p>
          {r.question_text && <p>{r.question_text}</p>}
        </div>
      ) : (
        <p className="text-sm mb-3 whitespace-pre-wrap">{r.question_text}</p>
      )}

      {r.image_url && (
        <img
          src={r.image_url}
          alt="Question reference image"
          className="max-h-64 rounded-md border border-ink/10 mb-3"
        />
      )}

      <div className="space-y-1.5 mb-3">
        {r.options.map((opt) => {
          const isCorrect = r.correct_answers.includes(opt.key);
          const wasChosen = r.selected.includes(opt.key);
          let cls = "border-ink/10";
          if (isCorrect) cls = "border-clinic bg-clinic/5";
          if (wasChosen && !isCorrect) cls = "border-alert bg-alert/5";
          return (
            <div key={opt.key} className={`flex gap-2 items-start rounded border px-3 py-2 text-sm ${cls}`}>
              <span className="font-mono text-xs mt-0.5 text-ink/50">{opt.key}</span>
              <span className="flex-1">{opt.text}</span>
              {isCorrect && <span className="text-xs text-clinicdark font-medium">correct</span>}
              {wasChosen && !isCorrect && (
                <span className="text-xs text-alert font-medium">your answer</span>
              )}
            </div>
          );
        })}
      </div>

      {r.explanation && (
        <div className="bg-chart rounded-md p-3 text-sm leading-relaxed">
          <span className="font-mono text-xs uppercase tracking-wider text-ink/50 block mb-1">
            Explanation
          </span>
          {r.explanation}
        </div>
      )}
    </div>
  );
}

export default function Results() {
  const { attemptId } = useParams<{ attemptId: string }>();
  const location = useLocation();
  const [result, setResult] = useState<TestResult | null>(
    (location.state as { result?: TestResult } | null)?.result ?? null
  );
  const [filter, setFilter] = useState<Filter>("all");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (result || !attemptId) return;
    api.attemptResult(attemptId).then(setResult).catch((e) => setError(e.message));
  }, [result, attemptId]);

  if (error) return <p className="text-alert text-sm">{error}</p>;
  if (!result) return <p className="text-ink/50">Loading result…</p>;

  const pct = Math.round(result.accuracy * 100);
  const filtered = result.results.filter((r) =>
    filter === "all" ? true : filter === "incorrect" ? !r.is_correct && !r.skipped : r.skipped
  );

  return (
    <div className="space-y-6">
      <div className="flex items-end justify-between flex-wrap gap-4">
        <div>
          <h1 className="font-display text-3xl font-semibold">Result</h1>
          <p className="text-ink/60 text-sm mt-1">
            Submitted {new Date(result.submitted_at).toLocaleString()}
            {result.auto_submitted && (
              <span className="text-amber ml-2">· auto-submitted at time limit</span>
            )}
          </p>
        </div>
        <Link to="/analytics" className="btn-ghost">
          See how this changes your analytics →
        </Link>
      </div>

      <div className="grid sm:grid-cols-4 gap-3">
        <div className="card p-4">
          <p className="label">Score</p>
          <p className="font-display text-3xl">
            {result.score}
            <span className="text-base text-ink/40"> / {result.total_questions}</span>
          </p>
        </div>
        <div className="card p-4">
          <p className="label">Accuracy</p>
          <p className={`font-display text-3xl ${pct >= 60 ? "text-clinicdark" : "text-alert"}`}>
            {pct}%
          </p>
        </div>
        <div className="card p-4">
          <p className="label">Correct / Incorrect</p>
          <p className="font-display text-3xl">
            {result.correct_count}
            <span className="text-base text-ink/40"> / {result.incorrect_count}</span>
          </p>
        </div>
        <div className="card p-4">
          <p className="label">Skipped</p>
          <p className="font-display text-3xl">{result.skipped_count}</p>
        </div>
      </div>

      <div className="flex gap-2">
        {(["all", "incorrect", "skipped"] as Filter[]).map((f) => (
          <button
            key={f}
            onClick={() => setFilter(f)}
            className={`px-3 py-1.5 rounded-md text-sm border transition-colors ${
              filter === f ? "bg-ink text-white border-ink" : "border-ink/15 hover:bg-ink/5"
            }`}
          >
            {f === "all" ? "All questions" : f === "incorrect" ? "Incorrect only" : "Skipped only"}
          </button>
        ))}
      </div>

      <div className="space-y-4">
        {filtered.map((r) => (
          <ResultCard key={r.question_id} r={r} index={result.results.indexOf(r)} />
        ))}
        {filtered.length === 0 && (
          <div className="card p-8 text-center text-ink/50 text-sm">
            Nothing in this category — nice work.
          </div>
        )}
      </div>
    </div>
  );
}
