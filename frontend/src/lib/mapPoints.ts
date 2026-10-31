import type { Itinerary } from "../api/client";

/** One colour per day (cycled), chosen to stay distinguishable on the map tiles. */
export const DAY_COLORS = ["#2563eb", "#dc2626", "#16a34a", "#9333ea", "#ea580c", "#0891b2", "#be185d"];

export interface MapPoint {
  stopId: string;
  dayId: string;
  dayNumber: number;
  /** 1-based position of the stop within its day (the number shown on the marker). */
  order: number;
  title: string;
  lat: number;
  lng: number;
  color: string;
}

export function dayColor(dayNumber: number): string {
  return DAY_COLORS[(dayNumber - 1) % DAY_COLORS.length]!;
}

/** Every stop that has coordinates, in visiting order. Stops without coordinates are skipped. */
export function mapPoints(itinerary: Itinerary): MapPoint[] {
  return itinerary.days.flatMap((day) =>
    day.stops.flatMap((stop, index) =>
      stop.lat != null && stop.lng != null
        ? [
            {
              stopId: stop.id,
              dayId: day.id,
              dayNumber: day.day_number,
              order: index + 1,
              title: stop.title,
              lat: stop.lat,
              lng: stop.lng,
              color: dayColor(day.day_number),
            },
          ]
        : [],
    ),
  );
}

export function countStops(itinerary: Itinerary): number {
  return itinerary.days.reduce((total, day) => total + day.stops.length, 0);
}
