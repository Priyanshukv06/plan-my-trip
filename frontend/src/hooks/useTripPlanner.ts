import { useCallback, useEffect, useReducer, useRef } from "react";
import type { ApiError, Day, Itinerary, TripRequest } from "../api/client";
import { refineItinerary, streamItinerary, type StreamUpdate } from "../api/itineraries";
import { moveStop, removeStop, withoutEmptyDays } from "../lib/editItinerary";

export type PlannerStatus = "idle" | "loading" | "streaming" | "success" | "error";

export interface PlannerState {
  /** loading = waiting for the AI to start; streaming = days are arriving. */
  status: PlannerStatus;
  /** Current itinerary, including the user's own edits. Kept while new requests run or fail. */
  itinerary: Itinerary | null;
  /** Days received so far in the current stream (previews; replaced by the final itinerary). */
  partialDays: Day[];
  error: ApiError | null;
  /** The request that produced the current plan; retry() resends exactly this. */
  lastRequest: TripRequest | null;
  /** Bumped whenever the AI delivers a new itinerary (use as a React key to reset view state). */
  version: number;
  isRefining: boolean;
  /** A failed refinement never replaces the plan; its error is shown next to the refine form. */
  refineError: ApiError | null;
}

type Action =
  | { type: "start"; request: TripRequest }
  | { type: "stream"; update: StreamUpdate }
  | { type: "success"; itinerary: Itinerary }
  | { type: "failure"; error: ApiError }
  | { type: "refine-start" }
  | { type: "refine-success"; itinerary: Itinerary }
  | { type: "refine-failure"; error: ApiError }
  | { type: "edit"; itinerary: Itinerary };

export const initialPlannerState: PlannerState = {
  status: "idle",
  itinerary: null,
  partialDays: [],
  error: null,
  lastRequest: null,
  version: 0,
  isRefining: false,
  refineError: null,
};

export function plannerReducer(state: PlannerState, action: Action): PlannerState {
  switch (action.type) {
    case "start":
      // A new plan supersedes any refinement in flight, so its busy flag is reset here
      // (the old project left `isRefining` stuck in exactly this situation).
      return {
        ...state,
        status: "loading",
        error: null,
        partialDays: [],
        lastRequest: action.request,
        isRefining: false,
        refineError: null,
      };
    case "stream": {
      const { update } = action;
      if (update.type === "start") return { ...state, status: "streaming" };
      if (update.type === "retry") return { ...state, partialDays: [] };
      return { ...state, status: "streaming", partialDays: [...state.partialDays, update.day] };
    }
    case "success":
      return {
        ...state,
        status: "success",
        itinerary: action.itinerary,
        partialDays: [],
        error: null,
        version: state.version + 1,
      };
    case "failure":
      // partialDays are kept so the user still sees what arrived before the failure.
      return { ...state, status: "error", error: action.error };
    case "refine-start":
      return { ...state, isRefining: true, refineError: null };
    case "refine-success":
      return { ...state, itinerary: action.itinerary, isRefining: false, version: state.version + 1 };
    case "refine-failure":
      return { ...state, isRefining: false, refineError: action.error };
    case "edit":
      return { ...state, itinerary: action.itinerary };
  }
}

export function useTripPlanner() {
  const [state, dispatch] = useReducer(plannerReducer, initialPlannerState);
  // Only the newest request (generate or refine) may update state; older ones are aborted.
  const latestId = useRef(0);
  const controllerRef = useRef<AbortController | null>(null);

  const begin = useCallback(() => {
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    const id = ++latestId.current;
    return { signal: controller.signal, isCurrent: () => id === latestId.current };
  }, []);

  const generate = useCallback(
    async (request: TripRequest) => {
      const { signal, isCurrent } = begin();
      dispatch({ type: "start", request });
      const result = await streamItinerary(request, signal, (update) => {
        if (isCurrent()) dispatch({ type: "stream", update });
      });
      if (!isCurrent()) return; // stale: a newer request has started
      dispatch(result.ok ? { type: "success", itinerary: result.data } : { type: "failure", error: result.error });
    },
    [begin],
  );

  const retry = useCallback(() => {
    if (state.lastRequest) void generate(state.lastRequest);
  }, [generate, state.lastRequest]);

  const refine = useCallback(
    async (instruction: string) => {
      if (!state.itinerary) return;
      // Starting a refine aborts whatever request is running; never abandon a new plan midway.
      if (state.status === "loading" || state.status === "streaming") return;
      const current = withoutEmptyDays(state.itinerary); // what the user sees, edits included
      if (current.days.length === 0) return;
      const { signal, isCurrent } = begin();
      dispatch({ type: "refine-start" });
      const result = await refineItinerary(current, instruction, signal);
      if (!isCurrent()) return;
      dispatch(
        result.ok ? { type: "refine-success", itinerary: result.data } : { type: "refine-failure", error: result.error },
      );
    },
    [begin, state.itinerary, state.status],
  );

  const edit = useCallback(
    (change: (itinerary: Itinerary) => Itinerary) => {
      if (state.itinerary && !state.isRefining) dispatch({ type: "edit", itinerary: change(state.itinerary) });
    },
    [state.itinerary, state.isRefining],
  );

  const removeStopById = useCallback(
    (dayId: string, stopId: string) => edit((it) => removeStop(it, dayId, stopId)),
    [edit],
  );
  const moveStopById = useCallback(
    (dayId: string, stopId: string, direction: -1 | 1) => edit((it) => moveStop(it, dayId, stopId, direction)),
    [edit],
  );

  useEffect(() => () => controllerRef.current?.abort(), []);

  return { ...state, generate, retry, refine, removeStop: removeStopById, moveStop: moveStopById };
}
