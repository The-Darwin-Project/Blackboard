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
import React, { type ReactNode } from 'react';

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

import { WebGLContextGuard, WebGLErrorBoundary } from './WebGLContextGuard';
import { probeWebGLAvailability } from './graphSync';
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
  });

  describe('T-16b: probeWebGLAvailability', () => {
    it('returns false when canvas.getContext returns null', () => {
      vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null);
      expect(probeWebGLAvailability()).toBe(false);
    });

    it('returns true and immediately releases context via WEBGL_lose_context', () => {
      const loseContext = vi.fn();
      const getExtension = vi.fn((name: string) =>
        name === 'WEBGL_lose_context' ? { loseContext } : null,
      );
      vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
        getExtension,
      } as unknown as RenderingContext);

      expect(probeWebGLAvailability()).toBe(true);
      expect(getExtension).toHaveBeenCalledWith('WEBGL_lose_context');
      expect(loseContext).toHaveBeenCalledTimes(1);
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

      expect(
        screen.getByText(/WebGL unavailable.*enable hardware acceleration or close unused WebGL tabs/i),
      ).toBeInTheDocument();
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
