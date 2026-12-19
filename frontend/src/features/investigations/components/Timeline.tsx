"use client";

import clsx from "clsx";
import { StatusBadge } from "@/components/feedback/StatusBadge";
import type { EventOut, FindingOut, LinkOut } from "@/lib/api/client";
import { formatTime } from "@/lib/formatTime";

const KIND_LABEL: Record<string, string> = { email: "Email", sign_in: "Sign-in", network: "Network" };
const kindLabel = (k: string) => KIND_LABEL[k] ?? k.replaceAll("_", " ");

function describe(e: EventOut) {
  const a = e.attributes as Record<string, unknown>;
  const ids = Object.fromEntries(
    Object.entries(e.identifiers).map(([k, v]) => [k, String(v).split(":").slice(1).join(":")]),
  );
  if (e.kind === "email") return `Message to ${ids.account_id ?? "unknown"}${a.subject ? `: “${a.subject}”` : ""}`;
  if (e.kind === "sign_in")
    return `${ids.account_id ?? "Unknown account"} sign-in ${a.outcome ?? ""} on ${ids.device_id ?? "unrecorded device"}${ids.session_id ? ` (session ${ids.session_id})` : ""}`;
  // Network and plugin-provided types: describe by device and what happened.
  const what = a.event_type ?? a.action ?? e.kind;
  return `${ids.device_id ?? ids.account_id ?? "Unknown source"}: ${String(what).replaceAll("_", " ")}${ids.session_id ? ` (session ${ids.session_id})` : ""}`;
}

export function Timeline({
  events,
  links,
  findings,
  selectedEventIds,
  onSelectEvent,
}: {
  events: EventOut[];
  links: LinkOut[];
  findings: FindingOut[];
  selectedEventIds: string[];
  onSelectEvent: (id: string) => void;
}) {
  const severity = new Map<string, string>();
  for (const f of findings) for (const id of f.event_ids) severity.set(id, f.severity);
  return (
    <ol className="relative space-y-2 border-l-2 border-line pl-5" aria-label="Events in time order">
      {events.map((e) => {
        const related = links.filter((l) => l.left.id === e.id || l.right.id === e.id);
        const selected = selectedEventIds.includes(e.id);
        return (
          <li key={e.id} className="relative">
            <span aria-hidden="true" className="absolute -left-[27px] top-3 h-3 w-3 rounded-full border-2 border-white bg-slate-400" />
            <button
              onClick={() => onSelectEvent(e.id)}
              aria-pressed={selected}
              className={clsx(
                "w-full rounded-lg border bg-panel p-3 text-left",
                selected ? "border-accent ring-2 ring-accent/20" : "border-line hover:border-slate-300",
              )}
            >
              <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
                <time dateTime={e.occurred_at}>{formatTime(e.occurred_at)}</time>
                <span className="rounded bg-slate-100 px-1.5">{kindLabel(e.kind)}</span>
                <span className="font-mono">{e.external_id}</span>
                {severity.has(e.id) && <StatusBadge status={severity.get(e.id)} />}
              </div>
              <p className="mt-1 text-sm">{describe(e)}</p>
              {related.length > 0 && (
                <ul className="mt-2 flex flex-wrap gap-1.5">
                  {related.map((l) => {
                    const other = l.left.id === e.id ? l.right : l.left;
                    return (
                      <li key={l.id} className="flex items-center gap-1 text-xs text-slate-600">
                        ↔ {other.external_id} <StatusBadge status={l.status} />
                      </li>
                    );
                  })}
                </ul>
              )}
            </button>
          </li>
        );
      })}
    </ol>
  );
}
