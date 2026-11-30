import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

// Vitest globals are off, so Testing Library can't register its own auto-cleanup.
afterEach(cleanup);

// The real map needs WebGL, which jsdom lacks; tests use a stand-in (see the file).
vi.mock("./lib/maplibre", () => import("./test/maplibreMock"));
