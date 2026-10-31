import { DayList, ItineraryView } from "./components/ItineraryView";
import { RefineForm } from "./components/RefineForm";
import { TripForm } from "./components/TripForm";
import { useTripPlanner } from "./hooks/useTripPlanner";

/** Minimal, unstyled UI wired to the planner logic. */
export default function App() {
  const planner = useTripPlanner();
  const busy = planner.status === "loading" || planner.status === "streaming";
  const showPartial = planner.partialDays.length > 0 && planner.status !== "success";

  return (
    <main>
      <h1>AI Trip Planner</h1>
      <TripForm disabled={busy || planner.isRefining} onSubmit={(request) => void planner.generate(request)} />

      <div aria-live="polite">
        {planner.status === "loading" && <p role="status">Asking the AI…</p>}
        {planner.status === "streaming" && (
          <p role="status">
            Planning… {planner.partialDays.length} {planner.partialDays.length === 1 ? "day" : "days"} ready
          </p>
        )}
        {planner.isRefining && <p role="status">Updating your plan…</p>}
      </div>

      {planner.status === "error" && planner.error && (
        <div role="alert">
          <p>{planner.error.message}</p>
          {planner.error.fields?.map((f) => (
            <p key={f.path}>
              {f.path}: {f.message}
            </p>
          ))}
          {planner.error.code !== "invalid_request" && (
            <button type="button" onClick={planner.retry}>
              Try again
            </button>
          )}
        </div>
      )}

      {planner.status === "idle" && <p>Describe a trip above to get a day-by-day plan.</p>}
      {showPartial ? (
        <section aria-label="Itinerary preview">
          <DayList days={planner.partialDays} />
        </section>
      ) : (
        planner.itinerary && (
          <>
            <RefineForm busy={busy || planner.isRefining} error={planner.refineError} onSubmit={planner.refine} />
            <ItineraryView
              key={planner.version}
              itinerary={planner.itinerary}
              editing={{ disabled: busy || planner.isRefining, onRemove: planner.removeStop, onMove: planner.moveStop }}
            />
          </>
        )
      )}
    </main>
  );
}
