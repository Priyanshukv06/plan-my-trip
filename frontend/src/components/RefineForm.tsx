import { useState, type FormEvent } from "react";
import { Sparkles } from "lucide-react";
import type { ApiError } from "../api/client";
import type { RefineOptions } from "../api/itineraries";

export const MAX_INSTRUCTION_LENGTH = 1000;
const SUGGESTIONS = [
  "Make day 2 more relaxed",
  "Add more local food spots",
  "Add a rainy-day backup",
  "Swap a museum for something outdoors",
];

interface Props {
  busy: boolean;
  error: ApiError | null;
  onSubmit: (instruction: string, options?: RefineOptions) => void;
}

/** Change the whole plan with one sentence. */
export function RefineForm({ busy, error, onSubmit }: Props) {
  const [instruction, setInstruction] = useState("");
  const [allowDayCountChange, setAllowDayCountChange] = useState(false);
  const [blank, setBlank] = useState(false);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!instruction.trim()) {
      setBlank(true);
      return;
    }
    setBlank(false);
    onSubmit(instruction.trim(), allowDayCountChange ? { allowDayCountChange: true } : undefined);
  }

  return (
    <form onSubmit={submit} aria-label="Change this plan" className="card relative overflow-hidden p-5 sm:p-6">
      <span aria-hidden className="pointer-events-none absolute -top-20 -right-16 size-56 rounded-full opacity-20 blur-3xl" style={{ background: "var(--dusk)" }} />
      <label htmlFor="refine-instruction" className="relative flex items-center gap-2.5 font-display text-xl font-bold tracking-tight">
        <span aria-hidden className="grid size-8 place-items-center rounded-lg text-white" style={{ background: "var(--dusk)" }}>
          <Sparkles className="size-4" />
        </span>
        Change something
      </label>
      <div className="mt-3 flex flex-col gap-3 sm:flex-row">
        <input
          id="refine-instruction"
          value={instruction}
          maxLength={MAX_INSTRUCTION_LENGTH}
          disabled={busy}
          onChange={(e) => {
            setInstruction(e.target.value);
            setBlank(false);
          }}
          placeholder="e.g. Make day 2 more relaxed"
          className="field"
        />
        <button type="submit" disabled={busy} className="btn-accent shrink-0">
          <Sparkles aria-hidden className="size-4" />
          {busy ? "Updating…" : "Update plan"}
        </button>
      </div>
      <div className="mt-3 flex flex-wrap gap-2">
        {SUGGESTIONS.map((text) => (
          <button key={text} type="button" disabled={busy} onClick={() => setInstruction(text)} className="chip">
            {text}
          </button>
        ))}
      </div>
      <label className="mt-3 flex items-center gap-2 text-sm text-ink-soft">
        <input
          type="checkbox"
          className="size-4 accent-[var(--color-ink)]"
          checked={allowDayCountChange}
          disabled={busy}
          onChange={(e) => setAllowDayCountChange(e.target.checked)}
        />
        Allow changing the number of days
      </label>
      {blank && (
        <p role="alert" className="mt-2 text-sm text-danger">
          Write what you'd like to change.
        </p>
      )}
      {error && (
        <p role="alert" className="mt-2 text-sm text-danger">
          Couldn't update the plan: {error.message}
        </p>
      )}
    </form>
  );
}
