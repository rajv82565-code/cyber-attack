import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { api, type ConnectorOut } from "@/lib/api/client";
import { ConnectedSourcesPanel } from "./ConnectedSourcesPanel";

const connector: ConnectorOut = {
  id: "con_1", kind: "folder_watch", label: "Folder watch", enabled: false,
  config: { folder: "case-1", kind: null, namespace: "campus", auto_run: true },
  location: "/var/lib/sentinelmesh/inbox/case-1", created_by: "ana",
  created_at: "2026-03-02T09:00:00Z", last_polled_at: "2026-03-02T09:10:00Z",
  last_status: "error", last_error: "Turned off: its creator no longer has upload access to this case.",
  poll_pending: false, imported_count: 3, rejected_count: 1,
};

function renderPanel(canManage: boolean) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <ConnectedSourcesPanel caseId="case_1" canManage={canManage} />
    </QueryClientProvider>,
  );
}

describe("ConnectedSourcesPanel", () => {
  afterEach(() => vi.restoreAllMocks());

  it("shows where to drop files, counts and why a connector stopped", async () => {
    vi.spyOn(api.connectors, "list").mockResolvedValue([connector]);
    renderPanel(true);
    expect(await screen.findByText("/var/lib/sentinelmesh/inbox/case-1")).toBeInTheDocument();
    expect(screen.getByText(/3 imported · 1 rejected/)).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("no longer has upload access");
    expect(screen.getByRole("button", { name: "Check now" })).toBeDisabled(); // it is off
    expect(screen.getByRole("button", { name: "Turn on" })).toBeEnabled();
  });

  it("hides management actions from reviewers", async () => {
    vi.spyOn(api.connectors, "list").mockResolvedValue([{ ...connector, enabled: true, last_status: "ok", last_error: null }]);
    renderPanel(false);
    expect(await screen.findByText(/Watching/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Check now" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Connect a folder" })).not.toBeInTheDocument();
  });
});
