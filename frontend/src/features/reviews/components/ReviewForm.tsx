"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { StatusBadge } from "@/components/feedback/StatusBadge";
import { api, ApiError, type LinkOut, type ReviewOut } from "@/lib/api/client";
import { formatTime } from "@/lib/formatTime";

type Decision = "confirm" | "reject" | "uncertain";
interface Latest {
  revision: number;
  decision: Decision;
  rationale: string;
  reviewer_id: string;
  created_at: string;
}

const OPTIONS: { id: Decision; label: string; help: string }[] = [
  { id: "confirm", label: "Agree with the system", help: "The system status matches the records." },
  { id: "reject", label: "Disagree with the system", help: "The records point the other way." },
  { id: "uncertain", label: "Cannot decide", help: "More evidence is needed." },
];

export function ReviewForm({
  caseId,
  link,
  onSaved,
  submit = api.links.review,
}: {
  caseId: string;
  link: LinkOut;
  onSaved?: (review: ReviewOut) => void;
  submit?: typeof api.links.review;
}) {
  const qc = useQueryClient();
  const [decision, setDecision] = useState<Decision | null>(null);
  const [rationale, setRationale] = useState("");
  const [expected, setExpected] = useState(link.revision);
  const [conflict, setConflict] = useState<Latest | null>(null);
  const [error, setError] = useState<string | null>(null);

  const mutation = useMutation({
    mutationFn: () =>
      submit(caseId, link.id, { decision: decision!, rationale, expected_revision: expected }),
    onSuccess: (review) => {
      setRationale("");
      setDecision(null);
      setConflict(null);
      setExpected(review.revision);
      // Graph, table, report and counts all read the same decision.
      qc.invalidateQueries({ queryKey: ["cases", caseId, "runs", link.run_id, "links"] });
      qc.invalidateQueries({ queryKey: ["cases", caseId, "links", link.id] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
      onSaved?.(review);
    },
    onError: (err) => {
      if (err instanceof ApiError && err.code === "REVIEW_REVISION_CONFLICT") {
        // Keep the draft; show the newer decision so the reviewer can reconcile.
        setConflict((err.problem.latest as Latest | undefined) ?? null);
        setError(null);
        qc.invalidateQueries({ queryKey: ["cases", caseId, "runs", link.run_id, "links"] });
      } else {
        setError(err instanceof ApiError ? err.message : "The decision was not saved. Try again.");
      }
    },
  });

  const tooShort = rationale.trim().length < 5;
  const canSubmit = decision !== null && !tooShort && !mutation.isPending;

  return (
    <form
      className="space-y-3 rounded-lg border border-line bg-panel p-4"
      onSubmit={(e) => {
        e.preventDefault();
        if (canSubmit) mutation.mutate();
      }}
      aria-labelledby={`review-${link.id}`}
    >
      <h3 id={`review-${link.id}`} className="font-semibold">
        Record your decision
      </h3>
      <fieldset className="space-y-1.5">
        <legend className="text-sm text-slate-600">
          System status: <StatusBadge status={link.status} />
        </legend>
        {OPTIONS.map((o) => (
          <label key={o.id} className="flex items-start gap-2 text-sm">
            <input
              type="radio"
              name={`decision-${link.id}`}
              className="mt-1"
              checked={decision === o.id}
              onChange={() => setDecision(o.id)}
            />
            <span>
              <span className="font-medium">{o.label}</span>
              <span className="block text-xs text-slate-500">{o.help}</span>
            </span>
          </label>
        ))}
      </fieldset>
      <div>
        <label htmlFor={`rationale-${link.id}`} className="block text-sm font-medium">
          Reason
        </label>
        <textarea
          id={`rationale-${link.id}`}
          rows={3}
          value={rationale}
          onChange={(e) => setRationale(e.target.value)}
          className="mt-1 w-full rounded-md border border-line px-2 py-1.5 text-sm"
          aria-describedby={`rationale-hint-${link.id}`}
        />
        <p id={`rationale-hint-${link.id}`} className="text-xs text-slate-500">
          Saved permanently in the review history and the report as a human comment.
        </p>
      </div>

      {conflict && (
        <div role="alert" className="rounded-md border border-violet-200 bg-violet-50 p-3 text-sm">
          <p className="font-medium text-review">Someone recorded a newer decision while you were writing.</p>
          <div className="mt-2 grid gap-2 sm:grid-cols-2">
            <div className="rounded bg-white p-2">
              <p className="text-xs font-semibold text-slate-500">Latest saved (revision {conflict.revision})</p>
              <StatusBadge status={conflict.decision} />
              <p className="mt-1">{conflict.rationale}</p>
              <p className="text-xs text-slate-500">
                {conflict.reviewer_id} · {formatTime(conflict.created_at)}
              </p>
            </div>
            <div className="rounded bg-white p-2">
              <p className="text-xs font-semibold text-slate-500">Your unsaved draft</p>
              {decision && <StatusBadge status={decision} />}
              <p className="mt-1">{rationale || <em>No reason entered</em>}</p>
            </div>
          </div>
          <Button
            className="mt-2"
            variant="secondary"
            onClick={() => {
              setExpected(conflict.revision);
              setConflict(null);
            }}
          >
            I have read it — submit my draft as revision {conflict.revision + 1}
          </Button>
        </div>
      )}
      {error && (
        <p role="alert" className="text-sm text-rejected">
          {error}
        </p>
      )}
      <Button type="submit" disabled={!canSubmit || conflict !== null}>
        {mutation.isPending ? "Saving…" : "Save decision"}
      </Button>
    </form>
  );
}
