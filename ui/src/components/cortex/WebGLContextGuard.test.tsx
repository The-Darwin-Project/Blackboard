// BlackBoard/ui/src/components/cortex/WebGLContextGuard.test.tsx
// @ai-rules:
// 1. [Pattern]: Red-First ATDD specs for T-16a (3-canvas burst dedup, listener cleanup, bounded remounts)
//    and T-16b (WebGL probe, error boundary fallback, raw CSS cascade order).
// 2. [Constraint]: vi.hoisted() MUST shim WebGLRenderingContext & WebGL2RenderingContext constants before
//    importing CortexGraph or @sigma/* modules in jsdom.
import { render, screen, fireEvent, act } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import React, { useEffect, type ReactNode } from 'react';

vi.hoisted(() => {
  class WebGLContextStub {
    static readonly FLOAT = 5126;
    static readonly UNSIGNED_BYTE = 5121;
    static readonly TRIANGLES = 4;
    readonly FLOAT = 5126;
    readonly UNSIGNED_BYTE = 5121;
    readonly TRIANGLES = 4;
  }
  if (typeof globalThis.WebGL2RenderingContext === 'undefined') {
    Object.defineProperty(globalThis, 'WebGL2RenderingContext', {
      value: WebGLContextStub,
      configurable: true,
      writable: true,
    });
  }
  if (typeof globalThis.WebGLRenderingContext === 'undefined') {
    Object.defineProperty(globalThis, 'WebGLRenderingContext', {
      value: WebGLContextStub,
      configurable: true,
      writable: true,
    });
  }
});

const sigmaHarness = vi.hoisted(() => {
  const createCanvas = () => document.createElement('canvas');
  const canvases = {
    edges: createCanvas(),
    nodes: createCanvas(),
    hoverNodes: createCanvas(),
  };
  const sigmaMock = {
    getCanvases: vi.fn(() => canvases),
    getGraph: vi.fn(() => ({
      nodes: () => [],
      edges: () => [],
      hasNode: () => false,
      forEachNode: () => {},
      forEachEdge: () => {},
      order: 0,
      size: 0,
    })),
    getContainer: vi.fn(() => document.createElement('div')),
    getCamera: vi.fn(() => ({
      animate: vi.fn(),
      animatedZoom: vi.fn(),
      animatedUnzoom: vi.fn(),
      animatedReset: vi.fn(),
      getState: vi.fn(() => ({ x: 0.5, y: 0.5, ratio: 1, angle: 0 })),
    })),
    on: vi.fn(),
    off: vi.fn(),
    setSetting: vi.fn(),
    refresh: vi.fn(),
    scheduleRender: vi.fn(),
    resize: vi.fn(),
    createCanvasContext: vi.fn(),
    killLayer: vi.fn(),
    graphToViewport: vi.fn(() => ({ x: 0, y: 0 })),
    viewportToGraph: vi.fn(() => ({ x: 0, y: 0 })),
  };
  return {
    canvases,
    sigmaMock,
    throwOnMount: false,
    mountCount: 0,
    resetCanvases() {
      canvases.edges = createCanvas();
      canvases.nodes = createCanvas();
      canvases.hoverNodes = createCanvas();
    },
  };
});

vi.mock('@react-sigma/core', () => ({
  SigmaContainer: ({ children, className, style }: { children?: ReactNode; className?: string; style?: React.CSSProperties }) => {
    if (sigmaHarness.throwOnMount) {
      throw new TypeError("Cannot read properties of null (reading 'blendFunc')");
    }
    sigmaHarness.mountCount += 1;
    return (
      <div data-testid="sigma-container" className={className} style={style}>
        {children}
      </div>
    );
  },
  useSigma: () => sigmaHarness.sigmaMock,
  useLoadGraph: () => vi.fn(),
  useRegisterEvents: () => vi.fn(),
}));

import { WebGLContextGuard, WebGLErrorBoundary, WebGLFallbackCard } from './WebGLContextGuard';
import { probeWebGLAvailability } from './graphSync';
import { useWebGLRecovery } from './useWebGLRecovery';
import CortexGraph from './CortexGraph';

function dispatchBurst(canvases: { edges: HTMLCanvasElement; nodes: HTMLCanvasElement; hoverNodes: HTMLCanvasElement }) {
  const events = [canvases.edges, canvases.nodes, canvases.hoverNodes].map((canvas) => {
    const ev = new Event('webglcontextlost', { cancelable: true });
    canvas.dispatchEvent(ev);
    return ev;
  });
  return events;
}

describe('WebGLContextGuard & WebGL Resilience (T-16a / T-16b)', () => {
  beforeEach(() => {
    sigmaHarness.throwOnMount = false;
    sigmaHarness.mountCount = 0;
    sigmaHarness.resetCanvases();
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  describe('T-16a: WebGLContextGuard 3-canvas burst dedup & teardown', () => {
    it('listens on edges/nodes/hoverNodes, prevents default on all 3, and deduplicates a burst to 1 callback per mount', () => {
      const onContextLost = vi.fn();
      const { unmount } = render(<WebGLContextGuard onContextLost={onContextLost} />);

      const events = dispatchBurst(sigmaHarness.canvases);

      for (const ev of events) {
        expect(ev.defaultPrevented).toBe(true);
      }
      expect(onContextLost).toHaveBeenCalledTimes(1);

      // Additional event on same mount still suppresses default without double-firing callback
      const followUp = new Event('webglcontextlost', { cancelable: true });
      sigmaHarness.canvases.nodes.dispatchEvent(followUp);
      expect(followUp.defaultPrevented).toBe(true);
      expect(onContextLost).toHaveBeenCalledTimes(1);

      // Unmount detaches all 3 listeners cleanly before sigma.kill()
      unmount();
      const afterUnmount = dispatchBurst(sigmaHarness.canvases);
      for (const ev of afterUnmount) {
        expect(ev.defaultPrevented).toBe(false);
      }
      expect(onContextLost).toHaveBeenCalledTimes(1);
    });

    it('respects cooldownMs > 0 via timer and cancels pending callback on unmount (R2-3)', () => {
      vi.useFakeTimers();
      try {
        const onContextLost = vi.fn();
        const { unmount } = render(<WebGLContextGuard onContextLost={onContextLost} cooldownMs={500} />);

        dispatchBurst(sigmaHarness.canvases);
        expect(onContextLost).not.toHaveBeenCalled();

        vi.advanceTimersByTime(499);
        expect(onContextLost).not.toHaveBeenCalled();

        vi.advanceTimersByTime(1);
        expect(onContextLost).toHaveBeenCalledTimes(1);
        unmount();

        // Unmount before cooldown elapses cancels pending timer cleanly
        const onLostCancelled = vi.fn();
        const { unmount: unmountEarly } = render(
          <WebGLContextGuard onContextLost={onLostCancelled} cooldownMs={500} />,
        );
        dispatchBurst(sigmaHarness.canvases);
        unmountEarly();
        vi.advanceTimersByTime(1000);
        expect(onLostCancelled).not.toHaveBeenCalled();
      } finally {
        vi.useRealTimers();
      }
    });

    it('deletes lost layers from sigma.webGLContexts on kill while keeping healthy layers intact', () => {
      const listeners = new Map<string, Set<() => void>>();
      const mockSigma = sigmaHarness.sigmaMock as unknown as {
        webGLContexts?: Record<string, { isContextLost: () => boolean } | null | undefined>;
      };
      mockSigma.webGLContexts = {
        edges: { isContextLost: () => false },
        nodes: { isContextLost: () => false },
        hoverNodes: { isContextLost: () => true },
      };
      sigmaHarness.sigmaMock.on.mockImplementation((event: string, cb: () => void) => {
        const set = listeners.get(event) ?? new Set<() => void>();
        set.add(cb);
        listeners.set(event, set);
      });
      sigmaHarness.sigmaMock.off.mockImplementation((event: string, cb: () => void) => {
        listeners.get(event)?.delete(cb);
      });

      const onContextLost = vi.fn();
      const { unmount } = render(<WebGLContextGuard onContextLost={onContextLost} />);

      // Mark 'edges' lost via webglcontextlost even if isContextLost() still reports false
      sigmaHarness.canvases.edges.dispatchEvent(new Event('webglcontextlost', { cancelable: true }));
      for (const cb of listeners.get('kill') ?? []) cb();

      expect(mockSigma.webGLContexts.edges).toBeUndefined();
      expect(mockSigma.webGLContexts.hoverNodes).toBeUndefined();
      expect(mockSigma.webGLContexts.nodes).toBeDefined();

      unmount();
      expect(listeners.get('kill')?.size ?? 0).toBe(0);
      delete mockSigma.webGLContexts;
    });
  });

  describe('T-16b: probeWebGLAvailability', () => {
    it('returns false when canvas.getContext returns null', () => {
      vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null);
      expect(probeWebGLAvailability()).toBe(false);
    });

    it('returns true and immediately releases 3 simultaneous contexts via WEBGL_lose_context', () => {
      const loseContext = vi.fn();
      const getExtension = vi.fn((name: string) =>
        name === 'WEBGL_lose_context' ? { loseContext } : null,
      );
      vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
        getExtension,
      } as unknown as RenderingContext);

      expect(probeWebGLAvailability()).toBe(true);
      expect(getExtension).toHaveBeenCalledWith('WEBGL_lose_context');
      expect(loseContext).toHaveBeenCalledTimes(3);
    });

    it('returns false without calling loseContext when gl.isContextLost() is true', () => {
      const loseContext = vi.fn();
      const getExtension = vi.fn(() => ({ loseContext }));
      vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
        isContextLost: () => true,
        getExtension,
      } as unknown as RenderingContext);

      expect(probeWebGLAvailability()).toBe(false);
      expect(getExtension).not.toHaveBeenCalled();
      expect(loseContext).not.toHaveBeenCalled();
    });

    describe('T-14: 3-context simultaneous probe', () => {
      function trackCanvases() {
        const created: HTMLCanvasElement[] = [];
        const origCreateElement = document.createElement.bind(document);
        vi.spyOn(document, 'createElement').mockImplementation(
          (tagName: string, options?: ElementCreationOptions) => {
            const el = origCreateElement(tagName, options);
            if (tagName.toLowerCase() === 'canvas') created.push(el);
            return el;
          },
        );
        return created;
      }

      it('C4-2/C6-3: returns false and does not throw when gl.isContextLost() throws', () => {
        vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
          isContextLost: () => { throw new Error('isContextLost crashed'); },
          getExtension: vi.fn(),
        } as unknown as RenderingContext);

        expect(probeWebGLAvailability()).toBe(false);
      });

      it('C4-2/C6-3: returns true and does not throw when getExtension("WEBGL_lose_context").loseContext() throws, still releasing remaining contexts', () => {
        const created = trackCanvases();
        const loseSpies = [
          vi.fn(),
          vi.fn(() => { throw new Error('loseContext crashed'); }),
          vi.fn()
        ];
        const ctxByCanvas = new Map<HTMLCanvasElement, RenderingContext>();
        let seenCanvases = 0;

        vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockImplementation(function (
          this: HTMLCanvasElement,
        ) {
          if (ctxByCanvas.has(this)) return ctxByCanvas.get(this)!;
          seenCanvases += 1;
          const idx = seenCanvases - 1;
          const ctx = {
            isContextLost: () => false,
            getExtension: (name: string) =>
              name === 'WEBGL_lose_context' ? { loseContext: loseSpies[idx] } : null,
          } as unknown as RenderingContext;
          ctxByCanvas.set(this, ctx);
          return ctx;
        });

        expect(probeWebGLAvailability()).toBe(true);
        expect(created.length).toBe(3);
        expect(loseSpies[0]).toHaveBeenCalledTimes(1);
        expect(loseSpies[1]).toHaveBeenCalledTimes(1);
        expect(loseSpies[2]).toHaveBeenCalledTimes(1);
      });

      it('C4-2/C6-3: returns false and does not throw when context creation fails and loseContext() throws in finally', () => {
        const created = trackCanvases();
        const loseSpies = [
          vi.fn(() => { throw new Error('loseContext crashed'); }),
          vi.fn()
        ];
        const ctxByCanvas = new Map<HTMLCanvasElement, RenderingContext | null>();
        let seenCanvases = 0;

        vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockImplementation(function (
          this: HTMLCanvasElement,
        ) {
          if (ctxByCanvas.has(this)) return ctxByCanvas.get(this) as unknown as RenderingContext;
          seenCanvases += 1;
          const idx = seenCanvases - 1;
          if (idx === 2) {
            ctxByCanvas.set(this, null);
            return null as unknown as RenderingContext;
          }
          const ctx = {
            isContextLost: () => false,
            getExtension: (name: string) =>
              name === 'WEBGL_lose_context' ? { loseContext: loseSpies[idx] } : null,
          } as unknown as RenderingContext;
          ctxByCanvas.set(this, ctx);
          return ctx;
        });

        expect(probeWebGLAvailability()).toBe(false);
        expect(created.length).toBe(3);
        expect(loseSpies[0]).toHaveBeenCalledTimes(1);
        expect(loseSpies[1]).toHaveBeenCalledTimes(1);
      });

      it('creates 3 distinct canvases, returns true when all 3 succeed, and releases all 3', () => {
        const created = trackCanvases();
        const loseSpies = [vi.fn(), vi.fn(), vi.fn()];
        const ctxByCanvas = new Map<HTMLCanvasElement, RenderingContext>();
        let nextIdx = 0;

        vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockImplementation(function (
          this: HTMLCanvasElement,
        ) {
          let ctx = ctxByCanvas.get(this);
          if (!ctx) {
            const lose = loseSpies[nextIdx++];
            ctx = {
              isContextLost: () => false,
              getExtension: (name: string) =>
                name === 'WEBGL_lose_context' ? { loseContext: lose } : null,
            } as unknown as RenderingContext;
            ctxByCanvas.set(this, ctx);
          }
          return ctx;
        });

        expect(probeWebGLAvailability()).toBe(true);
        expect(created.length).toBe(3);
        expect(new Set(created).size).toBe(3);
        expect(loseSpies[0]).toHaveBeenCalledTimes(1);
        expect(loseSpies[1]).toHaveBeenCalledTimes(1);
        expect(loseSpies[2]).toHaveBeenCalledTimes(1);
      });

      it('returns false when 3rd context returns null and still releases contexts 1 and 2', () => {
        const created = trackCanvases();
        const loseSpies = [vi.fn(), vi.fn()];
        const ctxByCanvas = new Map<HTMLCanvasElement, RenderingContext | null>();
        let seenCanvases = 0;

        vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockImplementation(function (
          this: HTMLCanvasElement,
        ) {
          if (ctxByCanvas.has(this)) return ctxByCanvas.get(this) ?? null;
          seenCanvases += 1;
          if (seenCanvases >= 3) {
            ctxByCanvas.set(this, null);
            return null;
          }
          const lose = loseSpies[seenCanvases - 1];
          const ctx = {
            isContextLost: () => false,
            getExtension: (name: string) =>
              name === 'WEBGL_lose_context' ? { loseContext: lose } : null,
          } as unknown as RenderingContext;
          ctxByCanvas.set(this, ctx);
          return ctx;
        });

        expect(probeWebGLAvailability()).toBe(false);
        expect(created.length).toBe(3);
        expect(new Set(created).size).toBe(3);
        expect(loseSpies[0]).toHaveBeenCalledTimes(1);
        expect(loseSpies[1]).toHaveBeenCalledTimes(1);
      });

      it('returns false when 3rd context evicts 1st context and releases only non-lost contexts', () => {
        const created = trackCanvases();
        const loseSpies = [vi.fn(), vi.fn(), vi.fn()];
        let ctx1Lost = false;
        const ctxByCanvas = new Map<HTMLCanvasElement, RenderingContext>();
        let seenCanvases = 0;

        vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockImplementation(function (
          this: HTMLCanvasElement,
        ) {
          if (ctxByCanvas.has(this)) return ctxByCanvas.get(this)!;
          seenCanvases += 1;
          const idx = seenCanvases - 1;
          if (seenCanvases === 3) ctx1Lost = true;
          const ctx = {
            isContextLost: () => (idx === 0 ? ctx1Lost : false),
            getExtension: (name: string) =>
              name === 'WEBGL_lose_context' ? { loseContext: loseSpies[idx] } : null,
          } as unknown as RenderingContext;
          ctxByCanvas.set(this, ctx);
          return ctx;
        });

        expect(probeWebGLAvailability()).toBe(false);
        expect(created.length).toBe(3);
        expect(new Set(created).size).toBe(3);
        expect(loseSpies[0]).not.toHaveBeenCalled();
        expect(loseSpies[1]).toHaveBeenCalledTimes(1);
        expect(loseSpies[2]).toHaveBeenCalledTimes(1);
      });
    });
  });

  describe('T-16a & T-16b: CortexGraph fallback, ErrorBoundary, and bounded remounts', () => {
    const baseProps = {
      neurons: [],
      glowingIds: new Set<string>(),
      activeEvents: [],
      liveBatches: [],
      cooldownMs: 0,
    };

    it('renders dark #080d17 diagnostic card + Retry when WebGL is unavailable (gl === null)', () => {
      vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null);

      const { container } = render(<CortexGraph {...baseProps} />);

      expect(screen.queryByTestId('sigma-container')).toBeNull();
      expect(
        screen.getByText(/WebGL unavailable.*enable hardware acceleration or close unused WebGL tabs/i),
      ).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /retry/i })).toBeInTheDocument();
      expect(
        container.innerHTML.includes('#080d17') || container.innerHTML.includes('rgb(8, 13, 23)'),
      ).toBe(true);
    });

    it('catches SigmaContainer blendFunc crash in WebGLErrorBoundary and recovers on Retry', () => {
      const consoleErrorSpy = vi.spyOn(console, 'error').mockImplementation(() => {});
      const loseContext = vi.fn();
      vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
        getExtension: () => ({ loseContext }),
      } as unknown as RenderingContext);
      sigmaHarness.throwOnMount = true;

      const { container } = render(<CortexGraph {...baseProps} />);

      expect(screen.getByText('Restoring WebGL canvas…')).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /retry/i })).toBeInTheDocument();
      expect(
        container.innerHTML.includes('#080d17') || container.innerHTML.includes('rgb(8, 13, 23)'),
      ).toBe(true);

      // Recovery on Retry
      sigmaHarness.throwOnMount = false;
      fireEvent.click(screen.getByRole('button', { name: /retry/i }));
      expect(screen.getByTestId('sigma-container')).toBeInTheDocument();
      consoleErrorSpy.mockRestore();
    });

    it('caps remounts at MAX_REMOUNTS = 3 across repeated 3-canvas bursts and shows fallback banner', () => {
      const loseContext = vi.fn();
      vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
        getExtension: () => ({ loseContext }),
      } as unknown as RenderingContext);

      render(<CortexGraph {...baseProps} />);
      expect(sigmaHarness.mountCount).toBe(1);

      // 3 recoverable bursts -> each remounts SigmaContainer once (1 -> 2 -> 3 -> 4)
      for (let i = 1; i <= 3; i++) {
        act(() => {
          dispatchBurst(sigmaHarness.canvases);
        });
        expect(sigmaHarness.mountCount).toBe(1 + i);
      }

      // 4th burst exceeds MAX_REMOUNTS = 3 -> stops remounting and renders recovery banner + Retry
      act(() => {
        dispatchBurst(sigmaHarness.canvases);
      });
      expect(sigmaHarness.mountCount).toBe(4);
      expect(screen.queryByTestId('sigma-container')).toBeNull();
      expect(screen.getByRole('button', { name: /retry/i })).toBeInTheDocument();
    });

    it('WebGLErrorBoundary renders fallback directly when child throws', () => {
      const consoleErrorSpy = vi.spyOn(console, 'error').mockImplementation(() => {});
      const Explode = () => {
        throw new Error('blendFunc failed');
      };

      render(
        <WebGLErrorBoundary>
          <Explode />
        </WebGLErrorBoundary>,
      );

      expect(screen.getByText(/WebGL unavailable/i)).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /retry/i })).toBeInTheDocument();
      consoleErrorSpy.mockRestore();
    });

    it('shows restoring state without timers while hidden, then auto-remounts on wake', () => {
      vi.useFakeTimers();
      const origVis = Object.getOwnPropertyDescriptor(document, 'visibilityState');
      let visibilityState: DocumentVisibilityState = 'visible';
      Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => visibilityState });
      const getContextSpy = vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
        getExtension: () => ({ loseContext: vi.fn() }),
      } as unknown as RenderingContext);

      try {
        render(<CortexGraph {...baseProps} />);
        expect(sigmaHarness.mountCount).toBe(1);

        visibilityState = 'hidden';
        getContextSpy.mockReturnValue(null);
        act(() => { dispatchBurst(sigmaHarness.canvases); });

        expect(screen.queryByTestId('sigma-container')).toBeNull();
        expect(screen.getByText('Restoring WebGL canvas…')).toBeInTheDocument();
        const probesWhileHidden = getContextSpy.mock.calls.length;

        act(() => { vi.advanceTimersByTime(60_000); });
        expect(getContextSpy.mock.calls.length).toBe(probesWhileHidden);
        expect(sigmaHarness.mountCount).toBe(1);

        visibilityState = 'visible';
        getContextSpy.mockReturnValue({
          getExtension: () => ({ loseContext: vi.fn() }),
        } as unknown as RenderingContext);
        act(() => { document.dispatchEvent(new Event('visibilitychange')); });

        expect(screen.getByTestId('sigma-container')).toBeInTheDocument();
        expect(sigmaHarness.mountCount).toBe(2);
      } finally {
        if (origVis) Object.defineProperty(document, 'visibilityState', origVis);
        vi.useRealTimers();
      }
    });

    it('auto-recovers WebGLErrorBoundary via resetKey and stops after MAX_REMOUNTS persistent throws', () => {
      vi.useFakeTimers();
      const consoleErrorSpy = vi.spyOn(console, 'error').mockImplementation(() => {});
      vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
        getExtension: () => ({ loseContext: vi.fn() }),
      } as unknown as RenderingContext);

      try {
        sigmaHarness.throwOnMount = true;
        const { unmount } = render(<CortexGraph {...baseProps} />);
        expect(screen.getByText('Restoring WebGL canvas…')).toBeInTheDocument();
        expect(screen.getByRole('button', { name: /retry/i })).toBeInTheDocument();

        // Transient throw heals on first backoff probe (250ms)
        sigmaHarness.throwOnMount = false;
        act(() => { vi.advanceTimersByTime(250); });
        expect(screen.getByTestId('sigma-container')).toBeInTheDocument();
        unmount();

        // Persistent throws stop after MAX_REMOUNTS = 3 retries
        sigmaHarness.throwOnMount = true;
        const probeSpy = vi.spyOn(HTMLCanvasElement.prototype, 'getContext');
        render(<CortexGraph {...baseProps} />);
        const initialProbes = probeSpy.mock.calls.length;
        act(() => { vi.advanceTimersByTime(250); });
        act(() => { vi.advanceTimersByTime(500); });
        act(() => { vi.advanceTimersByTime(1000); });
        const afterCapProbes = probeSpy.mock.calls.length;
        expect(afterCapProbes).toBeGreaterThan(initialProbes);
        act(() => { vi.advanceTimersByTime(30_000); });
        expect(probeSpy.mock.calls.length).toBe(afterCapProbes);
        expect(screen.getByText(/WebGL unavailable/i)).toBeInTheDocument();
      } finally {
        consoleErrorSpy.mockRestore();
        vi.useRealTimers();
      }
    });

    it('resets remountCount after STABLE_RESET_MS so 4+ spaced sleep/wake cycles recover cleanly', () => {
      vi.useFakeTimers();
      vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
        getExtension: () => ({ loseContext: vi.fn() }),
      } as unknown as RenderingContext);

      try {
        render(<CortexGraph {...baseProps} />);
        expect(sigmaHarness.mountCount).toBe(1);

        for (let cycle = 1; cycle <= 5; cycle++) {
          const before = sigmaHarness.mountCount;
          act(() => { dispatchBurst(sigmaHarness.canvases); });
          expect(sigmaHarness.mountCount).toBe(before + 1);
          expect(screen.getByTestId('sigma-container')).toBeInTheDocument();
          act(() => { vi.advanceTimersByTime(10_000); });
        }
      } finally {
        vi.useRealTimers();
      }
    });

    it('recovers from !webglOk when window focus fires and WebGL becomes available', () => {
      const getContextSpy = vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null);
      render(<CortexGraph {...baseProps} />);
      expect(screen.queryByTestId('sigma-container')).toBeNull();

      getContextSpy.mockReturnValue({ getExtension: () => ({ loseContext: vi.fn() }) } as unknown as RenderingContext);
      act(() => { window.dispatchEvent(new Event('focus')); });
      expect(screen.getByTestId('sigma-container')).toBeInTheDocument();
    });

    it('cancels STABLE_RESET_MS when webglcontextlost starts inside 10s before cooldownMs completes', () => {
      vi.useFakeTimers();
      vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
        getExtension: () => ({ loseContext: vi.fn() }),
      } as unknown as RenderingContext);

      try {
        render(<CortexGraph {...baseProps} cooldownMs={500} />);
        // Drive remountCount to 3 (1 -> 2 -> 3)
        for (let i = 0; i < 3; i++) {
          act(() => { dispatchBurst(sigmaHarness.canvases); vi.advanceTimersByTime(500); });
        }
        expect(screen.getByTestId('sigma-container')).toBeInTheDocument();

        // Advance to 9,800ms, then start 4th loss burst (cooldown finishes at 10,300ms > 10,000ms)
        act(() => { vi.advanceTimersByTime(9_800); });
        act(() => { dispatchBurst(sigmaHarness.canvases); });
        act(() => { vi.advanceTimersByTime(500); });

        // Stable reset must NOT have fired at 10,000ms; 4th loss exceeds MAX_REMOUNTS = 3
        expect(screen.queryByTestId('sigma-container')).toBeNull();
        expect(screen.getByText(/WebGL unavailable/i)).toBeInTheDocument();
      } finally {
        vi.useRealTimers();
      }
    });

    it('changing cooldownMs mid-cooldown does not cancel pending callback or forget lostLayers', () => {
      vi.useFakeTimers();
      const listeners = new Map<string, Set<() => void>>();
      const mockSigma = sigmaHarness.sigmaMock as unknown as {
        webGLContexts?: Record<string, { isContextLost: () => boolean }>;
      };
      mockSigma.webGLContexts = {
        edges: { isContextLost: () => false },
        nodes: { isContextLost: () => false },
      };
      sigmaHarness.sigmaMock.on.mockImplementation((event: string, cb: () => void) => {
        const set = listeners.get(event) ?? new Set<() => void>();
        set.add(cb);
        listeners.set(event, set);
      });
      sigmaHarness.sigmaMock.off.mockImplementation((event: string, cb: () => void) => {
        listeners.get(event)?.delete(cb);
      });

      try {
        const onContextLost = vi.fn();
        const { rerender, unmount } = render(<WebGLContextGuard onContextLost={onContextLost} cooldownMs={500} />);
        sigmaHarness.canvases.edges.dispatchEvent(new Event('webglcontextlost', { cancelable: true }));

        rerender(<WebGLContextGuard onContextLost={onContextLost} cooldownMs={1000} />);
        vi.advanceTimersByTime(500);
        expect(onContextLost).toHaveBeenCalledTimes(1);

        for (const cb of listeners.get('kill') ?? []) cb();
        expect(mockSigma.webGLContexts.edges).toBeUndefined();
        expect(mockSigma.webGLContexts.nodes).toBeDefined();
        unmount();
      } finally {
        delete mockSigma.webGLContexts;
        vi.useRealTimers();
      }
    });

    it('schedules full backoff sequence starting at 250ms after an immediate wake probe fails', () => {
      vi.useFakeTimers();
      const origVis = Object.getOwnPropertyDescriptor(document, 'visibilityState');
      let visibilityState: DocumentVisibilityState = 'visible';
      Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => visibilityState });
      const getContextSpy = vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
        getExtension: () => ({ loseContext: vi.fn() }),
      } as unknown as RenderingContext);

      try {
        render(<CortexGraph {...baseProps} />);
        visibilityState = 'hidden';
        getContextSpy.mockReturnValue(null);
        act(() => { dispatchBurst(sigmaHarness.canvases); });

        // Wake while WebGL is still unavailable -> immediate probe(0) fails, next attempt at 250ms
        visibilityState = 'visible';
        getContextSpy.mockClear();
        act(() => { document.dispatchEvent(new Event('visibilitychange')); });
        const afterWake = getContextSpy.mock.calls.length;
        expect(afterWake).toBeGreaterThan(0);

        act(() => { vi.advanceTimersByTime(249); });
        expect(getContextSpy.mock.calls.length).toBe(afterWake);

        getContextSpy.mockReturnValue({ getExtension: () => ({ loseContext: vi.fn() }) } as unknown as RenderingContext);
        act(() => { vi.advanceTimersByTime(1); });
        expect(screen.getByTestId('sigma-container')).toBeInTheDocument();
      } finally {
        if (origVis) Object.defineProperty(document, 'visibilityState', origVis);
        vi.useRealTimers();
      }
    });

    it('T-1: Given a healthy graph in a backgrounded tab, When evicted 5 consecutive times while hidden and woken each time, Then auto-recovers every time without exhausting MAX_REMOUNTS', () => {
      const origVis = Object.getOwnPropertyDescriptor(document, 'visibilityState');
      let visibilityState: DocumentVisibilityState = 'visible';
      Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => visibilityState });
      vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
        getExtension: () => ({ loseContext: vi.fn() }),
      } as unknown as RenderingContext);

      try {
        render(<CortexGraph {...baseProps} />);
        expect(sigmaHarness.mountCount).toBe(1);

        for (let cycle = 1; cycle <= 5; cycle++) {
          visibilityState = 'hidden';
          act(() => { dispatchBurst(sigmaHarness.canvases); });
          expect(screen.queryByTestId('sigma-container')).toBeNull();
          expect(screen.getByText('Restoring WebGL canvas…')).toBeInTheDocument();

          visibilityState = 'visible';
          act(() => { document.dispatchEvent(new Event('visibilitychange')); });
          expect(screen.getByTestId('sigma-container')).toBeInTheDocument();
          expect(sigmaHarness.mountCount).toBe(1 + cycle);
        }
      } finally {
        if (origVis) Object.defineProperty(document, 'visibilityState', origVis);
      }
    });

    it('T-2: Given context loss starts while hidden with 500ms cooldown and tab wakes at 200ms, When cooldown elapses at 500ms, Then eviction does not burn the visible crash budget', () => {
      vi.useFakeTimers();
      const origVis = Object.getOwnPropertyDescriptor(document, 'visibilityState');
      let visibilityState: DocumentVisibilityState = 'visible';
      Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => visibilityState });
      vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
        getExtension: () => ({ loseContext: vi.fn() }),
      } as unknown as RenderingContext);

      try {
        render(<CortexGraph {...baseProps} cooldownMs={500} />);
        expect(sigmaHarness.mountCount).toBe(1);

        // Burn all 3 visible remounts (remountCount reaches MAX_REMOUNTS = 3; elapsed 1500ms << STABLE_RESET_MS)
        for (let i = 1; i <= 3; i++) {
          act(() => {
            dispatchBurst(sigmaHarness.canvases);
            vi.advanceTimersByTime(500);
          });
          expect(sigmaHarness.mountCount).toBe(1 + i);
        }
        expect(screen.getByTestId('sigma-container')).toBeInTheDocument();

        // 4th loss starts while hidden at t=0, wakes at t=200ms, cooldown ends at t=500ms
        visibilityState = 'hidden';
        act(() => { dispatchBurst(sigmaHarness.canvases); });
        act(() => { vi.advanceTimersByTime(200); });
        visibilityState = 'visible';
        act(() => { document.dispatchEvent(new Event('visibilitychange')); });
        act(() => { vi.advanceTimersByTime(300); });

        // Still classified as background eviction -> recovers without exhausting crash budget
        expect(screen.getByTestId('sigma-container')).toBeInTheDocument();
        expect(sigmaHarness.mountCount).toBe(5);

        // Next visible loss pushes remountCount from 3 -> 4 (proving budget stayed at 3, not reset to 0)
        act(() => {
          dispatchBurst(sigmaHarness.canvases);
          vi.advanceTimersByTime(500);
        });
        expect(screen.queryByTestId('sigma-container')).toBeNull();
        expect(screen.getByText(/WebGL unavailable/i)).toBeInTheDocument();
      } finally {
        if (origVis) Object.defineProperty(document, 'visibilityState', origVis);
        vi.useRealTimers();
      }
    });

    it('T-3: Given 4 visible losses latch fallback while WebGL probe passes, When window merely focuses it stays latched; When tab hides and wakes it performs exactly 1 bounded recovery attempt', () => {
      const origVis = Object.getOwnPropertyDescriptor(document, 'visibilityState');
      let visibilityState: DocumentVisibilityState = 'visible';
      Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => visibilityState });
      vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
        getExtension: () => ({ loseContext: vi.fn() }),
      } as unknown as RenderingContext);

      try {
        render(<CortexGraph {...baseProps} />);
        expect(sigmaHarness.mountCount).toBe(1);

        // 4 visible bursts latch fallback while webglOk remains true (1 -> 2 -> 3 -> 4, then latched)
        for (let i = 1; i <= 4; i++) {
          act(() => { dispatchBurst(sigmaHarness.canvases); });
        }
        expect(sigmaHarness.mountCount).toBe(4);
        expect(screen.queryByTestId('sigma-container')).toBeNull();
        expect(screen.getByText(/WebGL unavailable/i)).toBeInTheDocument();

        // Bare window.focus while visible must NOT unlatch or trigger a crash-storm
        act(() => { window.dispatchEvent(new Event('focus')); });
        expect(sigmaHarness.mountCount).toBe(4);
        expect(screen.queryByTestId('sigma-container')).toBeNull();

        // visibilitychange while still visible (no real hide->visible cycle) must NOT unlatch
        act(() => { document.dispatchEvent(new Event('visibilitychange')); });
        expect(sigmaHarness.mountCount).toBe(4);
        expect(screen.queryByTestId('sigma-container')).toBeNull();

        // Real hide -> visible cycle grants exactly 1 bounded recovery attempt (remountCount = MAX_REMOUNTS)
        visibilityState = 'hidden';
        act(() => { document.dispatchEvent(new Event('visibilitychange')); });
        visibilityState = 'visible';
        act(() => { document.dispatchEvent(new Event('visibilitychange')); });
        expect(screen.getByTestId('sigma-container')).toBeInTheDocument();
        expect(sigmaHarness.mountCount).toBe(5);

        // Failing once more re-latches cleanly (does NOT reset to 0 for another 3-crash storm)
        act(() => { dispatchBurst(sigmaHarness.canvases); });
        expect(sigmaHarness.mountCount).toBe(5);
        expect(screen.queryByTestId('sigma-container')).toBeNull();
        expect(screen.getByText(/WebGL unavailable/i)).toBeInTheDocument();
      } finally {
        if (origVis) Object.defineProperty(document, 'visibilityState', origVis);
      }
    });

    it('C1-3: Given latched fallback (webglOk=true), When hiding and waking while WebGL probe returns false, Then does not unlatch or trigger remount', () => {
      const origVis = Object.getOwnPropertyDescriptor(document, 'visibilityState');
      let visibilityState: DocumentVisibilityState = 'visible';
      Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => visibilityState });
      const getContextSpy = vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
        getExtension: () => ({ loseContext: vi.fn() }),
      } as unknown as RenderingContext);

      try {
        render(<CortexGraph {...baseProps} />);
        expect(sigmaHarness.mountCount).toBe(1);

        // Latch it
        for (let i = 1; i <= 4; i++) {
          act(() => { dispatchBurst(sigmaHarness.canvases); });
        }
        expect(sigmaHarness.mountCount).toBe(4);
        expect(screen.queryByTestId('sigma-container')).toBeNull();

        // Now probe returns false
        getContextSpy.mockReturnValue(null);

        // Hide and wake
        visibilityState = 'hidden';
        act(() => { document.dispatchEvent(new Event('visibilitychange')); });
        visibilityState = 'visible';
        act(() => { document.dispatchEvent(new Event('visibilitychange')); });

        expect(sigmaHarness.mountCount).toBe(4); // No remount
        expect(screen.queryByTestId('sigma-container')).toBeNull();
        expect(screen.getByText(/WebGL unavailable/i)).toBeInTheDocument();
      } finally {
        if (origVis) Object.defineProperty(document, 'visibilityState', origVis);
      }
    });
  });

  describe('useWebGLRecovery: retryFailCount tracking', () => {
    it('starts at 0, increments on each failed handleRetry(), and resets to 0 on successful retry or auto-recovery', () => {
      type RecoveryWithRetryCount = ReturnType<typeof useWebGLRecovery> & { retryFailCount?: number };
      let latestHook!: RecoveryWithRetryCount;
      function RecoveryHarness() {
        const hook = useWebGLRecovery() as RecoveryWithRetryCount;
        useEffect(() => { latestHook = hook; });
        return null;
      }

      const getContextSpy = vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null);
      const { unmount } = render(<RecoveryHarness />);

      expect(latestHook.webglOk).toBe(false);
      expect(latestHook.retryFailCount).toBe(0);

      act(() => { latestHook.handleRetry(); });
      expect(latestHook.webglOk).toBe(false);
      expect(latestHook.retryFailCount).toBe(1);

      act(() => { latestHook.handleRetry(); });
      expect(latestHook.webglOk).toBe(false);
      expect(latestHook.retryFailCount).toBe(2);

      // Successful manual retry resets retryFailCount to 0
      getContextSpy.mockReturnValue({ getExtension: () => ({ loseContext: vi.fn() }) } as unknown as RenderingContext);
      act(() => { latestHook.handleRetry(); });
      expect(latestHook.webglOk).toBe(true);
      expect(latestHook.retryFailCount).toBe(0);
      unmount();

      // Auto-recovery via focus when !webglOk also resets retryFailCount to 0
      getContextSpy.mockReturnValue(null);
      render(<RecoveryHarness />);
      act(() => { latestHook.handleRetry(); });
      expect(latestHook.retryFailCount).toBe(1);

      getContextSpy.mockReturnValue({ getExtension: () => ({ loseContext: vi.fn() }) } as unknown as RenderingContext);
      act(() => { window.dispatchEvent(new Event('focus')); });
      expect(latestHook.webglOk).toBe(true);
      expect(latestHook.retryFailCount).toBe(0);
    });

    it('recovers directly inside handleContextLost() and re-arms stable timer without visibilitychange', () => {
      vi.useFakeTimers();
      const origVis = Object.getOwnPropertyDescriptor(document, 'visibilityState');
      let visibilityState: DocumentVisibilityState = 'visible';
      Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => visibilityState });
      vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
        getExtension: () => ({ loseContext: vi.fn() }),
      } as unknown as RenderingContext);

      try {
        let latestHook!: ReturnType<typeof useWebGLRecovery>;
        function RecoveryHarness() {
          const hook = useWebGLRecovery();
          useEffect(() => { latestHook = hook; });
          return null;
        }

        render(<RecoveryHarness />);

        act(() => {
          latestHook.cancelStableReset();
          latestHook.handleContextLost();
        });
        
        expect(latestHook.remountCount).toBe(1);
        const initialKey = latestHook.remountKey;

        visibilityState = 'hidden';
        act(() => { latestHook.cancelStableReset(); });
        visibilityState = 'visible';
        
        act(() => { latestHook.handleContextLost(); });
        
        expect(latestHook.remountCount).toBe(1);
        expect(latestHook.remountKey).toBeGreaterThan(initialKey);

        act(() => { vi.advanceTimersByTime(10_000); });
        
        expect(latestHook.remountCount).toBe(0);
      } finally {
        if (origVis) Object.defineProperty(document, 'visibilityState', origVis);
        vi.useRealTimers();
      }
    });
  });

  describe('T-4 & T-5: Actionable WebGLFallbackCard hints and Retry status feedback (D-5)', () => {
    const baseProps = {
      neurons: [],
      glowingIds: new Set<string>(),
      activeEvents: [],
      liveBatches: [],
      cooldownMs: 0,
    };

    it('T-4: Given WebGL is disabled, When opening Cortex, Then shows primary message plus non-link chrome://gpu and chrome://restart <code> hints (hidden while recovering)', () => {
      vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null);

      const { container, unmount } = render(<CortexGraph {...baseProps} />);

      expect(
        screen.getByText(/WebGL unavailable.*enable hardware acceleration or close unused WebGL tabs/i),
      ).toBeInTheDocument();

      const codeTexts = Array.from(container.querySelectorAll('code')).map((el) => el.textContent?.trim());
      expect(codeTexts).toContain('chrome://gpu');
      expect(codeTexts).toContain('chrome://restart');

      const chromeLinks = Array.from(container.querySelectorAll('a')).filter((el) =>
        (el.getAttribute('href') ?? '').toLowerCase().startsWith('chrome://'),
      );
      expect(chromeLinks).toHaveLength(0);
      expect(screen.queryByRole('status')).toBeNull();
      unmount();

      // Hints are hidden while recovering
      const { container: recoveringContainer } = render(<WebGLFallbackCard recovering />);
      const recoveringCodes = Array.from(recoveringContainer.querySelectorAll('code')).map((el) =>
        el.textContent?.trim(),
      );
      expect(recoveringCodes).not.toContain('chrome://gpu');
      expect(recoveringCodes).not.toContain('chrome://restart');
    });

    it('T-5: Given WebGL remains unavailable, When clicking Retry twice, Then shows polite role="status" feedback with incremented count and chrome://restart; When WebGL returns and Retry is clicked, Then status clears and graph mounts', () => {
      const getContextSpy = vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null);

      render(<CortexGraph {...baseProps} />);
      expect(screen.queryByTestId('sigma-container')).toBeNull();
      expect(screen.queryByRole('status')).toBeNull();

      // 1st failed Retry
      fireEvent.click(screen.getByRole('button', { name: /retry/i }));
      const status1 = screen.getByRole('status');
      expect(status1).toBeInTheDocument();
      expect(status1.getAttribute('aria-live')).toBe('polite');
      expect(status1.textContent).toMatch(/still unavailable/i);
      expect(status1.textContent).toMatch(/\b1\b/);
      expect(status1.textContent).toMatch(/chrome:\/\/restart/i);

      // 2nd failed Retry
      fireEvent.click(screen.getByRole('button', { name: /retry/i }));
      const status2 = screen.getByRole('status');
      expect(status2).toBeInTheDocument();
      expect(status2.getAttribute('aria-live')).toBe('polite');
      expect(status2.textContent).toMatch(/still unavailable/i);
      expect(status2.textContent).toMatch(/\b2\b/);
      expect(status2.textContent).toMatch(/chrome:\/\/restart/i);

      // WebGL becomes available -> Retry clears status and mounts SigmaContainer
      getContextSpy.mockReturnValue({
        getExtension: () => ({ loseContext: vi.fn() }),
      } as unknown as RenderingContext);
      fireEvent.click(screen.getByRole('button', { name: /retry/i }));
      expect(screen.getByTestId('sigma-container')).toBeInTheDocument();
      expect(screen.queryByRole('status')).toBeNull();
      expect(screen.queryByText(/WebGL unavailable/i)).toBeNull();
    });
  });

  describe('T-16b: Raw CSS cascade order (index.css & main.tsx)', () => {
    it('declares --sigma-background-color: #080d17 on :root, .react-sigma in index.css', () => {
      const indexCssPath = resolve(__dirname, '../../index.css');
      const css = readFileSync(indexCssPath, 'utf-8');
      expect(css).toMatch(/:root\s*,\s*\.react-sigma[\s\S]*?--sigma-background-color:\s*#080d17/i);
    });

    it('imports @react-sigma/core/lib/style.css BEFORE ./index.css in main.tsx', () => {
      const mainTsxPath = resolve(__dirname, '../../main.tsx');
      const src = readFileSync(mainTsxPath, 'utf-8');
      const sigmaIdx = src.indexOf('@react-sigma/core/lib/style.css');
      const indexIdx = src.indexOf('./index.css');
      expect(sigmaIdx).toBeGreaterThan(-1);
      expect(indexIdx).toBeGreaterThan(-1);
      expect(sigmaIdx).toBeLessThan(indexIdx);
    });
  });
});
