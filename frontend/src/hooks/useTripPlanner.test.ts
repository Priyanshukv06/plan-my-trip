import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { jsonResponse, makeItinerary, routeFetch, sseResponse, streamFor } from "../test/fixtures";
import { initialPlannerState, plannerReducer, useTripPlanner } from "./useTripPlanner";

afterEach(() => vi.unstubAllGlobals());

const STREAM = "/api/itineraries/stream";
const REFINE = "/api/itineraries/refine";
const LOCATE = "/api/itineraries/locate";

test("success keeps the request and bumps the version", async () => {
  routeFetch({ [STREAM]: [() => streamFor(makeItinerary())] });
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
  routeFetch({
    [STREAM]: [sseResponse([["start", {}], ["day", day], ["error", { error: { code: "upstream_error", message: "x" } }]])],
  });
  const { result } = renderHook(() => useTripPlanner());

  await act(() => result.current.generate({ description: "Kyoto" }));

  expect(result.current.status).toBe("error");
  expect(result.current.partialDays).toEqual([day]);
});

test("a stale response never overwrites a newer one", async () => {
  const pending: Array<(r: Response) => void> = [];
  routeFetch({ [STREAM]: [() => new Promise<Response>((resolve) => pending.push(resolve))] });
  const { result } = renderHook(() => useTripPlanner());

  act(() => void result.current.generate({ description: "first" }));
  act(() => void result.current.generate({ description: "second" }));

  await act(async () => pending[1]!(streamFor(makeItinerary("Second trip"))));
  await act(async () => pending[0]!(streamFor(makeItinerary("First trip"))));

  await waitFor(() => expect(result.current.status).toBe("success"));
  expect(result.current.itinerary?.title).toBe("Second trip");
});

test("a failure keeps the previous itinerary and retry resends the same request", async () => {
  const { calls } = routeFetch({
    [STREAM]: [
      () => streamFor(makeItinerary("Old plan")),
      () => jsonResponse({ error: { code: "upstream_error", message: "x" } }, 502),
      () => streamFor(makeItinerary("New plan")),
    ],
  });
  const { result } = renderHook(() => useTripPlanner());

  await act(() => result.current.generate({ description: "a" }));
  await act(() => result.current.generate({ description: "b", preferences: { days: 2 } }));
  expect(result.current.status).toBe("error");
  expect(result.current.itinerary?.title).toBe("Old plan");

  await act(async () => result.current.retry());
  await waitFor(() => expect(result.current.itinerary?.title).toBe("New plan"));
  expect(calls(STREAM)[2]).toEqual({ description: "b", preferences: { days: 2 } });
});

test("refine sends the edited plan and replaces it on success", async () => {
  const { calls } = routeFetch({
    [STREAM]: [() => streamFor(makeItinerary("Original"))],
    [REFINE]: [() => jsonResponse(makeItinerary("Refined"))],
  });
  const { result } = renderHook(() => useTripPlanner());

  await act(() => result.current.generate({ description: "Kyoto" }));
  await act(() => result.current.refine("Make it relaxed"));

  const [body] = calls(REFINE);
  expect(body.instruction).toBe("Make it relaxed");
  expect(body.itinerary.title).toBe("Original");
  expect(result.current.itinerary?.title).toBe("Refined");
  expect(result.current.version).toBe(2);
  expect(result.current.isRefining).toBe(false);
});

test("a single-day refine sends the target day and the day-count option", async () => {
  const { calls } = routeFetch({
    [STREAM]: [() => streamFor(makeItinerary("Original"))],
    [REFINE]: [() => jsonResponse(makeItinerary("Refined"))],
  });
  const { result } = renderHook(() => useTripPlanner());

  await act(() => result.current.generate({ description: "Kyoto", preferences: { days: 1 } }));
  await act(() => result.current.refine("More food", { targetDayId: "d1" }));
  await act(() => result.current.refine("Add a day", { allowDayCountChange: true }));

  const [first, second] = calls(REFINE);
  expect(first).toMatchObject({ target_day_id: "d1", preferences: { days: 1 } });
  expect(first.allow_day_count_change).toBeUndefined();
  expect(second).toMatchObject({ allow_day_count_change: true });
  expect(second.target_day_id).toBeUndefined();
});

test("map statuses are tracked per stop", async () => {
  routeFetch({
    [STREAM]: [() => streamFor(makeItinerary())],
    [LOCATE]: [
      () =>
        sseResponse([
          ["area", {}],
          ["point", { stop_id: "d1-s1", status: "unresolved", lat: null, lng: null }],
          ["done", { found: 0, missing: 1, skipped: 0 }],
        ]),
    ],
  });
  const { result } = renderHook(() => useTripPlanner());
  await act(() => result.current.generate({ description: "Kyoto" }));
  await waitFor(() => expect(result.current.mapStatus).toBe("ready"));
  expect(result.current.locationStatus).toEqual({ "d1-s1": "unresolved" });
  expect(result.current.itinerary?.days[0]?.stops[0]?.lat ?? null).toBeNull();
});

test("a failed refine keeps the current plan and reports the error separately", async () => {
  routeFetch({
    [STREAM]: [() => streamFor(makeItinerary("Original"))],
    [REFINE]: [() => jsonResponse({ error: { code: "invalid_response", message: "x" } }, 502)],
  });
  const { result } = renderHook(() => useTripPlanner());

  await act(() => result.current.generate({ description: "Kyoto" }));
  await act(() => result.current.refine("Something"));

  expect(result.current.itinerary?.title).toBe("Original");
  expect(result.current.status).toBe("success");
  expect(result.current.refineError?.code).toBe("invalid_response");
});

test("a new plan during a refinement resets the refining flag", () => {
  let state = plannerReducer(initialPlannerState, { type: "refine-start" });
  expect(state.isRefining).toBe(true);
  state = plannerReducer(state, { type: "start", request: { description: "new" } });
  expect(state.isRefining).toBe(false);
});

test("removing a stop updates the plan without an AI request", async () => {
  const { calls } = routeFetch({ [STREAM]: [() => streamFor(makeItinerary())] });
  const { result } = renderHook(() => useTripPlanner());

  await act(() => result.current.generate({ description: "Kyoto" }));
  act(() => result.current.removeStop("d1", "d1-s1"));

  expect(result.current.itinerary?.days[0]?.stops).toEqual([]);
  expect(calls(STREAM)).toHaveLength(1);
});

test("a new plan is located automatically and coordinates are merged into its stops", async () => {
  const area = { lat: 35, lng: 135.7, south: 34.9, west: 135.6, north: 35.1, east: 135.9 };
  const { calls } = routeFetch({
    [STREAM]: [() => streamFor(makeItinerary())],
    [LOCATE]: [
      () =>
        sseResponse([
          ["area", area],
          ["point", { stop_id: "d1-s1", lat: 34.96, lng: 135.77 }],
          ["done", { found: 1, missing: 0 }],
        ]),
    ],
  });
  const { result } = renderHook(() => useTripPlanner());

  await act(() => result.current.generate({ description: "Kyoto" }));
  await waitFor(() => expect(result.current.mapStatus).toBe("ready"));

  expect(calls(LOCATE)[0].itinerary.destination).toBe("Kyoto, Japan");
  expect(result.current.mapArea).toEqual(area);
  expect(result.current.itinerary?.days[0]?.stops[0]).toMatchObject({ lat: 34.96, lng: 135.77 });
});

test("a map failure never affects the plan", async () => {
  routeFetch({
    [STREAM]: [() => streamFor(makeItinerary())],
    [LOCATE]: [() => jsonResponse({ error: { code: "internal_error", message: "x" } }, 500)],
  });
  const { result } = renderHook(() => useTripPlanner());

  await act(() => result.current.generate({ description: "Kyoto" }));
  await waitFor(() => expect(result.current.mapStatus).toBe("ready"));
  expect(result.current.status).toBe("success");
  expect(result.current.error).toBeNull();
});
