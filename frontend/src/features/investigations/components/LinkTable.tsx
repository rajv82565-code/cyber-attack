"use client";

import { DataTable } from "@/components/ui/DataTable";
import { StatusBadge } from "@/components/feedback/StatusBadge";
import type { LinkOut } from "@/lib/api/client";

// The same information as the graph, in a table (accessible alternative).
export function LinkTable({
  links,
  selectedId,
  onSelect,
}: {
  links: LinkOut[];
  selectedId: string | null;
  onSelect: (link: LinkOut) => void;
}) {
  return (
    <DataTable<LinkOut>
      caption="Proposed links between events"
      rows={links}
      rowKey={(l) => l.id}
      selectedKey={selectedId}
      onSelect={onSelect}
      empty="No events fell within the correlation window, so no links were proposed."
      columns={[
        { key: "pair", header: "Events", render: (l) => <span className="font-mono">{l.left.external_id} ↔ {l.right.external_id}</span> },
        { key: "status", header: "System status", render: (l) => <StatusBadge status={l.status} /> },
        { key: "claim", header: "Claim", render: (l) => l.relation.replaceAll("_", " ") },
        {
          key: "review",
          header: "Human decision",
          render: (l) => (l.latest_review ? <StatusBadge status={l.latest_review.decision} /> : <span className="text-xs text-slate-500">None yet</span>),
        },
      ]}
    />
  );
}
