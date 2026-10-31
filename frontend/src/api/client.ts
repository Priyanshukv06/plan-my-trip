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
  | "upstream_timeout"
  | "upstream_error"
  | "invalid_response"
  | "network"
  | "timeout"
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
  upstream_timeout: "The AI took too long to answer. Try again.",
  upstream_error: "The AI service had a problem. Try again in a moment.",
  invalid_response: "The AI's answer wasn't a usable itinerary. Try again.",
  network: "Couldn't reach the server. Check your connection.",
  timeout: "That took too long. Try again.",
  aborted: "Request cancelled.",
  unknown: "Something went wrong. Try again.",
};

export function errorFor(code: ApiErrorCode, fields?: ApiError["fields"]): ApiError {
  return fields ? { code, message: MESSAGES[code], fields } : { code, message: MESSAGES[code] };
}

function knownCode(code: unknown): ApiErrorCode {
  return typeof code === "string" && code in MESSAGES ? (code as ApiErrorCode) : "unknown";
}

/** Minimal runtime check: the server validates fully, this only guards against garbage. */
export function looksLikeItinerary(value: unknown): value is Itinerary {
  if (typeof value !== "object" || value === null) return false;
  const days = (value as { days?: unknown }).days;
  return Array.isArray(days) && days.every((d) => Array.isArray((d as { stops?: unknown })?.stops));
}

export const REQUEST_TIMEOUT_MS = 90_000; // server allows 60 s per LLM call plus one retry

export async function postJson<T>(
  path: string,
  body: unknown,
  options: { signal: AbortSignal; isValid: (v: unknown) => v is T; timeoutMs?: number },
): Promise<ApiResult<T>> {
  const controller = new AbortController();
  const forwardAbort = () => controller.abort();
  options.signal.addEventListener("abort", forwardAbort);
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, options.timeoutMs ?? REQUEST_TIMEOUT_MS);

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
      return { ok: false, error: errorFor(timedOut ? "timeout" : options.signal.aborted ? "aborted" : "network") };
    }

    let payload: unknown;
    try {
      payload = await response.json();
    } catch {
      if (timedOut) return { ok: false, error: errorFor("timeout") };
      return { ok: false, error: errorFor(response.ok ? "invalid_response" : "unknown") };
    }

    if (!response.ok) {
      const serverError = (payload as { error?: Partial<ServerError> })?.error;
      return { ok: false, error: errorFor(knownCode(serverError?.code), serverError?.fields ?? undefined) };
    }
    if (!options.isValid(payload)) return { ok: false, error: errorFor("invalid_response") };
    return { ok: true, data: payload };
  } finally {
    clearTimeout(timer);
    options.signal.removeEventListener("abort", forwardAbort);
  }
}

export function generateItinerary(request: TripRequest, signal: AbortSignal) {
  return postJson("/api/itineraries/generate", request, { signal, isValid: looksLikeItinerary });
}
