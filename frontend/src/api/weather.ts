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

/** Short text, e.g. "Light rain · 98% · 12–20°C". Icons are added by the UI. */
export function weatherLabel(day: DayWeather): string {
  if (day.source === "unavailable") return "Weather unavailable";
  const parts = [day.summary];
  if (day.precipitation_probability != null && day.precipitation_probability > 0) {
    parts.push(`${day.precipitation_probability}%`);
  }
  if (day.temp_min != null && day.temp_max != null) {
    parts.push(`${Math.round(day.temp_min)}–${Math.round(day.temp_max)}°C`);
  }
  return parts.join(" · ");
}

/** Where the numbers come from, in words a traveller understands. */
export function weatherSource(day: DayWeather): string {
  if (day.source === "forecast") return "Forecast";
  if (day.source === "unavailable") return "No data for this date";
  return day.reference_date ? `Same date last year (${day.reference_date})` : "Same date last year";
}
