/**
 * Trips saved from THIS browser, with their management tokens.
 *
 * The token is the only way to revoke or delete a trip, and the server keeps just its hash,
 * so it lives here and nowhere else (never in a URL). Losing browser storage only means
 * the trip can no longer be managed; the share link keeps working.
 */

const KEY = "plan-my-trip:saved-trips";

export interface SavedTripRecord {
  slug: string;
  title: string;
  token: string;
  savedAt: string;
  /** True once the share link was revoked from this device. */
  revoked?: boolean;
}

function readAll(): SavedTripRecord[] {
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(KEY) ?? "[]");
    return Array.isArray(parsed)
      ? parsed.filter((r): r is SavedTripRecord => typeof r?.slug === "string" && typeof r?.token === "string")
      : [];
  } catch {
    return [];
  }
}

function writeAll(records: SavedTripRecord[]): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(records));
  } catch {
    // Storage full or disabled: the trip is still saved on the server, just not manageable.
  }
}

export function listSavedTrips(): SavedTripRecord[] {
  return readAll().sort((a, b) => b.savedAt.localeCompare(a.savedAt));
}

export function findSavedTrip(slug: string): SavedTripRecord | undefined {
  return readAll().find((r) => r.slug === slug);
}

export function rememberSavedTrip(record: SavedTripRecord): void {
  writeAll([record, ...readAll().filter((r) => r.slug !== record.slug)]);
}

export function markRevoked(slug: string): void {
  writeAll(readAll().map((r) => (r.slug === slug ? { ...r, revoked: true } : r)));
}

export function forgetSavedTrip(slug: string): void {
  writeAll(readAll().filter((r) => r.slug !== slug));
}
