// The single timestamp formatter. Evidence times are shown in UTC by default because
// analysts compare records from systems in different zones.

export type TimeZoneMode = "utc" | "local";

export function formatTime(value: string | null | undefined, mode: TimeZoneMode = "utc"): string {
  if (!value) return "Unknown time";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Unknown time";
  if (mode === "utc") {
    return `${date.toISOString().slice(0, 10)} ${date.toISOString().slice(11, 19)} UTC`;
  }
  return date.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    timeZoneName: "short",
  });
}

export function formatClock(value: string | null | undefined): string {
  if (!value) return "--:--";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "--:--" : date.toISOString().slice(11, 16);
}
