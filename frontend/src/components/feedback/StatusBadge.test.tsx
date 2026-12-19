import { render, screen } from "@testing-library/react";
import { StatusBadge, statusLabel } from "./StatusBadge";

describe("StatusBadge", () => {
  it("shows text, not colour alone, for a known status", () => {
    render(<StatusBadge status="rejected" />);
    expect(screen.getByText("Rejected")).toBeInTheDocument();
  });

  it("displays Unknown for unrecognized values", () => {
    render(<StatusBadge status="definitely_new_status" />);
    expect(screen.getByText("Unknown")).toBeInTheDocument();
    expect(statusLabel(undefined)).toBe("Unknown");
  });
});
