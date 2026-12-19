// The one typed HTTP client. Every request goes through here so errors, CSRF headers and
// credentials are handled identically on every screen.

import { config } from "@/lib/config";
import type { components } from "@/lib/api/generated";

type Schemas = components["schemas"];
export type CaseOut = Schemas["CaseOut"];
export type CaseDetail = Schemas["CaseDetail"];
export type CasePage = Schemas["CasePage"];
export type SourceOut = Schemas["SourceOut"];
export type EventOut = Schemas["EventOut"];
export type EventPage = Schemas["EventPage"];
export type EvidenceExcerpt = Schemas["EvidenceExcerpt"];
export type RunOut = Schemas["RunOut"];
export type RunAccepted = Schemas["RunAccepted"];
export type FindingOut = Schemas["FindingOut"];
export type LinkOut = Schemas["LinkOut"];
export type LinkDetail = Schemas["LinkDetail"];
export type ReviewOut = Schemas["ReviewOut"];
export type ReviewCreate = Schemas["ReviewCreate"];
export type UserOut = Schemas["UserOut"];
export type DashboardOut = Schemas["DashboardOut"];
export type PluginsOut = Schemas["PluginsOut"];
export type ConnectorOut = Schemas["ConnectorOut"];
export type ConnectorFileOut = Schemas["ConnectorFileOut"];

/** @public Used by features/uploads/components/UploadPanel.tsx (knip misses this import). */
export interface FieldError {
  field?: string | null;
  row?: number;
  message?: string;
  code?: string;
}

export interface Problem {
  title: string;
  status: number;
  detail: string;
  code: string;
  request_id: string;
  errors?: FieldError[];
  [extra: string]: unknown;
}

export class ApiError extends Error {
  constructor(public problem: Problem) {
    super(problem.detail);
    this.name = "ApiError";
  }
  get status() {
    return this.problem.status;
  }
  get code() {
    return this.problem.code;
  }
  /** Field-level messages keyed by field name, for forms. */
  fieldErrors(): Record<string, string> {
    const out: Record<string, string> = {};
    for (const e of this.problem.errors ?? []) {
      if (e.field && !out[e.field]) out[e.field] = e.message ?? this.problem.detail;
    }
    return out;
  }
}

const TRANSIENT = new Set([502, 503, 504]);

async function toProblem(response: Response): Promise<Problem> {
  try {
    const body = await response.json();
    if (body && typeof body.detail === "string" && typeof body.code === "string") return body;
  } catch {
    /* fall through */
  }
  return {
    title: response.statusText || "Error",
    status: response.status,
    detail: "The server returned an unexpected response.",
    code: "UNEXPECTED_RESPONSE",
    request_id: response.headers.get("x-request-id") ?? "unknown",
  };
}

type Init = Omit<RequestInit, "body"> & { body?: unknown; idempotencyKey?: string };

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

export async function request<T>(path: string, init: Init = {}): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase();
  const headers = new Headers(init.headers);
  let body: BodyInit | undefined;
  if (init.body instanceof FormData) {
    body = init.body;
  } else if (init.body !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(init.body);
  }
  if (method !== "GET") headers.set("X-Requested-With", "sentinelmesh");
  if (init.idempotencyKey) headers.set("Idempotency-Key", init.idempotencyKey);

  // Only safe reads are retried automatically, with backoff and jitter.
  const attempts = method === "GET" ? 3 : 1;
  for (let attempt = 1; ; attempt++) {
    let response: Response;
    try {
      response = await fetch(`${config.apiBase}${path}`, {
        ...init,
        method,
        headers,
        body,
        credentials: "same-origin",
      });
    } catch {
      if (attempt < attempts) {
        await sleep(2 ** attempt * 200 + Math.random() * 200);
        continue;
      }
      throw new ApiError({
        title: "Network error",
        status: 0,
        detail: "Could not reach the server. Check your connection and try again.",
        code: "NETWORK_ERROR",
        request_id: "none",
      });
    }
    if (response.ok) {
      if (response.status === 204) return undefined as T;
      const type = response.headers.get("content-type") ?? "";
      return (type.includes("json") ? response.json() : response.text()) as Promise<T>;
    }
    if (TRANSIENT.has(response.status) && attempt < attempts) {
      await sleep(2 ** attempt * 200 + Math.random() * 200);
      continue;
    }
    throw new ApiError(await toProblem(response));
  }
}

export const api = {
  session: {
    demoUsers: () => request<UserOut[]>("/session/demo-users"),
    current: () => request<UserOut>("/session"),
    signIn: (user_id: string) => request<UserOut>("/session", { method: "POST", body: { user_id } }),
    signOut: () => request<void>("/session", { method: "DELETE" }),
  },
  dashboard: () => request<DashboardOut>("/dashboard"),
  cases: {
    list: (params: { status?: string; cursor?: string; limit?: number } = {}) => {
      const q = new URLSearchParams();
      if (params.status) q.set("status", params.status);
      if (params.cursor) q.set("cursor", params.cursor);
      if (params.limit) q.set("limit", String(params.limit));
      const qs = q.toString();
      return request<CasePage>(`/cases${qs ? `?${qs}` : ""}`);
    },
    get: (caseId: string) => request<CaseDetail>(`/cases/${caseId}`),
    create: (body: { title: string; description?: string }) =>
      request<CaseOut>("/cases", { method: "POST", body }),
    setMember: (caseId: string, user_id: string, permission: "analyst" | "reviewer") =>
      request<void>(`/cases/${caseId}/members`, { method: "PUT", body: { user_id, permission } }),
  },
  sources: {
    list: (caseId: string) => request<SourceOut[]>(`/cases/${caseId}/sources`),
    upload: (caseId: string, kind: string, namespace: string, file: File) => {
      const form = new FormData();
      form.set("kind", kind);
      form.set("namespace", namespace);
      form.set("file", file);
      return request<SourceOut>(`/cases/${caseId}/sources`, { method: "POST", body: form });
    },
  },
  events: {
    list: (caseId: string, cursor?: string) =>
      request<EventPage>(
        `/cases/${caseId}/events?limit=100${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ""}`,
      ),
    get: (caseId: string, eventId: string) =>
      request<EvidenceExcerpt>(`/cases/${caseId}/events/${eventId}`),
  },
  runs: {
    list: (caseId: string) => request<RunOut[]>(`/cases/${caseId}/runs`),
    get: (caseId: string, runId: string) => request<RunOut>(`/cases/${caseId}/runs/${runId}`),
    start: (caseId: string, source_ids: string[], mode: "verified" | "baseline", key: string) =>
      request<RunAccepted>(`/cases/${caseId}/runs`, {
        method: "POST",
        body: { source_ids, mode },
        idempotencyKey: key,
      }),
    findings: (caseId: string, runId: string) =>
      request<FindingOut[]>(`/cases/${caseId}/runs/${runId}/findings`),
    links: (caseId: string, runId: string) =>
      request<LinkOut[]>(`/cases/${caseId}/runs/${runId}/links`),
    reportUrl: (caseId: string, runId: string) =>
      `${config.apiBase}/cases/${caseId}/runs/${runId}/report?format=html`,
  },
  links: {
    get: (caseId: string, linkId: string) => request<LinkDetail>(`/cases/${caseId}/links/${linkId}`),
    review: (caseId: string, linkId: string, body: ReviewCreate) =>
      request<ReviewOut>(`/cases/${caseId}/links/${linkId}/reviews`, { method: "POST", body }),
  },
  plugins: () => request<PluginsOut>("/plugins"),
  connectors: {
    list: (caseId: string) => request<ConnectorOut[]>(`/cases/${caseId}/connectors`),
    create: (caseId: string, kind: string, config: Record<string, unknown>) =>
      request<ConnectorOut>(`/cases/${caseId}/connectors`, { method: "POST", body: { kind, config } }),
    setEnabled: (caseId: string, id: string, enabled: boolean) =>
      request<ConnectorOut>(`/cases/${caseId}/connectors/${id}`, { method: "PUT", body: { enabled } }),
    poll: (caseId: string, id: string) =>
      request<ConnectorOut>(`/cases/${caseId}/connectors/${id}/poll`, { method: "POST" }),
    files: (caseId: string, id: string) =>
      request<ConnectorFileOut[]>(`/cases/${caseId}/connectors/${id}/files?limit=50`),
  },
  evaluation: (split: "test" | "development" = "test") =>
    request<EvaluationResults>(`/evaluation/results?split=${split}`),
};

export interface VariantResult {
  name: string;
  precision: number | null;
  recall: number | null;
  f1: number | null;
  false_positive_rate: number | null;
  review_rate: number | null;
  counts: Record<string, number>;
  by_family: Record<string, Record<string, number>>;
  example_errors: { case_id: string; family: string; pair: string[]; error: string }[];
}

export interface EvaluationResults {
  dataset: string;
  split: string;
  cases: number;
  label_definition: string;
  window_minutes: number;
  variants: Record<string, VariantResult>;
  not_run: Record<string, string>;
  note: string;
}
