import {
  errorFor,
  errorFromBody,
  inactivityTimer,
  linkedController,
  looksLikeDay,
  looksLikeItinerary,
  postJson,
  type ApiResult,
  type Day,
  type Itinerary,
  type TripRequest,
} from "./client";
import { SseParser, type SseEvent } from "./sse";

/** POST /api/itineraries/generate: the whole itinerary in one response (no streaming). */
export function generateItinerary(request: TripRequest, signal: AbortSignal) {
  return postJson("/api/itineraries/generate", request, { signal, isValid: looksLikeItinerary });
}

export interface RefineOptions {
  /** Change only this day; every other day comes back exactly as sent. */
  targetDayId?: string;
  /** Allow the AI to add or remove days (otherwise the day count is kept). */
  allowDayCountChange?: boolean;
}

/** POST /api/itineraries/refine: send the plan as the user sees it plus one instruction. */
export function refineItinerary(
  itinerary: Itinerary,
  instruction: string,
  signal: AbortSignal,
  preferences?: TripRequest["preferences"],
  options: RefineOptions = {},
) {
  const body = {
    itinerary,
    instruction,
    ...(preferences ? { preferences } : {}),
    ...(options.targetDayId ? { target_day_id: options.targetDayId } : {}),
    ...(options.allowDayCountChange ? { allow_day_count_change: true } : {}),
  };
  return postJson("/api/itineraries/refine", body, { signal, isValid: looksLikeItinerary });
}

export type StreamUpdate = { type: "start" } | { type: "day"; day: Day } | { type: "retry" };

/** Max silence between bytes. The server's own per-chunk LLM timeout is 40 s. */
export const STREAM_IDLE_TIMEOUT_MS = 60_000;

/**
 * POST /api/itineraries/stream. Calls `onUpdate` for progress events and resolves with the
 * final validated itinerary or an error. Errors before the stream starts arrive as normal
 * HTTP errors; errors after it starts arrive as an `error` event.
 */
export async function streamItinerary(
  request: TripRequest,
  signal: AbortSignal,
  onUpdate: (update: StreamUpdate) => void,
  idleTimeoutMs = STREAM_IDLE_TIMEOUT_MS,
): Promise<ApiResult<Itinerary>> {
  const [controller, unlink] = linkedController(signal);
  const timer = inactivityTimer(controller, idleTimeoutMs);
  const failed = (fallback: "network" | "stream_interrupted"): ApiResult<Itinerary> => ({
    ok: false,
    error: errorFor(timer.timedOut ? "timeout" : signal.aborted ? "aborted" : fallback),
  });

  try {
    let response: Response;
    try {
      response = await fetch("/api/itineraries/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
        body: JSON.stringify(request),
        signal: controller.signal,
      });
    } catch {
      return failed("network");
    }

    if (!response.ok) {
      const payload = await response.json().catch(() => null);
      return { ok: false, error: errorFromBody(payload) };
    }
    if (!response.body) return { ok: false, error: errorFor("invalid_response") };

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    const parser = new SseParser();

    const handle = (events: SseEvent[]): ApiResult<Itinerary> | null => {
      for (const { event, data } of events) {
        let payload: unknown;
        try {
          payload = JSON.parse(data);
        } catch {
          continue; // ignore a garbled event; the final `done` is what matters
        }
        if (event === "start") onUpdate({ type: "start" });
        else if (event === "retry") onUpdate({ type: "retry" });
        else if (event === "day" && looksLikeDay(payload)) onUpdate({ type: "day", day: payload });
        else if (event === "error") return { ok: false, error: errorFromBody(payload) };
        else if (event === "done") {
          return looksLikeItinerary(payload)
            ? { ok: true, data: payload }
            : { ok: false, error: errorFor("invalid_response") };
        }
      }
      return null;
    };

    try {
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        timer.touch();
        const outcome = handle(parser.push(decoder.decode(value, { stream: true })));
        if (outcome) return outcome;
      }
      const outcome = handle([...parser.push(decoder.decode()), ...parser.flush()]);
      return outcome ?? { ok: false, error: errorFor("stream_interrupted") };
    } catch {
      return failed("stream_interrupted");
    } finally {
      reader.cancel().catch(() => undefined);
    }
  } finally {
    timer.stop();
    unlink();
  }
}
