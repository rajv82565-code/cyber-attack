"use client";

import { useEffect, useMemo } from "react";
import { AsyncPanel } from "@/components/feedback/AsyncPanel";
import { Tabs } from "@/components/ui/Tabs";
import { DataTable } from "@/components/ui/DataTable";
import { EvidenceReference } from "@/components/feedback/EvidenceReference";
import { api, type EventOut, type LinkOut, type RunOut } from "@/lib/api/client";
import { formatTime } from "@/lib/formatTime";
import { useEvents, useFindings, useLinks, useSources } from "@/features/cases/api/caseQueries";
import { CaseHeader } from "@/features/cases/components/CaseHeader";
import { useCase, useCaseView, type CaseTab } from "@/features/cases/hooks/useCase";
import { CaseGraph } from "@/features/investigations/components/CaseGraph";
import { FindingsList } from "@/features/investigations/components/FindingsList";
import { LinkEvidencePanel } from "@/features/investigations/components/LinkEvidencePanel";
import { LinkTable } from "@/features/investigations/components/LinkTable";
import { RunControls } from "@/features/investigations/components/RunControls";
import { Timeline } from "@/features/investigations/components/Timeline";
import { useSelection } from "@/features/investigations/selectionStore";
import { ReviewForm } from "@/features/reviews/components/ReviewForm";
import { ReviewHistory } from "@/features/reviews/ReviewHistory";
import { ConnectedSourcesPanel } from "@/features/connectors/components/ConnectedSourcesPanel";
import { ParseSummary, UploadPanel } from "@/features/uploads/components/UploadPanel";

const TABS: { id: CaseTab; label: string }[] = [
  { id: "overview", label: "Overview" },
  { id: "evidence", label: "Evidence" },
  { id: "timeline", label: "Timeline" },
  { id: "graph", label: "Graph" },
  { id: "review", label: "Review" },
];

export function CaseScreen({ caseId }: { caseId: string }) {
  const detail = useCase(caseId);
  const view = useCaseView(caseId);
  const ensureScope = useSelection((s) => s.ensureScope);
  useEffect(() => ensureScope(`${caseId}:${view.run?.id ?? ""}`), [caseId, view.run?.id, ensureScope]);

  return (
    <AsyncPanel isLoading={detail.isLoading} error={detail.error} data={detail.data} onRetry={() => detail.refetch()}>
      {(d) => (
        <div>
          <CaseHeader detail={d} runs={view.runs.data ?? []} run={view.run} onSelectRun={view.setRun} />
          <Tabs items={TABS} active={view.tab} onChange={view.setTab} label="Case sections" />
          <div role="tabpanel" id={`panel-${view.tab}`} aria-labelledby={`tab-${view.tab}`} className="pt-5">
            <CaseTabContent
              tab={view.tab}
              caseId={caseId}
              run={view.run}
              actions={d.permitted_actions}
              onRunStarted={view.setRun}
            />
          </div>
        </div>
      )}
    </AsyncPanel>
  );
}

function CaseTabContent({
  tab,
  caseId,
  run,
  actions,
  onRunStarted,
}: {
  tab: CaseTab;
  caseId: string;
  run: RunOut | null;
  actions: string[];
  onRunStarted: (id: string) => void;
}) {
  const sources = useSources(caseId);
  const events = useEvents(caseId);
  const findings = useFindings(caseId, run?.id ?? null, run?.state);
  const links = useLinks(caseId, run?.id ?? null, run?.state);
  const { linkId, eventIds, selectLink, selectEvent } = useSelection();
  const eventMap = useMemo(
    () => new Map((events.data?.items ?? []).map((e) => [e.id, e] as const)),
    [events.data],
  );
  // Only events in the selected run's source snapshot belong on its graph and timeline.
  const runEvents = useMemo(
    () => (events.data?.items ?? []).filter((e) => !run || run.source_ids.includes(e.source_id)),
    [events.data, run],
  );
  const selectedLink = links.data?.find((l) => l.id === linkId) ?? null;
  const onSelectLink = (l: LinkOut) => selectLink(l.id, [l.left.id, l.right.id]);

  if (tab === "overview") {
    return (
      <div className="grid gap-5 lg:grid-cols-[1fr_380px]">
        <div className="space-y-5">
          <RunControls
            caseId={caseId}
            sources={sources.data ?? []}
            run={run}
            canRun={actions.includes("run")}
            onStarted={onRunStarted}
          />
          <section aria-labelledby="findings-heading">
            <h2 id="findings-heading" className="mb-2 font-semibold">
              Findings
            </h2>
            {!run ? (
              <p className="text-sm text-slate-500">Run an analysis to see findings.</p>
            ) : (
              <AsyncPanel
                isLoading={findings.isLoading || run.state === "queued" || run.state === "running"}
                loadingLabel="Analysis in progress…"
                error={findings.error}
                data={findings.data}
                onRetry={() => findings.refetch()}
                isEmpty={(f) => f.length === 0}
                empty="No findings were produced."
              >
                {(f) => <FindingsList caseId={caseId} findings={f} events={eventMap} />}
              </AsyncPanel>
            )}
          </section>
        </div>
        <div className="space-y-5">
          {actions.includes("upload") && <UploadPanel caseId={caseId} />}
          <ConnectedSourcesPanel caseId={caseId} canManage={actions.includes("upload")} />
          <section aria-labelledby="sources-heading" className="rounded-lg border border-line bg-panel p-4">
            <h2 id="sources-heading" className="font-semibold">
              Sources
            </h2>
            <AsyncPanel
              isLoading={sources.isLoading}
              error={sources.error}
              data={sources.data}
              isEmpty={(s) => s.length === 0}
              empty="No sources uploaded yet."
            >
              {(list) => (
                <div className="space-y-2">
                  {list.map((s) => (
                    <ParseSummary key={s.id} source={s} />
                  ))}
                </div>
              )}
            </AsyncPanel>
          </section>
          {run && ["completed", "partial"].includes(run.state) && actions.includes("report") && (
            <a
              className="block rounded-lg border border-line bg-panel p-4 text-sm font-medium text-accent hover:border-accent"
              href={api.runs.reportUrl(caseId, run.id)}
            >
              Export report (HTML) →
            </a>
          )}
        </div>
      </div>
    );
  }

  if (tab === "evidence") {
    return (
      <AsyncPanel isLoading={events.isLoading} error={events.error} data={events.data} onRetry={() => events.refetch()}>
        {(page) => (
          <div className="grid gap-5 lg:grid-cols-[1fr_420px]">
            <DataTable<EventOut>
              caption="Normalized events"
              rows={page.items}
              rowKey={(e) => e.id}
              selectedKey={eventIds[0] ?? null}
              onSelect={(e) => selectEvent(e.id)}
              empty="Upload a source to see its events."
              columns={[
                { key: "id", header: "Event", render: (e) => <span className="font-mono">{e.external_id}</span> },
                { key: "kind", header: "Source", render: (e) => e.kind.replace("_", "-") },
                { key: "time", header: "Time", render: (e) => formatTime(e.occurred_at) },
                {
                  key: "ids",
                  header: "Identifiers",
                  render: (e) => (
                    <span className="font-mono text-xs">
                      {Object.entries(e.identifiers)
                        .map(([k, v]) => `${k.replace("_id", "")}=${String(v).split(":").slice(1).join(":")}`)
                        .join("  ")}
                    </span>
                  ),
                },
              ]}
            />
            <div>
              {eventIds[0] ? (
                <EvidenceReference
                  key={eventIds[0]}
                  caseId={caseId}
                  eventId={eventIds[0]}
                  label={`Original record ${eventMap.get(eventIds[0])?.external_id ?? ""}`}
                  defaultOpen
                />
              ) : (
                <p className="text-sm text-slate-500">Select an event to open its original record.</p>
              )}
            </div>
          </div>
        )}
      </AsyncPanel>
    );
  }

  const needRun = !run ? (
    <p className="text-sm text-slate-500">Run an analysis first.</p>
  ) : run.state === "queued" || run.state === "running" ? (
    <p role="status" className="text-sm text-slate-500">
      Analysis in progress…
    </p>
  ) : null;
  if (needRun) return needRun;

  const ready = links.data && findings.data && events.data;
  if (!ready) {
    return (
      <AsyncPanel
        isLoading={true}
        error={links.error ?? findings.error ?? events.error}
        data={undefined}
        onRetry={() => {
          links.refetch();
          findings.refetch();
        }}
      >
        {() => null}
      </AsyncPanel>
    );
  }

  if (tab === "timeline") {
    return (
      <div className="grid gap-5 lg:grid-cols-[1fr_420px]">
        <Timeline
          events={runEvents}
          links={links.data}
          findings={findings.data}
          selectedEventIds={eventIds}
          onSelectEvent={selectEvent}
        />
        <div className="space-y-2">
          {eventIds.map((id) => (
            <EvidenceReference key={id} caseId={caseId} eventId={id} label={`Original record ${eventMap.get(id)?.external_id ?? ""}`} defaultOpen />
          ))}
          {eventIds.length === 0 && <p className="text-sm text-slate-500">Select an event to open its record.</p>}
        </div>
      </div>
    );
  }

  if (tab === "graph") {
    return (
      <div className="space-y-4">
        <div className="grid gap-5 lg:grid-cols-[1fr_420px]">
          <CaseGraph
            events={runEvents}
            links={links.data}
            findings={findings.data}
            selectedLinkId={linkId}
            selectedEventIds={eventIds}
            onSelectLink={onSelectLink}
            onSelectEvent={selectEvent}
          />
          <div className="rounded-lg border border-line bg-panel p-4">
            {selectedLink ? (
              <LinkEvidencePanel caseId={caseId} link={selectedLink} />
            ) : (
              <p className="text-sm text-slate-500">
                Select a line in the graph, or a row in the table below, to see the evidence for and
                against that link.
              </p>
            )}
          </div>
        </div>
        <LinkTable links={links.data} selectedId={linkId} onSelect={onSelectLink} />
      </div>
    );
  }

  // Review tab
  return (
    <div className="grid gap-5 lg:grid-cols-[1fr_440px]">
      <div className="space-y-4">
        <LinkTable links={links.data} selectedId={linkId} onSelect={onSelectLink} />
        {selectedLink && (
          <div className="rounded-lg border border-line bg-panel p-4">
            <LinkEvidencePanel caseId={caseId} link={selectedLink} />
          </div>
        )}
      </div>
      <div className="space-y-4">
        {!selectedLink && <p className="text-sm text-slate-500">Select a link to review it.</p>}
        {selectedLink && actions.includes("review") && (
          <ReviewForm key={selectedLink.id} caseId={caseId} link={selectedLink} />
        )}
        {selectedLink && !actions.includes("review") && (
          <p className="rounded bg-slate-100 p-3 text-sm text-slate-600">
            Only reviewers assigned to this case can record decisions.
          </p>
        )}
        {selectedLink && <ReviewHistory caseId={caseId} linkId={selectedLink.id} />}
      </div>
    </div>
  );
}
