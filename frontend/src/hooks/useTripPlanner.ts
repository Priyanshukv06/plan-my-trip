import { useCallback, useEffect, useReducer, useRef } from "react";
import { generateItinerary, type ApiError, type Itinerary, type TripRequest } from "../api/client";

export type PlannerStatus = "idle" | "loading" | "success" | "error";

export interface PlannerState {
  status: PlannerStatus;
  /** Last good itinerary. Kept while a new request runs or fails, so the old plan stays visible. */
  itinerary: Itinerary | null;
  error: ApiError | null;
  /** The request that produced the current status; retry() resends exactly this. */
  lastRequest: TripRequest | null;
  /** Bumped on every new itinerary so views can reset local edits (use as a React key). */
  version: number;
}

type Action =
  | { type: "start"; request: TripRequest }
  | { type: "success"; itinerary: Itinerary }
  | { type: "failure"; error: ApiError };

export const initialPlannerState: PlannerState = {
  status: "idle",
  itinerary: null,
  error: null,
  lastRequest: null,
  version: 0,
};

export function plannerReducer(state: PlannerState, action: Action): PlannerState {
  switch (action.type) {
    case "start":
      return { ...state, status: "loading", error: null, lastRequest: action.request };
    case "success":
      return { ...state, status: "success", itinerary: action.itinerary, error: null, version: state.version + 1 };
    case "failure":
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
    return { id: ++latestId.current, signal: controller.signal };
  }, []);

  const generate = useCallback(
    async (request: TripRequest) => {
      const { id, signal } = begin();
      dispatch({ type: "start", request });
      const result = await generateItinerary(request, signal);
      if (id !== latestId.current) return; // stale: a newer request has started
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
