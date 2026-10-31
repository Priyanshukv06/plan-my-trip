import { afterEach, describe, expect, test, vi } from "vitest";
import { jsonResponse, makeItinerary } from "../test/fixtures";
import { looksLikeItinerary, postJson } from "./client";
import { generateItinerary } from "./itineraries";

const request = { description: "Kyoto" };

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("generateItinerary", () => {
  test("returns the itinerary on success", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse(makeItinerary())));
    const result = await generateItinerary(request, new AbortController().signal);
    expect(result.ok && result.data.destination).toBe("Kyoto, Japan");
  });

  test("maps a server error code to a friendly message", async () => {
    const body = { error: { code: "rate_limited", message: "server text" } };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse(body, 429)));
    const result = await generateItinerary(request, new AbortController().signal);
    expect(result).toEqual({
      ok: false,
      error: { code: "rate_limited", message: "The AI is busy right now. Try again in a minute." },
    });
  });

  test("keeps field errors for invalid requests", async () => {
    const fields = [{ path: "preferences.days", message: "too big" }];
    const body = { error: { code: "invalid_request", message: "x", fields } };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse(body, 422)));
    const result = await generateItinerary(request, new AbortController().signal);
    expect(!result.ok && result.error.fields).toEqual(fields);
  });

  test("unknown server codes and non-JSON errors become 'unknown'", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("<html>502</html>", { status: 502 })));
    const result = await generateItinerary(request, new AbortController().signal);
    expect(!result.ok && result.error.code).toBe("unknown");
  });

  test("a garbage 200 body is invalid_response", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse({ days: "three" })));
    const result = await generateItinerary(request, new AbortController().signal);
    expect(!result.ok && result.error.code).toBe("invalid_response");
  });

  test("network failure", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    const result = await generateItinerary(request, new AbortController().signal);
    expect(!result.ok && result.error.code).toBe("network");
  });
});

test("times out a hung request", async () => {
  vi.useFakeTimers();
  vi.stubGlobal(
    "fetch",
    vi.fn((_url: string, init: RequestInit) => {
      return new Promise((_resolve, reject) => {
        init.signal?.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
      });
    }),
  );
  const pending = postJson("/x", {}, { signal: new AbortController().signal, isValid: looksLikeItinerary, timeoutMs: 1000 });
  await vi.advanceTimersByTimeAsync(1000);
  const result = await pending;
  expect(!result.ok && result.error.code).toBe("timeout");
});

test("our own rate limit has its own message", async () => {
  const body = { error: { code: "too_many_requests", message: "x" } };
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse(body, 429)));
  const result = await generateItinerary(request, new AbortController().signal);
  expect(!result.ok && result.error.message).toBe("You're planning very fast! Please wait a minute and try again.");
});
