"use client";

import clsx from "clsx";
import { useRef, type KeyboardEvent } from "react";

export interface TabItem<T extends string> {
  id: T;
  label: string;
}

// Accessible tab list: arrow keys move between tabs, the active tab is in the URL.
export function Tabs<T extends string>({
  items,
  active,
  onChange,
  label,
}: {
  items: TabItem<T>[];
  active: T;
  onChange: (id: T) => void;
  label: string;
}) {
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const onKey = (e: KeyboardEvent, index: number) => {
    const delta = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (!delta) return;
    e.preventDefault();
    const next = (index + delta + items.length) % items.length;
    refs.current[next]?.focus();
    onChange(items[next]!.id);
  };
  return (
    <div role="tablist" aria-label={label} className="flex gap-1 border-b border-line">
      {items.map((item, i) => (
        <button
          key={item.id}
          ref={(el) => {
            refs.current[i] = el;
          }}
          role="tab"
          id={`tab-${item.id}`}
          aria-selected={item.id === active}
          aria-controls={`panel-${item.id}`}
          tabIndex={item.id === active ? 0 : -1}
          onKeyDown={(e) => onKey(e, i)}
          onClick={() => onChange(item.id)}
          className={clsx(
            "-mb-px border-b-2 px-3 py-2 text-sm font-medium",
            item.id === active
              ? "border-accent text-accent"
              : "border-transparent text-slate-600 hover:text-ink",
          )}
        >
          {item.label}
        </button>
      ))}
    </div>
  );
}
