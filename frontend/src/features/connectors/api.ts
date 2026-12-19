"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { api } from "@/lib/api/client";
import { keys } from "@/features/cases/api/caseQueries";

// Installed plugins change only on deployment, so cache them for the session.
export const usePlugins = () =>
  useQuery({ queryKey: ["plugins"], queryFn: api.plugins, staleTime: Infinity });

const connectorsKey = (caseId: string) => ["cases", caseId, "connectors"] as const;

export function useConnectors(caseId: string) {
  const qc = useQueryClient();
  const query = useQuery({
    queryKey: connectorsKey(caseId),
    queryFn: () => api.connectors.list(caseId),
    // Watch for new imports while a connector is switched on.
    refetchInterval: (q) => (q.state.data?.some((c) => c.enabled) ? 5000 : false),
  });
  // When the worker imports files, refresh everything that depends on sources.
  const lastImported = useRef<number | null>(null);
  const imported = query.data?.reduce((n, c) => n + c.imported_count, 0);
  useEffect(() => {
    if (imported === undefined) return;
    if (lastImported.current !== null && imported !== lastImported.current) {
      qc.invalidateQueries({ queryKey: keys.sources(caseId) });
      qc.invalidateQueries({ queryKey: keys.events(caseId) });
      qc.invalidateQueries({ queryKey: keys.runs(caseId) });
      qc.invalidateQueries({ queryKey: keys.case(caseId), exact: true });
      qc.invalidateQueries({ queryKey: [...connectorsKey(caseId), "files"] });
    }
    lastImported.current = imported;
  }, [imported, caseId, qc]);
  return query;
}

export const useConnectorFiles = (caseId: string, connectorId: string, enabled: boolean) =>
  useQuery({
    queryKey: [...connectorsKey(caseId), "files", connectorId],
    queryFn: () => api.connectors.files(caseId, connectorId),
    enabled,
  });

function useConnectorMutation<V>(caseId: string, fn: (v: V) => Promise<unknown>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: () => qc.invalidateQueries({ queryKey: connectorsKey(caseId) }),
  });
}

export const useCreateConnector = (caseId: string) =>
  useConnectorMutation(caseId, (v: { kind: string; config: Record<string, unknown> }) =>
    api.connectors.create(caseId, v.kind, v.config),
  );

export const useToggleConnector = (caseId: string) =>
  useConnectorMutation(caseId, (v: { id: string; enabled: boolean }) =>
    api.connectors.setEnabled(caseId, v.id, v.enabled),
  );

export const usePollConnector = (caseId: string) =>
  useConnectorMutation(caseId, (id: string) => api.connectors.poll(caseId, id));
