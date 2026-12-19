"use client";

import { AsyncPanel } from "@/components/feedback/AsyncPanel";
import { StatusBadge } from "@/components/feedback/StatusBadge";
import { formatTime } from "@/lib/formatTime";
import { useLinkDetail } from "@/features/cases/api/caseQueries";

export function ReviewHistory({ caseId, linkId }: { caseId: string; linkId: string }) {
  const detail = useLinkDetail(caseId, linkId);
  return (
    <section aria-label="Review history">
      <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Review history</h3>
      <AsyncPanel
        isLoading={detail.isLoading}
        error={detail.error}
        data={detail.data}
        isEmpty={(d) => d.history.length === 0}
        empty="No human decisions yet."
        onRetry={() => detail.refetch()}
      >
        {(d) => (
          <ol className="mt-1 space-y-2">
            {d.history.map((r) => (
              <li key={r.id} className="rounded border border-line bg-panel p-2 text-sm">
                <div className="flex items-center gap-2 text-xs text-slate-500">
                  <span>Revision {r.revision}</span>
                  <StatusBadge status={r.decision} />
                  <span>
                    {r.reviewer_id} · {formatTime(r.created_at)}
                  </span>
                </div>
                <p className="mt-1">{r.rationale}</p>
              </li>
            ))}
          </ol>
        )}
      </AsyncPanel>
    </section>
  );
}
