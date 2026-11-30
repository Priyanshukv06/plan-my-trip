import { useEffect, useState } from "react";
import { fetchPhotos, type Photo, type PhotoQuery } from "../api/photos";

// Shared across the page, so a landmark found for the hero isn't asked for again by a card.
const found = new Map<string, Photo | null>();
const cacheKey = (q: PhotoQuery) => `${q.query.toLowerCase()}|${q.exact ? 1 : 0}|${q.size ?? "large"}`;

/**
 * Photos for the given queries, keyed by each query's `key`. A key is missing while loading,
 * and null when no suitable photo exists. Only uncached queries hit the server, in one batch.
 */
export function usePhotos(queries: PhotoQuery[]): Record<string, Photo | null | undefined> {
  const signature = queries.map((q) => `${q.key}=${cacheKey(q)}`).join("\n");
  const [, setVersion] = useState(0);

  useEffect(() => {
    const missing = queries.filter((q) => !found.has(cacheKey(q)));
    if (missing.length === 0) return;
    const controller = new AbortController();
    void fetchPhotos(missing, controller.signal).then((result) => {
      if (!result.ok) return; // decoration only: on failure, the gradient stays
      for (const q of missing) found.set(cacheKey(q), result.data.photos[q.key] ?? null);
      if (!controller.signal.aborted) setVersion((v) => v + 1);
    });
    return () => controller.abort();
    // `signature` captures everything that matters about `queries`.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [signature]);

  return Object.fromEntries(queries.map((q) => [q.key, found.get(cacheKey(q))]));
}

/** Preloads an image so it can fade in once decoded, instead of painting in strips. */
export function useImageReady(url: string | null | undefined): boolean {
  const [ready, setReady] = useState<string | null>(null);
  useEffect(() => {
    if (!url || typeof Image === "undefined") return;
    let live = true;
    const image = new Image();
    image.onload = () => live && setReady(url);
    image.src = url;
    return () => {
      live = false;
    };
  }, [url]);
  return Boolean(url) && ready === url;
}
