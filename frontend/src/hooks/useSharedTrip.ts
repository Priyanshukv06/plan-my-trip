import { useCallback, useEffect, useState } from "react";
import type { ApiError } from "../api/client";
import { deleteTrip, loadTrip, revokeTrip, type SavedTrip } from "../api/trips";
import { findSavedTrip, forgetSavedTrip, markRevoked } from "../lib/savedTrips";

export type SharedTripState =
  | { status: "loading" }
  | { status: "loaded"; trip: SavedTrip; canManage: boolean }
  | { status: "gone"; reason: "revoked" | "deleted" }
  | { status: "error"; error: ApiError };

/** Loads a shared trip by slug. Offers revoke/delete when this browser holds its token. */
export function useSharedTrip(slug: string) {
  const [state, setState] = useState<SharedTripState>({ status: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    setState({ status: "loading" });
    void loadTrip(slug, controller.signal).then((result) => {
      if (controller.signal.aborted) return;
      setState(
        result.ok
          ? { status: "loaded", trip: result.data, canManage: Boolean(findSavedTrip(slug)) }
          : { status: "error", error: result.error },
      );
    });
    return () => controller.abort();
  }, [slug]);

  const manage = useCallback(
    async (action: "revoke" | "delete") => {
      const record = findSavedTrip(slug);
      if (!record) return;
      const signal = new AbortController().signal;
      const result = action === "revoke" ? await revokeTrip(slug, record.token, signal) : await deleteTrip(slug, record.token, signal);
      if (!result.ok) {
        setState({ status: "error", error: result.error });
        return;
      }
      if (action === "revoke") markRevoked(slug);
      else forgetSavedTrip(slug);
      setState({ status: "gone", reason: action === "revoke" ? "revoked" : "deleted" });
    },
    [slug],
  );

  return { state, revoke: () => manage("revoke"), remove: () => manage("delete") };
}
