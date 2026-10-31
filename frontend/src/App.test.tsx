import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import App from "./App";
import { jsonResponse, makeItinerary, sseResponse, streamFor } from "./test/fixtures";

afterEach(() => vi.unstubAllGlobals());

test("plans a trip end to end and sends only the preferences that were set", async () => {
  const fetchMock = vi.fn().mockResolvedValue(streamFor(makeItinerary()));
  vi.stubGlobal("fetch", fetchMock);
  const user = userEvent.setup();
  render(<App />);

  await user.type(screen.getByLabelText("Describe your trip"), "Kyoto for food lovers");
  await user.type(screen.getByLabelText("Days"), "3");
  await user.selectOptions(screen.getByLabelText("Pace"), "relaxed");
  await user.click(screen.getByLabelText("food"));
  await user.click(screen.getByRole("button", { name: "Plan my trip" }));

  expect(await screen.findByRole("heading", { name: "Kyoto Food & Temples" })).toBeInTheDocument();
  expect(screen.getByText(/Fushimi Inari Shrine/)).toBeInTheDocument();
  expect(fetchMock.mock.calls[0]![0]).toBe("/api/itineraries/stream");
  expect(JSON.parse(fetchMock.mock.calls[0]![1].body)).toEqual({
    description: "Kyoto for food lovers",
    preferences: { interests: ["food"], days: 3, pace: "relaxed" },
  });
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
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(
      sseResponse([["start", {}], ["day", day], ["error", { error: { code: "upstream_error", message: "x" } }]]),
    )
    .mockResolvedValueOnce(streamFor(makeItinerary()));
  vi.stubGlobal("fetch", fetchMock);
  const user = userEvent.setup();
  render(<App />);

  await user.type(screen.getByLabelText("Describe your trip"), "Kyoto");
  await user.click(screen.getByRole("button", { name: "Plan my trip" }));
  expect(await screen.findByText("The AI service had a problem. Try again in a moment.")).toBeInTheDocument();
  expect(screen.getByRole("region", { name: "Itinerary preview" })).toHaveTextContent("Fushimi Inari Shrine");

  await user.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByRole("heading", { name: "Kyoto Food & Temples" })).toBeInTheDocument();
});

test("errors before streaming starts show the server's code", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse({ error: { code: "upstream_timeout", message: "x" } }, 504)));
  const user = userEvent.setup();
  render(<App />);
  await user.type(screen.getByLabelText("Describe your trip"), "Kyoto");
  await user.click(screen.getByRole("button", { name: "Plan my trip" }));
  expect(await screen.findByText("The AI took too long to answer. Try again.")).toBeInTheDocument();
});

test("a stop can be removed and the edited plan is refined", async () => {
  const plan = makeItinerary();
  const first = plan.days[0]!.stops[0]!;
  plan.days[0]!.stops.push({ ...first, id: "d1-s2", title: "Nishiki Market", category: "food" });
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(streamFor(plan))
    .mockResolvedValueOnce(jsonResponse(makeItinerary("Relaxed Kyoto")));
  vi.stubGlobal("fetch", fetchMock);
  const user = userEvent.setup();
  render(<App />);

  await user.type(screen.getByLabelText("Describe your trip"), "Kyoto");
  await user.click(screen.getByRole("button", { name: "Plan my trip" }));
  await screen.findByRole("heading", { name: "Kyoto Food & Temples" });

  await user.click(screen.getByRole("button", { name: "Remove Fushimi Inari Shrine" }));
  expect(screen.queryByText(/Fushimi Inari Shrine/)).not.toBeInTheDocument();

  await user.click(screen.getByRole("button", { name: "Add more local food spots" }));
  await user.click(screen.getByRole("button", { name: "Update plan" }));

  expect(await screen.findByRole("heading", { name: "Relaxed Kyoto" })).toBeInTheDocument();
  const body = JSON.parse(fetchMock.mock.calls[1]![1].body);
  expect(body.instruction).toBe("Add more local food spots");
  // The server receives the plan as the user left it, with the removed stop gone.
  expect(body.itinerary.days[0].stops.map((s: { title: string }) => s.title)).toEqual(["Nishiki Market"]);
});
