"use client";

import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { ApiError } from "@/lib/api/client";

function redirectOnExpiredSession(error: unknown) {
  if (error instanceof ApiError && error.status === 401 && typeof window !== "undefined") {
    if (!window.location.pathname.startsWith("/sign-in")) {
      const next = encodeURIComponent(window.location.pathname);
      window.location.assign(`/sign-in?next=${next}`);
    }
  }
}

export function Providers({ children }: { children: ReactNode }) {
  const [client] = useState(
    () =>
      new QueryClient({
        queryCache: new QueryCache({ onError: redirectOnExpiredSession }),
        mutationCache: new MutationCache({ onError: redirectOnExpiredSession }),
        defaultOptions: {
          queries: {
            staleTime: 15_000,
            refetchOnWindowFocus: false,
            // The API client already retries transient failures for reads.
            retry: false,
          },
        },
      }),
  );
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}
