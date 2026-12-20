import "@testing-library/jest-dom";

// Minimal ResizeObserver polyfill required by Recharts ResponsiveContainer in jsdom.
if (typeof globalThis.ResizeObserver === "undefined") {
  class MockResizeObserver {
    observe() {}
    unobserve() {}
    disconnect() {}
  }
  globalThis.ResizeObserver = MockResizeObserver as unknown as typeof ResizeObserver;
}
