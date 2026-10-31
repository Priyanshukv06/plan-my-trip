import type { ReactNode } from "react";
import type { Day, Itinerary } from "../api/client";
import { weatherLabel, type TripWeather } from "../api/weather";

export interface StopEditing {
  disabled: boolean;
  onRemove: (dayId: string, stopId: string) => void;
  onMove: (dayId: string, stopId: string, direction: -1 | 1) => void;
}

/** Plain rendering of an itinerary, with optional stop editing controls. */
export function ItineraryView({
  itinerary,
  editing,
  selection,
  map,
  weather,
}: {
  itinerary: Itinerary;
  editing?: StopEditing;
  selection?: StopSelection;
  weather?: TripWeather | null;
  /** Rendered between the overview and the day list (the trip map). */
  map?: ReactNode;
}) {
  const { budget } = itinerary;
  return (
    <article aria-label="Itinerary">
      <h2>{itinerary.title || "Your trip"}</h2>
      <p>
        {itinerary.destination}
        {itinerary.best_time && ` · Best time: ${itinerary.best_time}`}
      </p>
      {itinerary.summary && <p>{itinerary.summary}</p>}

      {map}
      <DayList days={itinerary.days} editing={editing} selection={selection} weather={weather} />

      {budget && (
        <section aria-label="Budget">
          <h3>Estimated budget per person</h3>
          <ul>
            {budget.items.map((item) => (
              <li key={item.label}>
                {item.label}: {formatMoney(item.amount, budget.currency)}
              </li>
            ))}
          </ul>
          <p>Total: {formatMoney(budget.total, budget.currency)}</p>
        </section>
      )}
      <ListSection title="Packing list" items={itinerary.packing_list} />
      <ListSection title="Tips" items={itinerary.tips} />
    </article>
  );
}

export interface StopSelection {
  selectedStopId: string | null;
  onSelect: (stopId: string) => void;
}

export function DayList({
  days,
  editing,
  selection,
  weather,
}: {
  days: Day[];
  editing?: StopEditing;
  selection?: StopSelection;
  weather?: TripWeather | null;
}) {
  const weatherByDay = new Map(weather?.days.map((w) => [w.day_id, w]) ?? []);
  return (
    <>
      {days.map((day) => (
        <section key={day.id} aria-labelledby={`${day.id}-heading`}>
          <h3 id={`${day.id}-heading`}>
            Day {day.day_number}
            {day.title && `: ${day.title}`}
          </h3>
          {weatherByDay.has(day.id) && (
            <p data-testid={`weather-${day.id}`}>
              {weatherByDay.get(day.id)!.date} · {weatherLabel(weatherByDay.get(day.id)!)}
              {weatherByDay.get(day.id)!.wet && weatherByDay.get(day.id)!.outdoor_stops.length > 0 && (
                <strong> · Outdoor plans at risk</strong>
              )}
            </p>
          )}
          {day.summary && <p>{day.summary}</p>}
          {day.stops.length === 0 && <p>No stops left on this day.</p>}
          <ol>
            {day.stops.map((stop, index) => (
              <li
                key={stop.id}
                id={`stop-${stop.id}`}
                aria-current={selection?.selectedStopId === stop.id ? "true" : undefined}
                style={selection?.selectedStopId === stop.id ? { outline: "2px solid currentColor" } : undefined}
              >
                <strong>
                  {stop.time && `${stop.time} · `}
                  {stop.title}
                </strong>{" "}
                <small>[{stop.category}]</small>
                {selection && stop.lat != null && stop.lng != null && (
                  <button type="button" aria-label={`Show ${stop.title} on map`} onClick={() => selection.onSelect(stop.id)}>
                    Show on map
                  </button>
                )}
                {stop.location && <div>{stop.location}</div>}
                {stop.description && <div>{stop.description}</div>}
                {stop.price && <div>Price: {stop.price}</div>}
                {stop.tip && <div>Tip: {stop.tip}</div>}
                {editing && (
                  <div>
                    <button
                      type="button"
                      aria-label={`Move ${stop.title} up`}
                      disabled={editing.disabled || index === 0}
                      onClick={() => editing.onMove(day.id, stop.id, -1)}
                    >
                      Up
                    </button>
                    <button
                      type="button"
                      aria-label={`Move ${stop.title} down`}
                      disabled={editing.disabled || index === day.stops.length - 1}
                      onClick={() => editing.onMove(day.id, stop.id, 1)}
                    >
                      Down
                    </button>
                    <button
                      type="button"
                      aria-label={`Remove ${stop.title}`}
                      disabled={editing.disabled}
                      onClick={() => editing.onRemove(day.id, stop.id)}
                    >
                      Remove
                    </button>
                  </div>
                )}
              </li>
            ))}
          </ol>
        </section>
      ))}
    </>
  );
}

function ListSection({ title, items }: { title: string; items?: string[] }) {
  if (!items?.length) return null;
  return (
    <section aria-label={title}>
      <h3>{title}</h3>
      <ul>
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </section>
  );
}

export function formatMoney(amount: number, currency: string): string {
  try {
    return new Intl.NumberFormat(undefined, { style: "currency", currency, maximumFractionDigits: 0 }).format(amount);
  } catch {
    return `${Math.round(amount)} ${currency}`;
  }
}
