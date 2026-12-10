import type { ReactNode } from "react";
import { motion, useScroll, useSpring } from "motion/react";
import { Moon, Sun } from "lucide-react";
import { useTheme } from "../hooks/useTheme";

export function Header({ children }: { children?: ReactNode }) {
  const [theme, setTheme] = useTheme();
  // A thin sunset bar along the bottom edge shows how far down the page you are.
  const { scrollYProgress } = useScroll();
  const progress = useSpring(scrollYProgress, { stiffness: 160, damping: 30, restDelta: 0.001 });

  return (
    <header className="sticky top-0 z-[1100] border-b border-rule/70 bg-paper/75 backdrop-blur-xl">
      <div className="mx-auto flex h-14 max-w-[1440px] items-center justify-between gap-4 px-4 sm:px-6">
        <a href="/" className="group flex items-center gap-2.5" aria-label="Plan My Trip, home">
          <svg aria-hidden viewBox="0 0 32 32" className="size-8 transition-transform duration-300 group-hover:-rotate-6">
            <defs>
              <linearGradient id="logo-sunset" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0" stopColor="#ff3d6e" />
                <stop offset="0.5" stopColor="#ff5a36" />
                <stop offset="1" stopColor="#ffb020" />
              </linearGradient>
            </defs>
            <rect width="32" height="32" rx="9" fill="url(#logo-sunset)" />
            <path
              d="M9 23c3-1 4-5 7-7s6-1 7-5"
              fill="none"
              stroke="#fff"
              strokeWidth="2.2"
              strokeLinecap="round"
              strokeDasharray="0.1 4.2"
            />
            <circle cx="9" cy="23" r="2.6" fill="#16142b" />
            <circle cx="23" cy="11" r="2.6" fill="#fff" />
          </svg>
          <span className="font-display text-lg font-bold tracking-tight">
            Plan My <span className="text-sunset">Trip</span>
          </span>
        </a>
        <div className="flex items-center gap-2">
          {children}
          <button
            type="button"
            className="btn-quiet min-h-9 px-2.5"
            aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
            title={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
            onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
          >
            {theme === "dark" ? <Sun aria-hidden className="size-4" /> : <Moon aria-hidden className="size-4" />}
          </button>
        </div>
      </div>
      <motion.div
        aria-hidden
        className="absolute inset-x-0 -bottom-px h-0.5 origin-left"
        style={{ scaleX: progress, background: "var(--sunset)" }}
      />
    </header>
  );
}
