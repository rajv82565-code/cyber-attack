"use client";

import { useQuery } from "@tanstack/react-query";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback } from "react";
import { api } from "@/lib/api/client";
import { keys, useRuns } from "@/features/cases/api/caseQueries";

const CASE_TABS = ["overview", "evidence", "timeline", "graph", "review"] as const;
export type CaseTab = (typeof CASE_TABS)[number];

export function useCase(caseId: string) {
  return useQuery({ queryKey: keys.case(caseId), queryFn: () => api.cases.get(caseId) });
}

// Tab and selected run live in the URL so a refresh restores the same view.
// Search terms are not stored here because they could contain sensitive values.
export function useCaseView(caseId: string) {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const runs = useRuns(caseId);

  const rawTab = params.get("tab");
  const tab: CaseTab = (CASE_TABS as readonly string[]).includes(rawTab ?? "")
    ? (rawTab as CaseTab)
    : "overview";
  const requestedRun = params.get("run");
  const run =
    runs.data?.find((r) => r.id === requestedRun) ?? runs.data?.[0] ?? null;

  const setParams = useCallback(
    (next: Record<string, string | null>) => {
      const q = new URLSearchParams(params.toString());
      for (const [k, v] of Object.entries(next)) {
        if (v === null) q.delete(k);
        else q.set(k, v);
      }
      router.replace(`${pathname}?${q.toString()}`, { scroll: false });
    },
    [params, pathname, router],
  );

  return {
    tab,
    run,
    runs,
    setTab: (t: CaseTab) => setParams({ tab: t }),
    setRun: (id: string) => setParams({ run: id }),
  };
}
