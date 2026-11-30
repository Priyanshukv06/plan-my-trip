import { expect, test } from "vitest";
import { makeItinerary } from "../test/fixtures";
import { tripPhotoQueries } from "./tripPhotos";

test("asks for the headline sight, the destination, and each photogenic stop, with the city", () => {
  const base = makeItinerary();
  const stop = base.days[0]!.stops[0]!;
  const itinerary = {
    ...base,
    destination: "Lisbon, Portugal",
    days: [
      {
        ...base.days[0]!,
        stops: [
          { ...stop, id: "a", title: "Lunch at a tasca", category: "food" as const },
          { ...stop, id: "b", title: "Belém Tower", category: "sight" as const },
          { ...stop, id: "c", title: "Tram 28", category: "transport" as const },
          { ...stop, id: "d", title: "Sintra hills", category: "nature" as const },
        ],
      },
    ],
  };
  expect(tripPhotoQueries(itinerary)).toEqual([
    { key: "banner-landmark", query: "Belém Tower Lisbon", size: "large" },
    { key: "banner-city", query: "Lisbon, Portugal", size: "large" },
    { key: "stop-b", query: "Belém Tower Lisbon", size: "small" },
    { key: "stop-d", query: "Sintra hills Lisbon", size: "small" },
  ]);
});
