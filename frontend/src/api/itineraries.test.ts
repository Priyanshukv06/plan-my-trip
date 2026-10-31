import { afterEach, expect, test, vi } from "vitest";
import { jsonResponse, makeItinerary, sseResponse, sseText, streamFor } from "../test/fixtures";
import { streamItinerary, type StreamUpdate } from "./itineraries";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

async function run(response: Response | Promise<Response>, idleMs?: number) {
  vi.stubGlobal("fetch", vi.fn().mockReturnValue(Promise.resolve(response)));
  const updates: StreamUpdate[] = [];
  const result = await streamItinerary({ description: "Kyoto" }, new AbortController().signal, (u) => updates.push(u), idleMs);
  return { result, updates };
}

test("reports start and each day, then resolves with the final itinerary", async () => {
  const itinerary = makeItinerary();
  const { result, updates } = await run(streamFor(itinerary));
  expect(updates.map((u) => u.type)).toEqual(["start", "day"]);
  expect(result).toEqual({ ok: true, data: itinerary });
});

test("works with CRLF and a final event without trailing blank line", async () => {
  const text = sseText([["start", {}], ["done", makeItinerary()]], "\r\n").replace(/\r\n\r\n$/, "");
  const { result } = await run(sseResponse(text, 4));
  expect(result.ok).toBe(true);
});

test("an error event ends the stream with that code", async () => {
  const { result, updates } = await run(
    sseResponse([["start", {}], ["day", makeItinerary().days[0]], ["error", { error: { code: "upstream_error", message: "x" } }]]),
  );
  expect(updates).toHaveLength(2);
  expect(!result.ok && result.error.code).toBe("upstream_error");
});

test("errors before the stream starts come back as HTTP errors", async () => {
  const { result } = await run(jsonResponse({ error: { code: "rate_limited", message: "x" } }, 429));
  expect(!result.ok && result.error.code).toBe("rate_limited");
});

test("a stream that ends without done is interrupted", async () => {
  const { result } = await run(sseResponse([["start", {}]]));
  expect(!result.ok && result.error.code).toBe("stream_interrupted");
});

test("retry events are forwarded", async () => {
  const { updates } = await run(sseResponse([["start", {}], ["retry", {}], ["done", makeItinerary()]]));
  expect(updates.map((u) => u.type)).toEqual(["start", "retry"]);
});

test("a silent stream times out", async () => {
  vi.useFakeTimers();
  vi.stubGlobal(
    "fetch",
    vi.fn((_url: string, init: RequestInit) => {
      const body = new ReadableStream({
        start(controller) {
          init.signal?.addEventListener("abort", () => controller.error(new DOMException("aborted", "AbortError")));
        },
      });
      return Promise.resolve(new Response(body, { status: 200 }));
    }),
  );
  const pending = streamItinerary({ description: "x" }, new AbortController().signal, () => {}, 1000);
  await vi.advanceTimersByTimeAsync(1000);
  const result = await pending;
  expect(!result.ok && result.error.code).toBe("timeout");
});
