import { useEffect, useState } from "react";

/**
 * Which day section is crossing the middle of the viewport (elements with `data-day-id`).
 * Null while the reader is above the first day. Drives the map camera as the list scrolls.
 */
export function useActiveDay(dayIds: string[], enabled: boolean): string | null {
  const [active, setActive] = useState<string | null>(null);
  const key = dayIds.join("|");

  useEffect(() => {
    if (!enabled || typeof IntersectionObserver === "undefined") {
      setActive(null);
      return;
    }
    const sections = [...document.querySelectorAll<HTMLElement>("[data-day-id]")];
    if (sections.length === 0) return;
    const crossing = new Set<string>();
    const update = () => {
      const current = sections.find((section) => crossing.has(section.dataset.dayId!));
      if (current) setActive(current.dataset.dayId!);
      else if (sections[0]!.getBoundingClientRect().top > window.innerHeight / 2) setActive(null);
    };
    // A thin band across the middle of the screen: the section under it is the one being read.
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          const id = (entry.target as HTMLElement).dataset.dayId!;
          if (entry.isIntersecting) crossing.add(id);
          else crossing.delete(id);
        }
        update();
      },
      { rootMargin: "-45% 0px -50% 0px" },
    );
    sections.forEach((section) => observer.observe(section));
    return () => observer.disconnect();
  }, [key, enabled]);

  return active;
}
