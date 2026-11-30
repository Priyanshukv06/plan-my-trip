import { useEffect, useRef, useState, type ReactNode } from "react";
import { animate, AnimatePresence, motion, useInView, useReducedMotion, type HTMLMotionProps } from "motion/react";

/** Fades and lifts its content in the first time it scrolls into view. */
export function Reveal({
  children,
  delay = 0,
  y = 24,
  ...rest
}: { children: ReactNode; delay?: number; y?: number } & HTMLMotionProps<"div">) {
  return (
    <motion.div
      initial={{ opacity: 0, y }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "0px 0px -60px 0px" }}
      transition={{ duration: 0.6, delay, ease: [0.2, 0.7, 0.2, 1] }}
      {...rest}
    >
      {children}
    </motion.div>
  );
}

/**
 * A number that counts up to its value when it comes into view. Screen readers and tests get
 * the final text straight away; only the visible digits animate.
 */
export function CountUp({ value, format = (n) => String(Math.round(n)) }: { value: number; format?: (n: number) => string }) {
  const ref = useRef<HTMLSpanElement>(null);
  const inView = useInView(ref, { once: true });
  const reduced = useReducedMotion();
  const [shown, setShown] = useState(reduced ? value : 0);

  useEffect(() => {
    if (!inView) return;
    if (reduced) {
      setShown(value);
      return;
    }
    const controls = animate(0, value, { duration: 1.2, ease: [0.2, 0.7, 0.2, 1], onUpdate: setShown });
    return () => controls.stop();
  }, [inView, value, reduced]);

  return (
    <span ref={ref}>
      <span className="sr-only">{format(value)}</span>
      <span aria-hidden>{format(shown)}</span>
    </span>
  );
}

/** Cycles through words with a vertical slide, for the hero headline. */
/** Advances an index every `interval` ms (never with reduced motion). */
export function useCycle(length: number, interval = 2600): number {
  const [index, setIndex] = useState(0);
  const reduced = useReducedMotion();
  useEffect(() => {
    if (reduced || length < 2) return;
    const timer = setInterval(() => setIndex((i) => (i + 1) % length), interval);
    return () => clearInterval(timer);
  }, [length, interval, reduced]);
  return index;
}

export function RotatingWord({
  words,
  index: controlled,
  className = "",
}: {
  words: string[];
  /** Which word to show; without it the word cycles on its own. */
  index?: number;
  className?: string;
}) {
  const own = useCycle(controlled === undefined ? words.length : 0);
  const index = controlled ?? own;
  const reduced = useReducedMotion();

  const word = words[index] ?? "";
  return (
    // The class (e.g. gradient text) goes on each word: background-clip text on a parent does not
    // follow children that are moving, so the two words would smear together mid-swap.
    <span className="relative inline-grid overflow-hidden align-bottom">
      {/* The longest word reserves the width, so the line never jumps. */}
      <span aria-hidden className={`invisible col-start-1 row-start-1 ${className}`}>
        {words.reduce((a, b) => (b.length > a.length ? b : a), "")}
      </span>
      <AnimatePresence initial={false}>
        <motion.span
          key={word}
          className={`col-start-1 row-start-1 ${className}`}
          initial={reduced ? false : { y: "100%", opacity: 0 }}
          animate={{ y: "0%", opacity: 1 }}
          exit={{ y: "-100%", opacity: 0 }}
          transition={{ duration: 0.55, ease: [0.2, 0.7, 0.2, 1] }}
        >
          {word}
        </motion.span>
      </AnimatePresence>
    </span>
  );
}
