/**
 * Single entry point for MapLibre, so the worker is configured once and tests can mock "maplibre-gl".
 *
 * MapLibre v6 finds its worker relative to its own module URL, which breaks once Vite bundles it
 * into a chunk. Importing the worker as an asset URL gives Vite a real file to emit.
 */
import "maplibre-gl/dist/maplibre-gl.css";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";
import * as maplibre from "maplibre-gl";

if (typeof maplibre.setWorkerUrl === "function") maplibre.setWorkerUrl(workerUrl);

export { maplibre };
export type { LngLatLike, Map as MapLibreMap, StyleSpecification } from "maplibre-gl";

/** WebGL is required for the vector map; checked once per page. */
let webglSupport: boolean | undefined;
export function canUseWebGL(): boolean {
  if (webglSupport === undefined) {
    try {
      const canvas = document.createElement("canvas");
      webglSupport = Boolean(canvas.getContext("webgl2") ?? canvas.getContext("webgl"));
    } catch {
      webglSupport = false;
    }
  }
  return webglSupport;
}
