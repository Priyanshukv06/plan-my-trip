import type { components } from "./schema";
import { postJson, type Itinerary } from "./client";

export type TripWeather = components["schemas"]["TripWeather"];
export type DayWeather = components["schemas"]["DayWeather"];

function looksLikeTripWeather(value: unknown): value is TripWeather {
  return typeof value === "object" && value !== null && Array.isArray((value as { days?: unknown }).days);
}

/** POST /api/itineraries/weather: per-day weather and an optional weather-aware refine suggestion. */
export function fetchTripWeather(itinerary: Itinerary, startDate: string, signal: AbortSignal) {
  return postJson(
    "/api/itineraries/weather",
    { itinerary, start_date: startDate },
    { signal, isValid: looksLikeTripWeather, timeoutMs: 30_000 },
  );
}

const ICONS: Record<DayWeather["kind"], string> = {
  clear: "☀️",
  cloudy: "⛅",
  fog: "🌫️",
  drizzle: "🌦️",
  rain: "🌧️",
  snow: "❄️",
  storm: "⛈️",
  unknown: "❔",
};

/** Short badge text, e.g. "🌧️ Light rain · 98% · 12–20°C (forecast)". */
export function weatherLabel(day: DayWeather): string {
  const parts = [`${ICONS[day.kind]} ${day.summary}`];
  if (day.precipitation_probability != null && day.precipitation_probability > 0) {
    parts.push(`${day.precipitation_probability}%`);
  }
  if (day.temp_min != null && day.temp_max != null) {
    parts.push(`${Math.round(day.temp_min)}–${Math.round(day.temp_max)}°C`);
  }
  const source = day.source === "forecast" ? "forecast" : day.source === "unavailable" ? "unavailable" : `historical reference${day.reference_date ? `, ${day.reference_date}` : ""}`;
  return `${parts.join(" · ")} (${source})`;
}
