import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ApiError } from "@/lib/api/client";
import { AsyncPanel } from "./AsyncPanel";

const problem = { title: "Service Unavailable", status: 503, detail: "The database is unavailable.", code: "DATABASE_UNAVAILABLE", request_id: "req_9" };

describe("AsyncPanel", () => {
  it("distinguishes loading from empty", () => {
    const { rerender } = render(
      <AsyncPanel isLoading error={null} data={undefined as number[] | undefined} isEmpty={(d) => d.length === 0} empty="Nothing yet">
        {() => <p>content</p>}
      </AsyncPanel>,
    );
    expect(screen.getByRole("status")).toHaveTextContent("Loading");
    rerender(
      <AsyncPanel isLoading={false} error={null} data={[] as number[]} isEmpty={(d) => d.length === 0} empty="Nothing yet">
        {() => <p>content</p>}
      </AsyncPanel>,
    );
    expect(screen.getByText("Nothing yet")).toBeInTheDocument();
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("shows a retryable failure with the request ID", async () => {
    const retry = vi.fn();
    render(
      <AsyncPanel isLoading={false} error={new ApiError(problem)} data={undefined} onRetry={retry}>
        {() => null}
      </AsyncPanel>,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("The database is unavailable.");
    expect(screen.getByRole("alert")).toHaveTextContent("req_9");
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(retry).toHaveBeenCalledOnce();
  });

  it("keeps showing saved data when a refresh fails", () => {
    render(
      <AsyncPanel isLoading={false} error={new ApiError(problem)} data={[1]}>
        {(d) => <p>rows: {d.length}</p>}
      </AsyncPanel>,
    );
    expect(screen.getByText("rows: 1")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("latest refresh failed");
  });
});
