import type { components } from "./schema";
import { postJson } from "./client";

export type Photo = components["schemas"]["Photo"];
type PhotoQuerySchema = components["schemas"]["PhotoQuery"];
/** The generated type marks defaulted fields as required; on requests they're optional. */
export type PhotoQuery = Omit<PhotoQuerySchema, "exact" | "size"> & Partial<Pick<PhotoQuerySchema, "exact" | "size">>;

export const MAX_PHOTO_QUERIES = 24;

function looksLikePhotos(value: unknown): value is { photos: Record<string, Photo | null> } {
  return typeof value === "object" && value !== null && typeof (value as { photos?: unknown }).photos === "object";
}

/** POST /api/photos: freely licensed landmark photos with credits; misses come back as null. */
export function fetchPhotos(queries: PhotoQuery[], signal: AbortSignal) {
  return postJson("/api/photos", { queries: queries.slice(0, MAX_PHOTO_QUERIES) }, { signal, isValid: looksLikePhotos, timeoutMs: 20_000 });
}

/** "Photo: Jane Doe, CC BY-SA 4.0" (or as much of it as is known). */
export function photoCredit(photo: Photo): string {
  return ["Photo:", [photo.artist, photo.license].filter(Boolean).join(", ") || "Wikimedia Commons"].join(" ");
}
