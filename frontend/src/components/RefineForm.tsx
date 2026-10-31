import { useState, type FormEvent } from "react";
import type { ApiError } from "../api/client";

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
  onSubmit: (instruction: string) => void;
}

export function RefineForm({ busy, error, onSubmit }: Props) {
  const [instruction, setInstruction] = useState("");
  const [blank, setBlank] = useState(false);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!instruction.trim()) {
      setBlank(true);
      return;
    }
    setBlank(false);
    onSubmit(instruction.trim());
  }

  return (
    <form onSubmit={submit} aria-label="Change this plan">
      <label>
        Change something
        <textarea
          value={instruction}
          maxLength={MAX_INSTRUCTION_LENGTH}
          rows={2}
          disabled={busy}
          onChange={(e) => {
            setInstruction(e.target.value);
            setBlank(false);
          }}
          placeholder="e.g. Make day 2 more relaxed"
        />
      </label>
      <div>
        {SUGGESTIONS.map((text) => (
          <button key={text} type="button" disabled={busy} onClick={() => setInstruction(text)}>
            {text}
          </button>
        ))}
      </div>
      <button type="submit" disabled={busy}>
        {busy ? "Updating…" : "Update plan"}
      </button>
      {blank && <p role="alert">Write what you'd like to change.</p>}
      {error && <p role="alert">Couldn't update the plan: {error.message}</p>}
    </form>
  );
}
