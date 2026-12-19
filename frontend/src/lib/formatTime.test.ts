import { formatClock, formatTime } from "./formatTime";

describe("formatTime", () => {
  it("formats UTC consistently regardless of the input offset", () => {
    expect(formatTime("2026-03-02T14:30:00+05:30")).toBe("2026-03-02 09:00:00 UTC");
    expect(formatClock("2026-03-02T09:07:00+00:00")).toBe("09:07");
  });
  it("handles missing and invalid values the same way", () => {
    expect(formatTime(null)).toBe("Unknown time");
    expect(formatTime("not a date")).toBe("Unknown time");
    expect(formatClock(undefined)).toBe("--:--");
  });
});
