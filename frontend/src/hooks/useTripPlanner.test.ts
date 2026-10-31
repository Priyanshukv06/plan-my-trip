import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { jsonResponse, makeItinerary } from "../test/fixtures";
import { useTripPlanner } from "./useTripPlanner";

afterEach(() => vi.unstubAllGlobals());

/** fetch mock whose responses are released manually, in any order. */
function controllableFetch() {
  const pending: Array<(r: Response) => void> = [];
  const fetchMock = vi.fn(
    () =>
      new Promise<Response>((resolve) => {
        pending.push(resolve);
      }),
  );
  vi.stubGlobal("fetch", fetchMock);
  return pending;
}

test("success keeps the request and bumps the version", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse(makeItinerary())));
  const { result } = renderHook(() => useTripPlanner());

  await act(() => result.current.generate({ description: "Kyoto" }));

  expect(result.current.status).toBe("success");
  expect(result.current.version).toBe(1);
  expect(result.current.lastRequest).toEqual({ description: "Kyoto" });
});

test("a stale response never overwrites a newer one", async () => {
  const pending = controllableFetch();
  const { result } = renderHook(() => useTripPlanner());

  act(() => void result.current.generate({ description: "first" }));
  act(() => void result.current.generate({ description: "second" }));

  await act(async () => pending[1]!(jsonResponse(makeItinerary("Second trip"))));
  await act(async () => pending[0]!(jsonResponse(makeItinerary("First trip"))));

  await waitFor(() => expect(result.current.status).toBe("success"));
  expect(result.current.itinerary?.title).toBe("Second trip");
  expect(result.current.lastRequest?.description).toBe("second");
});

test("a failure keeps the previous itinerary and retry resends the same request", async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(jsonResponse(makeItinerary("Old plan")))
    .mockResolvedValueOnce(jsonResponse({ error: { code: "upstream_error", message: "x" } }, 502))
    .mockResolvedValueOnce(jsonResponse(makeItinerary("New plan")));
  vi.stubGlobal("fetch", fetchMock);
  const { result } = renderHook(() => useTripPlanner());

  await act(() => result.current.generate({ description: "a" }));
  await act(() => result.current.generate({ description: "b", preferences: { days: 2 } }));
  expect(result.current.status).toBe("error");
  expect(result.current.itinerary?.title).toBe("Old plan");

  await act(async () => result.current.retry());
  await waitFor(() => expect(result.current.itinerary?.title).toBe("New plan"));
  expect(JSON.parse(fetchMock.mock.calls[2]![1].body)).toEqual({ description: "b", preferences: { days: 2 } });
});
