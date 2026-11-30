import { afterEach, expect, test, vi } from "vitest";
import { makeItinerary, sseResponse } from "../test/fixtures";
import { locateStops, toLocateUpdate, type LocateUpdate } from "./locate";

afterEach(() => vi.unstubAllGlobals());

test("streams the area, each point with its status, and done", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      sseResponse([
        ["area", { lat: 35, lng: 135.7, south: 34.9, west: 135.6, north: 35.1, east: 135.9 }],
        ["point", { stop_id: "d1-s1", status: "approximate", lat: 34.96, lng: 135.77 }],
        ["point", { stop_id: "d1-s2", status: "unresolved", lat: null, lng: null }],
        ["point", { stop_id: "d1-s3", status: "skipped", lat: null, lng: null }],
        ["done", { found: 1, missing: 2, skipped: 1 }],
      ]),
    ),
  );
  const updates: LocateUpdate[] = [];
  const finished = await locateStops(makeItinerary(), new AbortController().signal, (u) => updates.push(u));

  expect(finished).toBe(true);
  expect(updates).toEqual([
    { type: "area", area: { lat: 35, lng: 135.7, south: 34.9, west: 135.6, north: 35.1, east: 135.9 } },
    { type: "point", stopId: "d1-s1", point: { lat: 34.96, lng: 135.77 }, status: "approximate" },
    { type: "point", stopId: "d1-s2", point: null, status: "unresolved" },
    { type: "point", stopId: "d1-s3", point: null, status: "skipped" },
    { type: "done", found: 1, missing: 2, skipped: 1 },
  ]);
});

test("without a status, it is inferred from the coordinates", () => {
  expect(toLocateUpdate("point", JSON.stringify({ stop_id: "a", lat: 1, lng: 2 }))).toMatchObject({ status: "approximate" });
  expect(toLocateUpdate("point", JSON.stringify({ stop_id: "a", lat: null, lng: null }))).toMatchObject({ status: "unresolved" });
});

test("failures resolve false instead of throwing", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
  expect(await locateStops(makeItinerary(), new AbortController().signal, () => { })).toBe(false);
});

test("malformed events are ignored", () => {
  expect(toLocateUpdate("point", "not json")).toBeNull();
  expect(toLocateUpdate("point", JSON.stringify({ lat: 1 }))).toBeNull();
  expect(toLocateUpdate("area", "{}")).toEqual({ type: "area", area: null });
});
