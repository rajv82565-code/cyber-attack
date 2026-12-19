import clsx from "clsx";

// Maps a known status to text, icon and colour. Colour is never the only signal.
const KNOWN: Record<string, { label: string; icon: string; className: string }> = {
  supported: { label: "Supported", icon: "✓", className: "bg-emerald-50 text-supported ring-emerald-200" },
  rejected: { label: "Rejected", icon: "✕", className: "bg-red-50 text-rejected ring-red-200" },
  insufficient: { label: "Insufficient evidence", icon: "?", className: "bg-amber-50 text-insufficient ring-amber-200" },
  needs_review: { label: "Needs review", icon: "!", className: "bg-violet-50 text-review ring-violet-200" },
  queued: { label: "Queued", icon: "…", className: "bg-slate-50 text-slate-700 ring-slate-200" },
  running: { label: "Running", icon: "↻", className: "bg-blue-50 text-accent ring-blue-200" },
  completed: { label: "Completed", icon: "✓", className: "bg-emerald-50 text-supported ring-emerald-200" },
  partial: { label: "Partial", icon: "◐", className: "bg-amber-50 text-insufficient ring-amber-200" },
  failed: { label: "Failed", icon: "✕", className: "bg-red-50 text-rejected ring-red-200" },
  cancelled: { label: "Cancelled", icon: "–", className: "bg-slate-50 text-slate-600 ring-slate-200" },
  high: { label: "High", icon: "▲", className: "bg-red-50 text-rejected ring-red-200" },
  medium: { label: "Medium", icon: "■", className: "bg-amber-50 text-insufficient ring-amber-200" },
  low: { label: "Low", icon: "▼", className: "bg-sky-50 text-sky-800 ring-sky-200" },
  info: { label: "Info", icon: "i", className: "bg-slate-50 text-slate-700 ring-slate-200" },
  confirm: { label: "Confirmed by reviewer", icon: "✓", className: "bg-emerald-50 text-supported ring-emerald-200" },
  reject: { label: "Rejected by reviewer", icon: "✕", className: "bg-red-50 text-rejected ring-red-200" },
  uncertain: { label: "Reviewer uncertain", icon: "?", className: "bg-amber-50 text-insufficient ring-amber-200" },
};

const UNKNOWN = { label: "Unknown", icon: "·", className: "bg-slate-50 text-slate-600 ring-slate-200" };

export function statusLabel(status: string | null | undefined) {
  return (status && KNOWN[status]?.label) || UNKNOWN.label;
}

export function StatusBadge({ status, className }: { status: string | null | undefined; className?: string }) {
  const meta = (status && KNOWN[status]) || UNKNOWN;
  return (
    <span
      className={clsx(
        "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset whitespace-nowrap",
        meta.className,
        className,
      )}
    >
      <span aria-hidden="true">{meta.icon}</span>
      {meta.label}
    </span>
  );
}
