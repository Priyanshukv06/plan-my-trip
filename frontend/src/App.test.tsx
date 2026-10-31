import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import App from "./App";
import { jsonResponse, makeItinerary, routeFetch, sseResponse, streamFor } from "./test/fixtures";

afterEach(() => vi.unstubAllGlobals());

const STREAM = "/api/itineraries/stream";
const REFINE = "/api/itineraries/refine";
const LOCATE = "/api/itineraries/locate";

async function planTrip(description = "Kyoto") {
  const user = userEvent.setup();
  render(<App />);
  await user.type(screen.getByLabelText("Describe your trip"), description);
  await user.click(screen.getByRole("button", { name: "Plan my trip" }));
  return user;
}

test("plans a trip end to end and sends only the preferences that were set", async () => {
  const { calls } = routeFetch({ [STREAM]: [() => streamFor(makeItinerary())] });
  const user = userEvent.setup();
  render(<App />);

  await user.type(screen.getByLabelText("Describe your trip"), "Kyoto for food lovers");
  await user.type(screen.getByLabelText("Days"), "3");
  await user.selectOptions(screen.getByLabelText("Pace"), "relaxed");
  await user.click(screen.getByLabelText("food"));
  await user.click(screen.getByRole("button", { name: "Plan my trip" }));

  expect(await screen.findByRole("heading", { name: "Kyoto Food & Temples" })).toBeInTheDocument();
  expect(screen.getByText(/Fushimi Inari Shrine/)).toBeInTheDocument();
  expect(calls(STREAM)).toEqual([
    { description: "Kyoto for food lovers", preferences: { interests: ["food"], days: 3, pace: "relaxed" } },
  ]);
});

test("blank description is blocked on the client", async () => {
  const fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);
  render(<App />);
  await userEvent.click(screen.getByRole("button", { name: "Plan my trip" }));
  expect(screen.getByRole("alert")).toHaveTextContent("Describe your trip first.");
  expect(fetchMock).not.toHaveBeenCalled();
});

test("days that arrived stay visible when the stream fails, and retry works", async () => {
  const day = makeItinerary().days[0]!;
  routeFetch({
    [STREAM]: [
      () => sseResponse([["start", {}], ["day", day], ["error", { error: { code: "upstream_error", message: "x" } }]]),
      () => streamFor(makeItinerary()),
    ],
  });
  const user = await planTrip();

  expect(await screen.findByText("The AI service had a problem. Try again in a moment.")).toBeInTheDocument();
  expect(screen.getByRole("region", { name: "Itinerary preview" })).toHaveTextContent("Fushimi Inari Shrine");

  await user.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByRole("heading", { name: "Kyoto Food & Temples" })).toBeInTheDocument();
});

test("errors before streaming starts show the server's code", async () => {
  routeFetch({ [STREAM]: [() => jsonResponse({ error: { code: "upstream_timeout", message: "x" } }, 504)] });
  await planTrip();
  expect(await screen.findByText("The AI took too long to answer. Try again.")).toBeInTheDocument();
});

test("a stop can be removed and the edited plan is refined", async () => {
  const plan = makeItinerary();
  const first = plan.days[0]!.stops[0]!;
  plan.days[0]!.stops.push({ ...first, id: "d1-s2", title: "Nishiki Market", category: "food" });
  const { calls } = routeFetch({
    [STREAM]: [() => streamFor(plan)],
    [REFINE]: [() => jsonResponse(makeItinerary("Relaxed Kyoto"))],
  });
  const user = await planTrip();
  await screen.findByRole("heading", { name: "Kyoto Food & Temples" });

  await user.click(screen.getByRole("button", { name: "Remove Fushimi Inari Shrine" }));
  expect(screen.queryByText(/Fushimi Inari Shrine/)).not.toBeInTheDocument();

  await user.click(screen.getByRole("button", { name: "Add more local food spots" }));
  await user.click(screen.getByRole("button", { name: "Update plan" }));

  expect(await screen.findByRole("heading", { name: "Relaxed Kyoto" })).toBeInTheDocument();
  const [body] = calls(REFINE);
  expect(body.instruction).toBe("Add more local food spots");
  // The server receives the plan as the user left it, with the removed stop gone.
  expect(body.itinerary.days[0].stops.map((s: { title: string }) => s.title)).toEqual(["Nishiki Market"]);
});

test("located stops appear on the map, and map and list select each other", async () => {
  routeFetch({
    [STREAM]: [() => streamFor(makeItinerary())],
    [LOCATE]: [
      () =>
        sseResponse([
          ["area", {}],
          ["point", { stop_id: "d1-s1", lat: 34.96, lng: 135.77 }],
          ["done", { found: 1, missing: 0 }],
        ]),
    ],
  });
  const user = await planTrip();

  const map = await screen.findByRole("region", { name: "Trip map" });
  const marker = await within(map).findByRole("button", { name: "Day 1, stop 1: Fushimi Inari Shrine" });
  await user.click(marker);
  expect(document.getElementById("stop-d1-s1")).toHaveAttribute("aria-current", "true");

  await user.click(screen.getByRole("button", { name: "Show Fushimi Inari Shrine on map" }));
  expect(document.getElementById("stop-d1-s1")).toHaveAttribute("aria-current", "true");
});
