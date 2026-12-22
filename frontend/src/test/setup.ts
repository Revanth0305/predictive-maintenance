import '@testing-library/jest-dom/vitest';

// Minimal ResizeObserver mock for Recharts under jsdom
class ResizeObserverMock {
  observe() {}
  unobserve() {}
  disconnect() {}
}

globalThis.ResizeObserver = ResizeObserverMock as unknown as typeof ResizeObserver;
