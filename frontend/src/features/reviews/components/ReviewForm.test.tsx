import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ApiError, type LinkOut, api } from "@/lib/api/client";
import { ReviewForm } from "./ReviewForm";

const link = {
  id: "lnk_1", run_id: "run_1", relation: "same_account", status: "rejected", reasons: [],
  explanation: "", explanation_generated: false, verifier_version: "1.0.0", latest_review: null, revision: 0,
  left: { id: "e1", external_id: "E1", kind: "email", occurred_at: "2026-03-02T09:00:00Z" },
  right: { id: "e2", external_id: "E2", kind: "sign_in", occurred_at: "2026-03-02T09:05:00Z" },
} as LinkOut;

function renderForm(submit: unknown) {
  const qc = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <ReviewForm caseId="case_1" link={link} submit={submit as typeof api.links.review} />
    </QueryClientProvider>,
  );
}

describe("ReviewForm", () => {
  it("keeps the draft and shows the latest decision on a revision conflict", async () => {
    const submit = vi
      .fn()
      .mockRejectedValueOnce(
        new ApiError({
          title: "Conflict", status: 409, detail: "newer decision", code: "REVIEW_REVISION_CONFLICT", request_id: "r",
          latest: { revision: 1, decision: "confirm", rationale: "Other reviewer's reason", reviewer_id: "rev2", created_at: "2026-03-02T10:00:00Z" },
        }),
      )
      .mockResolvedValueOnce({ id: "rev_2", revision: 2, decision: "reject" });
    renderForm(submit);
    const user = userEvent.setup();
    await user.click(screen.getByLabelText(/Disagree with the system/));
    await user.type(screen.getByLabelText("Reason"), "E1 should stay separate.");
    await user.click(screen.getByRole("button", { name: "Save decision" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Other reviewer's reason");
    expect(screen.getByLabelText("Reason")).toHaveValue("E1 should stay separate.");
    expect(screen.getByRole("button", { name: "Save decision" })).toBeDisabled();

    await user.click(screen.getByRole("button", { name: /submit my draft as revision 2/ }));
    await user.click(screen.getByRole("button", { name: "Save decision" }));
    expect(submit).toHaveBeenLastCalledWith("case_1", "lnk_1", {
      decision: "reject", rationale: "E1 should stay separate.", expected_revision: 1,
    });
  });

  it("requires a decision and a reason", async () => {
    renderForm(vi.fn());
    expect(screen.getByRole("button", { name: "Save decision" })).toBeDisabled();
  });
});
