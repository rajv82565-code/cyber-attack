"use client";

import { Background, Controls, ReactFlow, type Edge, type Node } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useMemo } from "react";
import type { EventOut, FindingOut, LinkOut } from "@/lib/api/client";
import { formatClock } from "@/lib/formatTime";

const EDGE_STYLE: Record<string, { stroke: string; dash?: string; label: string }> = {
  supported: { stroke: "#0f7b4b", label: "✓ supported" },
  rejected: { stroke: "#b42318", dash: "6 4", label: "✕ rejected" },
  insufficient: { stroke: "#8a6100", dash: "2 4", label: "? insufficient" },
  needs_review: { stroke: "#6d3fc0", dash: "8 3", label: "! needs review" },
};

const KIND_ROW: Record<string, number> = { email: 0, sign_in: 1, network: 2 };
const KIND_LABEL: Record<string, string> = { email: "Email", sign_in: "Sign-in", network: "Network" };
const SEV_RING: Record<string, string> = { high: "#b42318", medium: "#8a6100", low: "#0369a1", info: "#94a3b8" };

// React Flow only needs nodes and edges. Layout: x by time, y by source type.
export function CaseGraph({
  events,
  links,
  findings,
  selectedLinkId,
  selectedEventIds,
  onSelectLink,
  onSelectEvent,
}: {
  events: EventOut[];
  links: LinkOut[];
  findings: FindingOut[];
  selectedLinkId: string | null;
  selectedEventIds: string[];
  onSelectLink: (link: LinkOut) => void;
  onSelectEvent: (eventId: string) => void;
}) {
  const { nodes, edges } = useMemo(() => {
    const severity = new Map<string, string>();
    for (const f of findings) for (const e of f.event_ids) severity.set(e, f.severity);
    const times = events.map((e) => new Date(e.occurred_at).getTime());
    const min = Math.min(...times);
    const span = Math.max(1, Math.max(...times) - min);
    const nodes: Node[] = events.map((e, i) => {
      const selected = selectedEventIds.includes(e.id);
      return {
        id: e.id,
        position: {
          x: ((new Date(e.occurred_at).getTime() - min) / span) * 560 + (i % 2) * 8,
          y: (KIND_ROW[e.kind] ?? 3) * 130,
        },
        data: {
          label: (
            <div className="text-left">
              <div className="text-[10px] uppercase tracking-wide text-slate-500">{KIND_LABEL[e.kind] ?? e.kind.replaceAll("_", " ")}</div>
              <div className="font-mono text-sm font-semibold">{e.external_id}</div>
              <div className="text-[11px] text-slate-500">{formatClock(e.occurred_at)} UTC</div>
            </div>
          ),
        },
        style: {
          width: 120,
          borderRadius: 8,
          border: `2px solid ${selected ? "#2f5bea" : (SEV_RING[severity.get(e.id) ?? "info"] ?? "#94a3b8")}`,
          boxShadow: selected ? "0 0 0 3px rgba(47,91,234,.25)" : undefined,
          background: "white",
        },
        ariaLabel: `${KIND_LABEL[e.kind]} event ${e.external_id}`,
      };
    });
    const edges: Edge[] = links.map((l) => {
      const s = EDGE_STYLE[l.status] ?? { stroke: "#64748b", label: "unknown" };
      const selected = l.id === selectedLinkId;
      return {
        id: l.id,
        source: l.left.id,
        target: l.right.id,
        label: s.label,
        labelStyle: { fill: s.stroke, fontSize: 11, fontWeight: 600 },
        labelBgStyle: { fill: "white" },
        style: { stroke: s.stroke, strokeWidth: selected ? 4 : 2, strokeDasharray: s.dash },
        interactionWidth: 24,
        ariaLabel: `Link ${l.left.external_id} to ${l.right.external_id}: ${s.label}`,
      };
    });
    return { nodes, edges };
  }, [events, links, findings, selectedLinkId, selectedEventIds]);

  return (
    <div className="h-[440px] rounded-lg border border-line bg-panel" aria-describedby="graph-help">
      <p id="graph-help" className="sr-only">
        Graph of events and proposed links. The link table below lists the same information.
      </p>
      <ReactFlow
        nodes={nodes}
        edges={edges}
        fitView
        fitViewOptions={{ padding: 0.3 }}
        nodesDraggable={false}
        nodesConnectable={false}
        onEdgeClick={(_, edge) => {
          const link = links.find((l) => l.id === edge.id);
          if (link) onSelectLink(link);
        }}
        onNodeClick={(_, node) => onSelectEvent(node.id)}
        proOptions={{ hideAttribution: false }}
      >
        <Background gap={20} color="#e2e5ea" />
        <Controls showInteractive={false} />
      </ReactFlow>
    </div>
  );
}
