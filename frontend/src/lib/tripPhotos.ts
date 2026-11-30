import type { Itinerary, Stop } from "../api/client";
import type { PhotoQuery } from "../api/photos";

/** Stop kinds that are usually a named place with a good photo (not meals or transfers). */
const PHOTOGENIC: Stop["category"][] = ["sight", "culture", "nature", "activity"];
const MAX_STOP_PHOTOS = 20;

export function tripCity(itinerary: Itinerary): string {
  return (itinerary.destination ?? "").split(",")[0]!.trim() || itinerary.title || "";
}

/**
 * The photo queries for a plan: its headline landmark (the first sight), the destination itself
 * as a fallback, and one photo per photogenic stop. Searches include the city, so "Old Cathedral"
 * finds the right one.
 */
export function tripPhotoQueries(itinerary: Itinerary): PhotoQuery[] {
  const city = tripCity(itinerary);
  const stops = itinerary.days.flatMap((d) => d.stops).filter((s) => PHOTOGENIC.includes(s.category));
  const headline = stops.find((s) => s.category === "sight" || s.category === "culture") ?? stops[0];
  const queries: PhotoQuery[] = [];
  if (headline) queries.push({ key: "banner-landmark", query: `${headline.title} ${city}`.trim(), size: "large" });
  if (itinerary.destination) queries.push({ key: "banner-city", query: itinerary.destination, size: "large" });
  for (const stop of stops.slice(0, MAX_STOP_PHOTOS)) {
    queries.push({ key: `stop-${stop.id}`, query: `${stop.title} ${city}`.trim(), size: "small" });
  }
  return queries.filter((q) => q.query.length >= 2).map((q) => ({ ...q, query: q.query.slice(0, 200) }));
}
