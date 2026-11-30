import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

// Vitest globals are off, so Testing Library can't register its own auto-cleanup.
afterEach(cleanup);

// The real map needs WebGL, which jsdom lacks; tests use a stand-in (see the file).
vi.mock("./lib/maplibre", () => import("./test/maplibreMock"));

// jsdom has no IntersectionObserver; scroll-reveal animations need one. This stand-in reports
// every element as visible straight away, so revealed content is present in tests.
class VisibleIntersectionObserver {
  private callback: IntersectionObserverCallback;
  constructor(callback: IntersectionObserverCallback) {
    this.callback = callback;
  }
  observe(target: Element) {
    this.callback([{ isIntersecting: true, target, intersectionRatio: 1 } as IntersectionObserverEntry], this as never);
  }
  unobserve() { }
  disconnect() { }
  takeRecords() {
    return [];
  }
}
if (typeof window !== "undefined" && !("IntersectionObserver" in window)) {
  Object.assign(window, { IntersectionObserver: VisibleIntersectionObserver });
}