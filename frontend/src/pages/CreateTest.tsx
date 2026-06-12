import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { EXAM_TYPES, LANGUAGE_NAMES, type QuestionMeta, type TestSession } from "../types";

export default function CreateTest() {
  const navigate = useNavigate();
  const [meta, setMeta] = useState<QuestionMeta>({});
  const [examType, setExamType] = useState<string>("NEET_PG");
  const [difficulty, setDifficulty] = useState<string>("");
  const [language, setLanguage] = useState<string>("");
  const [subjects, setSubjects] = useState<string[]>([]);
  const [questionCount, setQuestionCount] = useState(20);
  const [durationMinutes, setDurationMinutes] = useState(25);
  const [error, setError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);

  useEffect(() => {
    api.questionMeta().then(setMeta).catch((e) => setError(e.message));
  }, []);

  const examMeta = meta[examType];
  const availableSubjects = useMemo(() => examMeta?.subjects ?? [], [examMeta]);
  const availableLanguages = useMemo(() => examMeta?.languages ?? [], [examMeta]);

  const toggleSubject = (s: string) =>
    setSubjects((prev) => (prev.includes(s) ? prev.filter((x) => x !== s) : [...prev, s]));

  async function startTest() {
    setCreating(true);
    setError(null);
    try {
      const session: TestSession = await api.createTest({
        exam_type: examType,
        question_count: questionCount,
        duration_minutes: durationMinutes,
        difficulty: difficulty || null,
        subjects,
        language: language || null,
      });
      // Pass the session to the runner so it doesn't refetch
      navigate(`/test/${session.test_id}`, { state: { session } });
    } catch (e: any) {
      setError(e.message);
    } finally {
      setCreating(false);
    }
  }

  return (
    <div className="max-w-2xl space-y-6">
      <div>
        <h1 className="font-display text-3xl font-semibold">Configure your mock test</h1>
        <p className="text-ink/60 text-sm mt-1">
          Questions are selected on the server when you start — the paper is locked from
          that moment.
        </p>
      </div>

      <div className="card p-6 space-y-6">
        <div>
          <label className="label">Exam</label>
          <div className="flex flex-wrap gap-2">
            {EXAM_TYPES.map((e) => (
              <button
                key={e}
                onClick={() => {
                  setExamType(e);
                  setSubjects([]);
                  setLanguage("");
                }}
                className={`px-3 py-1.5 rounded-md text-sm border transition-colors ${
                  examType === e
                    ? "bg-clinic text-white border-clinic"
                    : "border-ink/15 hover:bg-ink/5"
                }`}
              >
                {e.replace("_", " ")}
                {meta[e] && <span className="ml-1.5 opacity-60 text-xs">{meta[e].count}</span>}
              </button>
            ))}
          </div>
          {examMeta === undefined && Object.keys(meta).length > 0 && (
            <p className="text-xs text-amber mt-2">
              No questions loaded yet for this exam — import some from the question bank.
            </p>
          )}
        </div>

        {availableSubjects.length > 0 && (
          <div>
            <label className="label">Subjects (optional — all if none selected)</label>
            <div className="flex flex-wrap gap-2">
              {availableSubjects.map((s) => (
                <button
                  key={s}
                  onClick={() => toggleSubject(s)}
                  className={`px-3 py-1 rounded-full text-xs border transition-colors ${
                    subjects.includes(s)
                      ? "bg-clinicdark text-white border-clinicdark"
                      : "border-ink/15 hover:bg-ink/5"
                  }`}
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        {availableLanguages.length > 1 && (
          <div>
            <label className="label" htmlFor="language">
              Language
            </label>
            <select
              id="language"
              className="input max-w-xs"
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
            >
              <option value="">Any language</option>
              {availableLanguages.map((l) => (
                <option key={l} value={l}>
                  {LANGUAGE_NAMES[l] ?? l.toUpperCase()}
                </option>
              ))}
            </select>
            <p className="text-xs text-ink/40 mt-1">
              Previous-year NEET papers are available in multiple languages.
            </p>
          </div>
        )}

        <div className="grid sm:grid-cols-3 gap-4">
          <div>
            <label className="label" htmlFor="difficulty">
              Difficulty
            </label>
            <select
              id="difficulty"
              className="input"
              value={difficulty}
              onChange={(e) => setDifficulty(e.target.value)}
            >
              <option value="">Mixed</option>
              <option value="easy">Easy</option>
              <option value="medium">Medium</option>
              <option value="hard">Hard</option>
            </select>
          </div>
          <div>
            <label className="label" htmlFor="count">
              Questions
            </label>
            <input
              id="count"
              type="number"
              min={5}
              max={200}
              className="input"
              value={questionCount}
              onChange={(e) => setQuestionCount(Number(e.target.value))}
            />
          </div>
          <div>
            <label className="label" htmlFor="duration">
              Duration (min)
            </label>
            <input
              id="duration"
              type="number"
              min={5}
              max={240}
              className="input"
              value={durationMinutes}
              onChange={(e) => setDurationMinutes(Number(e.target.value))}
            />
          </div>
        </div>

        {error && <p className="text-alert text-sm">{error}</p>}

        <button className="btn-primary w-full" onClick={startTest} disabled={creating}>
          {creating ? "Generating paper…" : "Start timed test"}
        </button>
      </div>
    </div>
  );
}
