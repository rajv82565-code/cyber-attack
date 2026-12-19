import { ApiError, request } from "./client";

function respond(status: number, body: unknown, type = "application/problem+json") {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": type } });
}

describe("API client", () => {
  afterEach(() => vi.restoreAllMocks());

  it("maps a 422 problem to field errors the same way for every screen", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      respond(422, {
        title: "Unprocessable Content", status: 422, detail: "Row 12 needs a timestamp with a timezone offset.",
        code: "TIMESTAMP_OFFSET_MISSING", request_id: "req_02",
        errors: [{ row: 12, field: "occurred_at", message: "needs an offset" }],
      }),
    );
    const err = (await request("/x").catch((e: unknown) => e)) as ApiError;
    expect(err).toBeInstanceOf(ApiError);
    expect(err.code).toBe("TIMESTAMP_OFFSET_MISSING");
    expect(err.fieldErrors()).toEqual({ occurred_at: "needs an offset" });
  });

  it("sends the CSRF header and idempotency key on writes, and never retries them", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(respond(503, { detail: "down", code: "X", title: "", status: 503, request_id: "r" }));
    await request("/cases/c/runs", { method: "POST", body: {}, idempotencyKey: "k1" }).catch(() => null);
    expect(spy).toHaveBeenCalledTimes(1);
    const headers = spy.mock.calls[0]![1]!.headers as Headers;
    expect(headers.get("X-Requested-With")).toBe("sentinelmesh");
    expect(headers.get("Idempotency-Key")).toBe("k1");
  });

  it("retries a safe read after a transient failure", async () => {
    const spy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(respond(503, { detail: "down", code: "X", title: "", status: 503, request_id: "r" }))
      .mockResolvedValueOnce(respond(200, { ok: true }, "application/json"));
    await expect(request("/cases")).resolves.toEqual({ ok: true });
    expect(spy).toHaveBeenCalledTimes(2);
  });

  it("wraps a non-problem error body", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("<html>", { status: 500 }));
    const err = (await request("/x").catch((e: unknown) => e)) as ApiError;
    expect(err.code).toBe("UNEXPECTED_RESPONSE");
  });
});
