import { render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import App from "./App";

afterEach(() => {
  vi.unstubAllGlobals();
});

test("shows backend status from /api/health", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ status: "ok", llm_provider: "gemini", llm_configured: false })),
    ),
  );
  render(<App />);
  expect(await screen.findByText(/Backend: ok/)).toBeInTheDocument();
  expect(screen.getByText(/no API key/)).toBeInTheDocument();
});

test("shows an alert when the backend is unreachable", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("network")));
  render(<App />);
  expect(await screen.findByRole("alert")).toHaveTextContent("Backend not reachable.");
});
