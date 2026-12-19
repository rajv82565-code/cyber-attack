"use client";

import { useState } from "react";
import { AsyncPanel } from "@/components/feedback/AsyncPanel";
import { Button } from "@/components/ui/Button";
import { ApiError, type ConnectorOut } from "@/lib/api/client";
import { formatTime } from "@/lib/formatTime";
import {
  useConnectorFiles,
  useConnectors,
  useCreateConnector,
  usePlugins,
  usePollConnector,
  useToggleConnector,
} from "@/features/connectors/api";

export function ConnectedSourcesPanel({ caseId, canManage }: { caseId: string; canManage: boolean }) {
  const connectors = useConnectors(caseId);
  const [adding, setAdding] = useState(false);
  return (
    <section aria-labelledby="connected-heading" className="rounded-lg border border-line bg-panel p-4">
      <div className="flex items-center justify-between">
        <h2 id="connected-heading" className="font-semibold">
          Connected sources
        </h2>
        {canManage && !adding && (
          <Button variant="secondary" onClick={() => setAdding(true)}>
            Connect a folder
          </Button>
        )}
      </div>
      <p className="text-xs text-slate-500">
        New files are imported automatically and checked exactly like manual uploads.
      </p>
      {adding && <AddFolderForm caseId={caseId} onDone={() => setAdding(false)} />}
      <div className="mt-3">
        <AsyncPanel
          isLoading={connectors.isLoading}
          error={connectors.error}
          data={connectors.data}
          onRetry={() => connectors.refetch()}
          isEmpty={(d) => d.length === 0}
          empty="No connected sources yet."
        >
          {(list) => (
            <ul className="space-y-3">
              {list.map((c) => (
                <ConnectorCard key={c.id} caseId={caseId} connector={c} canManage={canManage} />
              ))}
            </ul>
          )}
        </AsyncPanel>
      </div>
    </section>
  );
}

function ConnectorCard({ caseId, connector: c, canManage }: { caseId: string; connector: ConnectorOut; canManage: boolean }) {
  const [showFiles, setShowFiles] = useState(false);
  const toggle = useToggleConnector(caseId);
  const poll = usePollConnector(caseId);
  const files = useConnectorFiles(caseId, c.id, showFiles);
  const state = !c.enabled ? "Off" : c.last_status === "error" ? "Problem" : c.poll_pending ? "Checking…" : "Watching";
  const tone = !c.enabled ? "text-slate-500" : c.last_status === "error" ? "text-rejected" : "text-supported";
  const config = c.config as { kind?: string | null; namespace?: string; auto_run?: boolean };
  return (
    <li className="rounded-md border border-line p-3 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium">{c.label}</span>
        <span className={`text-xs font-medium ${tone}`}>
          <span aria-hidden="true">● </span>
          {state}
        </span>
      </div>
      <p className="mt-1 text-xs text-slate-600">Drop files into:</p>
      <code className="block break-all rounded bg-slate-100 px-2 py-1 text-xs">{c.location}</code>
      <p className="mt-1 text-xs text-slate-500">
        Type: {config.kind ? config.kind.replace("_", "-") : "from subfolder name or file extension"} · namespace{" "}
        <code>{config.namespace}</code> · {config.auto_run ? "starts a verified run after import" : "no automatic run"}
      </p>
      <p className="mt-1 text-xs text-slate-500">
        {c.imported_count} imported · {c.rejected_count} rejected · last checked{" "}
        {c.last_polled_at ? formatTime(c.last_polled_at) : "not yet"}
      </p>
      {c.last_error && (
        <p role="alert" className="mt-1 text-xs text-rejected">
          {c.last_error}
        </p>
      )}
      <div className="mt-2 flex flex-wrap gap-2">
        {canManage && (
          <>
            <Button variant="secondary" disabled={!c.enabled || poll.isPending} onClick={() => poll.mutate(c.id)}>
              Check now
            </Button>
            <Button variant="ghost" disabled={toggle.isPending} onClick={() => toggle.mutate({ id: c.id, enabled: !c.enabled })}>
              {c.enabled ? "Turn off" : "Turn on"}
            </Button>
          </>
        )}
        <Button variant="ghost" aria-expanded={showFiles} onClick={() => setShowFiles((v) => !v)}>
          {showFiles ? "Hide" : "Show"} import history
        </Button>
      </div>
      {showFiles && (
        <div className="mt-2">
          <AsyncPanel
            isLoading={files.isLoading}
            error={files.error}
            data={files.data}
            isEmpty={(d) => d.length === 0}
            empty="No files imported yet."
          >
            {(rows) => (
              <ul className="space-y-1 text-xs">
                {rows.map((f) => (
                  <li key={f.id} className="flex gap-2">
                    <span className={f.status === "imported" ? "text-supported" : "text-rejected"}>
                      {f.status === "imported" ? "✓" : "✕"}
                    </span>
                    <span>
                      <code>{f.file_key}</code> — {f.message}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </AsyncPanel>
        </div>
      )}
    </li>
  );
}

function AddFolderForm({ caseId, onDone }: { caseId: string; onDone: () => void }) {
  const plugins = usePlugins();
  const create = useCreateConnector(caseId);
  const [folder, setFolder] = useState(caseId.replace("case_", "case-"));
  const [kind, setKind] = useState("");
  const [namespace, setNamespace] = useState("campus");
  const [autoRun, setAutoRun] = useState(true);
  const fieldErrors = create.error instanceof ApiError ? create.error.fieldErrors() : {};

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await create.mutateAsync({
        kind: "folder_watch",
        config: { folder, kind: kind || null, namespace, auto_run: autoRun },
      });
      onDone();
    } catch {
      /* shown below */
    }
  };

  return (
    <form onSubmit={submit} className="mt-3 space-y-3 rounded-md bg-slate-50 p-3" noValidate>
      <div>
        <label htmlFor="cw-folder" className="block text-sm font-medium">
          Folder name
        </label>
        <input
          id="cw-folder"
          value={folder}
          onChange={(e) => setFolder(e.target.value)}
          className="mt-1 w-full rounded-md border border-line px-2 py-1.5 font-mono text-sm"
          aria-invalid={!!fieldErrors.folder}
          aria-describedby="cw-folder-hint"
        />
        <p id="cw-folder-hint" className={`mt-1 text-xs ${fieldErrors.folder ? "text-rejected" : "text-slate-500"}`}>
          {fieldErrors.folder ?? "Created inside the server's inbox folder. Letters, digits, - and _ only."}
        </p>
      </div>
      <div>
        <label htmlFor="cw-kind" className="block text-sm font-medium">
          Record type
        </label>
        <select
          id="cw-kind"
          value={kind}
          onChange={(e) => setKind(e.target.value)}
          className="mt-1 w-full rounded-md border border-line px-2 py-1.5 text-sm"
        >
          <option value="">Mixed: use subfolders (email/, sign_in/, …)</option>
          {(plugins.data?.sources ?? []).map((s) => (
            <option key={s.kind} value={s.kind}>
              Only {s.label}
            </option>
          ))}
        </select>
      </div>
      <div>
        <label htmlFor="cw-ns" className="block text-sm font-medium">
          Identity namespace
        </label>
        <input
          id="cw-ns"
          value={namespace}
          onChange={(e) => setNamespace(e.target.value)}
          className="mt-1 w-full rounded-md border border-line px-2 py-1.5 font-mono text-sm"
        />
      </div>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={autoRun} onChange={(e) => setAutoRun(e.target.checked)} />
        Start a verified analysis after new files arrive
      </label>
      {create.error && !Object.keys(fieldErrors).some((k) => k === "folder") && (
        <p role="alert" className="text-xs text-rejected">
          {create.error.message}
        </p>
      )}
      <div className="flex gap-2">
        <Button type="submit" disabled={create.isPending}>
          {create.isPending ? "Connecting…" : "Connect folder"}
        </Button>
        <Button variant="ghost" onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
