"use client";

import { create } from "zustand";

// Feature-local shared selection between graph, timeline and link table.
// Stores IDs only (never evidence content) and resets when the case or run changes.
interface SelectionState {
  scope: string | null;
  eventIds: string[];
  linkId: string | null;
  selectLink: (linkId: string, eventIds: string[]) => void;
  selectEvent: (eventId: string) => void;
  clear: () => void;
  ensureScope: (scope: string) => void;
}

export const useSelection = create<SelectionState>((set, get) => ({
  scope: null,
  eventIds: [],
  linkId: null,
  selectLink: (linkId, eventIds) => set({ linkId, eventIds }),
  selectEvent: (eventId) => set({ linkId: null, eventIds: [eventId] }),
  clear: () => set({ linkId: null, eventIds: [] }),
  ensureScope: (scope) => {
    if (get().scope !== scope) set({ scope, linkId: null, eventIds: [] });
  },
}));
