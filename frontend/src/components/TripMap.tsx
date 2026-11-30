import "leaflet/dist/leaflet.css";
import L from "leaflet";
import { useEffect, useMemo } from "react";
import { MapContainer, Marker, Polyline, TileLayer, Tooltip, useMap } from "react-leaflet";
import type { Itinerary } from "../api/client";
import type { DestinationArea } from "../api/locate";
import type { MapStatus } from "../hooks/useTripPlanner";
import { countStops, dayColor, mapPoints, type MapPoint } from "../lib/mapPoints";

interface Props {
  itinerary: Itinerary;
  area: DestinationArea | null;
  status: MapStatus;
  selectedStopId: string | null;
  onSelectStop: (stopId: string) => void;
}

/** Numbered, day-coloured marker. A DivIcon avoids Leaflet's default PNG icons (bundler issues). */
function markerIcon(point: MapPoint, selected: boolean): L.DivIcon {
  const size = selected ? 34 : 26;
  return L.divIcon({
    className: "trip-marker",
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
    html:
      `<span style="display:flex;align-items:center;justify-content:center;width:${size}px;` +
      `height:${size}px;border-radius:50%;background:${point.color};color:#fff;font:500 12px ` +
      `'IBM Plex Mono',ui-monospace,monospace;border:${selected ? 3 : 2}px solid #fff;box-shadow:0 1px 3px #0005">` +
      `${point.order}</span>`,
  });
}

/** Keeps the view framing all known points (or the destination before any point is known). */
function FitView({ points, area }: { points: MapPoint[]; area: DestinationArea | null }) {
  const map = useMap();
  const key = points.map((p) => p.stopId).join("|");
  useEffect(() => {
    if (points.length > 0) {
      map.fitBounds(L.latLngBounds(points.map((p) => [p.lat, p.lng])), { padding: [32, 32], maxZoom: 15 });
    } else if (area) {
      map.fitBounds([
        [area.south, area.west],
        [area.north, area.east],
      ]);
    }
    // Re-fit only when the set of points changes, not on every render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, area, map]);
  return null;
}

function PanToSelected({ point }: { point: MapPoint | undefined }) {
  const map = useMap();
  useEffect(() => {
    if (point) map.panTo([point.lat, point.lng]);
  }, [point, map]);
  return null;
}

/** Leaflet must be told when its container changes size (sticky panel, window resize). */
function KeepSized() {
  const map = useMap();
  useEffect(() => {
    const element = map.getContainer?.();
    if (!element || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => map.invalidateSize());
    observer.observe(element);
    return () => observer.disconnect();
  }, [map]);
  return null;
}

export function TripMap({ itinerary, area, status, selectedStopId, onSelectStop, className = "h-80" }: Props & { className?: string }) {
  const points = useMemo(() => mapPoints(itinerary), [itinerary]);
  const routes = useMemo(() => {
    const byDay = new Map<string, MapPoint[]>();
    for (const point of points) byDay.set(point.dayId, [...(byDay.get(point.dayId) ?? []), point]);
    return [...byDay.entries()];
  }, [points]);
  const total = countStops(itinerary);
  const selected = points.find((p) => p.stopId === selectedStopId);

  return (
    <section aria-label="Trip map" className={`relative flex flex-col overflow-hidden rounded-lg border border-rule bg-paper ${className}`}>
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 border-b border-rule px-3 py-2 text-xs">
        <ul className="flex flex-wrap gap-x-3 gap-y-1" aria-label="Map legend">
          {itinerary.days.map((day) => (
            <li key={day.id} className="flex items-center gap-1.5 text-ink-soft">
              <span aria-hidden className="h-0.5 w-4 rounded" style={{ background: dayColor(day.day_number) }} />
              Day {day.day_number}
            </li>
          ))}
        </ul>
        <p aria-live="polite" className="text-ink-muted">
          {status === "locating" && `Finding places on the map… ${points.length} of ${total}`}
          {status === "ready" && points.length < total && `${points.length} of ${total} stops could be placed on the map.`}
          {status === "ready" && points.length === total && total > 0 && "Positions are approximate."}
        </p>
      </div>
      <MapContainer center={[20, 0]} zoom={2} scrollWheelZoom={false} className="min-h-0 w-full flex-1">
        <TileLayer
          url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          maxZoom={19}
        />
        {routes.map(([dayId, dayPoints]) => (
          <Polyline
            key={dayId}
            positions={dayPoints.map((p) => [p.lat, p.lng] as [number, number])}
            pathOptions={{ color: dayPoints[0]!.color, weight: 3, opacity: 0.7, dashArray: "6 6" }}
          />
        ))}
        {points.map((point) => (
          <Marker
            key={point.stopId}
            position={[point.lat, point.lng]}
            icon={markerIcon(point, point.stopId === selectedStopId)}
            title={`Day ${point.dayNumber}, stop ${point.order}: ${point.title}`}
            alt={point.title}
            zIndexOffset={point.stopId === selectedStopId ? 1000 : 0}
            eventHandlers={{ click: () => onSelectStop(point.stopId) }}
          >
            <Tooltip direction="top" offset={[0, -14]}>
              Day {point.dayNumber} · {point.order}. {point.title}
            </Tooltip>
          </Marker>
        ))}
        <FitView points={points} area={area} />
        <PanToSelected point={selected} />
        <KeepSized />
      </MapContainer>
    </section>
  );
}
