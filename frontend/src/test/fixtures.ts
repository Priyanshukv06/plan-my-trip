import { vi } from "vitest";
import type { Itinerary } from "../api/client";

export function makeItinerary(title = "Kyoto Food & Temples"): Itinerary {
  return {
    title,
    destination: "Kyoto, Japan",
    summary: "Temples and street food.",
    best_time: "March to May",
    budget: { currency: "JPY", items: [{ label: "Food", amount: 15000 }], total: 15000 },
    packing_list: ["Umbrella"],
    tips: ["Carry cash."],
    days: [
      {
        id: "d1",
        day_number: 1,
        title: "Shrines",
        summary: "Classic Kyoto.",
        stops: [
          {
            id: "d1-s1",
            time: "9:00 AM",
            title: "Fushimi Inari Shrine",
            category: "sight",
            location: "Fushimi, Kyoto",
            description: "Thousands of torii gates.",
            price: "Free",
            tip: "Go early.",
          },
        ],
      },
    ],
  };
}

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

export type FakeEvent = [event: string, data: unknown];

export function sseText(events: FakeEvent[], lineEnding = "\n"): string {
  const nl = lineEnding;
  return events.map(([event, data]) => `event: ${event}${nl}data: ${JSON.stringify(data)}${nl}${nl}`).join("");
}

/** An SSE response whose body arrives in `chunkSize`-character pieces. */
export function sseResponse(events: FakeEvent[] | string, chunkSize = 13): Response {
  const text = typeof events === "string" ? events : sseText(events);
  const bytes = new TextEncoder().encode(text);
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (let i = 0; i < bytes.length; i += chunkSize) controller.enqueue(bytes.slice(i, i + chunkSize));
      controller.close();
    },
  });
  return new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream" } });
}

/** A normal, successful stream for `itinerary`. */
export function streamFor(itinerary: Itinerary): Response {
  return sseResponse([["start", {}], ...itinerary.days.map((d): FakeEvent => ["day", d]), ["done", itinerary]]);
}

type ResponseFactory = Response | (() => Response | Promise<Response>);

/**
 * A fetch mock that answers by URL, each URL with its own queue of responses (used in order;
 * the last one repeats). `/api/itineraries/locate` defaults to "nothing found" so tests about
 * planning don't have to care about the map. `calls(url)` returns the parsed request bodies.
 */
export function routeFetch(routes: Record<string, ResponseFactory[]>) {
  const queues = new Map(Object.entries(routes).map(([url, list]) => [url, [...list]]));
  if (!queues.has("/api/itineraries/locate")) {
    queues.set("/api/itineraries/locate", [() => sseResponse([["area", {}], ["done", { found: 0, missing: 0 }]])]);
  }
  // Photos are decoration; by default none are found.
  if (!queues.has("/api/photos")) queues.set("/api/photos", [() => jsonResponse({ photos: {} })]);
  const fetchMock = vi.fn(async (url: string, _init?: RequestInit) => {
    const queue = queues.get(url);
    if (!queue || queue.length === 0) throw new TypeError(`unexpected fetch ${url}`);
    const next = queue.length > 1 ? queue.shift()! : queue[0]!;
    return typeof next === "function" ? next() : next;
  });
  vi.stubGlobal("fetch", fetchMock);
  return {
    fetchMock,
    calls: (url: string) =>
      fetchMock.mock.calls.filter(([u]) => u === url).map(([, init]) => JSON.parse(String(init?.body))),
  };
}
