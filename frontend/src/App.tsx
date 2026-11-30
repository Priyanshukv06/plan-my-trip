import { useCallback, useState } from "react";
import { Plus } from "lucide-react";
import { DayRefine } from "./components/DayRefine";
import { Header } from "./components/Header";
import { DayList, ItineraryView } from "./components/ItineraryView";
import { RefineForm } from "./components/RefineForm";
import { SharePanel } from "./components/SharePanel";
import { DaySkeleton, ErrorNotice, Progress, WeatherAdvice } from "./components/Status";
import { TripForm } from "./components/TripForm";
import { TripMap } from "./components/TripMap";
import { TripNotes } from "./components/TripNotes";
import { useMediaQuery } from "./hooks/useMediaQuery";
import { useTripPlanner } from "./hooks/useTripPlanner";
import { useTripSharing } from "./hooks/useTripSharing";

export default function App() {
  const planner = useTripPlanner();
  const sharing = useTripSharing(planner.itinerary, planner.lastRequest);
  const wide = useMediaQuery("(min-width: 1024px)");
  const [selectedStopId, setSelectedStopId] = useState<string | null>(null);
  const [composerOpen, setComposerOpen] = useState(false);

  const busy = planner.status === "loading" || planner.status === "streaming";
  const working = busy || planner.isRefining;
  const showPartial = planner.partialDays.length > 0 && planner.status !== "success";
  const hasPlan = Boolean(planner.itinerary) || showPartial;
  const showComposer = !hasPlan || composerOpen;

  // Clicking a marker scrolls its stop into view in the list (and vice versa via the list button).
  const selectFromMap = useCallback((stopId: string) => {
    setSelectedStopId(stopId);
    document.getElementById(`stop-${stopId}`)?.scrollIntoView?.({ behavior: "smooth", block: "center" });
  }, []);

  const map = planner.itinerary && (
    <TripMap
      itinerary={planner.itinerary}
      area={planner.mapArea}
      status={planner.mapStatus}
      selectedStopId={selectedStopId}
      onSelectStop={selectFromMap}
      className={wide ? "h-full" : "h-80"}
    />
  );

  const progress = (
    <div aria-live="polite" className="min-h-5">
      {planner.status === "loading" && <Progress text="Asking the AI…" />}
      {planner.status === "streaming" && (
        <Progress
          text={`Planning… ${planner.partialDays.length} ${planner.partialDays.length === 1 ? "day" : "days"} ready`}
        />
      )}
      {planner.isRefining && <Progress text="Updating your plan…" />}
    </div>
  );

  return (
    <>
      <Header>
        {hasPlan && !composerOpen && (
          <button type="button" className="btn-quiet min-h-9" onClick={() => setComposerOpen(true)} disabled={working}>
            <Plus aria-hidden className="size-4" />
            New trip
          </button>
        )}
      </Header>

      <main className="mx-auto max-w-[1440px] px-4 sm:px-6">
        <div className={hasPlan ? "lg:grid lg:grid-cols-[minmax(0,1fr)_minmax(380px,44%)] lg:gap-10" : ""}>
          <div className={hasPlan ? "space-y-8 py-8" : "mx-auto max-w-3xl space-y-8 py-12 sm:py-20"}>
            <section aria-label="Plan a new trip" hidden={!showComposer} className="space-y-6">
              {!hasPlan && (
                <div className="space-y-3">
                  <h1 className="font-display text-5xl leading-[1.05] font-medium tracking-tight text-balance sm:text-6xl">
                    Tell us the trip.
                    <br />
                    <span className="text-ink-muted">Get the plan, day by day.</span>
                  </h1>
                  <p className="max-w-xl text-lg text-ink-soft">
                    A timed itinerary with real places, a map of every stop, a budget, and a check against the weather
                    forecast.
                  </p>
                </div>
              )}
              {hasPlan && (
                <div className="flex items-center justify-between">
                  <h2 className="font-display text-2xl font-medium">Plan a new trip</h2>
                  <button type="button" className="btn-ghost" onClick={() => setComposerOpen(false)}>
                    Cancel
                  </button>
                </div>
              )}
              <div className={hasPlan ? "rounded-lg border border-rule bg-paper p-5" : ""}>
                <TripForm
                  disabled={working}
                  onSubmit={(request) => {
                    setComposerOpen(false);
                    setSelectedStopId(null);
                    void planner.generate(request);
                  }}
                />
              </div>
            </section>

            {progress}

            {planner.status === "error" && planner.error && <ErrorNotice error={planner.error} onRetry={planner.retry} />}

            {showPartial ? (
              <section aria-label="Itinerary preview" className="space-y-10">
                <DayList days={planner.partialDays} />
                {planner.status === "streaming" && <DaySkeleton />}
              </section>
            ) : (
              planner.itinerary && (
                <ItineraryView
                  key={planner.version}
                  itinerary={planner.itinerary}
                  weather={planner.weather}
                  locationStatus={planner.locationStatus}
                  editing={{
                    disabled: working,
                    onRemove: planner.removeStop,
                    onMove: planner.moveStop,
                    onReorder: planner.reorderStop,
                  }}
                  selection={{ selectedStopId, onSelect: setSelectedStopId }}
                  dayTools={(day) => (
                    <DayRefine
                      day={day}
                      busy={working}
                      onSubmit={(instruction, dayId) => void planner.refine(instruction, { targetDayId: dayId })}
                    />
                  )}
                  actions={
                    <div className="space-y-4">
                      <SharePanel
                        {...sharing}
                        disabled={working}
                        onSave={() => void sharing.save()}
                        onRevoke={() => void sharing.revoke()}
                        onDelete={() => void sharing.remove()}
                      />
                      {planner.weather?.suggestion && (
                        <WeatherAdvice
                          disabled={working}
                          onAdjust={() => void planner.refine(planner.weather!.suggestion!)}
                        />
                      )}
                    </div>
                  }
                  map={!wide ? map : undefined}
                  notes={
                    <div className="space-y-10">
                      <RefineForm busy={working} error={planner.refineError} onSubmit={planner.refine} />
                      <TripNotes itinerary={planner.itinerary} />
                    </div>
                  }
                />
              )
            )}
          </div>

          {hasPlan && wide && (
            <aside className="sticky top-14 hidden h-[calc(100vh-3.5rem)] py-8 lg:block" aria-label="Map panel">
              {map ?? (
                <div className="flex h-full items-center justify-center rounded-lg border border-dashed border-rule-strong text-sm text-ink-muted">
                  The map appears when the plan is ready.
                </div>
              )}
            </aside>
          )}
        </div>
      </main>

      <footer className="mx-auto max-w-[1440px] px-4 py-10 text-xs text-ink-muted sm:px-6">
        Plans are AI-generated: check opening hours and prices before you go. Map data ©{" "}
        <a className="underline" href="https://www.openstreetmap.org/copyright">
          OpenStreetMap
        </a>{" "}
        contributors, weather by Open-Meteo.
      </footer>
    </>
  );
}
