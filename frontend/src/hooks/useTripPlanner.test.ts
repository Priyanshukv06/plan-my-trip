import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { jsonResponse, makeItinerary, sseResponse, streamFor } from "../test/fixtures";
import { initialPlannerState, plannerReducer, useTripPlanner } from "./useTripPlanner";

afterEach(() => vi.unstubAllGlobals());

test("success keeps the request and bumps the version", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(streamFor(makeItinerary())));
  const { result } = renderHook(() => useTripPlanner());

  await act(() => result.current.generate({ description: "Kyoto" }));

  expect(result.current.status).toBe("success");
  expect(result.current.version).toBe(1);
  expect(result.current.partialDays).toEqual([]);
  expect(result.current.lastRequest).toEqual({ description: "Kyoto" });
});

test("reducer: days accumulate while streaming and a retry clears them", () => {
  const day = makeItinerary().days[0]!;
  let state = plannerReducer(initialPlannerState, { type: "start", request: { description: "x" } });
  expect(state.status).toBe("loading");
  state = plannerReducer(state, { type: "stream", update: { type: "start" } });
  expect(state.status).toBe("streaming");
  state = plannerReducer(state, { type: "stream", update: { type: "day", day } });
  state = plannerReducer(state, { type: "stream", update: { type: "day", day } });
  expect(state.partialDays).toHaveLength(2);
  state = plannerReducer(state, { type: "stream", update: { type: "retry" } });
  expect(state.partialDays).toEqual([]);
});

test("a failed stream keeps the days that already arrived", async () => {
  const day = makeItinerary().days[0]!;
  const response = sseResponse([["start", {}], ["day", day], ["error", { error: { code: "upstream_error", message: "x" } }]]);
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));
  const { result } = renderHook(() => useTripPlanner());

  await act(() => result.current.generate({ description: "Kyoto" }));

  expect(result.current.status).toBe("error");
  expect(result.current.partialDays).toEqual([day]);
});

test("a stale response never overwrites a newer one", async () => {
  const pending: Array<(r: Response) => void> = [];
  vi.stubGlobal("fetch", vi.fn(() => new Promise<Response>((resolve) => pending.push(resolve))));
  const { result } = renderHook(() => useTripPlanner());

  act(() => void result.current.generate({ description: "first" }));
  act(() => void result.current.generate({ description: "second" }));

  await act(async () => pending[1]!(streamFor(makeItinerary("Second trip"))));
  await act(async () => pending[0]!(streamFor(makeItinerary("First trip"))));

  await waitFor(() => expect(result.current.status).toBe("success"));
  expect(result.current.itinerary?.title).toBe("Second trip");
});

test("a failure keeps the previous itinerary and retry resends the same request", async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(streamFor(makeItinerary("Old plan")))
    .mockResolvedValueOnce(jsonResponse({ error: { code: "upstream_error", message: "x" } }, 502))
    .mockResolvedValueOnce(streamFor(makeItinerary("New plan")));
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
