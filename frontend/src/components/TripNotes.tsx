import { useState } from "react";
import type { Itinerary } from "../api/client";
import { formatMoney } from "./ItineraryView";

/** Budget breakdown, packing checklist and local tips: the "back of the guidebook". */
export function TripNotes({ itinerary }: { itinerary: Itinerary }) {
  const { budget, packing_list: packing = [], tips = [] } = itinerary;
  if (!budget && packing.length === 0 && tips.length === 0) return null;
  return (
    <section aria-label="Trip notes" className="grid gap-10 border-t border-rule pt-8 md:grid-cols-2">
      {budget && (
        <div className="md:col-span-2">
          <h3 className="font-display text-xl font-medium">Estimated budget per person</h3>
          <BudgetBar budget={budget} />
        </div>
      )}
      {packing.length > 0 && <Packing items={packing} />}
      {tips.length > 0 && (
        <div>
          <h3 className="font-display text-xl font-medium">Tips</h3>
          <ul className="mt-3 space-y-2 text-ink-soft">
            {tips.map((tip) => (
              <li key={tip} className="border-l-2 border-rule-strong pl-3">
                {tip}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

const SHADES = ["bg-ink", "bg-ink-soft", "bg-ink-muted", "bg-rule-strong", "bg-accent", "bg-warn"];

function BudgetBar({ budget }: { budget: NonNullable<Itinerary["budget"]> }) {
  const total = budget.total || 1;
  return (
    <div className="mt-3">
      <div className="flex h-3 overflow-hidden rounded-full bg-rule" aria-hidden>
        {budget.items.map((item, i) => (
          <span key={item.label} className={SHADES[i % SHADES.length]} style={{ width: `${(item.amount / total) * 100}%` }} />
        ))}
      </div>
      <ul className="mt-3 grid gap-x-8 gap-y-1.5 text-sm sm:grid-cols-2">
        {budget.items.map((item, i) => (
          <li key={item.label} className="flex items-center justify-between gap-3">
            <span className="flex items-center gap-2 text-ink-soft">
              <span aria-hidden className={`size-2.5 rounded-sm ${SHADES[i % SHADES.length]}`} />
              {item.label}
            </span>
            <span className="font-mono">{formatMoney(item.amount, budget.currency)}</span>
          </li>
        ))}
      </ul>
      <p className="mt-3 flex justify-between border-t border-rule pt-2 font-medium">
        <span>Total</span>
        <span className="font-mono">{formatMoney(budget.total, budget.currency)}</span>
      </p>
    </div>
  );
}

function Packing({ items }: { items: string[] }) {
  const [packed, setPacked] = useState<Set<string>>(new Set());
  return (
    <div>
      <h3 className="font-display text-xl font-medium">
        Packing list{" "}
        <span className="font-mono text-sm font-normal text-ink-muted">
          {packed.size}/{items.length}
        </span>
      </h3>
      <ul className="mt-3 space-y-1">
        {items.map((item) => (
          <li key={item}>
            <label className="flex min-h-9 cursor-pointer items-center gap-3 text-ink-soft">
              <input
                type="checkbox"
                className="size-4 accent-[var(--color-ink)]"
                checked={packed.has(item)}
                onChange={() =>
                  setPacked((current) => {
                    const next = new Set(current);
                    if (next.has(item)) next.delete(item);
                    else next.add(item);
                    return next;
                  })
                }
              />
              <span className={packed.has(item) ? "line-through opacity-60" : ""}>{item}</span>
            </label>
          </li>
        ))}
      </ul>
    </div>
  );
}
