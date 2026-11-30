import type { ReactNode } from "react";
import { AnimatePresence, motion } from "motion/react";
import { CloudSun, Map as MapIcon, MessageSquareText, Plane, Sparkles, Wand2 } from "lucide-react";
import { DESTINATIONS, type Destination } from "../lib/destinations";
import { usePhotos } from "../hooks/usePhotos";
import { GRADIENTS } from "../lib/palette";
import { Reveal, RotatingWord, useCycle } from "./Motion";
import { PhotoBackdrop, PhotoCredit } from "./Photo";

const HERO_IDS = ["kyoto", "lisbon", "cape-town", "cusco", "reykjavik", "udaipur", "hanoi"];
const HERO_PLACES = HERO_IDS.map((id) => DESTINATIONS.find((d) => d.id === id)!);
const HERO_WORDS = HERO_PLACES.map((d) => d.name);

/** One request for every landmark on the landing page (hero and postcards share them). */
const LANDMARK_QUERIES = DESTINATIONS.map((d) => ({ key: d.id, query: d.landmark, exact: true, size: "large" as const }));


const stagger = {
  hidden: {},
  show: { transition: { staggerChildren: 0.09, delayChildren: 0.05 } },
};
const item = {
  hidden: { opacity: 0, y: 22 },
  show: { opacity: 1, y: 0, transition: { duration: 0.6, ease: [0.2, 0.7, 0.2, 1] as const } },
};

/** The first screen: headline and form on the left, the globe on the right. */
export function Hero({ form, globe, wide }: { form: ReactNode; globe: ReactNode; wide: boolean }) {
  const photos = usePhotos(LANDMARK_QUERIES);
  const index = useCycle(HERO_WORDS.length, 3200);
  const place = HERO_PLACES[index]!;
  const photo = photos[place.id];

  return (
    <section aria-label="Plan a new trip" className="relative isolate">
      <div aria-hidden className="aurora">
        <span />
        <span />
        <span />
        <span />
      </div>
      {/* The current city's landmark, faded into the page behind the headline. */}
      <div aria-hidden className="hero-photo pointer-events-none absolute inset-y-0 left-0 w-full lg:w-[58%]">
        <AnimatePresence>
          {photo && (
            <motion.div
              key={place.id}
              className="absolute inset-0"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 1.2 }}
            >
              <PhotoBackdrop photo={photo} />
            </motion.div>
          )}
        </AnimatePresence>
      </div>
      <div aria-hidden className="graticule pointer-events-none absolute inset-0" />

      <div className="relative mx-auto max-w-[1440px] px-4 py-10 sm:px-6 sm:py-14 lg:grid lg:grid-cols-[minmax(0,1fr)_minmax(420px,48%)] lg:gap-12 lg:py-16">
        <motion.div variants={stagger} initial="hidden" animate="show" className="min-w-0 space-y-7">
          <motion.p variants={item} className="glass inline-flex items-center gap-2 rounded-full px-3.5 py-1.5 text-xs font-semibold text-ink-soft">
            <span className="relative flex size-2">
              <span className="absolute inline-flex size-full animate-ping rounded-full bg-accent opacity-70" />
              <span className="relative inline-flex size-2 rounded-full bg-accent" />
            </span>
            AI itineraries · live 3D maps · weather-aware
          </motion.p>

          <motion.h1
            variants={item}
            aria-label="Your next trip, planned day by day."
            className="font-display text-[clamp(2.75rem,6.4vw,5.25rem)] leading-[0.98] font-extrabold tracking-[-0.035em]"
          >
            Your next trip to
            <br />
            <RotatingWord words={HERO_WORDS} index={index} className="text-sunset pb-[0.08em]" />
            <br />
            <span className="font-serif text-[1.02em] font-normal tracking-normal text-ink-soft italic">planned day by day.</span>
          </motion.h1>

          {photo && (
            <motion.p variants={item} className="-mt-4 font-mono text-[0.68rem] tracking-wide text-ink-muted">
              {place.landmark} · <PhotoCredit photo={photo} />
            </motion.p>
          )}

          <motion.p variants={item} className="max-w-xl text-lg leading-relaxed text-ink-soft">
            Describe it in plain words. The AI writes a timed itinerary while you watch, puts every stop on a 3D map you
            can fly through, and checks it against the weather.
          </motion.p>

          {/* One globe only (it is a WebGL map): stacked on small screens, a column on wide ones. */}
          {!wide && <motion.div variants={item}>{globe}</motion.div>}

          <motion.div variants={item} className="glass rounded-3xl p-5 sm:p-6">
            {form}
          </motion.div>
        </motion.div>

        {wide && (
          <motion.div
            initial={{ opacity: 0, scale: 0.94 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ duration: 1, delay: 0.2, ease: [0.2, 0.7, 0.2, 1] }}
          >
            <div className="sticky top-20 h-[min(82vh,780px)]">{globe}</div>
          </motion.div>
        )}
      </div>
    </section>
  );
}

/** An endless row of postcards. Each one fills the form, like the globe's city list. */
export function DestinationMarquee({ onPick }: { onPick: (destination: Destination) => void }) {
  const photos = usePhotos(LANDMARK_QUERIES);
  const cards = (copy: number) =>
    DESTINATIONS.map((d, i) => (
      <li key={`${copy}-${d.id}`} aria-hidden={copy === 1 || undefined}>
        <button
          type="button"
          tabIndex={copy === 1 ? -1 : undefined}
          onClick={() => onPick(d)}
          aria-label={copy === 0 ? `Start with ${d.name}: ${d.prompt}` : undefined}
          className="postcard group relative flex h-64 w-80 shrink-0 flex-col justify-between overflow-hidden rounded-3xl p-5 text-left text-white shadow-[var(--shadow-lift)] transition-[translate,rotate,box-shadow] duration-500 hover:-translate-y-2 hover:-rotate-1 hover:shadow-[0_30px_60px_-20px_rgb(22_20_43/0.5)]"
          style={{ background: GRADIENTS[i % GRADIENTS.length] }}
          title={photos[d.id] ? `${d.landmark}. ${photos[d.id]!.artist ?? ""} (${photos[d.id]!.license ?? "Wikimedia Commons"})` : undefined}
        >
          <PhotoBackdrop
            photo={photos[d.id]}
            className="transition-transform duration-700 group-hover:scale-110"
            overlay="linear-gradient(180deg, rgb(10 12 30 / 0.35) 0%, rgb(10 12 30 / 0) 30%, rgb(10 12 30 / 0.15) 50%, rgb(10 12 30 / 0.88) 100%)"
          />
          {/* A coloured edge in the card's gradient keeps each postcard distinct. */}
          <span aria-hidden className="absolute inset-x-0 top-0 h-1.5" style={{ background: GRADIENTS[i % GRADIENTS.length] }} />
          <span className="relative flex items-center justify-between gap-2">
            <span className="rounded-full bg-black/30 px-2.5 py-1 font-mono text-[0.65rem] tracking-widest text-white/90 uppercase backdrop-blur-md">
              {d.country}
            </span>
            <span className="font-mono text-[0.65rem] text-white/80 [text-shadow:0_1px_2px_#0008]">
              {Math.abs(d.lat).toFixed(1)}°{d.lat >= 0 ? "N" : "S"} {Math.abs(d.lng).toFixed(1)}°{d.lng >= 0 ? "E" : "W"}
            </span>
          </span>
          <span className="relative">
            <span className="block text-xs font-semibold tracking-wide text-white/80">{d.landmark.split(",")[0]}</span>
            <span className="block font-display text-4xl leading-none font-extrabold tracking-tight [text-shadow:0_2px_12px_#0006]">{d.name}</span>
            <span className="mt-2 line-clamp-2 block text-sm text-white/85">{d.prompt}</span>
          </span>
        </button>
      </li>
    ));

  return (
    <section aria-labelledby="ideas-heading" className="relative py-14">
      <div className="mx-auto mb-6 flex max-w-[1440px] items-end justify-between gap-4 px-4 sm:px-6">
        <Reveal>
          <p className="font-mono text-xs tracking-widest text-accent uppercase">Need an idea?</p>
          <h2 id="ideas-heading" className="mt-1 font-display text-3xl font-extrabold tracking-tight sm:text-4xl">
            Pick a postcard, <span className="font-serif font-normal italic">go from there</span>
          </h2>
        </Reveal>
      </div>
      <div className="marquee overflow-hidden [mask-image:linear-gradient(90deg,transparent,black_6%,black_94%,transparent)]">
        <ul className="marquee-track flex w-max gap-5 px-4 py-4">
          {cards(0)}
          {cards(1)}
        </ul>
      </div>
    </section>
  );
}

const STEPS = [
  {
    icon: MessageSquareText,
    title: "Say it like you'd tell a friend",
    text: "Where, how long, who's coming and what you love. Add a budget, pace or start date if you like.",
    gradient: "linear-gradient(135deg, #ff3d6e, #ffb020)",
  },
  {
    icon: Sparkles,
    title: "Watch the days appear",
    text: "The plan streams in day by day: timed stops, real places, prices and local tips.",
    gradient: "linear-gradient(135deg, #8a5cff, #ff4d8d)",
  },
  {
    icon: MapIcon,
    title: "Fly through it in 3D",
    text: "Every stop lands on a 3D map with terrain and buildings. The camera follows the day you're reading.",
    gradient: "linear-gradient(135deg, #00b3a4, #3d7bff)",
  },
  {
    icon: CloudSun,
    title: "Check the weather",
    text: "With a start date, each day gets a forecast. If rain hits an outdoor day, one click re-plans around it.",
    gradient: "linear-gradient(135deg, #ffb020, #ff5a36)",
  },
  {
    icon: Wand2,
    title: "Shape it your way",
    text: "Drag stops into a new order, rewrite a single day, or ask for changes in plain words.",
    gradient: "linear-gradient(135deg, #1f9d55, #00b3a4)",
  },
  {
    icon: Plane,
    title: "Share the link",
    text: "Save the plan and send a link. You keep a private key to turn the link off or delete it.",
    gradient: "linear-gradient(135deg, #3d7bff, #8a5cff)",
  },
];

export function HowItWorks() {
  return (
    <section aria-labelledby="how-heading" className="mx-auto max-w-[1440px] px-4 pt-6 pb-20 sm:px-6">
      <Reveal className="mb-10 max-w-2xl">
        <p className="font-mono text-xs tracking-widest text-accent uppercase">How it works</p>
        <h2 id="how-heading" className="mt-1 font-display text-3xl font-extrabold tracking-tight sm:text-4xl">
          From a sentence to a trip you can <span className="font-serif font-normal italic">walk</span>
        </h2>
      </Reveal>
      <ol className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
        {STEPS.map((step, i) => (
          <motion.li
            key={step.title}
            initial={{ opacity: 0, y: 24 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: "0px 0px -60px 0px" }}
            transition={{ duration: 0.6, delay: (i % 3) * 0.08, ease: [0.2, 0.7, 0.2, 1] }}
            className="card group relative h-full overflow-hidden p-6 transition-shadow duration-300 hover:shadow-[var(--shadow-lift)]"
          >
              <span
                aria-hidden
                className="absolute -top-16 -right-16 size-40 rounded-full opacity-10 blur-2xl transition-opacity duration-500 group-hover:opacity-30"
                style={{ background: step.gradient }}
              />
              <div className="flex items-center gap-3">
                <span
                  aria-hidden
                  className="grid size-11 place-items-center rounded-xl text-white shadow-md transition-transform duration-300 group-hover:scale-110 group-hover:-rotate-6"
                  style={{ background: step.gradient }}
                >
                  <step.icon className="size-5" />
                </span>
                <span className="font-mono text-xs text-ink-muted">0{i + 1}</span>
              </div>
              <h3 className="mt-4 font-display text-xl font-bold tracking-tight">{step.title}</h3>
              <p className="mt-2 leading-relaxed text-ink-soft">{step.text}</p>
          </motion.li>
        ))}
      </ol>
    </section>
  );
}
