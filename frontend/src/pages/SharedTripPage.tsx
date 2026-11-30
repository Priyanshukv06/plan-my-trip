import { useState } from "react";
import { Link2Off, Trash2 } from "lucide-react";
import { Header } from "../components/Header";
import { ItineraryView } from "../components/ItineraryView";
import { ErrorNotice } from "../components/Status";
import { LazyTripMap } from "../components/LazyMaps";
import { TripNotes } from "../components/TripNotes";
import { useActiveDay } from "../hooks/useActiveDay";
import { useMediaQuery } from "../hooks/useMediaQuery";
import { useSharedTrip } from "../hooks/useSharedTrip";

/** Read-only view of a shared trip at /t/<slug>. */
export function SharedTripPage({ slug }: { slug: string }) {
  const { state, revoke, remove } = useSharedTrip(slug);
  const wide = useMediaQuery("(min-width: 1024px)");
  const [selected, setSelected] = useState<string | null>(null);
  const loaded = state.status === "loaded" ? state.trip.itinerary : null;
  const activeDayId = useActiveDay(loaded?.days.map((d) => d.id) ?? [], wide && Boolean(loaded));

  const newTrip = (
    <a href="/" className="btn-accent min-h-9">
      Plan your own trip
    </a>
  );

  if (state.status !== "loaded") {
    return (
      <>
        <Header>{newTrip}</Header>
        <main className="mx-auto max-w-2xl space-y-6 px-4 py-20">
          {state.status === "loading" && (
            <p role="status" className="text-ink-muted">
              Opening the shared trip…
            </p>
          )}
          {state.status === "gone" && (
            <div className="space-y-2">
              <h1 className="font-display text-3xl font-medium">
                {state.reason === "revoked" ? "The link is turned off." : "The saved trip was deleted."}
              </h1>
              <p className="text-ink-soft">Nobody can open this link any more.</p>
            </div>
          )}
          {state.status === "error" &&
            (state.error.code === "trip_not_found" ? (
              <div className="space-y-2">
                <h1 className="font-display text-3xl font-medium">This trip isn't available.</h1>
                <p className="text-ink-soft">The link may be mistyped, turned off, or the trip was deleted.</p>
              </div>
            ) : (
              <ErrorNotice error={state.error} />
            ))}
        </main>
      </>
    );
  }

  const { trip, canManage } = state;
  const map = (
    <LazyTripMap
      itinerary={trip.itinerary}
      area={null}
      status="ready"
      selectedStopId={selected}
      onSelectStop={setSelected}
      activeDayId={wide ? activeDayId : null}
      className={wide ? "h-full" : "h-96"}
    />
  );

  return (
    <>
      <Header>{newTrip}</Header>
      <main className="mx-auto max-w-[1440px] px-4 sm:px-6 lg:grid lg:grid-cols-[minmax(0,1fr)_minmax(380px,44%)] lg:gap-10">
        <div className="py-8">
          <ItineraryView
            itinerary={trip.itinerary}
            activeDayId={activeDayId}
            selection={{ selectedStopId: selected, onSelect: setSelected }}
            map={!wide ? map : undefined}
            notes={<TripNotes itinerary={trip.itinerary} />}
            actions={
              <div className="flex flex-wrap items-center gap-2 text-sm text-ink-muted">
                <span>Shared plan · saved {new Date(trip.created_at).toLocaleDateString()}</span>
                {canManage && (
                  <>
                    <button type="button" className="btn-ghost min-h-9" onClick={() => void revoke()}>
                      <Link2Off aria-hidden className="size-4" /> Turn off link
                    </button>
                    <button type="button" className="btn-ghost min-h-9 text-danger" onClick={() => void remove()}>
                      <Trash2 aria-hidden className="size-4" /> Delete saved trip
                    </button>
                  </>
                )}
              </div>
            }
          />
        </div>
        {wide && (
          <aside className="sticky top-14 h-[calc(100vh-3.5rem)] py-8" aria-label="Map panel">
            {map}
          </aside>
        )}
      </main>
    </>
  );
}
