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
  await user.click(within(screen.getByRole("group", { name: "Pace" })).getByLabelText("Relaxed"));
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

test("with a start date, days show weather and rain can trigger a weather-aware refine", async () => {
  const startDate = new Date(Date.now() + 2 * 86_400_000).toISOString().slice(0, 10);
  const suggestion = "Adjust the plan for this weather forecast. Day 1: light rain.";
  const { calls } = routeFetch({
    [STREAM]: [() => streamFor(makeItinerary())],
    "/api/itineraries/weather": [
      () =>
        jsonResponse({
          destination: "Kyoto, Japan",
          suggestion,
          days: [
            {
              day_id: "d1",
              day_number: 1,
              date: startDate,
              source: "forecast",
              summary: "Light rain",
              kind: "rain",
              temp_max: 19.6,
              temp_min: 12.2,
              precipitation_mm: 7.5,
              precipitation_probability: 98,
              wet: true,
              outdoor_stops: ["Fushimi Inari Shrine"],
            },
          ],
        }),
    ],
    [REFINE]: [() => jsonResponse(makeItinerary("Rain-proof Kyoto"))],
  });
  const user = userEvent.setup();
  render(<App />);

  await user.type(screen.getByLabelText("Describe your trip"), "Kyoto");
  // Date inputs take the value as typed in ISO form.
  await user.type(screen.getByLabelText("Start date"), startDate);
  await user.click(screen.getByRole("button", { name: "Plan my trip" }));

  const badge = await screen.findByTestId("weather-d1");
  expect(badge).toHaveTextContent("Light rain · 98% · 12–20°C");
  expect(badge).toHaveTextContent("Outdoor plans at risk");
  expect(calls("/api/itineraries/weather")[0].start_date).toBe(startDate);

  await user.click(screen.getByRole("button", { name: "Adjust plan for the weather" }));
  expect(await screen.findByRole("heading", { name: "Rain-proof Kyoto" })).toBeInTheDocument();
  expect(calls(REFINE)[0].instruction).toBe(suggestion);
});

test("without a start date no weather is requested", async () => {
  const { calls } = routeFetch({ [STREAM]: [() => streamFor(makeItinerary())] });
  await planTrip();
  await screen.findByRole("heading", { name: "Kyoto Food & Temples" });
  expect(calls("/api/itineraries/weather")).toEqual([]);
  expect(screen.queryByRole("region", { name: "Weather advice" })).not.toBeInTheDocument();
});
