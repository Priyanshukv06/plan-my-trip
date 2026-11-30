import type { MapPoint } from "./mapPoints";

export type LngLat = [number, number];

export interface DayRoute {
  dayId: string;
  dayNumber: number;
  color: string;
  coordinates: LngLat[];
}

/** One route per day, joining that day's located stops in visiting order. */
export function dayRoutes(points: MapPoint[]): DayRoute[] {
  const byDay = new Map<string, DayRoute>();
  for (const point of points) {
    const route = byDay.get(point.dayId) ?? { dayId: point.dayId, dayNumber: point.dayNumber, color: point.color, coordinates: [] };
    route.coordinates.push([point.lng, point.lat]);
    byDay.set(point.dayId, route);
  }
  return [...byDay.values()];
}

/** [[west, south], [east, north]] around the points, or null when there are none. */
export function boundsOf(coordinates: LngLat[]): [LngLat, LngLat] | null {
  if (coordinates.length === 0) return null;
  let [west, south] = coordinates[0]!;
  let [east, north] = coordinates[0]!;
  for (const [lng, lat] of coordinates) {
    west = Math.min(west, lng);
    east = Math.max(east, lng);
    south = Math.min(south, lat);
    north = Math.max(north, lat);
  }
  return [
    [west, south],
    [east, north],
  ];
}

/**
 * The first `fraction` (0..1) of a polyline, measured along its length, so a route can be
 * drawn on progressively. Planar distance is fine at city scale.
 */
export function partialPath(coordinates: LngLat[], fraction: number): LngLat[] {
  if (coordinates.length < 2 || fraction >= 1) return coordinates;
  if (fraction <= 0) return coordinates.slice(0, 1);
  const lengths = coordinates.slice(1).map(([lng, lat], i) => Math.hypot(lng - coordinates[i]![0], lat - coordinates[i]![1]));
  const total = lengths.reduce((sum, length) => sum + length, 0);
  if (total === 0) return coordinates;
  let remaining = total * fraction;
  const path: LngLat[] = [coordinates[0]!];
  for (let i = 0; i < lengths.length; i++) {
    const length = lengths[i]!;
    const [fromLng, fromLat] = coordinates[i]!;
    const [toLng, toLat] = coordinates[i + 1]!;
    if (remaining >= length) {
      path.push([toLng, toLat]);
      remaining -= length;
    } else {
      const t = length === 0 ? 0 : remaining / length;
      path.push([fromLng + (toLng - fromLng) * t, fromLat + (toLat - fromLat) * t]);
      break;
    }
  }
  return path;
}

/** Compass bearing from one point to the next, used to point the camera along the route. */
export function bearingBetween([lng1, lat1]: LngLat, [lng2, lat2]: LngLat): number {
  const toRad = Math.PI / 180;
  const y = Math.sin((lng2 - lng1) * toRad) * Math.cos(lat2 * toRad);
  const x =
    Math.cos(lat1 * toRad) * Math.sin(lat2 * toRad) - Math.sin(lat1 * toRad) * Math.cos(lat2 * toRad) * Math.cos((lng2 - lng1) * toRad);
  return ((Math.atan2(y, x) / toRad) + 360) % 360;
}
