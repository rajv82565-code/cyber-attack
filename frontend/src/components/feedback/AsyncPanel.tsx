import type { ReactNode } from "react";
import { ApiError } from "@/lib/api/client";
import { Button } from "@/components/ui/Button";

// One consistent treatment for loading, empty, retryable failure and stale data.
export function AsyncPanel<T>({
  isLoading,
  error,
  data,
  isEmpty,
  isStale,
  onRetry,
  empty,
  children,
  loadingLabel = "Loading…",
}: {
  isLoading: boolean;
  error: unknown;
  data: T | undefined;
  isEmpty?: (data: T) => boolean;
  isStale?: boolean;
  onRetry?: () => void;
  empty?: ReactNode;
  loadingLabel?: string;
  children: (data: T) => ReactNode;
}) {
  if (isLoading && data === undefined) {
    return (
      <div role="status" aria-live="polite" className="py-8 text-center text-sm text-slate-500">
        {loadingLabel}
      </div>
    );
  }
  if (error && data === undefined) {
    const problem = error instanceof ApiError ? error.problem : null;
    return (
      <div role="alert" className="rounded-md border border-red-200 bg-red-50 p-4 text-sm">
        <p className="font-medium text-rejected">{problem?.detail ?? "Something went wrong."}</p>
        {problem && <p className="mt-1 text-xs text-slate-600">Request ID: {problem.request_id}</p>}
        {onRetry && (
          <Button variant="secondary" className="mt-3" onClick={onRetry}>
            Try again
          </Button>
        )}
      </div>
    );
  }
  if (data === undefined) return null;
  if (isEmpty?.(data)) {
    return <div className="py-8 text-center text-sm text-slate-500">{empty ?? "Nothing here yet."}</div>;
  }
  return (
    <>
      {(isStale || (error && data !== undefined)) && (
        <p role="status" className="mb-2 rounded bg-amber-50 px-3 py-1.5 text-xs text-insufficient">
          Showing saved data; the latest refresh failed.
          {onRetry && (
            <button className="ml-2 underline" onClick={onRetry}>
              Retry
            </button>
          )}
        </p>
      )}
      {children(data)}
    </>
  );
}
