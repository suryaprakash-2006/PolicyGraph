import "@testing-library/jest-dom";

// Polyfill ResizeObserver for Recharts / React Flow inside jsdom
class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}

if (typeof window !== "undefined" && !("ResizeObserver" in window)) {
  // @ts-expect-error jsdom polyfill
  window.ResizeObserver = ResizeObserverStub;
}
