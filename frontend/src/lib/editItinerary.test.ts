import { expect, test } from "vitest";
import type { Itinerary } from "../api/client";
import { makeItinerary } from "../test/fixtures";
import { moveStop, removeStop, withoutEmptyDays } from "./editItinerary";

function threeStops(): Itinerary {
  const base = makeItinerary();
  const stop = base.days[0]!.stops[0]!;
  const stops = ["A", "B", "C"].map((title, i) => ({ ...stop, id: `d1-s${i + 1}`, title }));
  return { ...base, days: [{ ...base.days[0]!, stops }] };
}

const titles = (it: Itinerary) => it.days[0]!.stops.map((s) => s.title);

test("moves a stop and leaves the input untouched", () => {
  const original = threeStops();
  expect(titles(moveStop(original, "d1", "d1-s1", 1))).toEqual(["B", "A", "C"]);
  expect(titles(moveStop(original, "d1", "d1-s3", -1))).toEqual(["A", "C", "B"]);
  expect(titles(original)).toEqual(["A", "B", "C"]);
});

test("moving past either end is a no-op", () => {
  const original = threeStops();
  expect(titles(moveStop(original, "d1", "d1-s1", -1))).toEqual(["A", "B", "C"]);
  expect(titles(moveStop(original, "d1", "d1-s3", 1))).toEqual(["A", "B", "C"]);
});

test("removes a stop", () => {
  expect(titles(removeStop(threeStops(), "d1", "d1-s2"))).toEqual(["A", "C"]);
});

test("empty days are dropped and the rest renumbered before sending", () => {
  const it = threeStops();
  const twoDays: Itinerary = {
    ...it,
    days: [{ ...it.days[0]!, id: "d1", stops: [] }, { ...it.days[0]!, id: "d2", day_number: 2 }],
  };
  const cleaned = withoutEmptyDays(twoDays);
  expect(cleaned.days.map((d) => [d.id, d.day_number])).toEqual([["d2", 1]]);
});
