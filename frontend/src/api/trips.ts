import type { components } from "./schema";
import { requestJson, type ApiResult, type Itinerary, type TripRequest } from "./client";

export type SavedTrip = components["schemas"]["SavedTrip"];
export type CreatedTrip = components["schemas"]["CreatedTrip"];

/** URL-safe random string from the browser's CSPRNG (base64url of `bytes` random bytes). */
export function randomToken(bytes = 32): string {
  const buffer = crypto.getRandomValues(new Uint8Array(bytes));
  let binary = "";
  for (const byte of buffer) binary += String.fromCharCode(byte);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

/**
 * Credentials for one save attempt, created BEFORE the first request and reused for retries.
 * If a response is lost, retrying with the same pair returns the same trip, and the browser
 * still holds the only copy of the management token.
 */
export interface SaveAttempt {
  managementToken: string;
  idempotencyKey: string;
}

export function newSaveAttempt(): SaveAttempt {
  return { managementToken: randomToken(32), idempotencyKey: randomToken(24) };
}

function looksLikeSavedTrip(value: unknown): value is SavedTrip {
  const v = value as Partial<SavedTrip> | null;
  return typeof v?.slug === "string" && Array.isArray(v?.itinerary?.days);
}

export function saveTrip(
  itinerary: Itinerary,
  request: TripRequest | null,
  attempt: SaveAttempt,
  signal: AbortSignal,
): Promise<ApiResult<SavedTrip>> {
  return requestJson("/api/trips", request ? { itinerary, request } : { itinerary }, {
    signal,
    isValid: looksLikeSavedTrip,
    headers: { Authorization: `Bearer ${attempt.managementToken}`, "Idempotency-Key": attempt.idempotencyKey },
  });
}

export function loadTrip(slug: string, signal: AbortSignal): Promise<ApiResult<SavedTrip>> {
  return requestJson(`/api/trips/${encodeURIComponent(slug)}`, undefined, {
    signal,
    method: "GET",
    isValid: looksLikeSavedTrip,
  });
}

export function revokeTrip(slug: string, token: string, signal: AbortSignal): Promise<ApiResult<void>> {
  return requestJson(`/api/trips/${encodeURIComponent(slug)}/revoke`, undefined, {
    signal,
    headers: { Authorization: `Bearer ${token}` },
  });
}

export function deleteTrip(slug: string, token: string, signal: AbortSignal): Promise<ApiResult<void>> {
  return requestJson(`/api/trips/${encodeURIComponent(slug)}`, undefined, {
    signal,
    method: "DELETE",
    headers: { Authorization: `Bearer ${token}` },
  });
}

export function shareUrl(slug: string, origin = window.location.origin): string {
  return `${origin}/t/${slug}`;
}
