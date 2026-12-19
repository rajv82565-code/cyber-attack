"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { AsyncPanel } from "@/components/feedback/AsyncPanel";
import { DataTable } from "@/components/ui/DataTable";
import { api, type VariantResult } from "@/lib/api/client";

const METRICS: { key: keyof VariantResult; label: string }[] = [
  { key: "precision", label: "Link precision" },
  { key: "recall", label: "Link recall" },
  { key: "f1", label: "F1" },
  { key: "false_positive_rate", label: "False positive rate" },
  { key: "review_rate", label: "Review rate" },
];
const COLORS: Record<string, string> = { A: "#94a3b8", C: "#2f5bea", D: "#0f7b4b" };

const pct = (v: number | null | undefined) => (v === null || v === undefined ? "unavailable" : `${(v * 100).toFixed(1)}%`);

// Experimental results only. Kept separate from live case counts.
export function EvaluationScreen() {
  const [split, setSplit] = useState<"test" | "development">("test");
  const q = useQuery({ queryKey: ["evaluation", split], queryFn: () => api.evaluation(split), staleTime: Infinity });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Evaluation</h1>
          <p className="text-sm text-slate-600">
            Does independent verification reduce false links while keeping genuine ones?
          </p>
        </div>
        <label className="text-sm">
          Split{" "}
          <select
            value={split}
            onChange={(e) => setSplit(e.target.value as typeof split)}
            className="ml-1 rounded-md border border-line bg-panel px-2 py-1"
          >
            <option value="test">Held-out test</option>
            <option value="development">Development</option>
          </select>
        </label>
      </div>
      <AsyncPanel isLoading={q.isLoading} error={q.error} data={q.data} onRetry={() => q.refetch()}>
        {(r) => {
          const ids = Object.keys(r.variants);
          const chart = METRICS.map((m) => ({
            metric: m.label,
            ...Object.fromEntries(ids.map((id) => [id, (r.variants[id]![m.key] as number | null) ?? 0])),
          }));
          const families = Object.keys(r.variants.D?.by_family ?? {});
          return (
            <>
              <p className="rounded-md bg-amber-50 px-3 py-2 text-sm text-insufficient">{r.note}</p>
              <p className="text-xs text-slate-500">
                {r.dataset} · {r.split} split · {r.cases} cases · window {r.window_minutes} min. Label: {r.label_definition}
              </p>
              <div className="grid gap-5 lg:grid-cols-[1fr_1fr]">
                <div className="rounded-lg border border-line bg-panel p-4">
                  <h2 className="mb-2 font-semibold">Variants compared on the same cases</h2>
                  <div className="h-72" role="img" aria-label="Bar chart of metrics per variant; the table lists the same values.">
                    <ResponsiveContainer>
                      <BarChart data={chart}>
                        <CartesianGrid strokeDasharray="3 3" vertical={false} />
                        <XAxis dataKey="metric" tick={{ fontSize: 11 }} />
                        <YAxis domain={[0, 1]} tickFormatter={(v) => `${Math.round(v * 100)}%`} tick={{ fontSize: 11 }} />
                        <Tooltip formatter={(v: number) => `${(v * 100).toFixed(1)}%`} />
                        <Legend />
                        {ids.map((id) => (
                          <Bar key={id} dataKey={id} name={`${id}: ${r.variants[id]!.name}`} fill={COLORS[id] ?? "#64748b"} />
                        ))}
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>
                <div className="space-y-3">
                  <DataTable<string>
                    caption="Metrics per variant"
                    rows={ids}
                    rowKey={(id) => id}
                    columns={[
                      { key: "v", header: "Variant", render: (id) => <span><b>{id}</b> {r.variants[id]!.name}</span> },
                      ...METRICS.map((m) => ({
                        key: m.key,
                        header: m.label,
                        render: (id: string) => pct(r.variants[id]![m.key] as number | null),
                      })),
                    ]}
                  />
                  <DataTable<string>
                    caption="Raw counts per variant"
                    rows={ids}
                    rowKey={(id) => id}
                    columns={[
                      { key: "v", header: "Variant", render: (id) => <b>{id}</b> },
                      ...["true_positive", "false_positive", "false_negative", "true_negative", "evaluated_pairs"].map((c) => ({
                        key: c,
                        header: c.replaceAll("_", " "),
                        render: (id: string) => r.variants[id]!.counts[c] ?? 0,
                      })),
                    ]}
                  />
                  <ul className="text-xs text-slate-600">
                    {Object.entries(r.not_run).map(([id, why]) => (
                      <li key={id}>
                        <b>{id}</b> not run: {why}
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
              <section className="rounded-lg border border-line bg-panel p-4">
                <h2 className="font-semibold">Where verification (D) helps and where it misses</h2>
                <p className="mb-2 text-sm text-slate-600">
                  Compare with A to see which false links D removes, and which true links it sends to review instead.
                </p>
                <DataTable<string>
                  caption="Counts by scenario family for variants A and D"
                  rows={families}
                  rowKey={(f) => f}
                  columns={[
                    { key: "f", header: "Scenario family", render: (f) => f.replaceAll("_", " ") },
                    ...(["A", "D"] as const).flatMap((v) => [
                      { key: `${v}fp`, header: `${v} false links`, render: (f: string) => r.variants[v]?.by_family[f]?.false_positive ?? 0 },
                      { key: `${v}fn`, header: `${v} missed links`, render: (f: string) => r.variants[v]?.by_family[f]?.false_negative ?? 0 },
                    ]),
                  ]}
                />
              </section>
            </>
          );
        }}
      </AsyncPanel>
    </div>
  );
}
