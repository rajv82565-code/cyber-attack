"use client";

import { useSession } from "@/features/session/useSession";

// Read-only in v1: roles, retention and service availability. Saved secrets are never displayed.
export function SettingsScreen() {
  const session = useSession();
  return (
    <div className="max-w-2xl space-y-4">
      <h1 className="text-xl font-semibold tracking-tight">Settings</h1>
      <section className="rounded-lg border border-line bg-panel p-4 text-sm">
        <h2 className="font-semibold">Your account</h2>
        <p className="mt-1">
          {session.data?.display_name} · role <b>{session.data?.role}</b>
        </p>
        <p className="mt-2 text-slate-600">
          Administrators manage membership and service settings, but opening case contents still
          requires a separate case permission.
        </p>
      </section>
      <section className="rounded-lg border border-line bg-panel p-4 text-sm">
        <h2 className="font-semibold">Retention</h2>
        <p className="mt-1 text-slate-600">
          Define retention rules before using real data. When a source expires, its evidence shows as
          unavailable and reports keep no sensitive excerpts.
        </p>
      </section>
      <section className="rounded-lg border border-line bg-panel p-4 text-sm">
        <h2 className="font-semibold">Services</h2>
        <p className="mt-1 text-slate-600">
          The local language model is optional and disabled by default. If it is unavailable, runs
          finish as partial with deterministic explanations.
        </p>
      </section>
    </div>
  );
}
