import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../api/client";
import type { Analytics as AnalyticsData, BucketAccuracy } from "../types";

const CLINIC = "#0e7a6a";
const ALERT = "#c2452d";

function pct(v: number) {
  return Math.round(v * 100);
}

function AccuracyBars({ title, data }: { title: string; data: BucketAccuracy[] }) {
  return (
    <div className="card p-5">
      <p className="label">{title}</p>
      {data.length === 0 ? (
        <p className="text-sm text-ink/40">No data yet.</p>
      ) : (
        <ResponsiveContainer width="100%" height={Math.max(120, data.length * 34)}>
          <BarChart data={data} layout="vertical" margin={{ left: 8, right: 24 }}>
            <XAxis type="number" domain={[0, 100]} tickFormatter={(v) => `${v}%`} fontSize={11} />
            <YAxis type="category" dataKey="name" width={120} fontSize={11} />
            <Tooltip
              formatter={(v: number) => [`${v}%`, "Accuracy"]}
              labelFormatter={(label) => {
                const row = data.find((d) => d.name === label);
                return `${label} — ${row?.correct}/${row?.attempted} correct`;
              }}
            />
            <Bar dataKey={(d: BucketAccuracy) => pct(d.accuracy)} radius={[0, 4, 4, 0]}>
              {data.map((d) => (
                <Cell key={d.name} fill={d.accuracy < 0.6 ? ALERT : CLINIC} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      )}
    </div>
  );
}

export default function Analytics() {
  const [data, setData] = useState<AnalyticsData | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.analytics().then(setData).catch((e) => setError(e.message));
  }, []);

  if (error) return <p className="text-alert text-sm">{error}</p>;
  if (!data) return <p className="text-ink/50">Crunching your numbers…</p>;

  const trendData = data.trend.map((t, i) => ({
    n: i + 1,
    accuracy: pct(t.accuracy),
    date: new Date(t.submitted_at).toLocaleDateString(),
  }));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-3xl font-semibold">Performance analytics</h1>
        <p className="text-ink/60 text-sm mt-1">
          Built from every question you've answered across {data.trend.length} attempt
          {data.trend.length === 1 ? "" : "s"}.
        </p>
      </div>

      <div className="grid sm:grid-cols-3 gap-3">
        <div className="card p-4">
          <p className="label">Questions answered</p>
          <p className="font-display text-3xl">{data.overall_attempted}</p>
        </div>
        <div className="card p-4">
          <p className="label">Overall accuracy</p>
          <p
            className={`font-display text-3xl ${
              data.overall_accuracy >= 0.6 ? "text-clinicdark" : "text-alert"
            }`}
          >
            {pct(data.overall_accuracy)}%
          </p>
        </div>
        <div className="card p-4">
          <p className="label">Weak topics flagged</p>
          <p className="font-display text-3xl text-alert">{data.weak_topics.length}</p>
        </div>
      </div>

      {/* Weak topics — the headline insight */}
      <div className="card p-5 border-l-4 border-l-alert">
        <p className="label">Weak topics — accuracy under 60% with 5+ attempts</p>
        {data.weak_topics.length === 0 ? (
          <p className="text-sm text-ink/50">
            None flagged yet. Topics appear here once you've attempted them at least 5 times
            with accuracy below 60%.
          </p>
        ) : (
          <ul className="divide-y divide-ink/5">
            {data.weak_topics.map((t) => (
              <li key={t.name} className="py-2 flex items-center gap-4 text-sm">
                <span className="font-medium">{t.name}</span>
                <span className="text-alert font-mono text-xs">{pct(t.accuracy)}%</span>
                <span className="ml-auto text-xs text-ink/40">
                  {t.correct}/{t.attempted} correct
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>

      {trendData.length > 1 && (
        <div className="card p-5">
          <p className="label">Accuracy trend across attempts</p>
          <ResponsiveContainer width="100%" height={220}>
            <LineChart data={trendData} margin={{ left: 0, right: 16, top: 8 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#10231f14" />
              <XAxis dataKey="n" fontSize={11} label={{ value: "Attempt", position: "insideBottom", offset: -2, fontSize: 11 }} />
              <YAxis domain={[0, 100]} tickFormatter={(v) => `${v}%`} fontSize={11} />
              <Tooltip formatter={(v: number) => [`${v}%`, "Accuracy"]} labelFormatter={(n) => trendData[Number(n) - 1]?.date ?? ""} />
              <Line type="monotone" dataKey="accuracy" stroke={CLINIC} strokeWidth={2} dot={{ r: 3 }} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}

      <div className="grid lg:grid-cols-2 gap-6">
        <AccuracyBars title="Subject-wise accuracy" data={data.subject_accuracy} />
        <AccuracyBars title="Difficulty-wise accuracy" data={data.difficulty_accuracy} />
      </div>

      <AccuracyBars title="Topic-wise accuracy" data={data.topic_accuracy} />
    </div>
  );
}
