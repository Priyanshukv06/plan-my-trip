import type { Itinerary } from "../api/client";

/** Pure edit helpers. They never mutate their input, so React state updates stay predictable. */

export function removeStop(itinerary: Itinerary, dayId: string, stopId: string): Itinerary {
  return {
    ...itinerary,
    days: itinerary.days.map((day) =>
      day.id === dayId ? { ...day, stops: day.stops.filter((s) => s.id !== stopId) } : day,
    ),
  };
}

export function moveStop(itinerary: Itinerary, dayId: string, stopId: string, direction: -1 | 1): Itinerary {
  return {
    ...itinerary,
    days: itinerary.days.map((day) => {
      if (day.id !== dayId) return day;
      const from = day.stops.findIndex((s) => s.id === stopId);
      const to = from + direction;
      if (from === -1 || to < 0 || to >= day.stops.length) return day;
      const stops = [...day.stops];
      [stops[from], stops[to]] = [stops[to]!, stops[from]!];
      return { ...day, stops };
    }),
  };
}

/** Move the stop at `from` to position `to` within one day (drag and drop). */
export function reorderStop(itinerary: Itinerary, dayId: string, from: number, to: number): Itinerary {
  return {
    ...itinerary,
    days: itinerary.days.map((day) => {
      if (day.id !== dayId || from === to || from < 0 || to < 0 || from >= day.stops.length || to >= day.stops.length) {
        return day;
      }
      const stops = [...day.stops];
      const [moved] = stops.splice(from, 1);
      stops.splice(to, 0, moved!);
      return { ...day, stops };
    }),
  };
}

/** The API rejects days without stops, so empty days are dropped (and renumbered) before sending. */
export function withoutEmptyDays(itinerary: Itinerary): Itinerary {
  const days = itinerary.days
    .filter((day) => day.stops.length > 0)
    .map((day, index) => ({ ...day, day_number: index + 1 }));
  return { ...itinerary, days };
}

/** Attach map coordinates to one stop (found by id, in any day). */
export function setStopPoint(itinerary: Itinerary, stopId: string, point: { lat: number; lng: number }): Itinerary {
  return {
    ...itinerary,
    days: itinerary.days.map((day) =>
      day.stops.some((s) => s.id === stopId)
        ? { ...day, stops: day.stops.map((s) => (s.id === stopId ? { ...s, lat: point.lat, lng: point.lng } : s)) }
        : day,
    ),
  };
}
