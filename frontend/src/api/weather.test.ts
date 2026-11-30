import { expect, test } from "vitest";
import { weatherLabel, weatherSource, type DayWeather } from "./weather";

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
  reference_date: null,
  wet: false,
  outdoor_stops: [],
};

test("labels summary, rain chance and temperatures", () => {
  expect(weatherLabel(base)).toBe("Clear sky · 12–20°C");
  expect(weatherLabel({ ...base, kind: "storm", summary: "Thunderstorm", precipitation_probability: 70, temp_max: null })).toBe(
    "Thunderstorm · 70%",
  );
});

test("explains the data source, including unavailable days", () => {
  expect(weatherSource(base)).toBe("Forecast");
  expect(weatherSource({ ...base, source: "historical_reference", reference_date: "2025-11-03" })).toBe(
    "Same date last year (2025-11-03)",
  );
  expect(weatherLabel({ ...base, source: "unavailable" })).toBe("Weather unavailable");
  expect(weatherSource({ ...base, source: "unavailable" })).toBe("No data for this date");
});
