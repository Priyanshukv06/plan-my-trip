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
