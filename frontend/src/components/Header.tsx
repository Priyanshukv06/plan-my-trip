import type { ReactNode } from "react";

export function Header({ children }: { children?: ReactNode }) {
  return (
    <header className="sticky top-0 z-[1100] border-b border-rule bg-paper">
      <div className="mx-auto flex h-14 max-w-[1440px] items-center justify-between gap-4 px-4 sm:px-6">
        <a href="/" className="flex items-center gap-2.5" aria-label="Plan My Trip, home">
          <svg aria-hidden viewBox="0 0 32 32" className="size-7">
            <rect width="32" height="32" rx="7" fill="currentColor" className="text-ink" />
            <path d="M9 23c3-1 4-5 7-7s6-1 7-5" fill="none" stroke="var(--color-paper)" strokeWidth="2.2" strokeLinecap="round" strokeDasharray="0.1 4.2" />
            <circle cx="9" cy="23" r="2.6" fill="var(--color-accent)" />
            <circle cx="23" cy="11" r="2.6" fill="var(--color-paper)" />
          </svg>
          <span className="font-display text-xl font-medium tracking-tight">Plan My Trip</span>
        </a>
        <div className="flex items-center gap-2">{children}</div>
      </div>
    </header>
  );
}
