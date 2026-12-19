"use client";

import { EvidenceReference } from "@/components/feedback/EvidenceReference";
import { StatusBadge } from "@/components/feedback/StatusBadge";
import type { LinkOut } from "@/lib/api/client";
import { formatClock } from "@/lib/formatTime";

interface Reason {
  kind: string;
  claim: string;
  field?: string;
  message: string;
}

const GROUPS = [
  { kind: "support", title: "Evidence for the link", tone: "text-supported" },
  { kind: "conflict", title: "Evidence against the link", tone: "text-rejected" },
  { kind: "missing", title: "What is unknown", tone: "text-insufficient" },
  { kind: "context", title: "Context (not proof)", tone: "text-slate-600" },
] as const;

export function LinkEvidencePanel({ caseId, link }: { caseId: string; link: LinkOut }) {
  const reasons = link.reasons as unknown as Reason[];
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="font-semibold">
          {link.left.external_id} ↔ {link.right.external_id}
        </h3>
        <StatusBadge status={link.status} />
        {link.latest_review && <StatusBadge status={link.latest_review.decision} />}
      </div>
      <p className="text-xs text-slate-500">
        {formatClock(link.left.occurred_at)} → {formatClock(link.right.occurred_at)} UTC · claim tested:{" "}
        {link.relation.replaceAll("_", " ")} · verifier v{link.verifier_version}
      </p>
      <p className="text-sm">
        {link.explanation}
        <span className="ml-1 text-xs text-slate-400">
          ({link.explanation_generated ? "drafted by local model, checked against records" : "system-generated"})
        </span>
      </p>
      {GROUPS.map((g) => {
        const items = reasons.filter((r) => r.kind === g.kind);
        if (items.length === 0) return null;
        return (
          <div key={g.kind}>
            <h4 className={`text-xs font-semibold uppercase tracking-wide ${g.tone}`}>{g.title}</h4>
            <ul className="mt-1 list-disc space-y-0.5 pl-5 text-sm">
              {items.map((r, i) => (
                <li key={i}>{r.message}</li>
              ))}
            </ul>
          </div>
        );
      })}
      <p className="text-xs text-slate-500">A link never establishes that one event caused the other.</p>
      <div className="grid gap-2 md:grid-cols-2">
        <EvidenceReference caseId={caseId} eventId={link.left.id} label={`Original record ${link.left.external_id}`} />
        <EvidenceReference caseId={caseId} eventId={link.right.id} label={`Original record ${link.right.external_id}`} />
      </div>
    </div>
  );
}
