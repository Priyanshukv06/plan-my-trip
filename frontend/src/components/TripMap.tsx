import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import { createPortal } from "react-dom";
import type { FeatureCollection } from "geojson";
import { Mountain, Plane, Square } from "lucide-react";
import type { Itinerary } from "../api/client";
import type { DestinationArea } from "../api/locate";
import { useMediaQuery } from "../hooks/useMediaQuery";
import { useActiveTheme } from "../hooks/useTheme";
import type { MapStatus } from "../hooks/useTripPlanner";
import { bearingBetween, boundsOf, dayRoutes, partialPath, type DayRoute, type LngLat } from "../lib/geo";
import { canUseWebGL, maplibre, type MapLibreMap } from "../lib/maplibre";
import { countStops, dayColor, mapPoints, type MapPoint } from "../lib/mapPoints";
import { decorateStyle, palette, setRelief, styleUrl, type MapTheme } from "../lib/mapStyle";

interface Props {
  itinerary: Itinerary;
  area: DestinationArea | null;
  status: MapStatus;
  selectedStopId: string | null;
  onSelectStop: (stopId: string) => void;
  /** The day being read in the list. The camera follows it and the other days fade back. */
  activeDayId?: string | null;
  className?: string;
}

const ROUTE_SOURCE = "trip-routes";

function routesData(routes: DayRoute[], fraction: number): FeatureCollection {
  return {
    type: "FeatureCollection",
    features: routes
      .filter((route) => route.coordinates.length > 1)
      .map((route) => ({
        type: "Feature",
        properties: { dayId: route.dayId, color: route.color },
        geometry: { type: "LineString", coordinates: partialPath(route.coordinates, fraction) },
      })),
  };
}

/** Route source and its two line layers (a paper-coloured casing under the day colour). */
function ensureRouteLayers(map: MapLibreMap, theme: MapTheme) {
  if (!map.getSource(ROUTE_SOURCE)) map.addSource(ROUTE_SOURCE, { type: "geojson", data: routesData([], 1) });
  if (!map.getLayer("trip-routes-casing")) {
    map.addLayer({
      id: "trip-routes-casing",
      type: "line",
      source: ROUTE_SOURCE,
      layout: { "line-cap": "round", "line-join": "round" },
      paint: { "line-color": palette(theme).casing, "line-width": ["interpolate", ["linear"], ["zoom"], 10, 5, 16, 9], "line-opacity": 0.9 },
    });
  }
  if (!map.getLayer("trip-routes-line")) {
    map.addLayer({
      id: "trip-routes-line",
      type: "line",
      source: ROUTE_SOURCE,
      layout: { "line-cap": "round", "line-join": "round" },
      paint: { "line-color": ["get", "color"], "line-width": ["interpolate", ["linear"], ["zoom"], 10, 2.5, 16, 5] },
    });
  }
}

const easeInOut = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);

export function TripMap({ itinerary, area, status, selectedStopId, onSelectStop, activeDayId = null, className = "h-80" }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [map, setMap] = useState<MapLibreMap | null>(null);
  const [mapReady, setMapReady] = useState(false);
  // Increments each time a style finishes loading, so layer effects re-run after a theme swap.
  const [styleEpoch, setStyleEpoch] = useState(0);
  const [webgl] = useState(canUseWebGL);
  const theme: MapTheme = useActiveTheme();
  const reduced = useMediaQuery("(prefers-reduced-motion: reduce)");
  const [relief, setReliefOn] = useState(true);
  const [pickedDayId, setPickedDayId] = useState<string | null>(null);
  const [tourIndex, setTourIndex] = useState<number | null>(null);
  const themeRef = useRef(theme);
  themeRef.current = theme;

  const points = useMemo(() => mapPoints(itinerary), [itinerary]);
  const routes = useMemo(() => dayRoutes(points), [points]);
  const stopsById = useMemo(() => new Map(itinerary.days.flatMap((d) => d.stops.map((s) => [s.id, s] as const))), [itinerary]);
  const total = countStops(itinerary);
  const pointsKey = points.map((p) => `${p.stopId}@${p.lng},${p.lat}`).join("|");

  // Scrolling to another day clears a day picked from the legend.
  useEffect(() => setPickedDayId(null), [activeDayId]);
  const focusDayId = pickedDayId ?? activeDayId;
  const focusPoints = useMemo(
    () => (focusDayId && points.some((p) => p.dayId === focusDayId) ? points.filter((p) => p.dayId === focusDayId) : points),
    [points, focusDayId],
  );
  const touring = tourIndex !== null;
  const tourPoint = touring ? focusPoints[tourIndex] : undefined;
  const highlightedId = tourPoint?.stopId ?? selectedStopId;

  // Create the map once. Theme changes swap the style rather than rebuilding the map.
  useEffect(() => {
    const container = containerRef.current;
    if (!container || !webgl) return;
    const instance = new maplibre.Map({
      container,
      style: styleUrl(themeRef.current),
      center: [10, 25],
      zoom: 1.3,
      maxPitch: 72,
      cooperativeGestures: true,
      attributionControl: { compact: true },
    });
    instance.addControl(new maplibre.NavigationControl({ visualizePitch: true }), "top-right");
    instance.on("style.load", () => {
      decorateStyle(instance, themeRef.current);
      ensureRouteLayers(instance, themeRef.current);
      setStyleEpoch((epoch) => epoch + 1);
    });
    instance.on("load", () => setMapReady(true));
    const observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(() => instance.resize());
    observer?.observe(container);
    setMap(instance);
    return () => {
      observer?.disconnect();
      instance.remove();
      setMap(null);
    };
  }, [webgl]);

  const appliedTheme = useRef(theme);
  useEffect(() => {
    if (!map || appliedTheme.current === theme) return;
    appliedTheme.current = theme;
    map.setStyle(styleUrl(theme), { diff: false });
  }, [map, theme]);

  useEffect(() => {
    if (map && styleEpoch > 0) setRelief(map, relief);
  }, [map, styleEpoch, relief]);

  // Routes draw themselves on once the stops are placed (and again after an edit).
  useEffect(() => {
    if (!map || styleEpoch === 0) return;
    const source = map.getSource(ROUTE_SOURCE) as maplibre.GeoJSONSource | undefined;
    if (!source) return;
    if (status === "locating") {
      source.setData(routesData([], 1));
      return;
    }
    if (reduced) {
      source.setData(routesData(routes, 1));
      return;
    }
    let frame = 0;
    const start = performance.now();
    const step = (now: number) => {
      const t = Math.min(1, (now - start) / 1800);
      source.setData(routesData(routes, easeInOut(t)));
      if (t < 1) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [map, styleEpoch, routes, status, reduced]);

  // Other days fade back while one day is in focus.
  useEffect(() => {
    if (!map || styleEpoch === 0 || !map.getLayer("trip-routes-line")) return;
    const byDay = (on: number, off: number): ["case", ["==", ["get", string], string], number, number] | number =>
      focusDayId ? ["case", ["==", ["get", "dayId"], focusDayId], on, off] : 0.9;
    map.setPaintProperty("trip-routes-line", "line-opacity", byDay(1, 0.18));
    map.setPaintProperty("trip-routes-casing", "line-opacity", byDay(0.9, 0));
  }, [map, styleEpoch, focusDayId]);

  const frameCoordinates = useCallback(
    (coordinates: LngLat[], duration: number) => {
      const bounds = boundsOf(coordinates);
      if (!map || !bounds) return;
      // Pitch and bearing go into the calculation, so the tilted view (not a flat one) fits the stops.
      const angles = { pitch: relief ? 50 : 0, bearing: relief ? -17 : 0 };
      const camera = map.cameraForBounds(bounds, { padding: { top: 96, bottom: 56, left: 56, right: 72 }, maxZoom: 15.5, ...angles });
      if (!camera) return;
      const tilted = { ...camera, ...angles };
      if (reduced || duration === 0) map.jumpTo(tilted);
      else map.flyTo({ ...tilted, duration, curve: 1.4, essential: true });
    },
    [map, relief, reduced],
  );

  // Frame the focused day (or the whole trip). The first framing flies in from the world view.
  const framedOnce = useRef(false);
  useEffect(() => {
    if (!map || touring) return;
    if (focusPoints.length === 0) {
      if (area) {
        map.fitBounds(
          [
            [area.west, area.south],
            [area.east, area.north],
          ],
          { padding: 32, duration: reduced ? 0 : 1200 },
        );
      }
      return;
    }
    frameCoordinates(
      focusPoints.map((p) => [p.lng, p.lat]),
      framedOnce.current ? (status === "locating" ? 900 : 1600) : 2600,
    );
    framedOnce.current = true;
    // pointsKey stands in for focusPoints' contents; re-framing on every render would fight the user.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [map, pointsKey, focusDayId, relief, touring, area]);

  // Selecting a stop (from the list or a pin) brings the camera down to it.
  const selected = points.find((p) => p.stopId === selectedStopId);
  useEffect(() => {
    if (!map || !selected || touring) return;
    map.flyTo({
      center: [selected.lng, selected.lat],
      zoom: Math.max(map.getZoom(), 15.5),
      pitch: relief ? 60 : 0,
      duration: reduced ? 0 : 1400,
      essential: true,
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [map, selected?.stopId]);

  // Fly-through: visit each stop in order, looking along the direction of travel.
  const tourRef = useRef(focusPoints);
  if (!touring) tourRef.current = focusPoints;
  useEffect(() => {
    if (!map || tourIndex === null) return;
    const stops = tourRef.current;
    const point = stops[tourIndex];
    if (!point) {
      setTourIndex(null);
      return;
    }
    const previous = stops[tourIndex - 1];
    const bearing = previous ? bearingBetween([previous.lng, previous.lat], [point.lng, point.lat]) : map.getBearing() - 30;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const advance = () => {
      timer = setTimeout(() => setTourIndex((i) => (i === null ? null : i + 1)), reduced ? 2600 : 1600);
    };
    map.once("moveend", advance);
    map.flyTo({ center: [point.lng, point.lat], zoom: 16.4, pitch: 64, bearing, duration: reduced ? 0 : 3400, curve: 1.2, essential: true });
    return () => {
      map.off("moveend", advance);
      clearTimeout(timer);
    };
  }, [map, tourIndex, reduced]);

  // Grabbing the map ends the tour, so the user is never fighting the camera.
  useEffect(() => {
    if (!map || !touring) return;
    const stop = () => setTourIndex(null);
    map.on("dragstart", stop);
    map.on("wheel", stop);
    return () => {
      map.off("dragstart", stop);
      map.off("wheel", stop);
    };
  }, [map, touring]);

  const tourStop = tourPoint ? stopsById.get(tourPoint.stopId) : undefined;

  return (
    <section aria-label="Trip map" className={`relative flex flex-col overflow-hidden rounded-3xl border border-rule bg-paper shadow-[var(--shadow-lift)] ${className}`}>
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 border-b border-rule px-3 py-2 text-xs">
        <ul className="flex flex-wrap gap-x-1 gap-y-1" aria-label="Map legend">
          {itinerary.days.map((day) => {
            const on = focusDayId === day.id;
            return (
              <li key={day.id}>
                <button
                  type="button"
                  aria-pressed={on}
                  onClick={() => setPickedDayId(on ? null : day.id)}
                  className={`flex items-center gap-1.5 rounded px-1.5 py-1 transition-colors ${on ? "bg-wash font-medium text-ink" : "text-ink-soft hover:text-ink"}`}
                >
                  <span aria-hidden className="h-0.5 w-4 rounded" style={{ background: dayColor(day.day_number) }} />
                  Day {day.day_number}
                </button>
              </li>
            );
          })}
        </ul>
        <p aria-live="polite" className="text-ink-muted">
          {status === "locating" && `Finding places on the map… ${points.length} of ${total}`}
          {status === "ready" && points.length < total && `${points.length} of ${total} stops could be placed on the map.`}
          {status === "ready" && points.length === total && total > 0 && "Positions are approximate."}
        </p>
      </div>

      {webgl ? (
        <div className="relative min-h-0 flex-1">
          {/* MapLibre's CSS makes its container position: relative, so it fills an absolute wrapper instead. */}
          <div className="absolute inset-0">
            <div ref={containerRef} className="trip-map h-full w-full" />
          </div>
          {!mapReady && <p role="status" className="pointer-events-none absolute inset-0 flex items-center justify-center bg-paper/70 text-sm font-medium text-ink-soft">Loading map tiles… Your trip is ready to read.</p>}
          {map &&
            points.map((point) => (
              <Pin
                key={point.stopId}
                map={map}
                point={point}
                selected={point.stopId === highlightedId}
                dimmed={Boolean(focusDayId) && point.dayId !== focusDayId}
                onSelect={onSelectStop}
              />
            ))}

          <div className="pointer-events-none absolute top-3 left-3 flex gap-1.5">
            <button
              type="button"
              className="map-control pointer-events-auto"
              aria-pressed={relief}
              onClick={() => setReliefOn((on) => !on)}
              title={relief ? "Switch to a flat map" : "Show terrain and 3D buildings"}
            >
              <Mountain aria-hidden className="size-3.5" />
              {relief ? "3D" : "2D"}
            </button>
            {points.length > 1 && (
              <button
                type="button"
                className="map-control pointer-events-auto"
                onClick={() => {
                  if (touring) setTourIndex(null);
                  else {
                    setReliefOn(true);
                    setTourIndex(0);
                  }
                }}
              >
                {touring ? <Square aria-hidden className="size-3.5" /> : <Plane aria-hidden className="size-3.5" />}
                {touring ? "Stop tour" : "Fly through"}
              </button>
            )}
          </div>

          {tourPoint && (
            <div
              aria-live="polite"
              className="pointer-events-none absolute right-3 bottom-8 left-3 max-w-sm rounded-lg border border-rule bg-paper/90 px-4 py-3 shadow-lg backdrop-blur sm:right-auto"
            >
              <p className="font-mono text-[0.7rem] tracking-widest uppercase" style={{ color: tourPoint.color }}>
                Day {tourPoint.dayNumber} · Stop {tourPoint.order}
                {tourStop?.time ? ` · ${tourStop.time}` : ""}
              </p>
              <p className="mt-0.5 font-display text-lg leading-snug font-medium">{tourPoint.title}</p>
              {tourStop?.location && <p className="truncate text-sm text-ink-muted">{tourStop.location}</p>}
              <div aria-hidden className="mt-2 h-0.5 overflow-hidden rounded bg-rule">
                <div
                  className="h-full transition-[width] duration-700"
                  style={{ width: `${(((tourIndex ?? 0) + 1) / Math.max(1, tourRef.current.length)) * 100}%`, background: tourPoint.color }}
                />
              </div>
            </div>
          )}
        </div>
      ) : (
        <div className="flex flex-1 items-center justify-center p-6 text-center text-sm text-ink-muted">
          This browser can't draw the interactive map (WebGL is turned off or unavailable). The plan works without it.
        </div>
      )}
    </section>
  );
}

/** A stop pin: a MapLibre marker whose content is rendered by React through a portal. */
function Pin({
  map,
  point,
  selected,
  dimmed,
  onSelect,
}: {
  map: MapLibreMap;
  point: MapPoint;
  selected: boolean;
  dimmed: boolean;
  onSelect: (stopId: string) => void;
}) {
  const element = useMemo(() => document.createElement("div"), []);
  useEffect(() => {
    const marker = new maplibre.Marker({ element, anchor: "bottom" }).setLngLat([point.lng, point.lat]).addTo(map);
    return () => {
      marker.remove();
    };
  }, [map, element, point.lng, point.lat]);
  element.style.zIndex = selected ? "3" : dimmed ? "1" : "2";

  return createPortal(
    <button
      type="button"
      className="trip-pin"
      data-selected={selected || undefined}
      data-dimmed={dimmed || undefined}
      style={{ "--pin": point.color } as CSSProperties}
      aria-label={`Day ${point.dayNumber}, stop ${point.order}: ${point.title}`}
      onClick={() => onSelect(point.stopId)}
    >
      <span aria-hidden className="trip-pin-label">
        {point.title}
      </span>
      <span aria-hidden className="trip-pin-head">
        {point.order}
      </span>
      <span aria-hidden className="trip-pin-stem" />
    </button>,
    element,
  );
}
