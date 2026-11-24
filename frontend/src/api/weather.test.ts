import { expect, test } from "vitest";
import { weatherLabel, type DayWeather } from "./weather";

const base: DayWeather = {
  day_id: "d1",
  day_number: 1,
  date: "2026-11-03",
  source: "forecast",
  summary: "Clear sky",
  kind: "clear",
  temp_max: 20.4,
  temp_min: 11.6,
  precipitation_mm: 0,
  precipitation_probability: 0,
  wet: false,
  outdoor_stops: [],
};

test("labels forecast and typical days differently", () => {
  expect(weatherLabel(base)).toBe("☀️ Clear sky · 12–20°C (forecast)");
  expect(weatherLabel({ ...base, source: "historical_reference", precipitation_probability: null })).toBe(
    "☀️ Clear sky · 12–20°C (historical reference)",
  );
});

test("shows the rain chance and copes with missing temperatures", () => {
  expect(weatherLabel({ ...base, kind: "storm", summary: "Thunderstorm", precipitation_probability: 70, temp_max: null })).toBe(
    "⛈️ Thunderstorm · 70% (forecast)",
  );
});
