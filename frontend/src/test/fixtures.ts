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
