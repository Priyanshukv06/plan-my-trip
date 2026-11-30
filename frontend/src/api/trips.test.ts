import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { useSharedTrip } from "../hooks/useSharedTrip";
import { useTripSharing } from "../hooks/useTripSharing";
import { findSavedTrip, listSavedTrips, rememberSavedTrip } from "../lib/savedTrips";
import { jsonResponse, makeItinerary } from "../test/fixtures";
import { randomToken, saveTrip, newSaveAttempt } from "./trips";

beforeEach(() => localStorage.clear());
afterEach(() => vi.unstubAllGlobals());

const created = (slug = "abcDEF123456") => ({
  slug,
  itinerary: makeItinerary(),
  created_at: "2026-11-24T10:00:00Z",
  schema_version: 1,
  management_token: "ignored-by-client",
});

test("tokens are URL-safe and long enough for the server", () => {
  const token = randomToken(32);
  expect(token).toMatch(/^[A-Za-z0-9_-]{43}$/);
  expect(randomToken(32)).not.toBe(token);
  expect(newSaveAttempt().idempotencyKey.length).toBeGreaterThanOrEqual(16);
});

test("save sends the management token and idempotency key as headers", async () => {
  const fetchMock = vi.fn().mockResolvedValue(jsonResponse(created(), 201));
  vi.stubGlobal("fetch", fetchMock);
  const attempt = newSaveAttempt();
  const result = await saveTrip(makeItinerary(), { description: "Kyoto" }, attempt, new AbortController().signal);

  expect(result.ok && result.data.slug).toBe("abcDEF123456");
  const init = fetchMock.mock.calls[0]![1] as RequestInit;
  expect(init.headers).toMatchObject({
    Authorization: `Bearer ${attempt.managementToken}`,
    "Idempotency-Key": attempt.idempotencyKey,
  });
  expect(JSON.parse(String(init.body))).toEqual({ itinerary: makeItinerary(), request: { description: "Kyoto" } });
});

test("a retried save reuses the same credentials, so the server returns the same trip", async () => {
  const fetchMock = vi
    .fn()
    .mockRejectedValueOnce(new TypeError("connection lost"))
    .mockResolvedValueOnce(jsonResponse(created(), 201));
  vi.stubGlobal("fetch", fetchMock);
  const itinerary = makeItinerary();
  const { result } = renderHook(() => useTripSharing(itinerary, null));

  await act(() => result.current.save());
  expect(result.current.status).toBe("error");
  await act(() => result.current.save());

  expect(result.current.status).toBe("saved");
  expect(result.current.url).toBe(`${window.location.origin}/t/abcDEF123456`);
  const auth = (n: number) => (fetchMock.mock.calls[n]![1] as RequestInit).headers as Record<string, string>;
  expect(auth(0)).toEqual(auth(1));
  expect(findSavedTrip("abcDEF123456")?.token).toBe(auth(1).Authorization!.slice(7));
});

test("revoke and delete use the stored token and update local records", async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(jsonResponse(created(), 201))
    .mockResolvedValueOnce(new Response(null, { status: 204 }))
    .mockResolvedValueOnce(new Response(null, { status: 204 }));
  vi.stubGlobal("fetch", fetchMock);
  const itinerary = makeItinerary();
  const { result } = renderHook(() => useTripSharing(itinerary, null));

  await act(() => result.current.save());
  await act(() => result.current.revoke());
  expect(result.current.status).toBe("revoked");
  expect(findSavedTrip("abcDEF123456")?.revoked).toBe(true);
  expect(fetchMock.mock.calls[1]![0]).toBe("/api/trips/abcDEF123456/revoke");

  await act(() => result.current.remove());
  expect(result.current.status).toBe("deleted");
  expect((fetchMock.mock.calls[2]![1] as RequestInit).method).toBe("DELETE");
  expect(listSavedTrips()).toEqual([]);
});

test("a shared trip loads; management is offered only with a stored token", async () => {
  vi.stubGlobal("fetch", vi.fn().mockImplementation(async () => jsonResponse(created())));
  const first = renderHook(() => useSharedTrip("abcDEF123456"));
  await waitFor(() => expect(first.result.current.state.status).toBe("loaded"));
  expect(first.result.current.state).toMatchObject({ canManage: false });

  rememberSavedTrip({ slug: "abcDEF123456", title: "Kyoto", token: "t".repeat(43), savedAt: "2026-11-24" });
  const second = renderHook(() => useSharedTrip("abcDEF123456"));
  await waitFor(() => expect(second.result.current.state.status).toBe("loaded"));
  expect(second.result.current.state).toMatchObject({ canManage: true });
});

test("a revoked or unknown link reports trip_not_found", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse({ error: { code: "trip_not_found", message: "x" } }, 404)));
  const { result } = renderHook(() => useSharedTrip("abcDEF123456"));
  await waitFor(() => expect(result.current.state.status).toBe("error"));
  expect(result.current.state).toMatchObject({ error: { code: "trip_not_found" } });
});
