import { useCallback, useEffect, useReducer, useRef } from "react";
import type { ApiError, Day, Itinerary, TripRequest } from "../api/client";
import { streamItinerary, type StreamUpdate } from "../api/itineraries";

export type PlannerStatus = "idle" | "loading" | "streaming" | "success" | "error";

export interface PlannerState {
  /** loading = waiting for the AI to start; streaming = days are arriving. */
  status: PlannerStatus;
  /** Last good itinerary. Kept while a new request runs or fails, so the old plan stays visible. */
  itinerary: Itinerary | null;
  /** Days received so far in the current stream (previews; replaced by the final itinerary). */
  partialDays: Day[];
  error: ApiError | null;
  /** The request that produced the current status; retry() resends exactly this. */
  lastRequest: TripRequest | null;
  /** Bumped on every new itinerary so views can reset local edits (use as a React key). */
  version: number;
}

type Action =
  | { type: "start"; request: TripRequest }
  | { type: "stream"; update: StreamUpdate }
  | { type: "success"; itinerary: Itinerary }
  | { type: "failure"; error: ApiError };

export const initialPlannerState: PlannerState = {
  status: "idle",
  itinerary: null,
  partialDays: [],
  error: null,
  lastRequest: null,
  version: 0,
};

export function plannerReducer(state: PlannerState, action: Action): PlannerState {
  switch (action.type) {
    case "start":
      return { ...state, status: "loading", error: null, partialDays: [], lastRequest: action.request };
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
  }
}

export function useTripPlanner() {
  const [state, dispatch] = useReducer(plannerReducer, initialPlannerState);
  // Only the newest request may update state; older ones are aborted and ignored.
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

  useEffect(() => () => controllerRef.current?.abort(), []);

  return { ...state, generate, retry };
}
