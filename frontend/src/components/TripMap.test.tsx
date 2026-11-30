import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import type { Itinerary } from "../api/client";
import { bearingBetween, boundsOf, dayRoutes, partialPath } from "../lib/geo";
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

test("dayRoutes joins each day's located stops as lng/lat lines", () => {
  const routes = dayRoutes(mapPoints(twoDayPlan()));
  expect(routes.map((r) => [r.dayId, r.coordinates])).toEqual([
    [
      "d1",
      [
        [135.77, 34.96],
        [135.76, 35.0],
      ],
    ],
    ["d2", [[135.67, 35.01]]],
  ]);
});

test("geometry helpers: bounds, partial paths and bearings", () => {
  expect(boundsOf([])).toBeNull();
  expect(
    boundsOf([
      [1, 5],
      [3, 2],
    ]),
  ).toEqual([
    [1, 2],
    [3, 5],
  ]);

  const line: [number, number][] = [
    [0, 0],
    [2, 0],
    [2, 2],
  ];
  expect(partialPath(line, 0)).toEqual([[0, 0]]);
  expect(partialPath(line, 0.25)).toEqual([
    [0, 0],
    [1, 0],
  ]);
  expect(partialPath(line, 0.75)).toEqual([
    [0, 0],
    [2, 0],
    [2, 1],
  ]);
  expect(partialPath(line, 1)).toBe(line);

  expect(bearingBetween([0, 0], [0, 1])).toBeCloseTo(0);
  expect(bearingBetween([0, 0], [1, 0])).toBeCloseTo(90);
});

test("draws a pin per located stop; clicking a pin selects its stop", async () => {
  const onSelect = vi.fn();
  render(<TripMap itinerary={twoDayPlan()} area={null} status="ready" selectedStopId={null} onSelectStop={onSelect} />);

  expect(await screen.findAllByRole("button", { name: /^Day \d, stop \d: / })).toHaveLength(3);
  expect(screen.getByText("3 of 4 stops could be placed on the map.")).toBeInTheDocument();

  await userEvent.click(screen.getByRole("button", { name: "Day 2, stop 1: Arashiyama" }));
  expect(onSelect).toHaveBeenCalledWith("d2-s1");
});

test("legend days focus the map and dim the other days' pins", async () => {
  render(<TripMap itinerary={twoDayPlan()} area={null} status="ready" selectedStopId={null} onSelectStop={() => { }} />);
  const day2 = screen.getByRole("button", { name: "Day 2" });
  await userEvent.click(day2);

  expect(day2).toHaveAttribute("aria-pressed", "true");
  expect(screen.getByRole("button", { name: "Day 1, stop 1: Fushimi" })).toHaveAttribute("data-dimmed", "true");
  expect(screen.getByRole("button", { name: "Day 2, stop 1: Arashiyama" })).not.toHaveAttribute("data-dimmed");
});

test("offers a 3D toggle and a fly-through tour", async () => {
  render(<TripMap itinerary={twoDayPlan()} area={null} status="ready" selectedStopId={null} onSelectStop={() => { }} />);
  const relief = screen.getByRole("button", { name: "3D" });
  expect(relief).toHaveAttribute("aria-pressed", "true");
  await userEvent.click(relief);
  expect(screen.getByRole("button", { name: "2D" })).toHaveAttribute("aria-pressed", "false");

  await userEvent.click(screen.getByRole("button", { name: "Fly through" }));
  // The tour turns 3D back on and captions the first stop.
  expect(screen.getByRole("button", { name: "3D" })).toBeInTheDocument();
  expect(screen.getByText("Day 1 · Stop 1 · 9:00 AM")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Stop tour" })).toBeInTheDocument();
});

test("shows progress while locating", () => {
  render(<TripMap itinerary={twoDayPlan()} area={null} status="locating" selectedStopId={null} onSelectStop={() => { }} />);
  expect(screen.getByText("Finding places on the map… 3 of 4")).toBeInTheDocument();
});
