/**
 * Test stand-in for react-leaflet. jsdom has no layout engine, so real Leaflet maps can't render
 * there; this renders markers as buttons and routes as lists so map behaviour stays testable.
 */
import type { ReactNode } from "react";

const fakeMap = {
  fitBounds: () => undefined,
  panTo: () => undefined,
  invalidateSize: () => undefined,
  getContainer: () => undefined,
};

export function MapContainer({ children }: { children?: ReactNode }) {
  return <div data-testid="map">{children}</div>;
}

export function TileLayer() {
  return null;
}

export function Polyline({ positions }: { positions: unknown[] }) {
  return <div data-testid="route" data-points={positions.length} />;
}

export function Marker({
  title,
  eventHandlers,
  children,
}: {
  title?: string;
  eventHandlers?: { click?: () => void };
  children?: ReactNode;
}) {
  return (
    <button type="button" data-testid="marker" aria-label={title} onClick={() => eventHandlers?.click?.()}>
      {children}
    </button>
  );
}

export function Tooltip({ children }: { children?: ReactNode }) {
  return <span>{children}</span>;
}

export function useMap() {
  return fakeMap;
}
