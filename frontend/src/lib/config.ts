// Browser-visible configuration only. Never put secrets or internal URLs here.
export const config = {
  apiBase: process.env.NEXT_PUBLIC_API_BASE ?? "/api/v1",
  pollIntervalMs: 3000,
} as const;
