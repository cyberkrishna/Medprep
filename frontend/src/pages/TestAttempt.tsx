import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useLocation, useNavigate, useParams } from "react-router-dom";
import { api } from "../api/client";
import type { QuestionPublic, TestSession } from "../types";

interface AnswerState {
  selected: string[];
  marked: boolean;
}

function formatClock(seconds: number) {
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

const TYPE_LABELS: Record<string, string> = {
  single_correct: "Single correct",
  multiple_correct: "Multiple correct — select all that apply",
  assertion_reason: "Assertion–Reason",
  clinical_scenario: "Clinical scenario",
  image_based: "Image-based",
};

export default function TestAttempt() {
  const { testId } = useParams<{ testId: string }>();
  const location = useLocation();
  const navigate = useNavigate();

  const [session, setSession] = useState<TestSession | null>(
    (location.state as { session?: TestSession } | null)?.session ?? null
  );
  const [answers, setAnswers] = useState<Record<string, AnswerState>>({});
  const [index, setIndex] = useState(0);
  const [remaining, setRemaining] = useState<number | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const submittedRef = useRef(false);

  // Resume after refresh
  useEffect(() => {
    if (session || !testId) return;
    api
      .getTest(testId)
      .then(setSession)
      .catch((e) => setError(e.message));
  }, [session, testId]);

  const questions: QuestionPublic[] = session?.questions ?? [];
  const current = questions[index];

  const doSubmit = useCallback(async () => {
    if (!session || submittedRef.current) return;
    submittedRef.current = true;
    setSubmitting(true);
    try {
      const payload = questions.map((q) => ({
        question_id: q.question_id,
        selected: answers[q.question_id]?.selected ?? [],
        marked_for_review: answers[q.question_id]?.marked ?? false,
      }));
      const result = await api.submitTest(session.test_id, payload);
      navigate(`/results/${result.attempt_id}`, { state: { result }, replace: true });
    } catch (e: any) {
      submittedRef.current = false;
      setSubmitting(false);
      setError(e.message);
    }
  }, [session, questions, answers, navigate]);

  // Countdown driven by the server-issued end_time, not a local duration
  useEffect(() => {
    if (!session) return;
    const end = new Date(session.end_time).getTime();
    const tick = () => {
      const left = Math.max(0, Math.floor((end - Date.now()) / 1000));
      setRemaining(left);
      if (left === 0) doSubmit();
    };
    tick();
    const id = setInterval(tick, 1000);
    return () => clearInterval(id);
  }, [session, doSubmit]);

  const toggleOption = (key: string) => {
    if (!current) return;
    setAnswers((prev) => {
      const cur = prev[current.question_id] ?? { selected: [], marked: false };
      let selected: string[];
      if (current.question_type === "multiple_correct") {
        selected = cur.selected.includes(key)
          ? cur.selected.filter((k) => k !== key)
          : [...cur.selected, key];
      } else {
        selected = cur.selected.includes(key) ? [] : [key];
      }
      return { ...prev, [current.question_id]: { ...cur, selected } };
    });
  };

  const toggleMark = () => {
    if (!current) return;
    setAnswers((prev) => {
      const cur = prev[current.question_id] ?? { selected: [], marked: false };
      return { ...prev, [current.question_id]: { ...cur, marked: !cur.marked } };
    });
  };

  const counts = useMemo(() => {
    let answered = 0,
      marked = 0;
    for (const q of questions) {
      const a = answers[q.question_id];
      if (a?.selected.length) answered++;
      if (a?.marked) marked++;
    }
    return { answered, marked, unanswered: questions.length - answered };
  }, [questions, answers]);

  if (error && !session) {
    return (
      <div className="min-h-screen grid place-items-center">
        <div className="card p-8 text-center">
          <p className="text-alert text-sm mb-4">{error}</p>
          <button className="btn-ghost" onClick={() => navigate("/")}>
            Back to dashboard
          </button>
        </div>
      </div>
    );
  }
  if (!session || !current) {
    return <div className="min-h-screen grid place-items-center text-ink/50">Loading test…</div>;
  }

  const state = answers[current.question_id] ?? { selected: [], marked: false };
  const lowTime = remaining !== null && remaining <= 120;

  return (
    <div className="min-h-screen flex flex-col">
      {/* Top bar */}
      <header className="bg-white border-b border-ink/10 sticky top-0 z-10">
        <div className="max-w-6xl mx-auto px-4 h-14 flex items-center gap-4">
          <span className="font-mono text-xs bg-clinic/10 text-clinicdark px-2 py-1 rounded">
            {session.exam_type}
          </span>
          <span className="text-sm text-ink/60">
            Question {index + 1} of {questions.length}
          </span>
          <div className="ml-auto flex items-center gap-4">
            <span
              className={`font-mono text-lg tabular-nums ${
                lowTime ? "text-alert animate-pulse" : "text-ink"
              }`}
              aria-live={lowTime ? "assertive" : "off"}
            >
              {remaining !== null ? formatClock(remaining) : "--:--"}
            </span>
            <button className="btn-primary" onClick={doSubmit} disabled={submitting}>
              {submitting ? "Submitting…" : "Submit test"}
            </button>
          </div>
        </div>
      </header>

      <div className="flex-1 max-w-6xl mx-auto w-full px-4 py-6 grid lg:grid-cols-[1fr_240px] gap-6">
        {/* Question area */}
        <div className="card p-6">
          <div className="flex items-center gap-3 mb-4">
            <span className="text-xs font-mono uppercase tracking-wider text-ink/50">
              {TYPE_LABELS[current.question_type]}
            </span>
            <span className="text-xs text-ink/40">
              {current.subject} · {current.topic} · {current.difficulty}
              {current.year ? ` · NEET ${current.year}` : ""}
            </span>
            <button
              onClick={toggleMark}
              className={`ml-auto text-xs px-2.5 py-1 rounded-full border transition-colors ${
                state.marked
                  ? "bg-amber/10 border-amber text-amber"
                  : "border-ink/15 text-ink/50 hover:bg-ink/5"
              }`}
            >
              {state.marked ? "Marked for review" : "Mark for review"}
            </button>
          </div>

          {current.assertion && current.reason ? (
            <div className="space-y-2 mb-4 text-[15px] leading-relaxed">
              <p>
                <strong>Assertion:</strong> {current.assertion}
              </p>
              <p>
                <strong>Reason:</strong> {current.reason}
              </p>
              {current.question_text && <p>{current.question_text}</p>}
            </div>
          ) : (
            <p className="text-[15px] leading-relaxed mb-4 whitespace-pre-wrap">
              {current.question_text}
            </p>
          )}

          {current.image_url && (
            <img
              src={current.image_url}
              alt="Question reference image"
              className="max-h-80 rounded-md border border-ink/10 mb-4"
            />
          )}

          <div className="space-y-2">
            {current.options.map((opt) => {
              const chosen = state.selected.includes(opt.key);
              return (
                <button
                  key={opt.key}
                  onClick={() => toggleOption(opt.key)}
                  className={`w-full text-left flex gap-3 items-start rounded-md border px-4 py-3 text-sm transition-colors ${
                    chosen
                      ? "border-clinic bg-clinic/5 ring-1 ring-clinic"
                      : "border-ink/15 hover:bg-ink/[0.03]"
                  }`}
                >
                  <span
                    className={`font-mono text-xs mt-0.5 w-5 h-5 grid place-items-center rounded ${
                      chosen ? "bg-clinic text-white" : "bg-ink/5 text-ink/60"
                    }`}
                  >
                    {opt.key}
                  </span>
                  <span>{opt.text}</span>
                </button>
              );
            })}
          </div>

          <div className="flex justify-between mt-6">
            <button
              className="btn-ghost"
              onClick={() => setIndex((i) => Math.max(0, i - 1))}
              disabled={index === 0}
            >
              ← Previous
            </button>
            <button
              className="btn-ghost"
              onClick={() => setIndex((i) => Math.min(questions.length - 1, i + 1))}
              disabled={index === questions.length - 1}
            >
              Next →
            </button>
          </div>
          {error && <p className="text-alert text-sm mt-4">{error}</p>}
        </div>

        {/* Palette */}
        <aside className="card p-4 h-fit lg:sticky lg:top-20">
          <p className="label">Question palette</p>
          <div className="grid grid-cols-6 lg:grid-cols-5 gap-1.5 mb-4">
            {questions.map((q, i) => {
              const a = answers[q.question_id];
              const isCurrent = i === index;
              let cls = "bg-ink/5 text-ink/60"; // unanswered
              if (a?.selected.length) cls = "bg-clinic text-white";
              if (a?.marked) cls = "bg-amber text-white";
              return (
                <button
                  key={q.question_id}
                  onClick={() => setIndex(i)}
                  className={`h-8 rounded text-xs font-mono transition-shadow ${cls} ${
                    isCurrent ? "ring-2 ring-ink/60" : ""
                  }`}
                  aria-label={`Go to question ${i + 1}`}
                >
                  {i + 1}
                </button>
              );
            })}
          </div>
          <dl className="text-xs space-y-1 text-ink/60">
            <div className="flex justify-between">
              <dt>Answered</dt>
              <dd className="font-mono">{counts.answered}</dd>
            </div>
            <div className="flex justify-between">
              <dt>Marked for review</dt>
              <dd className="font-mono">{counts.marked}</dd>
            </div>
            <div className="flex justify-between">
              <dt>Unanswered</dt>
              <dd className="font-mono">{counts.unanswered}</dd>
            </div>
          </dl>
        </aside>
      </div>
    </div>
  );
}
