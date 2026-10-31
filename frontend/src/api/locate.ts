import { inactivityTimer, linkedController, type Itinerary } from "./client";
import { SseParser } from "./sse";

export interface LatLng {
  lat: number;
  lng: number;
}

export interface DestinationArea extends LatLng {
  south: number;
  west: number;
  north: number;
  east: number;
}

export type LocateUpdate =
  | { type: "area"; area: DestinationArea | null }
  | { type: "point"; stopId: string; point: LatLng | null }
  | { type: "done"; found: number; missing: number };

const IDLE_TIMEOUT_MS = 30_000; // uncached lookups arrive about once per second

function isNumber(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

/** Parses one locate event; returns null for anything malformed. */
export function toLocateUpdate(event: string, data: string): LocateUpdate | null {
  let payload: Record<string, unknown>;
  try {
    payload = JSON.parse(data) as Record<string, unknown>;
  } catch {
    return null;
  }
  if (event === "area") {
    const { lat, lng, south, west, north, east } = payload;
    const ok = [lat, lng, south, west, north, east].every(isNumber);
    return { type: "area", area: ok ? (payload as unknown as DestinationArea) : null };
  }
  if (event === "point" && typeof payload.stop_id === "string") {
    const point = isNumber(payload.lat) && isNumber(payload.lng) ? { lat: payload.lat, lng: payload.lng } : null;
    return { type: "point", stopId: payload.stop_id, point };
  }
  if (event === "done") {
    return { type: "done", found: Number(payload.found) || 0, missing: Number(payload.missing) || 0 };
  }
  return null;
}

/**
 * POST /api/itineraries/locate. Streams map coordinates; resolves true when the server said
 * `done`, false on any failure. Map data is a nice-to-have, so errors are never surfaced
 * as blocking UI errors: stops without coordinates simply aren't drawn.
 */
export async function locateStops(
  itinerary: Itinerary,
  signal: AbortSignal,
  onUpdate: (update: LocateUpdate) => void,
): Promise<boolean> {
  const [controller, unlink] = linkedController(signal);
  const timer = inactivityTimer(controller, IDLE_TIMEOUT_MS);
  try {
    const response = await fetch("/api/itineraries/locate", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
      body: JSON.stringify({ itinerary }),
      signal: controller.signal,
    });
    if (!response.ok || !response.body) return false;

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    const parser = new SseParser();
    let finished = false;
    const handle = (text: string, end = false) => {
      const events = [...parser.push(text), ...(end ? parser.flush() : [])];
      for (const { event, data } of events) {
        const update = toLocateUpdate(event, data);
        if (!update) continue;
        if (update.type === "done") finished = true;
        onUpdate(update);
      }
    };
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      timer.touch();
      handle(decoder.decode(value, { stream: true }));
    }
    handle(decoder.decode(), true);
    return finished;
  } catch {
    return false;
  } finally {
    timer.stop();
    unlink();
  }
}
