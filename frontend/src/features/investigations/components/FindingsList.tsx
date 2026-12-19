"use client";

import { EvidenceReference } from "@/components/feedback/EvidenceReference";
import { StatusBadge } from "@/components/feedback/StatusBadge";
import type { EventOut, FindingOut } from "@/lib/api/client";

const AGENT_LABEL: Record<string, string> = { email: "Email agent", sign_in: "Sign-in agent", network: "Network agent" };
const ORDER: Record<string, number> = { high: 0, medium: 1, low: 2, info: 3 };

export function FindingsList({
  caseId,
  findings,
  events,
}: {
  caseId: string;
  findings: FindingOut[];
  events: Map<string, EventOut>;
}) {
  const sorted = [...findings].sort((a, b) => (ORDER[a.severity] ?? 9) - (ORDER[b.severity] ?? 9));
  return (
    <ul className="space-y-3">
      {sorted.map((f) => (
        <li key={f.id} className="rounded-lg border border-line bg-panel p-3">
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={f.severity} />
            <span className="text-xs font-medium text-slate-500">{AGENT_LABEL[f.agent] ?? `${f.agent.replaceAll("_", " ")} agent (plugin)`}</span>
            <span className="text-xs text-slate-400">v{f.agent_version}</span>
            {f.generated && <span className="rounded bg-violet-50 px-1.5 text-xs text-review">model-drafted</span>}
          </div>
          <p className="mt-1.5 text-sm">{f.observation}</p>
          {f.missing_fields.length > 0 && (
            <p className="mt-1 text-xs text-insufficient">
              Missing: {f.missing_fields.map((m) => m.replaceAll("_", " ")).join(", ")}
            </p>
          )}
          <div className="mt-2 space-y-1">
            {f.event_ids.map((id) => (
              <EvidenceReference
                key={id}
                caseId={caseId}
                eventId={id}
                label={`Original record for ${events.get(id)?.external_id ?? "event"}`}
              />
            ))}
          </div>
        </li>
      ))}
    </ul>
  );
}
