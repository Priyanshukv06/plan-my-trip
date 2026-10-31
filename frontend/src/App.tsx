import { ItineraryView } from "./components/ItineraryView";
import { TripForm } from "./components/TripForm";
import { useTripPlanner } from "./hooks/useTripPlanner";

/** Minimal, unstyled UI wired to the planner logic. */
export default function App() {
  const planner = useTripPlanner();
  const busy = planner.status === "loading";

  return (
    <main>
      <h1>AI Trip Planner</h1>
      <TripForm disabled={busy} onSubmit={(request) => void planner.generate(request)} />

      <div aria-live="polite">
        {busy && <p role="status">Planning your trip… this can take up to a minute.</p>}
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
      {planner.itinerary && <ItineraryView key={planner.version} itinerary={planner.itinerary} />}
    </main>
  );
}
