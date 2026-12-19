"use client";

import { useQuery } from "@tanstack/react-query";
import { AsyncPanel } from "@/components/feedback/AsyncPanel";
import { api } from "@/lib/api/client";
import { useSignIn } from "@/features/session/useSession";

export function SignInScreen() {
  const users = useQuery({ queryKey: ["demo-users"], queryFn: api.session.demoUsers });
  const signIn = useSignIn();
  return (
    <div className="grid min-h-screen place-items-center bg-ink px-4">
      <div className="w-full max-w-sm rounded-lg bg-panel p-6 shadow-xl">
        <h1 className="text-lg font-semibold">Sign in to SentinelMesh</h1>
        <p className="mt-1 text-sm text-slate-600">
          Local demonstration accounts with fictional data. Each sees only its assigned cases.
        </p>
        <div className="mt-4">
          <AsyncPanel isLoading={users.isLoading} error={users.error} data={users.data}>
            {(list) => (
              <ul className="space-y-2">
                {list.map((u) => (
                  <li key={u.id}>
                    <button
                      className="w-full rounded-md border border-line px-3 py-2 text-left text-sm hover:border-accent"
                      onClick={() => signIn.mutate(u.id)}
                      disabled={signIn.isPending}
                    >
                      <span className="font-medium">{u.display_name}</span>
                      <span className="ml-2 text-xs text-slate-500">{u.role}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </AsyncPanel>
          {signIn.error && (
            <p role="alert" className="mt-3 text-sm text-rejected">
              {signIn.error.message}
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
