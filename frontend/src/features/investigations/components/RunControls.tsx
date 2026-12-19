"use client";

import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { StatusBadge } from "@/components/feedback/StatusBadge";
import type { RunOut, SourceOut } from "@/lib/api/client";
import { useStartRun } from "@/features/cases/api/caseQueries";

const STAGE_ORDER = ["agents", "verify", "model", "report"];
const STAGE_LABEL: Record<string, string> = {
  agents: "Source agents",
  verify: "Correlation and verification",
  report: "Report",
  model: "Local model explanations",
};

export function RunControls({
  caseId,
  sources,
  run,
  canRun,
  onStarted,
}: {
  caseId: string;
  sources: SourceOut[];
  run: RunOut | null;
  canRun: boolean;
  onStarted: (runId: string) => void;
}) {
  const [mode, setMode] = useState<"verified" | "baseline">("verified");
  const start = useStartRun(caseId);
  // One idempotency key per intent: a double click or retry returns the same run.
  const [key, setKey] = useState(() => crypto.randomUUID());

  const launch = async () => {
    const res = await start.mutateAsync({ sourceIds: sources.map((s) => s.id), mode, key });
    setKey(crypto.randomUUID());
    onStarted(res.run_id);
  };

  return (
    <section aria-labelledby="run-heading" className="rounded-lg border border-line bg-panel p-4">
      <h2 id="run-heading" className="font-semibold">
        Analysis
      </h2>
      {canRun && (
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <fieldset className="flex gap-3 text-sm">
            <legend className="sr-only">Mode</legend>
            <label className="flex items-center gap-1">
              <input type="radio" checked={mode === "verified"} onChange={() => setMode("verified")} />
              Verified
            </label>
            <label className="flex items-center gap-1">
              <input type="radio" checked={mode === "baseline"} onChange={() => setMode("baseline")} />
              Time-window baseline
            </label>
          </fieldset>
          <Button onClick={launch} disabled={sources.length === 0 || start.isPending}>
            {start.isPending ? "Starting…" : `Analyze ${sources.length} source${sources.length === 1 ? "" : "s"}`}
          </Button>
          {start.error && (
            <p role="alert" className="text-xs text-rejected">
              {start.error.message}
            </p>
          )}
        </div>
      )}
      {run ? <RunProgress run={run} /> : <p className="mt-3 text-sm text-slate-500">No analysis has run yet.</p>}
    </section>
  );
}

function RunProgress({ run }: { run: RunOut }) {
  const agents = (run.coverage?.agents ?? {}) as Record<string, string>;
  const notes = (run.stages?.notes ?? []) as string[];
  return (
    <div className="mt-4 space-y-3 text-sm" aria-live="polite">
      <div className="flex items-center gap-2">
        <StatusBadge status={run.state} />
        <span className="text-slate-600">
          {run.mode === "baseline" ? "Baseline run (time window only)" : "Verified run"} · config{" "}
          <code className="text-xs">{run.config_version}</code> · model {run.model_version}
        </span>
      </div>
      {run.state === "partial" && (
        <p className="rounded bg-amber-50 px-3 py-2 text-insufficient">
          This run is incomplete. Findings below are usable, but some stages did not finish.
        </p>
      )}
      {run.failure_reason && <p className="text-xs text-rejected">{run.failure_reason}</p>}
      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Stages</h3>
          <ul className="mt-1 space-y-1">
            {Object.entries(run.stages)
              .filter(([k]) => k !== "notes")
              .sort(([a], [b]) => STAGE_ORDER.indexOf(a) - STAGE_ORDER.indexOf(b))
              .map(([stage, state]) => (
                <li key={stage} className="flex items-center justify-between gap-2">
                  <span>{STAGE_LABEL[stage] ?? stage}</span>
                  <StatusBadge status={String(state) === "pending" ? "queued" : String(state)} />
                </li>
              ))}
          </ul>
        </div>
        <div>
          <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Source coverage</h3>
          <ul className="mt-1 space-y-1">
            {Object.entries(agents).map(([agent, state]) => (
              <li key={agent} className="flex items-center justify-between gap-2">
                <span>{agent.replace("_", "-")} records</span>
                <span className={state === "completed" ? "text-supported" : state === "failed" ? "text-rejected" : "text-slate-500"}>
                  {state === "not_provided" ? "not provided" : state}
                </span>
              </li>
            ))}
            {Object.keys(agents).length === 0 && <li className="text-slate-500">Waiting for agents…</li>}
          </ul>
        </div>
      </div>
      {notes.length > 0 && (
        <ul className="list-disc pl-5 text-xs text-slate-600">
          {notes.map((n, i) => (
            <li key={i}>{n}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
