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

export function WeatherChip({ weather }: { weather: DayWeather }) {
  const Icon = ICONS[weather.kind] ?? CircleHelp;
  const atRisk = weather.wet && weather.outdoor_stops.length > 0;
  return (
    <p
      data-testid={`weather-${weather.day_id}`}
      className={`inline-flex flex-wrap items-center gap-x-2 gap-y-1 text-sm ${atRisk ? "text-warn" : "text-ink-soft"}`}
      title={weatherSource(weather)}
    >
      <Icon aria-hidden className="size-4 shrink-0" />
      <span>{weatherLabel(weather)}</span>
      <span className="text-xs text-ink-muted">{weatherSource(weather)}</span>
      {atRisk && <strong className="text-xs font-semibold">Outdoor plans at risk</strong>}
    </p>
  );
}
