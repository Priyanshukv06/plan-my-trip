import { useState, type ReactNode } from "react";
import { motion } from "motion/react";
import { Backpack, Check, Lightbulb, Wallet } from "lucide-react";
import type { Itinerary } from "../api/client";
import { tint } from "../lib/palette";
import { formatMoney } from "./ItineraryView";
import { CountUp, Reveal } from "./Motion";

const SLICE_COLORS = ["#ff5a36", "#3d7bff", "#00a396", "#ffb020", "#8a5cff", "#e83e8c", "#1f9d55"];
const TIP_COLORS = ["#ff5a36", "#3d7bff", "#00a396", "#8a5cff", "#e08a00", "#e83e8c"];

/** Budget breakdown, packing checklist and local tips: the "back of the guidebook". */
export function TripNotes({ itinerary }: { itinerary: Itinerary }) {
  const { budget, packing_list: packing = [], tips = [] } = itinerary;
  if (!budget && packing.length === 0 && tips.length === 0) return null;
  return (
    <section aria-label="Trip notes" className="grid gap-6 md:grid-cols-2">
      {budget && (
        <Reveal className="card p-6 md:col-span-2">
          <NoteHeading icon={<Wallet className="size-4" />} color="#ff5a36">
            Estimated budget per person
          </NoteHeading>
          <BudgetChart budget={budget} />
        </Reveal>
      )}
      {packing.length > 0 && (
        <Reveal className="card p-6">
          <Packing items={packing} />
        </Reveal>
      )}
      {tips.length > 0 && (
        <Reveal className="card p-6" delay={0.08}>
          <NoteHeading icon={<Lightbulb className="size-4" />} color="#e08a00">
            Tips
          </NoteHeading>
          <ul className="mt-4 space-y-2.5">
            {tips.map((tip, i) => (
              <li
                key={tip}
                className="rounded-xl border-l-4 px-3.5 py-2.5 text-ink-soft"
                style={{ borderColor: TIP_COLORS[i % TIP_COLORS.length], background: tint(TIP_COLORS[i % TIP_COLORS.length]!, 8) }}
              >
                {tip}
              </li>
            ))}
          </ul>
        </Reveal>
      )}
    </section>
  );
}

function NoteHeading({ icon, color, children, extra }: { icon: ReactNode; color: string; children: ReactNode; extra?: ReactNode }) {
  return (
    <h3 className="flex items-center gap-2.5 font-display text-xl font-bold tracking-tight">
      <span aria-hidden className="grid size-8 place-items-center rounded-lg text-white" style={{ background: color }}>
        {icon}
      </span>
      {children}
      {extra}
    </h3>
  );
}

/** A donut of the budget split that draws itself, next to the itemised list. */
function BudgetChart({ budget }: { budget: NonNullable<Itinerary["budget"]> }) {
  const total = budget.total || 1;
  const radius = 52;
  const circumference = 2 * Math.PI * radius;
  let offset = 0;
  const slices = budget.items.map((item, i) => {
    const length = (item.amount / total) * circumference;
    const slice = { ...item, color: SLICE_COLORS[i % SLICE_COLORS.length]!, length, offset };
    offset += length;
    return slice;
  });

  return (
    <div className="mt-5 grid items-center gap-8 sm:grid-cols-[auto_minmax(0,1fr)]">
      <div className="relative mx-auto size-44">
        <svg aria-hidden viewBox="0 0 128 128" className="size-full -rotate-90">
          <circle cx="64" cy="64" r={radius} fill="none" stroke="var(--color-rule)" strokeWidth="16" />
          {slices.map((slice, i) => (
            <motion.circle
              key={slice.label}
              cx="64"
              cy="64"
              r={radius}
              fill="none"
              stroke={slice.color}
              strokeWidth="16"
              strokeDashoffset={-slice.offset}
              initial={{ strokeDasharray: `0 ${circumference}` }}
              whileInView={{ strokeDasharray: `${Math.max(slice.length - 1.5, 0)} ${circumference}` }}
              viewport={{ once: true }}
              transition={{ duration: 0.7, delay: 0.15 + i * 0.12, ease: "easeOut" }}
            />
          ))}
        </svg>
        <div className="absolute inset-0 grid place-content-center text-center">
          <span className="text-xs font-semibold tracking-widest text-ink-muted uppercase">Total</span>
          <span className="font-display text-2xl font-extrabold tracking-tight">
            <CountUp value={budget.total} format={(n) => formatMoney(n, budget.currency)} />
          </span>
        </div>
      </div>
      <ul className="grid gap-x-8 gap-y-2.5 text-sm sm:grid-cols-2">
        {slices.map((slice) => (
          <li key={slice.label} className="flex items-center justify-between gap-3 rounded-xl bg-wash px-3 py-2">
            <span className="flex min-w-0 items-center gap-2.5 text-ink-soft">
              <span aria-hidden className="size-3 shrink-0 rounded-full" style={{ background: slice.color }} />
              <span className="truncate">{slice.label}</span>
            </span>
            <span className="font-mono font-medium">{formatMoney(slice.amount, budget.currency)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Packing({ items }: { items: string[] }) {
  const [packed, setPacked] = useState<Set<string>>(new Set());
  const done = packed.size === items.length;
  return (
    <div>
      <NoteHeading
        icon={<Backpack className="size-4" />}
        color="#00a396"
        extra={
          <span className="ml-auto font-mono text-sm font-normal text-ink-muted">
            {packed.size}/{items.length}
          </span>
        }
      >
        Packing list
      </NoteHeading>
      <div aria-hidden className="mt-3 h-1.5 overflow-hidden rounded-full bg-rule">
        <motion.div
          className="h-full rounded-full"
          style={{ background: "var(--lagoon)" }}
          animate={{ width: `${(packed.size / items.length) * 100}%` }}
          transition={{ type: "spring", stiffness: 120, damping: 20 }}
        />
      </div>
      {done && <p className="mt-2 text-sm font-semibold text-ok">All packed. Have a great trip!</p>}
      <ul className="mt-3 space-y-1">
        {items.map((item) => {
          const checked = packed.has(item);
          return (
            <li key={item}>
              <label className="flex min-h-10 cursor-pointer items-center gap-3 rounded-lg px-1 text-ink-soft transition-colors hover:bg-wash">
                <input
                  type="checkbox"
                  className="peer sr-only"
                  checked={checked}
                  onChange={() =>
                    setPacked((current) => {
                      const next = new Set(current);
                      if (next.has(item)) next.delete(item);
                      else next.add(item);
                      return next;
                    })
                  }
                />
                <span
                  aria-hidden
                  className={`grid size-5 shrink-0 place-items-center rounded-md border-2 transition-all duration-200 peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-accent ${checked ? "scale-110 border-transparent bg-sea text-white" : "border-rule-strong"
                    }`}
                >
                  {checked && <Check className="size-3.5" strokeWidth={3} />}
                </span>
                <span className={`transition-opacity ${checked ? "line-through opacity-55" : ""}`}>{item}</span>
              </label>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
