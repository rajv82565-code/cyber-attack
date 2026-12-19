"use client";

import Link from "next/link";
import { AsyncPanel } from "@/components/feedback/AsyncPanel";
import { formatTime } from "@/lib/formatTime";
import { useCaseList, useDashboard } from "@/features/cases/api/caseQueries";

export function DashboardScreen() {
  const counts = useDashboard();
  const recent = useCaseList();
  const tiles = [
    { label: "Open cases", value: counts.data?.open_cases, href: "/cases?status=open" },
    { label: "Cases waiting for review", value: counts.data?.cases_awaiting_review, href: "/cases" },
    { label: "Incomplete runs", value: counts.data?.incomplete_runs, href: "/cases" },
  ];
  return (
    <div className="space-y-6">
      <h1 className="text-xl font-semibold tracking-tight">Dashboard</h1>
      <div className="grid gap-3 sm:grid-cols-3">
        {tiles.map((t) => (
          <Link
            key={t.label}
            href={t.href}
            className="rounded-lg border border-line bg-panel p-4 hover:border-accent"
          >
            <p className="text-sm text-slate-600">{t.label}</p>
            <p className="mt-1 text-3xl font-semibold tabular-nums">
              {counts.isLoading ? "…" : (t.value ?? "–")}
            </p>
          </Link>
        ))}
      </div>
      <section aria-labelledby="recent-heading">
        <h2 id="recent-heading" className="mb-2 text-sm font-semibold text-slate-700">
          Recent cases
        </h2>
        <AsyncPanel
          isLoading={recent.isLoading}
          error={recent.error}
          data={recent.data}
          onRetry={() => recent.refetch()}
          isEmpty={(d) => d.items.length === 0}
          empty={
            <>
              No cases yet. <Link className="text-accent underline" href="/cases">Create one</Link>.
            </>
          }
        >
          {(page) => (
            <ul className="divide-y divide-line rounded-lg border border-line bg-panel">
              {page.items.slice(0, 8).map((c) => (
                <li key={c.id}>
                  <Link href={`/cases/${c.id}`} className="flex items-center gap-3 px-4 py-2.5 hover:bg-slate-50">
                    <span className="font-medium">{c.title}</span>
                    <span className="rounded bg-slate-100 px-1.5 py-0.5 text-xs text-slate-600">
                      {c.status.replace("_", " ")}
                    </span>
                    <span className="ml-auto text-xs text-slate-500">{formatTime(c.created_at)}</span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </AsyncPanel>
      </section>
    </div>
  );
}
