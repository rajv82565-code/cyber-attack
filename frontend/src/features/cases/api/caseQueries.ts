"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import { config } from "@/lib/config";

// Query keys mirror the API's resource nesting so related data invalidates together.
export const keys = {
  dashboard: ["dashboard"] as const,
  caseList: (status?: string) => ["cases", "list", { status: status ?? null }] as const,
  case: (caseId: string) => ["cases", caseId] as const,
  sources: (caseId: string) => ["cases", caseId, "sources"] as const,
  events: (caseId: string) => ["cases", caseId, "events"] as const,
  runs: (caseId: string) => ["cases", caseId, "runs"] as const,
  run: (caseId: string, runId: string) => ["cases", caseId, "runs", runId] as const,
  findings: (caseId: string, runId: string) => ["cases", caseId, "runs", runId, "findings"] as const,
  links: (caseId: string, runId: string) => ["cases", caseId, "runs", runId, "links"] as const,
  link: (caseId: string, linkId: string) => ["cases", caseId, "links", linkId] as const,
};

const ACTIVE = new Set(["queued", "running"]);

export const useDashboard = () => useQuery({ queryKey: keys.dashboard, queryFn: api.dashboard });

export const useCaseList = (status?: string) =>
  useQuery({ queryKey: keys.caseList(status), queryFn: () => api.cases.list({ status }) });

export const useSources = (caseId: string) =>
  useQuery({ queryKey: keys.sources(caseId), queryFn: () => api.sources.list(caseId) });

export const useEvents = (caseId: string) =>
  useQuery({ queryKey: keys.events(caseId), queryFn: () => api.events.list(caseId) });

export const useRuns = (caseId: string) =>
  useQuery({
    queryKey: keys.runs(caseId),
    queryFn: () => api.runs.list(caseId),
    // Poll only while some run is active; stop at a terminal state.
    refetchInterval: (q) =>
      q.state.data?.some((r) => ACTIVE.has(r.state)) ? config.pollIntervalMs : false,
  });

export const useFindings = (caseId: string, runId: string | null, runState?: string) =>
  useQuery({
    queryKey: keys.findings(caseId, runId ?? "none"),
    queryFn: () => api.runs.findings(caseId, runId!),
    enabled: !!runId && !!runState && !ACTIVE.has(runState),
  });

export const useLinks = (caseId: string, runId: string | null, runState?: string) =>
  useQuery({
    queryKey: keys.links(caseId, runId ?? "none"),
    queryFn: () => api.runs.links(caseId, runId!),
    enabled: !!runId && !!runState && !ACTIVE.has(runState),
  });

export const useLinkDetail = (caseId: string, linkId: string | null) =>
  useQuery({
    queryKey: keys.link(caseId, linkId ?? "none"),
    queryFn: () => api.links.get(caseId, linkId!),
    enabled: !!linkId,
  });

export function useCreateCase() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: api.cases.create,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["cases", "list"] });
      qc.invalidateQueries({ queryKey: keys.dashboard });
    },
  });
}

export function useStartRun(caseId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: { sourceIds: string[]; mode: "verified" | "baseline"; key: string }) =>
      api.runs.start(caseId, v.sourceIds, v.mode, v.key),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: keys.runs(caseId) });
      qc.invalidateQueries({ queryKey: keys.case(caseId), exact: true });
      qc.invalidateQueries({ queryKey: keys.dashboard });
    },
  });
}

/** @public Used by features/uploads/components/UploadPanel.tsx (knip misses this import). */
export function useUploadSource(caseId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: { kind: string; namespace: string; file: File }) =>
      api.sources.upload(caseId, v.kind, v.namespace, v.file),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: keys.sources(caseId) });
      qc.invalidateQueries({ queryKey: keys.events(caseId) });
      qc.invalidateQueries({ queryKey: keys.case(caseId), exact: true });
    },
  });
}
