import { useState, type FormEvent } from "react";
import { PencilLine, X } from "lucide-react";
import type { Day } from "../api/client";

/** "Change only this day": a single-day refinement; every other day stays exactly as it is. */
export function DayRefine({
  day,
  busy,
  onSubmit,
}: {
  day: Day;
  busy: boolean;
  onSubmit: (instruction: string, dayId: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [instruction, setInstruction] = useState("");
  const inputId = `day-refine-${day.id}`;

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!instruction.trim()) return;
    onSubmit(instruction.trim(), day.id);
    setOpen(false);
    setInstruction("");
  }

  if (!open) {
    return (
      <button type="button" disabled={busy} onClick={() => setOpen(true)} className="btn-ghost -ml-2 mt-1 min-h-9 text-sm">
        <PencilLine aria-hidden className="size-4" />
        Change this day
      </button>
    );
  }

  return (
    <form onSubmit={submit} aria-label={`Change day ${day.day_number}`} className="mt-3 flex flex-col gap-2 sm:flex-row">
      <label htmlFor={inputId} className="sr-only">
        What should change on day {day.day_number}?
      </label>
      <input
        id={inputId}
        autoFocus
        value={instruction}
        maxLength={1000}
        disabled={busy}
        onChange={(e) => setInstruction(e.target.value)}
        placeholder={`What should change on day ${day.day_number}?`}
        className="field"
      />
      <div className="flex gap-2">
        <button type="submit" disabled={busy || !instruction.trim()} className="btn-primary">
          Update day
        </button>
        <button type="button" onClick={() => setOpen(false)} className="btn-ghost" aria-label="Cancel">
          <X aria-hidden className="size-4" />
        </button>
      </div>
    </form>
  );
}
