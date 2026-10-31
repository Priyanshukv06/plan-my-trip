import type { Day, Itinerary } from "../api/client";

/** Plain read-only rendering of an itinerary. */
export function ItineraryView({ itinerary }: { itinerary: Itinerary }) {
  const { budget } = itinerary;
  return (
    <article aria-label="Itinerary">
      <h2>{itinerary.title || "Your trip"}</h2>
      <p>
        {itinerary.destination}
        {itinerary.best_time && ` · Best time: ${itinerary.best_time}`}
      </p>
      {itinerary.summary && <p>{itinerary.summary}</p>}

      <DayList days={itinerary.days} />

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

export function DayList({ days }: { days: Day[] }) {
  return (
    <>
      {days.map((day) => (
        <section key={day.id} aria-labelledby={`${day.id}-heading`}>
          <h3 id={`${day.id}-heading`}>
            Day {day.day_number}
            {day.title && `: ${day.title}`}
          </h3>
          {day.summary && <p>{day.summary}</p>}
          <ol>
            {day.stops.map((stop) => (
              <li key={stop.id}>
                <strong>
                  {stop.time && `${stop.time} · `}
                  {stop.title}
                </strong>{" "}
                <small>[{stop.category}]</small>
                {stop.location && <div>{stop.location}</div>}
                {stop.description && <div>{stop.description}</div>}
                {stop.price && <div>Price: {stop.price}</div>}
                {stop.tip && <div>Tip: {stop.tip}</div>}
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
