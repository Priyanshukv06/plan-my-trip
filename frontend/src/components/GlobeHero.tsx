import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Globe2, Undo2 } from "lucide-react";
import { useMediaQuery } from "../hooks/useMediaQuery";
import { useActiveTheme } from "../hooks/useTheme";
import { DESTINATIONS, type Destination } from "../lib/destinations";
import { canUseWebGL, maplibre, type MapLibreMap } from "../lib/maplibre";
import { decorateStyle, setRelief, styleUrl, type MapTheme } from "../lib/mapStyle";

interface Props {
  /** Called when a destination is chosen; omit for a purely decorative globe. */
  onPick?: (destination: Destination) => void;
  /** Text over the globe when it is only decoration (e.g. while a plan is being written). */
  caption?: string;
  className?: string;
}

const SPIN_DEGREES_PER_SECOND = 3.5;
const IDLE_BEFORE_SPIN_MS = 5000;

/** Zoom at which the whole globe fits the panel with a margin. */
/** Space kept clear at the bottom of the panel for the destination list. */
const CHIP_SPACE = 120;

function globeZoom(container: HTMLElement): number {
  const height = container.clientHeight ? container.clientHeight - CHIP_SPACE : container.clientWidth;
  const size = Math.min(container.clientWidth, height);
  // Measured: the globe's diameter is about 147 · 2^zoom pixels; aim for ~78% of the panel.
  return Math.max(0.5, Math.log2((size * 0.78) / 147));
}

/**
 * A real globe (MapLibre's globe projection over vector tiles). It turns slowly; choosing a place
 * dives from orbit down to that city in 3D, with terrain and extruded buildings.
 */
export function GlobeHero({ onPick, caption, className = "" }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [map, setMap] = useState<MapLibreMap | null>(null);
  const [webgl] = useState(canUseWebGL);
  const theme: MapTheme = useActiveTheme();
  const [mapReady, setMapReady] = useState(false);
  const reduced = useMediaQuery("(prefers-reduced-motion: reduce)");
  const [focus, setFocus] = useState<Destination | null>(null);
  const themeRef = useRef(theme);
  themeRef.current = theme;
  const onPickRef = useRef(onPick);

  useEffect(() => {
    const container = containerRef.current;
    if (!container || !webgl) return;
    const instance = new maplibre.Map({
      container,
      style: styleUrl(themeRef.current),
      center: [78, 22],
      zoom: globeZoom(container),
      maxPitch: 75,
      scrollZoom: false,
      attributionControl: false,
    });
    // Top right, so the credit never sits on top of the destination list.
    instance.addControl(new maplibre.AttributionControl({ compact: true }), "top-right");
    // Centre the globe in the space above the destination list.
    if (onPickRef.current) instance.setPadding({ top: 0, left: 0, right: 0, bottom: CHIP_SPACE });
    instance.on("style.load", () => {
      instance.setProjection({ type: "globe" });
      // From orbit, base-map labels compete with the city pins; they return as the camera comes down.
      for (const layer of instance.getStyle().layers ?? []) {
        if (layer.type === "symbol") instance.setLayerZoomRange(layer.id, Math.max(layer.minzoom ?? 0, 3.5), layer.maxzoom ?? 24);
      }
      decorateStyle(instance, themeRef.current);
      setRelief(instance, true);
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

  // Slow spin while nobody is touching it, paused when off screen or zoomed in on a city.
  useEffect(() => {
    if (!map || reduced || focus) return;
    let frame = 0;
    let last = performance.now();
    let idleUntil = 0;
    let visible = true;
    const hold = () => {
      idleUntil = performance.now() + IDLE_BEFORE_SPIN_MS;
    };
    const visibility =
      typeof IntersectionObserver === "undefined"
        ? null
        : new IntersectionObserver(([entry]) => {
          visible = Boolean(entry?.isIntersecting);
        });
    visibility?.observe(map.getContainer());
    map.on("mousedown", hold);
    map.on("touchstart", hold);
    map.on("wheel", hold);
    const tick = (now: number) => {
      const elapsed = Math.min(now - last, 100);
      last = now;
      if (visible && now > idleUntil && !map.isMoving()) {
        const center = map.getCenter();
        map.setCenter([center.lng - (SPIN_DEGREES_PER_SECOND * elapsed) / 1000, center.lat]);
      }
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(frame);
      visibility?.disconnect();
      map.off("mousedown", hold);
      map.off("touchstart", hold);
      map.off("wheel", hold);
    };
  }, [map, reduced, focus]);

  function pick(destination: Destination) {
    setFocus(destination);
    onPick?.(destination);
    map?.flyTo({
      center: [destination.lng, destination.lat],
      ...destination.view,
      duration: reduced ? 0 : 5200,
      curve: 1.7,
      essential: true,
    });
  }

  function backToGlobe() {
    if (!map) return;
    setFocus(null);
    map.flyTo({ center: map.getCenter(), zoom: globeZoom(map.getContainer()), pitch: 0, bearing: 0, duration: reduced ? 0 : 3200, essential: true });
  }

  return (
    <div className={`relative globe-panel overflow-hidden rounded-3xl border border-rule shadow-[var(--shadow-lift)] ${className}`}>
      {webgl ? (
        // MapLibre's CSS makes its container position: relative, so it fills an absolute wrapper instead.
        <div aria-hidden className="absolute inset-0">
          <div ref={containerRef} className="globe-map h-full w-full" />
        </div>
      ) : (
        <div aria-hidden className="absolute inset-0 grid place-items-center text-ink-muted">
          <Globe2 className="size-24 stroke-1" />
        </div>
      )}
      {map && DESTINATIONS.map((d) => <GlobePin key={d.id} map={map} destination={d} active={focus?.id === d.id} onPick={onPick ? pick : undefined} />)}
      {webgl && !mapReady && <p role="status" className="pointer-events-none absolute inset-x-0 top-1/2 -translate-y-1/2 text-center text-sm font-medium text-ink-soft">Loading the 3D globe… You can start planning now.</p>}

      {caption && (
        <p className="pointer-events-none absolute inset-x-0 bottom-6 text-center font-mono text-xs tracking-widest text-ink-muted uppercase">{caption}</p>
      )}

      {onPick && (
        <div className="pointer-events-none absolute inset-x-0 bottom-0 p-3 sm:p-4">
          {focus ? (
            <div className="pointer-events-auto flex max-w-md items-start justify-between gap-4 rounded-lg border border-rule bg-paper/90 p-4 shadow-lg backdrop-blur">
              <div aria-live="polite">
                <p className="font-mono text-[0.7rem] tracking-widest text-ink-muted uppercase">{focus.country}</p>
                <p className="font-display text-2xl leading-tight font-medium">{focus.name}</p>
                <p className="mt-1 text-sm text-ink-soft">Added to the form. Change it however you like.</p>
              </div>
              <button type="button" className="btn-quiet min-h-9 shrink-0 px-3" onClick={backToGlobe}>
                <Undo2 aria-hidden className="size-4" />
                Globe
              </button>
            </div>
          ) : (
            <div className="pointer-events-auto">
              <p className="mb-2 font-mono text-[0.7rem] tracking-widest text-ink-muted uppercase">Start from a place</p>
              <ul className="-mx-3 flex gap-1.5 overflow-x-auto px-3 pb-1 [scrollbar-width:none] sm:-mx-4 sm:px-4" aria-label="Example destinations">
                {DESTINATIONS.map((d) => (
                  <li key={d.id} className="shrink-0">
                    <button
                      type="button"
                      className="rounded-full border border-rule-strong bg-paper/85 px-3.5 py-1.5 text-sm font-medium whitespace-nowrap text-ink-soft backdrop-blur transition-all hover:-translate-y-px hover:border-accent hover:text-accent"
                      onClick={() => pick(d)}
                    >
                      {d.name}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

/** City dot on the globe. Mouse-only: the same choices are buttons in the list below the globe. */
function GlobePin({
  map,
  destination,
  active,
  onPick,
}: {
  map: MapLibreMap;
  destination: Destination;
  active: boolean;
  onPick?: (destination: Destination) => void;
}) {
  const element = useMemo(() => document.createElement("div"), []);
  useEffect(() => {
    const marker = new maplibre.Marker({ element, anchor: "center", opacityWhenCovered: "0" })
      .setLngLat([destination.lng, destination.lat])
      .addTo(map);
    return () => {
      marker.remove();
    };
  }, [map, element, destination.lng, destination.lat]);

  return createPortal(
    <button
      type="button"
      tabIndex={-1}
      aria-hidden
      className="globe-pin"
      data-active={active || undefined}
      disabled={!onPick}
      onClick={() => onPick?.(destination)}
    >
      <span className="globe-pin-dot" />
      <span className="globe-pin-label">{destination.name}</span>
    </button>,
    element,
  );
}
