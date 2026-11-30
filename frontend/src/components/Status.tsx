import { AlertTriangle, CloudRain, RotateCcw } from "lucide-react";
import type { ApiError } from "../api/client";

/** Progress line while the AI works. Lives in an aria-live region in the parent. */
export function Progress({ text }: { text: string }) {
  return (
    <p role="status" className="flex items-center gap-3 text-sm text-ink-soft">
      <span aria-hidden className="relative flex size-2.5">
        <span className="absolute inline-flex size-full animate-ping rounded-full bg-accent opacity-60 motion-reduce:hidden" />
        <span className="relative inline-flex size-2.5 rounded-full bg-accent" />
      </span>
      {text}
    </p>
  );
}

/** Placeholder lines for the day that is still being written. */
export function DaySkeleton() {
  return (
    <div aria-hidden className="space-y-4 border-t border-rule pt-4">
      <div className="h-3 w-20 rounded bg-rule" />
      <div className="h-6 w-2/3 rounded bg-rule" />
      {[0, 1, 2].map((i) => (
        <div key={i} className="grid grid-cols-[4.5rem_1.75rem_1fr] gap-3">
          <div className="h-3 rounded bg-rule" />
          <div className="size-7 rounded-full bg-rule" />
          <div className="space-y-2">
            <div className="h-4 w-1/2 rounded bg-rule" />
            <div className="h-3 w-5/6 rounded bg-rule" />
          </div>
        </div>
      ))}
    </div>
  );
}

export function ErrorNotice({ error, onRetry }: { error: ApiError; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex flex-wrap items-start gap-3 rounded-lg border border-danger/30 bg-danger-wash p-4 text-sm">
      <AlertTriangle aria-hidden className="mt-0.5 size-4 shrink-0 text-danger" />
      <div className="min-w-0 flex-1 space-y-1">
        <p className="font-medium text-ink">{error.message}</p>
        {error.fields?.map((f) => (
          <p key={f.path} className="text-ink-soft">
            <span className="font-mono">{f.path}</span>: {f.message}
          </p>
        ))}
      </div>
      {onRetry && error.code !== "invalid_request" && (
        <button type="button" onClick={onRetry} className="btn-quiet min-h-9">
          <RotateCcw aria-hidden className="size-4" />
          Try again
        </button>
      )}
    </div>
  );
}

export function WeatherAdvice({ disabled, onAdjust }: { disabled: boolean; onAdjust: () => void }) {
  return (
    <section aria-label="Weather advice" className="flex flex-wrap items-center gap-3 rounded-lg border border-warn/30 bg-warn-wash p-4 text-sm">
      <CloudRain aria-hidden className="size-5 shrink-0 text-warn" />
      <p className="min-w-0 flex-1 text-ink">
        <strong className="font-medium">Rain is forecast on days with outdoor stops.</strong>{" "}
        <span className="text-ink-soft">The AI can move them to drier days or swap them for indoor places.</span>
      </p>
      <button type="button" disabled={disabled} onClick={onAdjust} className="btn-primary min-h-9">
        Adjust plan for the weather
      </button>
    </section>
  );
}
