/**
 * Base map and 3D layers. Everything here is free and keyless:
 * - OpenFreeMap vector tiles (OpenMapTiles schema) for streets, labels and building footprints.
 * - Terrarium elevation tiles from the AWS Open Data terrain set for hills and mountains.
 */
import type { MapLibreMap } from "./maplibre";

export type MapTheme = "light" | "dark";

export function styleUrl(theme: MapTheme): string {
  // Liberty is the colourful OpenFreeMap style (parks, water, roads in colour); dark is tinted below.
  return `https://tiles.openfreemap.org/styles/${theme === "dark" ? "dark" : "liberty"}`;
}

const TERRARIUM_TILES = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png";
const DEM_ATTRIBUTION = 'Elevation: <a href="https://registry.opendata.aws/terrain-tiles/">Terrain Tiles</a>';

const PALETTE = {
  light: {
    building: "#efe6dc",
    buildingTop: "#e2d3c3",
    shadow: "#6b6862",
    highlight: "#ffffff",
    sky: "#dfe6ea",
    horizon: "#f3f3f1",
    fog: "#f3f3f1",
    casing: "#ffffff",
  },
  dark: {
    building: "#262d52",
    buildingTop: "#323a66",
    shadow: "#000000",
    highlight: "#5a5853",
    sky: "#0b0f20",
    horizon: "#1d2650",
    fog: "#141a36",
    casing: "#0b0f20",
  },
} as const;

export function palette(theme: MapTheme) {
  return PALETTE[theme];
}

/** First label layer, so shapes added later sit under the text. */
function firstSymbolLayer(map: MapLibreMap): string | undefined {
  return map.getStyle()?.layers?.find((layer) => layer.type === "symbol")?.id;
}

/**
 * Adds terrain sources, hillshading and extruded buildings to a freshly loaded style.
 * Safe to call again after `setStyle` (which drops custom layers).
 */
export function decorateStyle(map: MapLibreMap, theme: MapTheme): void {
  const colors = PALETTE[theme];
  const beforeId = firstSymbolLayer(map);

  // Liberty ships its own extruded buildings; ours replace them so both themes match.
  if (map.getLayer("building-3d")) map.setLayoutProperty("building-3d", "visibility", "none");

  // The stock dark style is near-black; tint land and sea towards the app's night-sky navy.
  if (theme === "dark") {
    if (map.getLayer("background")) map.setPaintProperty("background", "background-color", "#1a2142");
    if (map.getLayer("water")) map.setPaintProperty("water", "fill-color", "#0c1230");
  }

  // Terrain and hillshade use separate sources, as MapLibre recommends, so each caches its own tiles.
  for (const id of ["terrain-dem", "hillshade-dem"]) {
    if (!map.getSource(id)) {
      map.addSource(id, {
        type: "raster-dem",
        tiles: [TERRARIUM_TILES],
        encoding: "terrarium",
        tileSize: 256,
        maxzoom: 14,
        attribution: DEM_ATTRIBUTION,
      });
    }
  }

  if (!map.getLayer("hillshade")) {
    map.addLayer(
      {
        id: "hillshade",
        type: "hillshade",
        source: "hillshade-dem",
        paint: {
          "hillshade-exaggeration": theme === "dark" ? 0.35 : 0.22,
          "hillshade-shadow-color": colors.shadow,
          "hillshade-highlight-color": colors.highlight,
          "hillshade-accent-color": colors.shadow,
        },
      },
      beforeId,
    );
  }

  if (!map.getLayer("buildings-3d") && map.getSource("openmaptiles")) {
    map.addLayer(
      {
        id: "buildings-3d",
        type: "fill-extrusion",
        source: "openmaptiles",
        "source-layer": "building",
        minzoom: 13,
        filter: ["!=", ["get", "hide_3d"], true],
        paint: {
          "fill-extrusion-color": [
            "interpolate",
            ["linear"],
            ["coalesce", ["get", "render_height"], 0],
            0,
            colors.building,
            60,
            colors.buildingTop,
          ],
          "fill-extrusion-height": ["interpolate", ["linear"], ["zoom"], 13, 0, 14.5, ["coalesce", ["get", "render_height"], 6]],
          "fill-extrusion-base": ["coalesce", ["get", "render_min_height"], 0],
          "fill-extrusion-opacity": 0.85,
        },
      },
      beforeId,
    );
  }

  map.setSky({
    "sky-color": colors.sky,
    "horizon-color": colors.horizon,
    "fog-color": colors.fog,
    "sky-horizon-blend": 0.6,
    "horizon-fog-blend": 0.7,
    "fog-ground-blend": 0.55,
    // A soft halo around the globe when zoomed out, fading as the camera comes down to street level.
    "atmosphere-blend": ["interpolate", ["linear"], ["zoom"], 0, 0.9, 5, 0.4, 8, 0],
  });
}

/** Terrain on (3D) or off (flat). Exaggerated a little so hills read at city zoom levels. */
export function setRelief(map: MapLibreMap, on: boolean): void {
  if (!map.getSource("terrain-dem")) return;
  map.setTerrain(on ? { source: "terrain-dem", exaggeration: 1.35 } : null);
  if (map.getLayer("buildings-3d")) map.setLayoutProperty("buildings-3d", "visibility", on ? "visible" : "none");
}
