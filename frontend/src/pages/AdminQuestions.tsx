import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import { EXAM_TYPES } from "../types";

interface AdminQuestion {
  question_id: string;
  question_text: string;
  options: { key: string; text: string }[];
  correct_answers: string[];
  explanation: string;
  exam_type: string;
  subject: string;
  topic: string;
  subtopic: string;
  difficulty: string;
  question_type: string;
  is_deleted: boolean;
}

const EMPTY_FORM = {
  question_text: "",
  option_a: "",
  option_b: "",
  option_c: "",
  option_d: "",
  option_e: "",
  correct_answers: "A",
  explanation: "",
  exam_type: "NEET_PG",
  subject: "",
  topic: "",
  subtopic: "",
  difficulty: "medium",
  question_type: "single_correct",
};

export default function AdminQuestions() {
  const [items, setItems] = useState<AdminQuestion[]>([]);
  const [total, setTotal] = useState(0);
  const [filters, setFilters] = useState({ exam_type: "", q: "" });
  const [form, setForm] = useState({ ...EMPTY_FORM });
  const [editingId, setEditingId] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [importReport, setImportReport] = useState<{
    inserted: number;
    failed: number;
    errors: { row: number; error: string }[];
  } | null>(null);

  const load = useCallback(async () => {
    try {
      const params: Record<string, string> = { limit: "25" };
      if (filters.exam_type) params.exam_type = filters.exam_type;
      if (filters.q) params.q = filters.q;
      const data = await api.searchQuestions(params);
      setItems(data.items);
      setTotal(data.total);
    } catch (e: any) {
      setError(e.message);
    }
  }, [filters]);

  useEffect(() => {
    load();
  }, [load]);

  function set<K extends keyof typeof EMPTY_FORM>(key: K, value: string) {
    setForm((f) => ({ ...f, [key]: value }));
  }

  function buildPayload() {
    const optionEntries = (["a", "b", "c", "d", "e"] as const)
      .map((k, i) => ({ key: String.fromCharCode(65 + i), text: form[`option_${k}`].trim() }))
      .filter((o) => o.text);
    return {
      question_text: form.question_text,
      options: optionEntries,
      correct_answers: form.correct_answers
        .split(/[|,]/)
        .map((s) => s.trim().toUpperCase())
        .filter(Boolean),
      explanation: form.explanation,
      exam_type: form.exam_type,
      subject: form.subject,
      topic: form.topic,
      subtopic: form.subtopic,
      difficulty: form.difficulty,
      question_type: form.question_type,
    };
  }

  async function save() {
    setError(null);
    setMessage(null);
    try {
      if (editingId) {
        await api.updateQuestion(editingId, buildPayload());
        setMessage("Question updated.");
      } else {
        await api.createQuestion(buildPayload());
        setMessage("Question created.");
      }
      setForm({ ...EMPTY_FORM });
      setEditingId(null);
      load();
    } catch (e: any) {
      setError(e.message);
    }
  }

  function startEdit(q: AdminQuestion) {
    setEditingId(q.question_id);
    const byKey = Object.fromEntries(q.options.map((o) => [o.key, o.text]));
    setForm({
      question_text: q.question_text,
      option_a: byKey.A ?? "",
      option_b: byKey.B ?? "",
      option_c: byKey.C ?? "",
      option_d: byKey.D ?? "",
      option_e: byKey.E ?? "",
      correct_answers: q.correct_answers.join("|"),
      explanation: q.explanation,
      exam_type: q.exam_type,
      subject: q.subject,
      topic: q.topic,
      subtopic: q.subtopic ?? "",
      difficulty: q.difficulty,
      question_type: q.question_type,
    });
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  async function remove(id: string) {
    if (!window.confirm("Soft-delete this question? It will stop appearing in new tests.")) return;
    await api.deleteQuestion(id);
    load();
  }

  async function onImportFile(file: File | undefined) {
    if (!file) return;
    setError(null);
    setImportReport(null);
    try {
      const report = await api.importQuestions(file);
      setImportReport(report);
      load();
    } catch (e: any) {
      setError(e.message);
    }
  }

  return (
    <div className="space-y-8">
      <div>
        <h1 className="font-display text-3xl font-semibold">Question bank</h1>
        <p className="text-ink/60 text-sm mt-1">{total} questions in the active bank.</p>
      </div>

      {/* Bulk import */}
      <div className="card p-5">
        <p className="label">Bulk import (CSV or XLSX)</p>
        <p className="text-sm text-ink/60 mb-3">
          Columns: question_text, option_a–option_e, correct_answers (A or A|C), explanation,
          exam_type, subject, topic, subtopic, difficulty, question_type, tags, year, image_url,
          assertion, reason. A sample file is in <code className="font-mono text-xs">seed/sample_questions.csv</code>.
        </p>
        <input
          type="file"
          accept=".csv,.xlsx"
          onChange={(e) => onImportFile(e.target.files?.[0])}
          className="text-sm"
        />
        {importReport && (
          <div className="mt-3 text-sm">
            <p className="text-clinicdark">
              Imported {importReport.inserted} question{importReport.inserted === 1 ? "" : "s"}
              {importReport.failed > 0 && (
                <span className="text-alert"> — {importReport.failed} rows failed</span>
              )}
            </p>
            {importReport.errors.slice(0, 5).map((er) => (
              <p key={er.row} className="text-xs text-alert font-mono mt-1">
                Row {er.row}: {er.error}
              </p>
            ))}
          </div>
        )}
      </div>

      {/* Create / edit form */}
      <div className="card p-5 space-y-4">
        <p className="label">{editingId ? "Edit question" : "Create question"}</p>
        <textarea
          className="input min-h-20"
          placeholder="Question text (or stem for clinical scenarios)"
          value={form.question_text}
          onChange={(e) => set("question_text", e.target.value)}
        />
        <div className="grid sm:grid-cols-2 gap-3">
          {(["a", "b", "c", "d", "e"] as const).map((k) => (
            <input
              key={k}
              className="input"
              placeholder={`Option ${k.toUpperCase()}${k === "e" ? " (optional)" : ""}`}
              value={form[`option_${k}`]}
              onChange={(e) => set(`option_${k}`, e.target.value)}
            />
          ))}
          <input
            className="input"
            placeholder="Correct answers, e.g. A or A|C"
            value={form.correct_answers}
            onChange={(e) => set("correct_answers", e.target.value)}
          />
        </div>
        <textarea
          className="input min-h-16"
          placeholder="Explanation shown after submission"
          value={form.explanation}
          onChange={(e) => set("explanation", e.target.value)}
        />
        <div className="grid sm:grid-cols-3 lg:grid-cols-6 gap-3">
          <select className="input" value={form.exam_type} onChange={(e) => set("exam_type", e.target.value)}>
            {EXAM_TYPES.map((x) => (
              <option key={x} value={x}>{x}</option>
            ))}
          </select>
          <input className="input" placeholder="Subject" value={form.subject} onChange={(e) => set("subject", e.target.value)} />
          <input className="input" placeholder="Topic" value={form.topic} onChange={(e) => set("topic", e.target.value)} />
          <input className="input" placeholder="Subtopic" value={form.subtopic} onChange={(e) => set("subtopic", e.target.value)} />
          <select className="input" value={form.difficulty} onChange={(e) => set("difficulty", e.target.value)}>
            <option value="easy">Easy</option>
            <option value="medium">Medium</option>
            <option value="hard">Hard</option>
          </select>
          <select className="input" value={form.question_type} onChange={(e) => set("question_type", e.target.value)}>
            <option value="single_correct">Single correct</option>
            <option value="multiple_correct">Multiple correct</option>
            <option value="assertion_reason">Assertion–Reason</option>
            <option value="clinical_scenario">Clinical scenario</option>
            <option value="image_based">Image-based</option>
          </select>
        </div>
        <div className="flex gap-3 items-center">
          <button className="btn-primary" onClick={save}>
            {editingId ? "Save changes" : "Add to bank"}
          </button>
          {editingId && (
            <button
              className="btn-ghost"
              onClick={() => {
                setEditingId(null);
                setForm({ ...EMPTY_FORM });
              }}
            >
              Cancel edit
            </button>
          )}
          {message && <span className="text-sm text-clinicdark">{message}</span>}
          {error && <span className="text-sm text-alert">{error}</span>}
        </div>
      </div>

      {/* Search + list */}
      <div className="space-y-3">
        <div className="flex gap-3 flex-wrap">
          <select
            className="input max-w-44"
            value={filters.exam_type}
            onChange={(e) => setFilters((f) => ({ ...f, exam_type: e.target.value }))}
          >
            <option value="">All exams</option>
            {EXAM_TYPES.map((x) => (
              <option key={x} value={x}>{x}</option>
            ))}
          </select>
          <input
            className="input max-w-xs"
            placeholder="Search question text…"
            value={filters.q}
            onChange={(e) => setFilters((f) => ({ ...f, q: e.target.value }))}
          />
        </div>
        <div className="card divide-y divide-ink/5">
          {items.map((q) => (
            <div key={q.question_id} className="px-4 py-3 flex items-start gap-4">
              <div className="flex-1 min-w-0">
                <p className="text-sm truncate">{q.question_text}</p>
                <p className="text-xs text-ink/40 mt-0.5">
                  {q.exam_type} · {q.subject} · {q.topic} · {q.difficulty} · {q.question_type}
                </p>
              </div>
              <button className="btn-ghost text-xs px-2.5 py-1" onClick={() => startEdit(q)}>
                Edit
              </button>
              <button
                className="btn-ghost text-xs px-2.5 py-1 text-alert border-alert/30"
                onClick={() => remove(q.question_id)}
              >
                Delete
              </button>
            </div>
          ))}
          {items.length === 0 && (
            <div className="p-8 text-center text-ink/50 text-sm">
              No questions match. Import a CSV above to get started.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
