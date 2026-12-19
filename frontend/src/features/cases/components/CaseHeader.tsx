"use client";

import type { CaseDetail, RunOut } from "@/lib/api/client";
import { formatTime } from "@/lib/formatTime";
import { StatusBadge } from "@/components/feedback/StatusBadge";

// Stays visible across tabs: title, run selector and completion status.
export function CaseHeader({
  detail,
  runs,
  run,
  onSelectRun,
}: {
  detail: CaseDetail;
  runs: RunOut[];
  run: RunOut | null;
  onSelectRun: (id: string) => void;
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4 pb-4">
      <div>
        <p className="font-mono text-xs text-slate-500">{detail.id}</p>
        <h1 className="text-xl font-semibold tracking-tight">{detail.title}</h1>
        {detail.description && <p className="text-sm text-slate-600">{detail.description}</p>}
        <p className="mt-1 text-xs text-slate-500">
          Your access: <span className="font-medium">{detail.my_permission}</span>
        </p>
      </div>
      <div className="flex items-center gap-3">
        <label className="text-sm text-slate-600" htmlFor="run-select">
          Run
        </label>
        <select
          id="run-select"
          className="rounded-md border border-line bg-panel px-2 py-1.5 text-sm"
          value={run?.id ?? ""}
          onChange={(e) => onSelectRun(e.target.value)}
          disabled={runs.length === 0}
        >
          {runs.length === 0 && <option value="">No runs yet</option>}
          {runs.map((r) => (
            <option key={r.id} value={r.id}>
              {formatTime(r.created_at)} · {r.mode}
            </option>
          ))}
        </select>
        {run && <StatusBadge status={run.state} />}
      </div>
    </div>
  );
}
