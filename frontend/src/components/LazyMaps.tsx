import { Component, lazy, Suspense, type ComponentProps, type ReactNode } from "react";

// The WebGL map code (MapLibre) loads in its own chunk, after the page is already usable.
const TripMapChunk = lazy(() => import("./TripMap").then((m) => ({ default: m.TripMap })));
const GlobeHeroChunk = lazy(() => import("./GlobeHero").then((m) => ({ default: m.GlobeHero })));

/** Download the map code while the AI is writing, before the itinerary needs it. */
export function preloadTripMap() {
  void import("./TripMap");
}

export function MapPlaceholder({ className = "" }: { className?: string }) {
  return <div role="status" className={`shimmer flex items-center justify-center rounded-3xl border border-rule text-sm font-medium text-ink-soft ${className}`}>Loading the 3D map…</div>;
}

/**
 * If the map chunk can't load (offline, or a deploy replaced the files) or the map crashes,
 * only the map panel is replaced; the itinerary keeps working.
 */
class MapBoundary extends Component<{ className?: string; children: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div
        role="note"
        className={`flex items-center justify-center rounded-3xl border border-dashed border-rule-strong p-6 text-center text-sm text-ink-muted ${this.props.className ?? ""}`}
      >
        The map couldn't load. Reload the page to try again; the plan works without it.
      </div>
    );
  }
}

export function LazyTripMap(props: ComponentProps<typeof TripMapChunk>) {
  return (
    <MapBoundary className={props.className}>
      <Suspense fallback={<MapPlaceholder className={props.className} />}>
        <TripMapChunk {...props} />
      </Suspense>
    </MapBoundary>
  );
}

export function LazyGlobe(props: ComponentProps<typeof GlobeHeroChunk>) {
  return (
    <MapBoundary className={props.className}>
      <Suspense fallback={<MapPlaceholder className={props.className} />}>
        <GlobeHeroChunk {...props} />
      </Suspense>
    </MapBoundary>
  );
}
