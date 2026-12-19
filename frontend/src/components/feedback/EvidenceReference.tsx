"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "@/lib/api/client";
import { formatTime } from "@/lib/formatTime";
import { AsyncPanel } from "@/components/feedback/AsyncPanel";

// Opens a permitted excerpt of the original record. Uploaded content is rendered as escaped
// text (React escapes by default); links inside it are never made clickable.
export function EvidenceReference({
  caseId,
  eventId,
  label,
  defaultOpen = false,
}: {
  caseId: string;
  eventId: string;
  label: string;
  defaultOpen?: boolean;
}) {
  const [open, setOpen] = useState(defaultOpen);
  const query = useQuery({
    queryKey: ["cases", caseId, "events", eventId],
    queryFn: () => api.events.get(caseId, eventId),
    enabled: open,
    staleTime: 60_000,
  });
  return (
    <div className="rounded-md border border-line bg-panel">
      <button
        className="flex w-full items-center justify-between px-3 py-2 text-left text-sm font-medium"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        <span>{label}</span>
        <span aria-hidden="true" className="text-slate-400">
          {open ? "▾" : "▸"}
        </span>
      </button>
      {open && (
        <div className="border-t border-line px-3 py-2">
          <AsyncPanel
            isLoading={query.isLoading}
            error={query.error}
            data={query.data}
            onRetry={() => query.refetch()}
          >
            {(d) => (
              <div className="space-y-2 text-xs">
                <p className="text-slate-500">
                  {d.source_filename ?? "Unknown source"} · {refLabel(d.event.source_ref)} ·{" "}
                  {formatTime(d.event.occurred_at)} (recorded as{" "}
                  <code>{d.event.original_timestamp}</code>)
                </p>
                {d.available ? (
                  <pre className="max-h-56 overflow-auto whitespace-pre-wrap break-words rounded bg-slate-900 p-2 font-mono text-[11px] text-slate-100">
                    {d.excerpt}
                  </pre>
                ) : (
                  <p className="rounded bg-amber-50 p-2 text-insufficient">
                    The original record is no longer available (expired under the retention
                    policy). The normalized fields below are still shown.
                  </p>
                )}
                <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5">
                  {Object.entries(d.event.identifiers).map(([k, v]) => (
                    <div key={k} className="contents">
                      <dt className="text-slate-500">{k}</dt>
                      <dd className="font-mono">{String(v).split(":").slice(1).join(":")}</dd>
                    </div>
                  ))}
                </dl>
              </div>
            )}
          </AsyncPanel>
        </div>
      )}
    </div>
  );
}

function refLabel(ref: Record<string, unknown>) {
  if (typeof ref.row === "number") return `row ${ref.row}`;
  return "text range";
}
