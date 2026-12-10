import { useEffect, useState } from "react";

export type Theme = "light" | "dark";

function initialTheme(): Theme {
  try {
    const saved = localStorage.getItem("trip-planner-theme");
    if (saved === "light" || saved === "dark") return saved;
  } catch { /* Storage can be unavailable in private browsing. */ }
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export function useTheme(): [Theme, (theme: Theme) => void] {
  const [theme, setTheme] = useState<Theme>(initialTheme);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem("trip-planner-theme", theme); } catch { /* Keep the current choice for this page. */ }
    window.dispatchEvent(new Event("trip-planner-theme-change"));
  }, [theme]);

  return [theme, setTheme];
}

export function useActiveTheme(): Theme {
  const [theme, setTheme] = useState<Theme>(initialTheme);
  useEffect(() => {
    const update = () => setTheme(document.documentElement.dataset.theme === "dark" ? "dark" : "light");
    window.addEventListener("trip-planner-theme-change", update);
    return () => window.removeEventListener("trip-planner-theme-change", update);
  }, []);
  return theme;
}
