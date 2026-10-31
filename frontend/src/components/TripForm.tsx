import { useState, type FormEvent } from "react";
import type { TripPreferences, TripRequest } from "../api/client";

type Prefs = Required<Pick<TripPreferences, "interests">> & Omit<TripPreferences, "interests">;

const TRAVELERS = ["solo", "couple", "family", "friends"] as const;
const BUDGETS = ["budget", "moderate", "luxury"] as const;
const PACES = ["relaxed", "balanced", "packed"] as const;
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
export const MAX_DESCRIPTION_LENGTH = 2000;

interface Props {
  disabled: boolean;
  onSubmit: (request: TripRequest) => void;
}

/** Plain, unstyled form. Styling comes in the UI-design phase; behaviour stays here. */
export function TripForm({ disabled, onSubmit }: Props) {
  const [description, setDescription] = useState("");
  const [prefs, setPrefs] = useState<Prefs>({ interests: [] });
  const [error, setError] = useState<string | null>(null);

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

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (!description.trim()) {
      setError("Describe your trip first.");
      return;
    }
    setError(null);
    // Unset ("any") fields are left out entirely, so the server treats them as "AI decides".
    const preferences: TripPreferences = { interests: prefs.interests };
    if (prefs.days) preferences.days = prefs.days;
    if (prefs.travelers) preferences.travelers = prefs.travelers;
    if (prefs.budget) preferences.budget = prefs.budget;
    if (prefs.pace) preferences.pace = prefs.pace;
    if (prefs.start_date) preferences.start_date = prefs.start_date;
    onSubmit({ description: description.trim(), preferences });
  }

  return (
    <form onSubmit={handleSubmit} aria-label="Plan a trip">
      <label>
        Describe your trip
        <textarea
          value={description}
          maxLength={MAX_DESCRIPTION_LENGTH}
          rows={4}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? "description-error" : undefined}
          onChange={(e) => {
            setDescription(e.target.value);
            if (error) setError(null);
          }}
          placeholder="e.g. Food and temples in Kyoto, we love quiet gardens"
        />
      </label>
      {error && (
        <p id="description-error" role="alert">
          {error}
        </p>
      )}

      <fieldset disabled={disabled}>
        <legend>Preferences (optional)</legend>
        <label>
          Days
          <input
            type="number"
            min={1}
            max={14}
            value={prefs.days ?? ""}
            onChange={(e) => update("days", e.target.value ? Number(e.target.value) : null)}
          />
        </label>
        <label>
          Start date
          <input
            type="date"
            value={prefs.start_date ?? ""}
            onChange={(e) => update("start_date", e.target.value || null)}
          />
        </label>
        <Select label="Travelers" options={TRAVELERS} value={prefs.travelers} onChange={(v) => update("travelers", v)} />
        <Select label="Budget" options={BUDGETS} value={prefs.budget} onChange={(v) => update("budget", v)} />
        <Select label="Pace" options={PACES} value={prefs.pace} onChange={(v) => update("pace", v)} />
        <fieldset>
          <legend>Interests</legend>
          {INTERESTS.map((interest) => (
            <label key={interest}>
              <input
                type="checkbox"
                checked={prefs.interests.includes(interest)}
                onChange={() => toggleInterest(interest)}
              />
              {interest}
            </label>
          ))}
        </fieldset>
      </fieldset>

      <button type="submit" disabled={disabled}>
        {disabled ? "Planning…" : "Plan my trip"}
      </button>
    </form>
  );
}

function Select<T extends string>(props: {
  label: string;
  options: readonly T[];
  value: T | null | undefined;
  onChange: (value: T | null) => void;
}) {
  return (
    <label>
      {props.label}
      <select value={props.value ?? ""} onChange={(e) => props.onChange((e.target.value as T) || null)}>
        <option value="">Any</option>
        {props.options.map((option) => (
          <option key={option} value={option}>
            {option}
          </option>
        ))}
      </select>
    </label>
  );
}
