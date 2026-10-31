import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import type { Itinerary } from "../api/client";
import { dayColor, mapPoints } from "../lib/mapPoints";
import { makeItinerary } from "../test/fixtures";
import { TripMap } from "./TripMap";

function twoDayPlan(): Itinerary {
  const base = makeItinerary();
  const stop = base.days[0]!.stops[0]!;
  return {
    ...base,
    days: [
      {
        ...base.days[0]!,
        stops: [
          { ...stop, id: "d1-s1", title: "Fushimi", lat: 34.96, lng: 135.77 },
          { ...stop, id: "d1-s2", title: "Nowhere" }, // not located
          { ...stop, id: "d1-s3", title: "Nishiki", lat: 35.0, lng: 135.76 },
        ],
      },
      { ...base.days[0]!, id: "d2", day_number: 2, stops: [{ ...stop, id: "d2-s1", title: "Arashiyama", lat: 35.01, lng: 135.67 }] },
    ],
  };
}

test("mapPoints keeps located stops in order, numbered within their day", () => {
  const points = mapPoints(twoDayPlan());
  expect(points.map((p) => [p.stopId, p.order, p.dayNumber])).toEqual([
    ["d1-s1", 1, 1],
    ["d1-s3", 3, 1],
    ["d2-s1", 1, 2],
  ]);
  expect(points[2]!.color).toBe(dayColor(2));
  expect(dayColor(1)).not.toBe(dayColor(2));
});

test("draws a marker per located stop and a route per day; clicking selects", async () => {
  const onSelect = vi.fn();
  render(<TripMap itinerary={twoDayPlan()} area={null} status="ready" selectedStopId={null} onSelectStop={onSelect} />);

  expect(screen.getAllByTestId("marker")).toHaveLength(3);
  expect(screen.getAllByTestId("route").map((r) => r.dataset.points)).toEqual(["2", "1"]);
  expect(screen.getByText("3 of 4 stops could be placed on the map.")).toBeInTheDocument();

  await userEvent.click(screen.getByRole("button", { name: "Day 2, stop 1: Arashiyama" }));
  expect(onSelect).toHaveBeenCalledWith("d2-s1");
});

test("shows progress while locating", () => {
  render(<TripMap itinerary={twoDayPlan()} area={null} status="locating" selectedStopId={null} onSelectStop={() => {}} />);
  expect(screen.getByText("Finding places on the map… 3 of 4")).toBeInTheDocument();
});
