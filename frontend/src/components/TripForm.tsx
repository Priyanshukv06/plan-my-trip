import { useEffect, useState, type CSSProperties, type FormEvent } from "react";
import { ArrowRight, Minus, Plus } from "lucide-react";
import type { TripPreferences, TripRequest } from "../api/client";

type Prefs = Required<Pick<TripPreferences, "interests">> & Omit<TripPreferences, "interests">;

const TRAVELERS = [
  ["solo", "Solo"],
  ["couple", "Couple"],
  ["family", "Family"],
  ["friends", "Friends"],
] as const;
const BUDGETS = [
  ["budget", "Budget"],
  ["moderate", "Mid-range"],
  ["luxury", "Luxury"],
] as const;
const PACES = [
  ["relaxed", "Relaxed"],
  ["balanced", "Balanced"],
  ["packed", "Packed"],
] as const;
const INTERESTS = [
  "food",
  "culture",
  "history",
  "nature",
  "adventure",
  "beaches",
  "nightlife",
  "shopping",
  "art",
  "photography",
] as const;
/** Each interest has its own colour when chosen. */
const INTEREST_COLORS: Record<(typeof INTERESTS)[number], string> = {
  food: "#ff5a36",
  culture: "#8a5cff",
  history: "#b5651d",
  nature: "#1f9d55",
  adventure: "#e83e8c",
  beaches: "#00a396",
  nightlife: "#6d4aff",
  shopping: "#e08a00",
  art: "#ff4d8d",
  photography: "#3d7bff",
};
const EXAMPLES = [
  "Four slow days in Lisbon: viewpoints, tiled streets and seafood",
  "Kyoto in autumn with my parents, temples and quiet gardens",
  "A food-first weekend in Mexico City on a tight budget",
];
export const MAX_DESCRIPTION_LENGTH = 2000;
const MAX_DAYS = 14;

interface Props {
  disabled: boolean;
  onSubmit: (request: TripRequest) => void;
  /** Text pushed in from outside (e.g. a place picked on the globe). A new object replaces the text. */
  seed?: { text: string } | null;
}

/** The trip request: free text plus optional structured preferences. */
export function TripForm({ disabled, onSubmit, seed }: Props) {
  const [description, setDescription] = useState("");
  const [prefs, setPrefs] = useState<Prefs>({ interests: [] });
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!seed) return;
    setDescription(seed.text);
    setError(null);
  }, [seed]);

  function update<K extends keyof Prefs>(key: K, value: Prefs[K]) {
    setPrefs((current) => ({ ...current, [key]: value }));
  }

  function toggleInterest(interest: (typeof INTERESTS)[number]) {
    setPrefs((current) => ({
      ...current,
      interests: current.interests.includes(interest)
        ? current.interests.filter((i) => i !== interest)
        : [...current.interests, interest],
    }));
  }

  function stepDays(delta: number) {
    const next = (prefs.days ?? 0) + delta;
    update("days", next < 1 ? null : Math.min(next, MAX_DAYS));
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (!description.trim()) {
      setError("Describe your trip first.");
      return;
    }
    setError(null);
    // Unset fields are left out entirely, so the server treats them as "AI decides".
    const preferences: TripPreferences = { interests: prefs.interests };
    if (prefs.days) preferences.days = prefs.days;
    if (prefs.travelers) preferences.travelers = prefs.travelers;
    if (prefs.budget) preferences.budget = prefs.budget;
    if (prefs.pace) preferences.pace = prefs.pace;
    if (prefs.start_date) preferences.start_date = prefs.start_date;
    onSubmit({ description: description.trim(), preferences });
  }

  const today = new Date().toISOString().slice(0, 10);

  return (
    <form onSubmit={handleSubmit} aria-label="Plan a trip" className="space-y-6">
      <div>
        <label htmlFor="trip-description" className="sr-only">
          Describe your trip
        </label>
        <textarea
          id="trip-description"
          value={description}
          maxLength={MAX_DESCRIPTION_LENGTH}
          rows={3}
          disabled={disabled}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? "description-error" : "description-hint"}
          onChange={(e) => {
            setDescription(e.target.value);
            if (error) setError(null);
          }}
          placeholder="Where are you going, and what do you love doing?"
          className="field min-h-28 resize-y rounded-2xl px-4 py-3 font-display text-xl leading-snug font-medium sm:text-2xl"
        />
        <div className="mt-2 flex flex-wrap items-baseline justify-between gap-2 text-sm">
          {error ? (
            <p id="description-error" role="alert" className="font-medium text-danger">
              {error}
            </p>
          ) : (
            <p id="description-hint" className="text-ink-muted">
              Plain words are fine. Mention a city, the length and what you enjoy.
            </p>
          )}
          <span className="font-mono text-xs text-ink-muted">
            {description.length}/{MAX_DESCRIPTION_LENGTH}
          </span>
        </div>
        <div className="mt-3 flex flex-wrap items-baseline gap-x-4 gap-y-1 text-sm">
          <span className="text-ink-muted">Try:</span>
          {EXAMPLES.map((example) => (
            <button
              key={example}
              type="button"
              disabled={disabled}
              onClick={() => {
                setDescription(example);
                setError(null);
              }}
              className="text-left text-ink-soft underline decoration-rule-strong decoration-2 underline-offset-4 transition-colors hover:text-accent hover:decoration-accent"
            >
              {example}
            </button>
          ))}
        </div>
      </div>

      <fieldset disabled={disabled} className="grid gap-x-8 gap-y-5 border-t border-rule pt-5 sm:grid-cols-2">
        <legend className="sr-only">Preferences (optional)</legend>

        <div className="flex flex-wrap items-end gap-6">
          <div>
            <label htmlFor="trip-days" className="label">
              Days
            </label>
            <div className="mt-1.5 flex items-center gap-1">
              <button type="button" className="btn-quiet size-11 px-0" aria-label="Fewer days" onClick={() => stepDays(-1)}>
                <Minus aria-hidden className="size-4" />
              </button>
              <input
                id="trip-days"
                type="number"
                min={1}
                max={MAX_DAYS}
                placeholder="Any"
                value={prefs.days ?? ""}
                onChange={(e) => update("days", e.target.value ? Math.min(Number(e.target.value), MAX_DAYS) : null)}
                className="field w-20 text-center font-mono"
              />
              <button type="button" className="btn-quiet size-11 px-0" aria-label="More days" onClick={() => stepDays(1)}>
                <Plus aria-hidden className="size-4" />
              </button>
            </div>
          </div>
          <div>
            <label htmlFor="trip-start" className="label">
              Start date
            </label>
            <input
              id="trip-start"
              type="date"
              min={today}
              value={prefs.start_date ?? ""}
              onChange={(e) => update("start_date", e.target.value || null)}
              className="field mt-1.5 font-mono"
            />
          </div>
        </div>

        <ChipGroup label="Travelers" name="travelers" options={TRAVELERS} value={prefs.travelers} onChange={(v) => update("travelers", v)} />
        <ChipGroup label="Budget" name="budget" options={BUDGETS} value={prefs.budget} onChange={(v) => update("budget", v)} />
        <ChipGroup label="Pace" name="pace" options={PACES} value={prefs.pace} onChange={(v) => update("pace", v)} />

        <fieldset className="sm:col-span-2">
          <legend className="label">Interests</legend>
          <div className="mt-2 flex flex-wrap gap-2">
            {INTERESTS.map((interest) => (
              <label key={interest} className="chip capitalize" style={{ "--chip": INTEREST_COLORS[interest] } as CSSProperties}>
                <input
                  type="checkbox"
                  className="sr-only"
                  checked={prefs.interests.includes(interest)}
                  onChange={() => toggleInterest(interest)}
                />
                {interest}
              </label>
            ))}
          </div>
        </fieldset>
      </fieldset>

      <div className="flex flex-wrap items-center gap-4">
        <button type="submit" disabled={disabled} className="btn-accent min-h-12 px-7 text-base">
          {disabled ? "Planning…" : "Plan my trip"}
          {!disabled && <ArrowRight aria-hidden className="size-4" />}
        </button>
        <p className="text-sm text-ink-muted">Days appear as the AI writes them, usually within 10 seconds.</p>
      </div>
    </form>
  );
}

/** Single-choice chips with an explicit "Any". Native radios, so keyboard and screen readers just work. */
function ChipGroup<T extends string>(props: {
  label: string;
  name: string;
  options: readonly (readonly [T, string])[];
  value: T | null | undefined;
  onChange: (value: T | null) => void;
}) {
  const choices: (readonly [T | "", string])[] = [["", "Any"], ...props.options];
  return (
    <fieldset>
      <legend className="label">{props.label}</legend>
      <div className="mt-2 flex flex-wrap gap-2">
        {choices.map(([value, text]) => (
          <label key={value || "any"} className="chip">
            <input
              type="radio"
              className="sr-only"
              name={props.name}
              value={value}
              checked={(props.value ?? "") === value}
              onChange={() => props.onChange((value || null) as T | null)}
            />
            {text}
          </label>
        ))}
      </div>
    </fieldset>
  );
}
