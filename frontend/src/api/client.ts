import type { components } from "./schema";

export type Itinerary = components["schemas"]["Itinerary"];
export type Day = components["schemas"]["Day"];
export type Stop = components["schemas"]["Stop"];
export type TripRequest = components["schemas"]["TripRequest"];
export type TripPreferences = components["schemas"]["TripPreferences"];
type ServerError = components["schemas"]["ErrorResponse"]["error"];

/** Codes sent by the server, plus client-side ones for failures the server never saw. */
export type ApiErrorCode =
  | "invalid_request"
  | "llm_not_configured"
  | "rate_limited"
  | "too_many_requests"
  | "request_too_large"
  | "upstream_timeout"
  | "upstream_error"
  | "invalid_response"
  | "internal_error"
  | "network"
  | "timeout"
  | "stream_interrupted"
  | "destination_not_found"
  | "weather_unavailable"
  | "trip_not_found"
  | "storage_unavailable"
  | "aborted"
  | "unknown";

export interface ApiError {
  code: ApiErrorCode;
  message: string;
  fields?: ServerError["fields"];
}

export type ApiResult<T> = { ok: true; data: T } | { ok: false; error: ApiError };

const MESSAGES: Record<ApiErrorCode, string> = {
  invalid_request: "Some of the trip details are invalid.",
  llm_not_configured: "The AI service isn't set up on the server.",
  rate_limited: "The AI is busy right now. Try again in a minute.",
  too_many_requests: "You're planning very fast! Please wait a minute and try again.",
  request_too_large: "That request is too large.",
  upstream_timeout: "The AI took too long to answer. Try again.",
  upstream_error: "The AI service had a problem. Try again in a moment.",
  invalid_response: "The AI's answer wasn't a usable itinerary. Try again.",
  internal_error: "Something went wrong on our side. Try again.",
  network: "Couldn't reach the server. Check your connection.",
  timeout: "That took too long. Try again.",
  stream_interrupted: "The connection dropped before the plan was finished. Try again.",
  destination_not_found: "Couldn't find the destination.",
  weather_unavailable: "Weather data isn't available right now.",
  trip_not_found: "That trip doesn't exist or the link is wrong.",
  storage_unavailable: "Saving trips isn't available right now.",
  aborted: "Request cancelled.",
  unknown: "Something went wrong. Try again.",
};

export function errorFor(code: ApiErrorCode, fields?: ApiError["fields"]): ApiError {
  return fields ? { code, message: MESSAGES[code], fields } : { code, message: MESSAGES[code] };
}

function knownCode(code: unknown): ApiErrorCode {
  return typeof code === "string" && code in MESSAGES ? (code as ApiErrorCode) : "unknown";
}

/** Turns a server error body ({error: {code, fields}}) into an ApiError; tolerant of junk. */
export function errorFromBody(payload: unknown): ApiError {
  const serverError = (payload as { error?: Partial<ServerError> } | null)?.error;
  return errorFor(knownCode(serverError?.code), serverError?.fields ?? undefined);
}

/** Minimal runtime checks: the server validates fully, these only guard against garbage. */
export function looksLikeDay(value: unknown): value is Day {
  return typeof value === "object" && value !== null && Array.isArray((value as { stops?: unknown }).stops);
}

export function looksLikeItinerary(value: unknown): value is Itinerary {
  if (typeof value !== "object" || value === null) return false;
  const days = (value as { days?: unknown }).days;
  return Array.isArray(days) && days.every(looksLikeDay);
}

export const REQUEST_TIMEOUT_MS = 90_000; // server caps one non-streamed request at 85 s

/** Aborts `controller` after `ms` of inactivity; call `touch()` whenever progress happens. */
export function inactivityTimer(controller: AbortController, ms: number) {
  let timedOut = false;
  let timer = setTimeout(fire, ms);
  function fire() {
    timedOut = true;
    controller.abort();
  }
  return {
    touch() {
      clearTimeout(timer);
      timer = setTimeout(fire, ms);
    },
    stop() {
      clearTimeout(timer);
    },
    get timedOut() {
      return timedOut;
    },
  };
}

/** A controller that also aborts when `outer` aborts. Returns a cleanup function. */
export function linkedController(outer: AbortSignal): [AbortController, () => void] {
  const controller = new AbortController();
  const forward = () => controller.abort();
  outer.addEventListener("abort", forward);
  if (outer.aborted) controller.abort();
  return [controller, () => outer.removeEventListener("abort", forward)];
}

export async function postJson<T>(
  path: string,
  body: unknown,
  options: { signal: AbortSignal; isValid: (v: unknown) => v is T; timeoutMs?: number },
): Promise<ApiResult<T>> {
  const [controller, unlink] = linkedController(options.signal);
  const timer = inactivityTimer(controller, options.timeoutMs ?? REQUEST_TIMEOUT_MS);

  try {
    let response: Response;
    try {
      response = await fetch(path, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        signal: controller.signal,
      });
    } catch {
      return { ok: false, error: errorFor(timer.timedOut ? "timeout" : options.signal.aborted ? "aborted" : "network") };
    }

    let payload: unknown;
    try {
      payload = await response.json();
    } catch {
      if (timer.timedOut) return { ok: false, error: errorFor("timeout") };
      return { ok: false, error: errorFor(response.ok ? "invalid_response" : "unknown") };
    }

    if (!response.ok) return { ok: false, error: errorFromBody(payload) };
    if (!options.isValid(payload)) return { ok: false, error: errorFor("invalid_response") };
    return { ok: true, data: payload };
  } finally {
    timer.stop();
    unlink();
  }
}
