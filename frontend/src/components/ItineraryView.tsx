import { useState, type CSSProperties, type ReactNode } from "react";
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
import type { Photo } from "../api/photos";
import { usePhotos } from "../hooks/usePhotos";
import { gradientFor, tint } from "../lib/palette";
import { tripPhotoQueries } from "../lib/tripPhotos";
import { PhotoBackdrop, PhotoCredit } from "./Photo";
import { CountUp } from "./Motion";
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
  /** Photos by key (`stop-<id>`), shown at the top of a stop's card. */
  photos?: Record<string, Photo | null | undefined>;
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
  const photos = usePhotos(tripPhotoQueries(itinerary));
  const banner = photos["banner-landmark"] ?? photos["banner-city"];
  return (
    <article aria-label="Itinerary" className="space-y-10">
      <header className="space-y-4">
        {/* The trip as a poster: a gradient picked from the destination, with the key numbers. */}
        <div
          className="animate-rise relative overflow-hidden rounded-3xl p-6 text-white shadow-[var(--shadow-lift)] sm:p-8"
          style={{ background: gradientFor(itinerary.destination || itinerary.title) }}
        >
          {/* The destination's headline sight behind the title, darkened on the text side. */}
          <PhotoBackdrop
            photo={banner}
            drift
            overlay="linear-gradient(100deg, rgb(10 12 30 / 0.88) 0%, rgb(10 12 30 / 0.62) 45%, rgb(10 12 30 / 0.2) 100%)"
          />
          {!banner && (
            <>
              <span aria-hidden className="absolute -top-24 -right-20 size-72 rounded-full border-[28px] border-white/10" />
              <span aria-hidden className="absolute -bottom-28 left-1/3 size-64 rounded-full bg-white/10 blur-2xl" />
            </>
          )}
          {banner && (
            <span
              aria-hidden
              className="absolute inset-x-0 bottom-0 h-1.5"
              style={{ background: gradientFor(itinerary.destination || itinerary.title) }}
            />
          )}
          <div className="relative space-y-3">
            <p className="font-mono text-xs tracking-widest text-white/85 uppercase">
              {[itinerary.destination, `${itinerary.days.length} ${itinerary.days.length === 1 ? "day" : "days"}`]
                .filter(Boolean)
                .join(" · ")}
            </p>
            <h2 className="font-display text-4xl leading-[1.02] font-extrabold tracking-tight text-balance sm:text-5xl">
              {itinerary.title || "Your trip"}
            </h2>
            {itinerary.summary && <p className="max-w-prose text-lg leading-relaxed text-white/90">{itinerary.summary}</p>}
          </div>
          <dl className="relative mt-6 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
            <Fact label="Days" value={<CountUp value={itinerary.days.length} />} />
            <Fact label="Stops" value={<CountUp value={stopCount} />} />
            {itinerary.budget && (
              <Fact
                label="Est. budget"
                value={
                  <>
                    <CountUp value={itinerary.budget.total} format={(n) => formatMoney(n, itinerary.budget!.currency)} />
                    <span className="text-white/75"> / person</span>
                  </>
                }
              />
            )}
            {itinerary.best_time && <Fact label="Best time" value={itinerary.best_time} small />}
          </dl>
          {banner && (
            <p className="relative mt-4 truncate text-right text-[0.68rem] text-white/70">
              {banner.title} · <PhotoCredit photo={banner} />
            </p>
          )}
        </div>
        {actions}
      </header>

      {map}

      {itinerary.days.length > 1 && (
        <nav
          aria-label="Jump to day"
          className="sticky top-14 z-20 -mx-1 flex gap-1.5 overflow-x-auto bg-wash/85 px-1 py-2.5 backdrop-blur-xl"
        >
          {itinerary.days.map((day) => (
            <a
              key={day.id}
              href={`#${day.id}-heading`}
              aria-current={activeDayId === day.id ? "location" : undefined}
              style={{ "--day": dayColor(day.day_number) } as CSSProperties}
              className="flex shrink-0 items-center gap-2 rounded-full border border-rule bg-paper px-3.5 py-1.5 text-sm font-semibold text-ink-soft transition-all duration-300 hover:-translate-y-px hover:border-[var(--day)] hover:text-ink aria-[current]:border-transparent aria-[current]:bg-[var(--day)] aria-[current]:text-white aria-[current]:shadow-[0_8px_18px_-8px_var(--day)]"
            >
              <span aria-hidden className="size-2 rounded-full bg-[var(--day)] ring-2 ring-white/70" />
              Day {day.day_number}
            </a>
          ))}
        </nav>
      )}

      <DayList {...list} days={itinerary.days} photos={photos} />
      {notes}
    </article>
  );
}

function Fact({ label, value, small }: { label: string; value: ReactNode; small?: boolean }) {
  return (
    <div className="rounded-2xl bg-white/15 px-4 py-3 backdrop-blur-sm">
      <dt className="text-[0.68rem] font-semibold tracking-widest text-white/80 uppercase">{label}</dt>
      <dd className={`mt-1 font-display leading-tight font-bold ${small ? "text-base" : "text-2xl"}`}>{value}</dd>
    </div>
  );
}

export function DayList({ days, editing, selection, weather, locationStatus, dayTools, photos }: ListProps) {
  const weatherByDay = new Map(weather?.days.map((w) => [w.day_id, w]) ?? []);
  return (
    <div className="space-y-14">
      {days.map((day) => (
        <section key={day.id} data-day-id={day.id} aria-labelledby={`${day.id}-heading`} className="animate-rise scroll-mt-32">
          <header className="mb-6 flex items-start gap-4">
            <span
              aria-hidden
              className="grid size-16 shrink-0 place-content-center rounded-2xl text-center text-white shadow-[0_12px_24px_-12px_var(--day)]"
              style={{ "--day": dayColor(day.day_number), background: `linear-gradient(140deg, ${dayColor(day.day_number)}, ${tint(dayColor(day.day_number), 70)})` } as CSSProperties}
            >
              <span className="font-mono text-[0.6rem] font-medium tracking-[0.2em] uppercase opacity-85">Day</span>
              <span className="font-display text-2xl leading-none font-extrabold">{day.day_number}</span>
            </span>
            <div className="min-w-0 flex-1">
              {weatherByDay.has(day.id) && (
                <div className="mb-1">
                  <WeatherChip weather={weatherByDay.get(day.id)!} />
                </div>
              )}
              <h3 id={`${day.id}-heading`} className="font-display text-2xl leading-tight font-bold tracking-tight sm:text-3xl">
                <span className="sr-only">Day {day.day_number}: </span>
                {day.title || `Day ${day.day_number}`}
              </h3>
              {day.summary && <p className="mt-1 text-ink-soft">{day.summary}</p>}
              {dayTools?.(day)}
            </div>
          </header>
          {day.stops.length === 0 ? (
            <p className="text-sm text-ink-muted">No stops left on this day.</p>
          ) : (
            <StopList day={day} editing={editing} selection={selection} locationStatus={locationStatus} photos={photos} />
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
  photos,
}: {
  day: Day;
  editing?: StopEditing;
  selection?: StopSelection;
  locationStatus?: Record<string, LocateStatus>;
  photos?: Record<string, Photo | null | undefined>;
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
          photo={photos?.[`stop-${stop.id}`]}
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
  photo,
}: {
  photo?: Photo | null;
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
      className={`group animate-rise relative grid grid-cols-[3.5rem_2.25rem_minmax(0,1fr)] gap-x-3 py-2 sm:grid-cols-[4.5rem_2.25rem_minmax(0,1fr)] ${sortable.isDragging ? "z-10" : ""}`}
    >
      <p className="pt-4 text-right font-mono text-xs font-medium text-ink-muted sm:text-sm">{stop.time}</p>

      <div className="relative flex justify-center pt-3">
        {!isLast && (
          <span
            aria-hidden
            className="absolute top-12 -bottom-5 w-0.5 rounded-full"
            style={{ background: `linear-gradient(${color}, ${tint(color, 15)})` }}
          />
        )}
        <span
          aria-hidden
          className="relative flex size-9 items-center justify-center rounded-full font-mono text-sm font-semibold text-white ring-4 ring-wash transition-transform duration-300 group-hover:scale-110"
          style={{ background: color, boxShadow: `0 6px 14px -6px ${color}` }}
        >
          {index + 1}
        </span>
      </div>

      <div
        className={`card min-w-0 p-4 transition-all duration-300 group-hover:-translate-y-0.5 group-hover:shadow-[var(--shadow-lift)] ${sortable.isDragging ? "shadow-[var(--shadow-lift)]" : ""}`}
        style={selected ? { borderColor: color, boxShadow: `0 0 0 3px ${tint(color, 25)}, var(--shadow-lift)` } : undefined}
      >
        {photo && (
          <div className="relative -mx-4 -mt-4 mb-4 h-36 overflow-hidden rounded-t-[calc(1rem-1px)] sm:h-44">
            <PhotoBackdrop
              photo={photo}
              className="transition-transform duration-700 ease-out group-hover:scale-105"
              overlay="linear-gradient(180deg, rgb(10 12 30 / 0) 50%, rgb(10 12 30 / 0.6) 100%)"
            />
            <PhotoCredit photo={photo} className="absolute right-2.5 bottom-1.5 max-w-[75%] truncate text-[10px] text-white/85" />
          </div>
        )}
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="font-display text-lg leading-snug font-bold tracking-tight">
              <span className="sr-only">{stop.time} · </span>
              {stop.title}
            </p>
            <p className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-ink-muted">
              <span
                className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-semibold"
                style={{
                  // Mixed toward the text colour: darker on white, lighter on the dark theme.
                  color: `color-mix(in oklab, ${category.color} 72%, var(--color-ink))`,
                  background: tint(category.color, 13),
                }}
              >
                <Icon aria-hidden className="size-3.5" />
                {category.label}
              </span>
              {stop.location && <span className="truncate">{stop.location}</span>}
            </p>
          </div>
          {stop.price && (
            <p className="shrink-0 rounded-full bg-wash px-2.5 py-1 font-mono text-xs font-medium text-ink-soft">{stop.price}</p>
          )}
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
              <Lightbulb aria-hidden className="size-3.5 text-sun" />
              Local tip
            </button>
            {showTip && (
              <p className="mt-2 rounded-xl bg-warn-wash px-3 py-2 text-sm text-ink-soft" style={{ animation: "rise 300ms ease-out" }}>
                {stop.tip}
              </p>
            )}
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
