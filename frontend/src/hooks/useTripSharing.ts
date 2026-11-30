import { useCallback, useEffect, useRef, useState } from "react";
import type { ApiError, Itinerary, TripRequest } from "../api/client";
import { deleteTrip, newSaveAttempt, revokeTrip, saveTrip, shareUrl, type SaveAttempt } from "../api/trips";
import { forgetSavedTrip, markRevoked, rememberSavedTrip } from "../lib/savedTrips";

export type ShareStatus = "idle" | "saving" | "saved" | "revoking" | "revoked" | "deleting" | "deleted" | "error";

export interface ShareState {
  status: ShareStatus;
  slug: string | null;
  url: string | null;
  error: ApiError | null;
}

const INITIAL: ShareState = { status: "idle", slug: null, url: null, error: null };

/**
 * Save the current itinerary as a shareable trip, then revoke or delete it.
 *
 * The save credentials are created once per itinerary version and reused by retries, so a
 * retry after a lost response returns the same trip instead of a duplicate. Editing the plan
 * makes it a new payload, which gets fresh credentials (the server rejects a changed payload
 * under an old key).
 */
export function useTripSharing(itinerary: Itinerary | null, request: TripRequest | null) {
  const [state, setState] = useState<ShareState>(INITIAL);
  const attemptRef = useRef<{ for: Itinerary; attempt: SaveAttempt; token: string } | null>(null);
  const controllerRef = useRef<AbortController | null>(null);

  // A different itinerary (new plan, refine, or edit) is a different thing to share.
  useEffect(() => {
    if (attemptRef.current && attemptRef.current.for !== itinerary) {
      attemptRef.current = null;
      setState(INITIAL);
    }
  }, [itinerary]);

  useEffect(() => () => controllerRef.current?.abort(), []);

  const run = useCallback(() => {
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    return controller.signal;
  }, []);

  const save = useCallback(async () => {
    if (!itinerary) return;
    if (!attemptRef.current || attemptRef.current.for !== itinerary) {
      const attempt = newSaveAttempt();
      attemptRef.current = { for: itinerary, attempt, token: attempt.managementToken };
    }
    const { attempt } = attemptRef.current;
    setState((s) => ({ ...s, status: "saving", error: null }));
    const result = await saveTrip(itinerary, request, attempt, run());
    if (result.ok) {
      rememberSavedTrip({
        slug: result.data.slug,
        title: itinerary.title || itinerary.destination || "Untitled trip",
        token: attempt.managementToken,
        savedAt: new Date().toISOString(),
      });
      setState({ status: "saved", slug: result.data.slug, url: shareUrl(result.data.slug), error: null });
    } else if (result.error.code !== "aborted") {
      setState((s) => ({ ...s, status: "error", error: result.error }));
    }
  }, [itinerary, request, run]);

  const revoke = useCallback(async () => {
    const slug = state.slug;
    const token = attemptRef.current?.token;
    if (!slug || !token) return;
    setState((s) => ({ ...s, status: "revoking", error: null }));
    const result = await revokeTrip(slug, token, run());
    if (result.ok) {
      markRevoked(slug);
      setState((s) => ({ ...s, status: "revoked" }));
    } else if (result.error.code !== "aborted") {
      setState((s) => ({ ...s, status: "error", error: result.error }));
    }
  }, [state.slug, run]);

  const remove = useCallback(async () => {
    const slug = state.slug;
    const token = attemptRef.current?.token;
    if (!slug || !token) return;
    setState((s) => ({ ...s, status: "deleting", error: null }));
    const result = await deleteTrip(slug, token, run());
    if (result.ok) {
      forgetSavedTrip(slug);
      attemptRef.current = null;
      setState({ ...INITIAL, status: "deleted" });
    } else if (result.error.code !== "aborted") {
      setState((s) => ({ ...s, status: "error", error: result.error }));
    }
  }, [state.slug, run]);

  return { ...state, save, revoke, remove };
}
