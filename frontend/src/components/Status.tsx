import { useEffect, useState } from "react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { AlertTriangle, CloudRain, RotateCcw } from "lucide-react";
import type { ApiError } from "../api/client";

/** Progress line while the AI works. Lives in an aria-live region in the parent. */
export function Progress({ text }: { text: string }) {
  return (
    <p role="status" className="flex items-center gap-3 text-sm font-medium text-ink-soft">
      <span aria-hidden className="relative flex size-2.5">
        <span className="absolute inline-flex size-full animate-ping rounded-full bg-accent opacity-60 motion-reduce:hidden" />
        <span className="relative inline-flex size-2.5 rounded-full bg-accent" />
      </span>
      {text}
    </p>
  );
}

const ARC = "M 30 112 C 120 10, 300 10, 390 112";
const PLANNING_LINES = [
  "Reading what you asked for",
  "Choosing neighbourhoods",
  "Timing each stop",
  "Checking prices and tips",
  "Writing the first day",
];

/** Shown while the first day is being written: a plane crosses between two pins. */
export function PlanningScene({ daysReady }: { daysReady: number }) {
  const reduced = useReducedMotion();
  const [line, setLine] = useState(0);
  useEffect(() => {
    if (reduced) return;
    const timer = setInterval(() => setLine((i) => Math.min(i + 1, PLANNING_LINES.length - 1)), 1800);
    return () => clearInterval(timer);
  }, [reduced]);

  return (
    <div aria-hidden className="card relative overflow-hidden p-6 sm:p-8">
      <div className="pointer-events-none absolute inset-0 opacity-60" style={{ background: "radial-gradient(60% 80% at 20% 0%, #ff5a3622, transparent), radial-gradient(60% 80% at 90% 100%, #3d7bff22, transparent)" }} />
      <svg viewBox="0 0 420 130" className="relative mx-auto w-full max-w-md">
        <defs>
          <linearGradient id="arc-sunset" x1="0" x2="1">
            <stop offset="0" stopColor="#ff3d6e" />
            <stop offset="0.5" stopColor="#ff5a36" />
            <stop offset="1" stopColor="#ffb020" />
          </linearGradient>
        </defs>
        <path d={ARC} fill="none" stroke="var(--color-rule-strong)" strokeWidth="2" strokeDasharray="2 7" strokeLinecap="round" />
        <motion.path
          d={ARC}
          fill="none"
          stroke="url(#arc-sunset)"
          strokeWidth="3"
          strokeLinecap="round"
          initial={{ pathLength: 0 }}
          animate={{ pathLength: [0, 1, 1], opacity: [1, 1, 0] }}
          transition={{ duration: 3.2, repeat: Infinity, ease: "easeInOut", times: [0, 0.8, 1] }}
        />
        <circle cx="30" cy="112" r="7" fill="#ff5a36" />
        <circle cx="30" cy="112" r="14" fill="#ff5a36" opacity="0.18" />
        <circle cx="390" cy="112" r="7" fill="#3d7bff" />
        <circle cx="390" cy="112" r="14" fill="#3d7bff" opacity="0.18" />
        {/* SVG's own motion along the arc; with reduced motion the plane waits mid-flight. */}
        <g transform={reduced ? "translate(210 36)" : undefined}>
          <path d="M-10 -3 L6 -3 L12 0 L6 3 L-10 3 L-6 0 Z M-2 -3 L-6 -12 L-2 -12 L5 -3 Z M-2 3 L-6 12 L-2 12 L5 3 Z" fill="var(--color-ink)" />
          {!reduced && (
            <animateMotion dur="3.2s" repeatCount="indefinite" path={ARC} rotate="auto" keyPoints="0;1;1" keyTimes="0;0.8;1" calcMode="spline" keySplines="0.45 0 0.55 1;0 0 1 1" />
          )}
        </g>
      </svg>
      <div className="relative mt-4 text-center">
        <AnimatePresence mode="wait">
          <motion.p
            key={daysReady > 0 ? "days" : line}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.3 }}
            className="font-display text-xl font-bold tracking-tight"
          >
            {daysReady > 0 ? `Writing day ${daysReady + 1}…` : `${PLANNING_LINES[line]}…`}
          </motion.p>
        </AnimatePresence>
        <p className="mt-1 text-sm text-ink-muted">Days appear below the moment they're written.</p>
      </div>
    </div>
  );
}

/** Placeholder for the day that is still being written. */
export function DaySkeleton() {
  return (
    <div aria-hidden className="card space-y-5 p-5">
      <div className="flex items-center gap-4">
        <div className="shimmer size-14 rounded-2xl" />
        <div className="flex-1 space-y-2">
          <div className="shimmer h-3 w-24 rounded-full" />
          <div className="shimmer h-6 w-2/3 rounded-full" />
        </div>
      </div>
      {[0, 1, 2].map((i) => (
        <div key={i} className="flex gap-4">
          <div className="shimmer size-10 shrink-0 rounded-xl" />
          <div className="flex-1 space-y-2">
            <div className="shimmer h-4 w-1/2 rounded-full" />
            <div className="shimmer h-3 w-5/6 rounded-full" />
          </div>
        </div>
      ))}
    </div>
  );
}

export function ErrorNotice({ error, onRetry }: { error: ApiError; onRetry?: () => void }) {
  return (
    <motion.div
      role="alert"
      initial={{ opacity: 0, y: -6 }}
      animate={{ opacity: 1, y: 0 }}
      className="flex flex-wrap items-start gap-3 rounded-2xl border border-danger/25 bg-danger-wash p-4 text-sm"
    >
      <span className="grid size-8 shrink-0 place-items-center rounded-full bg-danger text-white">
        <AlertTriangle aria-hidden className="size-4" />
      </span>
      <div className="min-w-0 flex-1 space-y-1 pt-1">
        <p className="font-semibold text-ink">{error.message}</p>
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
    </motion.div>
  );
}

export function WeatherAdvice({ disabled, onAdjust }: { disabled: boolean; onAdjust: () => void }) {
  return (
    <section
      aria-label="Weather advice"
      className="relative flex flex-wrap items-center gap-4 overflow-hidden rounded-2xl p-4 text-sm text-white shadow-[var(--shadow-lift)]"
      style={{ background: "linear-gradient(120deg, #3d7bff, #00b3a4)" }}
    >
      <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-white/20">
        <CloudRain aria-hidden className="size-5" />
      </span>
      <p className="min-w-0 flex-1">
        <strong className="font-semibold">Rain is forecast on days with outdoor stops.</strong>{" "}
        <span className="text-white/85">The AI can move them to drier days or swap them for indoor places.</span>
      </p>
      <button
        type="button"
        disabled={disabled}
        onClick={onAdjust}
        className="btn min-h-9 bg-white text-[#1d3f9a] hover:-translate-y-px hover:shadow-lg"
      >
        Adjust plan for the weather
      </button>
    </section>
  );
}
