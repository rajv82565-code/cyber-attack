"use client";

import Link from "next/link";
import { useEffect } from "react";
import { Button } from "@/components/ui/Button";

// Route-level error boundary. Logs a sanitized message only, never evidence content.
export default function RouteError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error("render_error", { name: error.name, digest: error.digest });
  }, [error]);
  return (
    <div role="alert" className="mx-auto max-w-lg rounded-lg border border-line bg-panel p-6">
      <h1 className="text-lg font-semibold">This page could not be displayed</h1>
      <p className="mt-2 text-sm text-slate-600">
        Your saved work is unaffected. Reference: {error.digest ?? "not available"}
      </p>
      <div className="mt-4 flex gap-2">
        <Button onClick={reset}>Reload this view</Button>
        <Link href="/cases" className="rounded-md border border-line px-3 py-1.5 text-sm">
          Return to cases
        </Link>
      </div>
    </div>
  );
}
