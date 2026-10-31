import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

// Vitest globals are off, so Testing Library can't register its own auto-cleanup.
afterEach(cleanup);

// Real Leaflet needs a browser layout engine; tests use a simple stand-in (see the file).
vi.mock("react-leaflet", () => import("./test/reactLeafletMock"));
