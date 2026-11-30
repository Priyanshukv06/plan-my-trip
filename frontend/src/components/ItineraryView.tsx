import { useState, type ReactNode } from "react";
import {
  DndContext,
  KeyboardSensor,
  PointerSensor,
  closestCenter,
  useSensor,
  useSensors,
  type DragEndEvent,
} from "@dnd-kit/core";
import { SortableContext, sortableKeyboardCoordinates, useSortable, verticalListSortingStrategy } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { ArrowDown, ArrowUp, GripVertical, Lightbulb, LocateFixed, Trash2 } from "lucide-react";
import type { Day, Itinerary, Stop } from "../api/client";
import type { LocateStatus } from "../api/locate";
import type { TripWeather } from "../api/weather";
import { CATEGORIES } from "../lib/categories";
import { dayColor } from "../lib/mapPoints";
import { WeatherChip } from "./WeatherChip";

export interface StopEditing {
  disabled: boolean;
  onRemove: (dayId: string, stopId: string) => void;
  onMove: (dayId: string, stopId: string, direction: -1 | 1) => void;
  onReorder?: (dayId: string, from: number, to: number) => void;
}

export interface StopSelection {
  selectedStopId: string | null;
  onSelect: (stopId: string) => void;
}

interface ListProps {
  days: Day[];
  editing?: StopEditing;
  selection?: StopSelection;
  weather?: TripWeather | null;
  locationStatus?: Record<string, LocateStatus>;
  /** Extra controls rendered under each day's header (e.g. "change this day"). */
  dayTools?: (day: Day) => ReactNode;
}

/** The full itinerary: overview, then days, then trip notes. */
export function ItineraryView({
  itinerary,
  map,
  actions,
  notes,
  activeDayId = null,
  ...list
}: Omit<ListProps, "days"> & {
  itinerary: Itinerary;
  /** Rendered between the overview and the days (the map on small screens). */
  map?: ReactNode;
  /** Buttons next to the title (save, share). */
  actions?: ReactNode;
  /** Rendered after the days (budget, packing, tips). */
  notes?: ReactNode;
  /** The day being read; highlighted in the day navigation. */
  activeDayId?: string | null;
}) {
  const stopCount = itinerary.days.reduce((n, d) => n + d.stops.length, 0);
  return (
    <article aria-label="Itinerary" className="space-y-10">
      <header className="space-y-4">
        <p className="font-mono text-xs tracking-widest text-ink-muted uppercase">
          {[itinerary.destination, `${itinerary.days.length} ${itinerary.days.length === 1 ? "day" : "days"}`]
            .filter(Boolean)
            .join(" · ")}
        </p>
        <h2 className="font-display text-4xl leading-tight font-medium text-balance sm:text-5xl">
          {itinerary.title || "Your trip"}
        </h2>
        {itinerary.summary && <p className="max-w-prose text-lg text-ink-soft">{itinerary.summary}</p>}
        <dl className="flex flex-wrap gap-x-8 gap-y-3 border-y border-rule py-3 text-sm">
          <Fact label="Stops" value={String(stopCount)} />
          {itinerary.budget && (
            <Fact label="Est. budget" value={`${formatMoney(itinerary.budget.total, itinerary.budget.currency)} / person`} />
          )}
          {itinerary.best_time && <Fact label="Best time" value={itinerary.best_time} />}
        </dl>
        {actions}
      </header>

      {map}

      {itinerary.days.length > 1 && (
        <nav
          aria-label="Jump to day"
          className="sticky top-14 z-20 -mx-1 flex gap-1 overflow-x-auto border-b border-rule bg-wash/90 px-1 py-2 backdrop-blur"
        >
          {itinerary.days.map((day) => (
            <a
              key={day.id}
              href={`#${day.id}-heading`}
              aria-current={activeDayId === day.id ? "location" : undefined}
              className="flex shrink-0 items-center gap-2 rounded-md px-2.5 py-1.5 text-sm text-ink-soft transition-colors hover:bg-paper hover:text-ink aria-[current]:bg-paper aria-[current]:text-ink aria-[current]:shadow-sm"
            >
              <span aria-hidden className="size-2 rounded-full" style={{ background: dayColor(day.day_number) }} />
              Day {day.day_number}
            </a>
          ))}
        </nav>
      )}

      <DayList {...list} days={itinerary.days} />
      {notes}
    </article>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="label">{label}</dt>
      <dd className="mt-0.5 font-medium">{value}</dd>
    </div>
  );
}

export function DayList({ days, editing, selection, weather, locationStatus, dayTools }: ListProps) {
  const weatherByDay = new Map(weather?.days.map((w) => [w.day_id, w]) ?? []);
  return (
    <div className="space-y-12">
      {days.map((day) => (
        <section key={day.id} data-day-id={day.id} aria-labelledby={`${day.id}-heading`} className="animate-rise scroll-mt-32">
          <header className="mb-5 border-b border-rule pb-3">
            <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
              <span
                className="font-mono text-xs font-medium tracking-widest uppercase"
                style={{ color: dayColor(day.day_number) }}
              >
                Day {day.day_number}
              </span>
              {weatherByDay.has(day.id) && <WeatherChip weather={weatherByDay.get(day.id)!} />}
            </div>
            <h3 id={`${day.id}-heading`} className="mt-1 font-display text-2xl font-medium">
              <span className="sr-only">Day {day.day_number}: </span>
              {day.title || `Day ${day.day_number}`}
            </h3>
            {day.summary && <p className="mt-1 text-ink-soft">{day.summary}</p>}
            {dayTools?.(day)}
          </header>
          {day.stops.length === 0 ? (
            <p className="text-sm text-ink-muted">No stops left on this day.</p>
          ) : (
            <StopList day={day} editing={editing} selection={selection} locationStatus={locationStatus} />
          )}
        </section>
      ))}
    </div>
  );
}

function StopList({
  day,
  editing,
  selection,
  locationStatus,
}: {
  day: Day;
  editing?: StopEditing;
  selection?: StopSelection;
  locationStatus?: Record<string, LocateStatus>;
}) {
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 6 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  );
  const ids = day.stops.map((s) => s.id);

  function onDragEnd(event: DragEndEvent) {
    const from = ids.indexOf(String(event.active.id));
    const to = event.over ? ids.indexOf(String(event.over.id)) : -1;
    if (from !== -1 && to !== -1 && from !== to) editing?.onReorder?.(day.id, from, to);
  }

  const list = (
    <ol className="relative">
      {day.stops.map((stop, index) => (
        <StopRow
          key={stop.id}
          stop={stop}
          day={day}
          index={index}
          isLast={index === day.stops.length - 1}
          editing={editing}
          selection={selection}
          status={locationStatus?.[stop.id]}
        />
      ))}
    </ol>
  );
  if (!editing?.onReorder) return list;
  return (
    <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={onDragEnd}>
      <SortableContext items={ids} strategy={verticalListSortingStrategy} disabled={editing.disabled}>
        {list}
      </SortableContext>
    </DndContext>
  );
}

function StopRow({
  stop,
  day,
  index,
  isLast,
  editing,
  selection,
  status,
}: {
  stop: Stop;
  day: Day;
  index: number;
  isLast: boolean;
  editing?: StopEditing;
  selection?: StopSelection;
  status?: LocateStatus;
}) {
  const sortable = useSortable({ id: stop.id, disabled: !editing?.onReorder || editing.disabled });
  const [showTip, setShowTip] = useState(false);
  const selected = selection?.selectedStopId === stop.id;
  const color = dayColor(day.day_number);
  const category = CATEGORIES[stop.category] ?? CATEGORIES.other;
  const Icon = category.icon;
  const located = stop.lat != null && stop.lng != null;
  const notOnMap = status === "unresolved" || status === "skipped";

  return (
    <li
      ref={sortable.setNodeRef}
      id={`stop-${stop.id}`}
      aria-current={selected ? "true" : undefined}
      style={{
        transform: CSS.Transform.toString(sortable.transform),
        transition: sortable.transition,
        animationDelay: `${120 + index * 70}ms`,
      }}
      className={`group animate-rise relative grid grid-cols-[3.75rem_1.75rem_minmax(0,1fr)] gap-x-3 rounded-md py-3 pr-2 sm:grid-cols-[4.5rem_1.75rem_minmax(0,1fr)] ${selected ? "bg-paper ring-1 ring-ink" : ""
        } ${sortable.isDragging ? "z-10 bg-paper shadow-lg" : ""}`}
    >
      <p className="pt-0.5 text-right font-mono text-xs text-ink-muted sm:text-sm">{stop.time}</p>

      <div className="relative flex justify-center">
        {!isLast && <span aria-hidden className="absolute top-7 -bottom-3 w-px" style={{ background: color, opacity: 0.35 }} />}
        <span
          aria-hidden
          className="relative flex size-7 items-center justify-center rounded-full font-mono text-xs font-medium text-white"
          style={{ background: color }}
        >
          {index + 1}
        </span>
      </div>

      <div className="min-w-0">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="font-semibold leading-snug">
              <span className="sr-only">{stop.time} · </span>
              {stop.title}
            </p>
            <p className="mt-0.5 flex flex-wrap items-center gap-x-2 text-sm text-ink-muted">
              <span className="inline-flex items-center gap-1">
                <Icon aria-hidden className="size-3.5" />
                {category.label}
              </span>
              {stop.location && <span className="truncate">{stop.location}</span>}
            </p>
          </div>
          {stop.price && <p className="shrink-0 font-mono text-sm text-ink-soft">{stop.price}</p>}
        </div>

        {stop.description && <p className="mt-2 text-[0.95rem] leading-relaxed text-ink-soft">{stop.description}</p>}

        {stop.tip && (
          <div className="mt-2">
            <button
              type="button"
              onClick={() => setShowTip((v) => !v)}
              aria-expanded={showTip}
              className="inline-flex items-center gap-1.5 text-sm text-ink-muted hover:text-ink"
            >
              <Lightbulb aria-hidden className="size-3.5" />
              Local tip
            </button>
            {showTip && <p className="mt-1 border-l-2 border-accent pl-3 text-sm text-ink-soft">{stop.tip}</p>}
          </div>
        )}

        <div className="mt-2 flex flex-wrap items-center gap-1 text-sm">
          {selection && located && (
            <button
              type="button"
              className="btn-ghost min-h-9"
              aria-label={`Show ${stop.title} on map`}
              onClick={() => selection.onSelect(stop.id)}
            >
              <LocateFixed aria-hidden className="size-4" />
              <span className="hidden sm:inline">Map</span>
            </button>
          )}
          {notOnMap && <span className="px-2 text-xs text-ink-muted">Not on map</span>}
          {editing && (
            <span className="ml-auto flex items-center opacity-100 transition-opacity sm:opacity-0 sm:group-focus-within:opacity-100 sm:group-hover:opacity-100">
              {editing.onReorder && (
                <button
                  type="button"
                  className="btn-ghost min-h-9 cursor-grab touch-none"
                  aria-label={`Drag ${stop.title} to reorder`}
                  disabled={editing.disabled}
                  {...sortable.attributes}
                  {...sortable.listeners}
                >
                  <GripVertical aria-hidden className="size-4" />
                </button>
              )}
              <IconButton
                label={`Move ${stop.title} up`}
                disabled={editing.disabled || index === 0}
                onClick={() => editing.onMove(day.id, stop.id, -1)}
              >
                <ArrowUp aria-hidden className="size-4" />
              </IconButton>
              <IconButton
                label={`Move ${stop.title} down`}
                disabled={editing.disabled || isLast}
                onClick={() => editing.onMove(day.id, stop.id, 1)}
              >
                <ArrowDown aria-hidden className="size-4" />
              </IconButton>
              <IconButton label={`Remove ${stop.title}`} disabled={editing.disabled} onClick={() => editing.onRemove(day.id, stop.id)}>
                <Trash2 aria-hidden className="size-4" />
              </IconButton>
            </span>
          )}
        </div>
      </div>
    </li>
  );
}

function IconButton({
  label,
  disabled,
  onClick,
  children,
}: {
  label: string;
  disabled?: boolean;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button type="button" className="btn-ghost min-h-9" aria-label={label} title={label} disabled={disabled} onClick={onClick}>
      {children}
    </button>
  );
}

export function formatMoney(amount: number, currency: string): string {
  try {
    return new Intl.NumberFormat(undefined, { style: "currency", currency, maximumFractionDigits: 0 }).format(amount);
  } catch {
    return `${Math.round(amount)} ${currency}`;
  }
}
