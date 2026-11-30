import type { Itinerary } from "../api/client";

/**
 * One colour per day (cycled): the brand palette, each dark enough for white numbers on it
 * and distinct from its neighbours on the map.
 */
export const DAY_COLORS = ["#ef4a24", "#2f6bf0", "#008a7e", "#d63384", "#7a4cf0", "#b86e00", "#1a8a4a"];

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
