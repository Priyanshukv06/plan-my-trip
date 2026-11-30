import { useCallback, useEffect, useReducer, useRef } from "react";
import type { ApiError, Day, Itinerary, TripRequest } from "../api/client";
import { refineItinerary, streamItinerary, type RefineOptions, type StreamUpdate } from "../api/itineraries";
import { locateStops, type DestinationArea, type LatLng, type LocateStatus } from "../api/locate";
import { fetchTripWeather, type TripWeather } from "../api/weather";
import { moveStop, removeStop, reorderStop, setStopPoint, withoutEmptyDays } from "../lib/editItinerary";

export type PlannerStatus = "idle" | "loading" | "streaming" | "success" | "error";
export type MapStatus = "idle" | "locating" | "ready";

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
  /** Map data: the destination's area and progress of locating the stops. */
  mapArea: DestinationArea | null;
  mapStatus: MapStatus;
  /** How each stop was placed on the map (absent until its lookup finished). */
  locationStatus: Record<string, LocateStatus>;
  /** Per-day weather, fetched only when the trip has a start date. Never blocks the plan. */
  weather: TripWeather | null;
}

type Action =
  | { type: "start"; request: TripRequest }
  | { type: "stream"; update: StreamUpdate }
  | { type: "success"; itinerary: Itinerary }
  | { type: "failure"; error: ApiError }
  | { type: "refine-start" }
  | { type: "refine-success"; itinerary: Itinerary }
  | { type: "refine-failure"; error: ApiError }
  | { type: "edit"; itinerary: Itinerary }
  | { type: "locate-start" }
  | { type: "locate-area"; area: DestinationArea | null }
  | { type: "locate-point"; stopId: string; point: LatLng | null; status: LocateStatus }
  | { type: "locate-end" }
  | { type: "weather"; weather: TripWeather | null };

export const initialPlannerState: PlannerState = {
  status: "idle",
  itinerary: null,
  partialDays: [],
  error: null,
  lastRequest: null,
  version: 0,
  isRefining: false,
  refineError: null,
  mapArea: null,
  mapStatus: "idle",
  locationStatus: {},
  weather: null,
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
        mapArea: null,
        mapStatus: "idle",
        locationStatus: {},
        weather: null,
      };
    case "failure":
      // partialDays are kept so the user still sees what arrived before the failure.
      return { ...state, status: "error", error: action.error };
    case "refine-start":
      return { ...state, isRefining: true, refineError: null };
    case "refine-success":
      // Old weather belongs to the old day layout, so it is cleared until refetched.
      return { ...state, itinerary: action.itinerary, isRefining: false, version: state.version + 1, weather: null };
    case "refine-failure":
      return { ...state, isRefining: false, refineError: action.error };
    case "edit":
      return { ...state, itinerary: action.itinerary };
    case "locate-start":
      return { ...state, mapStatus: "locating", locationStatus: {} };
    case "locate-area":
      return { ...state, mapArea: action.area ?? state.mapArea };
    case "locate-point": {
      const locationStatus = { ...state.locationStatus, [action.stopId]: action.status };
      if (!state.itinerary || !action.point) return { ...state, locationStatus };
      return { ...state, locationStatus, itinerary: setStopPoint(state.itinerary, action.stopId, action.point) };
    }
    case "locate-end":
      return { ...state, mapStatus: "ready" };
    case "weather":
      return { ...state, weather: action.weather };
  }
}

export function useTripPlanner() {
  const [state, dispatch] = useReducer(plannerReducer, initialPlannerState);
  // Only the newest request (generate or refine) may update state; older ones are aborted.
  const latestId = useRef(0);
  const controllerRef = useRef<AbortController | null>(null);
  // Locating runs separately: it must not be aborted by stop edits, only by a newer itinerary.
  const locateRef = useRef<AbortController | null>(null);

  const begin = useCallback(() => {
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    const id = ++latestId.current;
    return { signal: controller.signal, isCurrent: () => id === latestId.current };
  }, []);

  const weatherRef = useRef<AbortController | null>(null);

  /** Weather for a freshly delivered itinerary, only when the trip has a start date. */
  const loadWeather = useCallback((itinerary: Itinerary, startDate: string | null | undefined) => {
    weatherRef.current?.abort();
    if (!startDate) return;
    const controller = new AbortController();
    weatherRef.current = controller;
    void fetchTripWeather(itinerary, startDate, controller.signal).then((result) => {
      if (weatherRef.current === controller && !controller.signal.aborted && result.ok) {
        dispatch({ type: "weather", weather: result.data });
      }
    });
  }, []);

  /** Look up map coordinates for a freshly delivered itinerary (cached lookups are instant). */
  const locate = useCallback((itinerary: Itinerary) => {
    locateRef.current?.abort();
    const controller = new AbortController();
    locateRef.current = controller;
    const isCurrent = () => locateRef.current === controller && !controller.signal.aborted;
    dispatch({ type: "locate-start" });
    void locateStops(itinerary, controller.signal, (update) => {
      if (!isCurrent()) return;
      if (update.type === "area") dispatch({ type: "locate-area", area: update.area });
      else if (update.type === "point")
        dispatch({ type: "locate-point", stopId: update.stopId, point: update.point, status: update.status });
    }).then(() => {
      if (isCurrent()) dispatch({ type: "locate-end" });
    });
  }, []);

  const generate = useCallback(
    async (request: TripRequest) => {
      const { signal, isCurrent } = begin();
      locateRef.current?.abort();
      weatherRef.current?.abort();
      dispatch({ type: "start", request });
      const result = await streamItinerary(request, signal, (update) => {
        if (isCurrent()) dispatch({ type: "stream", update });
      });
      if (!isCurrent()) return; // stale: a newer request has started
      if (result.ok) {
        dispatch({ type: "success", itinerary: result.data });
        locate(result.data);
        loadWeather(result.data, request.preferences?.start_date);
      } else {
        dispatch({ type: "failure", error: result.error });
      }
    },
    [begin, locate, loadWeather],
  );

  const retry = useCallback(() => {
    if (state.lastRequest) void generate(state.lastRequest);
  }, [generate, state.lastRequest]);

  const refine = useCallback(
    async (instruction: string, options: RefineOptions = {}) => {
      if (!state.itinerary) return;
      // Starting a refine aborts whatever request is running; never abandon a new plan midway.
      if (state.status === "loading" || state.status === "streaming") return;
      const current = withoutEmptyDays(state.itinerary); // what the user sees, edits included
      if (current.days.length === 0) return;
      const { signal, isCurrent } = begin();
      dispatch({ type: "refine-start" });
      const result = await refineItinerary(current, instruction, signal, state.lastRequest?.preferences, options);
      if (!isCurrent()) return;
      if (result.ok) {
        dispatch({ type: "refine-success", itinerary: result.data });
        locate(result.data);
        loadWeather(result.data, state.lastRequest?.preferences?.start_date);
      } else {
        dispatch({ type: "refine-failure", error: result.error });
      }
    },
    [begin, locate, loadWeather, state.itinerary, state.status, state.lastRequest],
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
  const reorderStopInDay = useCallback(
    (dayId: string, from: number, to: number) => edit((it) => reorderStop(it, dayId, from, to)),
    [edit],
  );

  useEffect(
    () => () => {
      controllerRef.current?.abort();
      locateRef.current?.abort();
      weatherRef.current?.abort();
    },
    [],
  );

  return {
    ...state,
    generate,
    retry,
    refine,
    removeStop: removeStopById,
    moveStop: moveStopById,
    reorderStop: reorderStopInDay,
  };
}
