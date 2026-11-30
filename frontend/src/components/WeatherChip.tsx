import { Cloud, CloudDrizzle, CloudFog, CloudLightning, CloudRain, CircleHelp, Snowflake, Sun, type LucideIcon } from "lucide-react";
import { weatherLabel, weatherSource, type DayWeather } from "../api/weather";

const ICONS: Record<DayWeather["kind"], LucideIcon> = {
  clear: Sun,
  cloudy: Cloud,
  fog: CloudFog,
  drizzle: CloudDrizzle,
  rain: CloudRain,
  snow: Snowflake,
  storm: CloudLightning,
  unknown: CircleHelp,
};

/** Pill colour per kind of weather: warm for sun, blues for wet, greys for overcast. */
const COLORS: Record<DayWeather["kind"], string> = {
  clear: "#e08a00",
  cloudy: "#6c7a99",
  fog: "#7b8794",
  drizzle: "#3d7bff",
  rain: "#2659d9",
  snow: "#0ea5e9",
  storm: "#6d4aff",
  unknown: "#6c6884",
};

export function WeatherChip({ weather }: { weather: DayWeather }) {
  const Icon = ICONS[weather.kind] ?? CircleHelp;
  const atRisk = weather.wet && weather.outdoor_stops.length > 0;
  return (
    <p
      data-testid={`weather-${weather.day_id}`}
      className="inline-flex flex-wrap items-center gap-x-2 gap-y-1 text-sm"
      title={weatherSource(weather)}
    >
      <span
        className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 font-semibold"
        style={{ color: COLORS[weather.kind], background: `color-mix(in oklab, ${COLORS[weather.kind]} 14%, transparent)` }}
      >
        <Icon aria-hidden className="size-4 shrink-0" />
        {weatherLabel(weather)}
      </span>
      <span className="text-xs text-ink-muted">{weatherSource(weather)}</span>
      {atRisk && (
        <strong className="rounded-full bg-warn-wash px-2 py-0.5 text-xs font-semibold text-warn">Outdoor plans at risk</strong>
      )}
    </p>
  );
}
