import { render } from '@testing-library/react';
import { describe, expect, it, vi, afterEach } from 'vitest';

vi.hoisted(() => {
  if (typeof globalThis.WebGL2RenderingContext === 'undefined') {
    Object.defineProperty(globalThis, 'WebGL2RenderingContext', { value: class {} });
  }
  if (typeof globalThis.WebGLRenderingContext === 'undefined') {
    Object.defineProperty(globalThis, 'WebGLRenderingContext', { value: class {} });
  }
});

import { HullLayerController } from './HullLayerController';
import { NodeDiamondProgram } from './NodeDiamondProgram';
import { createLensAnimator, DEFAULT_LENS_DURATION_MS } from './lensAnimator';
import React, { StrictMode } from 'react';

vi.mock('@react-sigma/core', () => ({
  useSigma: vi.fn()
}));

vi.mock('sigma/utils', async (importOriginal) => {
  const actual = await importOriginal<typeof import('sigma/utils')>();
  return {
    ...actual,
    animateNodes: vi.fn(() => vi.fn()), // returns cancel callback
  };
});

import { useSigma } from '@react-sigma/core';
import { animateNodes } from 'sigma/utils';
import type Sigma from 'sigma';
import type { NodeDisplayData } from 'sigma/types';
import type Graph from 'graphology-types';

describe('HullLayerController (T-12)', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  describe('T-12a: HullLayerController rendering and lifecycle', () => {
    it('double-mounts in StrictMode cleanly and binds Sigma events on a real mutable canvases object', () => {
      const ctx = {
        save: vi.fn(),
        restore: vi.fn(),
        setTransform: vi.fn(),
        clearRect: vi.fn(),
        beginPath: vi.fn(),
        moveTo: vi.fn(),
        lineTo: vi.fn(),
        closePath: vi.fn(),
        fill: vi.fn(),
        stroke: vi.fn(),
        fillText: vi.fn(),
        canvas: { width: 100, height: 100 }
      };

      const sharedCanvases: Record<string, unknown> = {};

      const createCanvasContext = vi.fn((id: string) => {
        sharedCanvases[id] = { width: 100, height: 100, getContext: vi.fn(() => ctx) };
      });
      const killLayer = vi.fn((id: string) => {
        delete sharedCanvases[id];
      });

      const getCanvases = vi.fn(() => sharedCanvases);
      const getContainer = vi.fn().mockReturnValue({ offsetWidth: 100, offsetHeight: 100 });
      const resize = vi.fn();
      const graphToViewport = vi.fn().mockReturnValue({ x: 50, y: 50 });
      const on = vi.fn();
      const off = vi.fn();
      const scheduleRender = vi.fn();
      const createWebGLContext = vi.fn();

      const sigmaMock = {
        createCanvasContext,
        getCanvases,
        getContainer,
        resize,
        graphToViewport,
        on,
        off,
        killLayer,
        scheduleRender,
        createWebGLContext
      };
      
      vi.mocked(useSigma).mockReturnValue(sigmaMock as unknown as ReturnType<typeof useSigma>);

      const hulls = [
        { id: 'C0', label: 'C0', polygon: [{ x: 0, y: 0 }, { x: 10, y: 0 }, { x: 0, y: 10 }], centroid: { x: 3, y: 3 }, color: '#3b82f6' }
      ];

      const { unmount, rerender } = render(
        <StrictMode>
          <HullLayerController hulls={hulls} visible={true} />
        </StrictMode>
      );

      // In StrictMode: mount -> unmount -> mount.
      // So createCanvasContext is called, then killLayer, then createCanvasContext again.
      expect(createCanvasContext).toHaveBeenCalledWith('hulls', { beforeLayer: 'edges' });
      expect(createWebGLContext).not.toHaveBeenCalled();
      expect(resize).toHaveBeenCalledWith(true);
      expect(on).toHaveBeenCalledWith('afterRender', expect.any(Function));
      
      const afterRenderCb = [...on.mock.calls].reverse().find(c => c[0] === 'afterRender')![1];
      
      afterRenderCb();
      expect(ctx.save).toHaveBeenCalled();
      expect(ctx.setTransform).toHaveBeenCalledWith(1, 0, 0, 1, 0, 0);
      expect(ctx.clearRect).toHaveBeenCalledWith(0, 0, 100, 100);
      expect(graphToViewport).toHaveBeenCalled();
      expect(ctx.fill).toHaveBeenCalled();
      expect(ctx.stroke).toHaveBeenCalled();
      expect(ctx.fillText).toHaveBeenCalledWith('C0', 50, 50);
      expect(ctx.restore).toHaveBeenCalled();

      // Trigger prop change
      rerender(
        <StrictMode>
          <HullLayerController hulls={hulls} visible={false} />
        </StrictMode>
      );
      expect(scheduleRender).toHaveBeenCalled();

      unmount();
      expect(off).toHaveBeenCalledWith('afterRender', expect.any(Function));
      expect(killLayer).toHaveBeenCalledWith('hulls');
    });

    it('pre-existing hulls layer: unmount MUST NOT call killLayer', () => {
      const createCanvasContext = vi.fn();
      const getCanvases = vi.fn().mockReturnValue({ hulls: {} }); // pre-existing 'hulls'
      const getContainer = vi.fn().mockReturnValue({ offsetWidth: 100, offsetHeight: 100 });
      const resize = vi.fn();
      const on = vi.fn();
      const off = vi.fn();
      const killLayer = vi.fn();
      const scheduleRender = vi.fn();

      vi.mocked(useSigma).mockReturnValue({
        createCanvasContext, getCanvases, getContainer, resize, graphToViewport: vi.fn(),
        on, off, killLayer, scheduleRender, createWebGLContext: vi.fn()
      } as unknown as ReturnType<typeof useSigma>);

      const { unmount } = render(<HullLayerController hulls={[]} visible={true} />);
      expect(createCanvasContext).not.toHaveBeenCalled();

      unmount();
      expect(killLayer).not.toHaveBeenCalled();
    });

    it('skips resize(true) on 0x0 container', () => {
      const getContainer = vi.fn().mockReturnValue({ offsetWidth: 0, offsetHeight: 0 });
      const resize = vi.fn();
      vi.mocked(useSigma).mockReturnValue({
        createCanvasContext: vi.fn(),
        getCanvases: vi.fn().mockReturnValue({}),
        getContainer,
        resize,
        on: vi.fn(),
        off: vi.fn(),
        killLayer: vi.fn(),
        scheduleRender: vi.fn()
      } as unknown as ReturnType<typeof useSigma>);
      render(<HullLayerController hulls={[]} visible={true} />);
      expect(resize).not.toHaveBeenCalled();
    });

    it('recomputes live hulls from sigma.getGraph() coordinates on afterRender during animation/drag', () => {
      const ctx = {
        save: vi.fn(),
        restore: vi.fn(),
        setTransform: vi.fn(),
        clearRect: vi.fn(),
        beginPath: vi.fn(),
        moveTo: vi.fn(),
        lineTo: vi.fn(),
        closePath: vi.fn(),
        fill: vi.fn(),
        stroke: vi.fn(),
        fillText: vi.fn(),
        canvas: { width: 200, height: 200 },
      };
      const sharedCanvases: Record<string, unknown> = {};
      const nodeCoords = new Map<string, { x: number; y: number; community: string }>([
        ['n1', { x: 0, y: 0, community: 'C0' }],
        ['n2', { x: 10, y: 0, community: 'C0' }],
        ['n3', { x: 0, y: 10, community: 'C0' }],
      ]);
      const mockGraph = {
        nodes: () => Array.from(nodeCoords.keys()),
        getNodeAttribute: (id: string, attr: string) =>
          (nodeCoords.get(id) as Record<string, unknown> | undefined)?.[attr],
      };
      const on = vi.fn();
      const graphToViewport = vi.fn((pt: { x: number; y: number }) => ({ x: pt.x, y: pt.y }));

      vi.mocked(useSigma).mockReturnValue({
        createCanvasContext: vi.fn((id: string) => {
          sharedCanvases[id] = { width: 200, height: 200, getContext: vi.fn(() => ctx) };
        }),
        getCanvases: vi.fn(() => sharedCanvases),
        getContainer: vi.fn().mockReturnValue({ offsetWidth: 200, offsetHeight: 200 }),
        getGraph: vi.fn(() => mockGraph),
        resize: vi.fn(),
        graphToViewport,
        on,
        off: vi.fn(),
        killLayer: vi.fn(),
        scheduleRender: vi.fn(),
      } as unknown as ReturnType<typeof useSigma>);

      const computeLiveHulls = vi.fn((graph: { nodes: () => string[]; getNodeAttribute: (id: string, attr: string) => unknown }) => {
        const pts = graph.nodes().map((id) => ({
          x: graph.getNodeAttribute(id, 'x') as number,
          y: graph.getNodeAttribute(id, 'y') as number,
        }));
        return [{ id: 'C0', label: 'C0 · kargo', polygon: pts, centroid: pts[0], color: '#3b82f6' }];
      });

      render(<HullLayerController computeLiveHulls={computeLiveHulls as never} visible={true} />);
      const afterRenderCb = on.mock.calls.find((c) => c[0] === 'afterRender')![1];

      afterRenderCb();
      expect(computeLiveHulls).toHaveBeenCalledTimes(1);
      expect(ctx.fillText).toHaveBeenLastCalledWith('C0 · kargo', 0, 0);

      // Mutate live graph coordinates (simulating animateNodes RAF tick or node drag) without React rerender
      nodeCoords.set('n1', { x: 100, y: 50, community: 'C0' });
      afterRenderCb();
      expect(computeLiveHulls).toHaveBeenCalledTimes(2);
      expect(ctx.fillText).toHaveBeenLastCalledWith('C0 · kargo', 100, 50);
    });

    it('renders radial gradient halo, quadratic bezier hull, deterministic dust particles, and pill label on full 2D context', () => {
      const randomSpy = vi.spyOn(Math, 'random');
      const addColorStop = vi.fn();
      const gradMock = { addColorStop };
      const ctx = {
        save: vi.fn(),
        restore: vi.fn(),
        setTransform: vi.fn(),
        clearRect: vi.fn(),
        beginPath: vi.fn(),
        moveTo: vi.fn(),
        lineTo: vi.fn(),
        quadraticCurveTo: vi.fn(),
        closePath: vi.fn(),
        arc: vi.fn(),
        roundRect: vi.fn(),
        fillRect: vi.fn(),
        measureText: vi.fn(() => ({ width: 64 })),
        createRadialGradient: vi.fn(() => gradMock),
        fill: vi.fn(),
        stroke: vi.fn(),
        fillText: vi.fn(),
        canvas: { width: 400, height: 400 },
      };

      const sharedCanvases: Record<string, unknown> = {};
      const on = vi.fn();
      const off = vi.fn();
      const killLayer = vi.fn((id: string) => { delete sharedCanvases[id]; });

      vi.mocked(useSigma).mockReturnValue({
        createCanvasContext: vi.fn((id: string) => {
          sharedCanvases[id] = { width: 400, height: 400, getContext: vi.fn(() => ctx) };
        }),
        getCanvases: vi.fn(() => sharedCanvases),
        getContainer: vi.fn().mockReturnValue({ offsetWidth: 400, offsetHeight: 400 }),
        resize: vi.fn(),
        graphToViewport: vi.fn((pt: { x: number; y: number }) => ({ x: pt.x, y: pt.y })),
        on,
        off,
        killLayer,
        scheduleRender: vi.fn(),
        createWebGLContext: vi.fn(),
      } as unknown as ReturnType<typeof useSigma>);

      const hulls = [
        {
          id: 'C0',
          label: 'C0 · kargo',
          polygon: [{ x: 100, y: 100 }, { x: 200, y: 100 }, { x: 200, y: 200 }, { x: 100, y: 200 }],
          centroid: { x: 150, y: 150 },
          color: '#3b82f6',
        },
      ];

      const { unmount } = render(
        <StrictMode>
          <HullLayerController hulls={hulls} visible={true} />
        </StrictMode>,
      );

      const afterRenderCb = [...on.mock.calls].reverse().find((c) => c[0] === 'afterRender')![1];
      afterRenderCb();

      // Halo: radial gradient centered at centroid with 1.3x max polygon radius
      const expectedMaxR = Math.hypot(50, 50);
      expect(ctx.createRadialGradient).toHaveBeenCalledWith(150, 150, 0, 150, 150, expectedMaxR * 1.3);
      expect(addColorStop).toHaveBeenCalledWith(0, 'rgba(59, 130, 246, 0.22)');
      expect(addColorStop).toHaveBeenCalledWith(1, 'rgba(59, 130, 246, 0)');

      // Smooth quadratic rounded hull boundary (1 curve per polygon edge)
      expect(ctx.quadraticCurveTo).toHaveBeenCalledTimes(4);
      expect(ctx.lineTo).not.toHaveBeenCalled();

      // Deterministic dust particles (1 halo arc + 16 particle arcs, zero Math.random)
      expect(ctx.arc).toHaveBeenCalledTimes(17);
      expect(randomSpy).not.toHaveBeenCalled();

      // Dark-backed rounded pill label
      expect(ctx.measureText).toHaveBeenCalledWith('C0 · kargo');
      expect(ctx.roundRect).toHaveBeenCalledWith(150 - (64 + 16) / 2, 150 - 9, 80, 18, 9);
      expect(ctx.fillText).toHaveBeenCalledWith('C0 · kargo', 150, 150);

      unmount();
      expect(off).toHaveBeenCalledWith('afterRender', expect.any(Function));
      expect(killLayer).toHaveBeenCalledWith('hulls');
    });

    it('clears under identity transform, draws under Sigma HiDPI transform, and restores transform on throw', () => {
      const initialTransform = [2, 0, 0, 2, 0, 0];
      const transformStack: number[][] = [[...initialTransform]];
      const recorded: Array<{ op: string; matrix: number[] }> = [];
      const snap = (op: string) => recorded.push({ op, matrix: [...transformStack[transformStack.length - 1]] });
      let shouldThrowInFillText = false;

      const ctx = {
        save: vi.fn(() => { transformStack.push([...transformStack[transformStack.length - 1]]); }),
        restore: vi.fn(() => { if (transformStack.length > 1) transformStack.pop(); }),
        setTransform: vi.fn((a: number, b: number, c: number, d: number, e: number, f: number) => {
          transformStack[transformStack.length - 1] = [a, b, c, d, e, f];
        }),
        clearRect: vi.fn(() => snap('clearRect')),
        beginPath: vi.fn(),
        moveTo: vi.fn(),
        lineTo: vi.fn(),
        quadraticCurveTo: vi.fn(() => snap('quadraticCurveTo')),
        closePath: vi.fn(),
        arc: vi.fn(() => snap('arc')),
        roundRect: vi.fn(),
        fillRect: vi.fn(),
        measureText: vi.fn(() => ({ width: 48 })),
        createRadialGradient: vi.fn(() => {
          snap('createRadialGradient');
          return { addColorStop: vi.fn() };
        }),
        fill: vi.fn(),
        stroke: vi.fn(),
        fillText: vi.fn(() => {
          snap('fillText');
          if (shouldThrowInFillText) throw new Error('boom during fillText');
        }),
        canvas: { width: 800, height: 800 },
      };

      const sharedCanvases: Record<string, unknown> = {};
      const on = vi.fn();
      const mockGraph = { nodes: () => [], getNodeAttribute: vi.fn() };
      vi.mocked(useSigma).mockReturnValue({
        createCanvasContext: vi.fn((id: string) => {
          sharedCanvases[id] = { width: 800, height: 800, getContext: vi.fn(() => ctx) };
        }),
        getCanvases: vi.fn(() => sharedCanvases),
        getContainer: vi.fn().mockReturnValue({ offsetWidth: 400, offsetHeight: 400 }),
        getGraph: vi.fn(() => mockGraph),
        resize: vi.fn(),
        graphToViewport: vi.fn((pt: { x: number; y: number }) => ({ x: pt.x, y: pt.y })),
        on,
        off: vi.fn(),
        killLayer: vi.fn((id: string) => { delete sharedCanvases[id]; }),
        scheduleRender: vi.fn(),
      } as unknown as ReturnType<typeof useSigma>);

      const hull = {
        id: 'C0',
        label: 'C0 · kargo',
        polygon: [{ x: 100, y: 100 }, { x: 200, y: 100 }, { x: 200, y: 200 }, { x: 100, y: 200 }],
        centroid: { x: 150, y: 150 },
        color: '#3b82f6',
      };

      const { rerender, unmount } = render(<HullLayerController hulls={[hull]} visible={true} />);
      const afterRenderCb = [...on.mock.calls].reverse().find((c) => c[0] === 'afterRender')![1];

      // Normal HiDPI render: clear under identity, draw all ops under [2,0,0,2,0,0]
      afterRenderCb();
      expect(recorded.find((r) => r.op === 'clearRect')?.matrix).toEqual([1, 0, 0, 1, 0, 0]);
      for (const op of ['createRadialGradient', 'quadraticCurveTo', 'arc', 'fillText']) {
        const ops = recorded.filter((r) => r.op === op);
        expect(ops.length).toBeGreaterThan(0);
        for (const r of ops) expect(r.matrix).toEqual(initialTransform);
      }
      expect(transformStack).toEqual([initialTransform]);

      // Draw error inside try/finally restores transform stack cleanly
      shouldThrowInFillText = true;
      expect(() => afterRenderCb()).toThrow('boom during fillText');
      expect(transformStack).toEqual([initialTransform]);

      // Throwing computeLiveHulls after clearRect also leaves HiDPI transform intact
      rerender(
        <HullLayerController
          computeLiveHulls={() => { throw new Error('computeLiveHulls failed'); }}
          visible={true}
        />,
      );
      expect(() => afterRenderCb()).toThrow('computeLiveHulls failed');
      expect(transformStack).toEqual([initialTransform]);

      unmount();
    });
  });

  describe('T-12b: NodeDiamondProgram and lensAnimator', () => {
    it('NodeDiamondProgram getDefinition and processVisibleItem without error swallowing', () => {
      const glMock = {
        VERTEX_SHADER: 35633, FRAGMENT_SHADER: 35632, ARRAY_BUFFER: 34962, STATIC_DRAW: 35044,
        FLOAT: 5126, UNSIGNED_BYTE: 5121, TRIANGLES: 4,
        createShader: vi.fn(() => ({})), shaderSource: vi.fn(), compileShader: vi.fn(),
        getShaderParameter: vi.fn(() => true), createProgram: vi.fn(() => ({})),
        attachShader: vi.fn(), linkProgram: vi.fn(), getProgramParameter: vi.fn(() => true),
        createBuffer: vi.fn(() => ({})), bindBuffer: vi.fn(), bufferData: vi.fn(),
        getAttribLocation: vi.fn(() => 0), getUniformLocation: vi.fn(() => ({})),
        enableVertexAttribArray: vi.fn(), vertexAttribPointer: vi.fn(), useProgram: vi.fn(),
        deleteProgram: vi.fn(), deleteShader: vi.fn(), deleteBuffer: vi.fn()
      } as unknown as WebGLRenderingContext;

      const renderer = { getSettings: () => ({}) } as unknown as Sigma;
      const p = new NodeDiamondProgram(glMock, null as unknown as WebGLBuffer, renderer);
      
      const def = (p as unknown as { getDefinition: () => { VERTICES: number, CONSTANT_DATA: number[] | number[][] } }).getDefinition();
      expect(def.VERTICES).toBe(6);
      
      const pAny = p as unknown as { VERTEX_SHADER_SOURCE: string };
      expect(pAny.VERTEX_SHADER_SOURCE).toContain('PICKING_MODE');
      expect(pAny.VERTEX_SHADER_SOURCE).toContain('vec4 a_id');

      // Check exact CONSTANT_DATA shape depending on implementation (nested or flattened)
      const cdata = def.CONSTANT_DATA;
      if (Array.isArray(cdata[0])) {
        expect(cdata).toEqual([[0], [Math.PI / 2], [-Math.PI / 2], [Math.PI / 2], [Math.PI], [-Math.PI / 2]]);
      } else {
        expect(cdata).toEqual([0, Math.PI / 2, -Math.PI / 2, Math.PI / 2, Math.PI, -Math.PI / 2]);
      }
      
      const array = new Float32Array(20);
      const ctx = { array };
      NodeDiamondProgram.prototype.processVisibleItem.call(
        ctx, 0, 0, { x: 12, y: 34, size: 5, color: '#ff0000' } as unknown as NodeDisplayData
      );
      
      expect(array[0]).toBe(12);
      expect(array[1]).toBe(34);
      expect(array[2]).toBe(5);
    });

    it('createLensAnimator calls animateNodes with done wrapper, clamps duration 0 to 1, and does not mutate targets', () => {
      const cancelPrev = vi.fn();
      vi.mocked(animateNodes).mockReturnValue(cancelPrev as unknown as ReturnType<typeof animateNodes>);

      const graphMock = { hasNode: (id: string) => id !== 'n_missing' } as unknown as Graph;
      const originalTargets = { n1: { x: 1, y: 1 }, n_missing: { x: 2, y: 2 } };
      const targets = { ...originalTargets };
      
      const animator = createLensAnimator();
      
      animator.animate(graphMock, targets, { duration: 0 });
      expect(animateNodes).toHaveBeenCalledWith(
        graphMock,
        { n1: { x: 1, y: 1 } },
        expect.objectContaining({ duration: 1 }), // clamped
        expect.any(Function)
      );
      
      expect(targets).toEqual(originalTargets);
      
      const doneCb = vi.mocked(animateNodes).mock.calls[0][3] as () => void;
      
      // Simulate natural completion
      doneCb();
      
      animator.cancel();
      expect(cancelPrev).not.toHaveBeenCalled(); // cancelCallback was cleared by doneCb
    });

    it('createLensAnimator falls back to DEFAULT_LENS_DURATION_MS when duration is NaN or Infinity (T-16c)', () => {
      vi.mocked(animateNodes).mockClear();
      const graphMock = { hasNode: () => true } as unknown as Graph;
      const animator = createLensAnimator();

      animator.animate(graphMock, { n1: { x: 1, y: 1 } }, { duration: Number.NaN });
      expect(animateNodes).toHaveBeenLastCalledWith(
        graphMock,
        { n1: { x: 1, y: 1 } },
        expect.objectContaining({ duration: DEFAULT_LENS_DURATION_MS }),
        expect.any(Function),
      );

      animator.animate(graphMock, { n1: { x: 2, y: 2 } }, { duration: Number.POSITIVE_INFINITY });
      expect(animateNodes).toHaveBeenLastCalledWith(
        graphMock,
        { n1: { x: 2, y: 2 } },
        expect.objectContaining({ duration: DEFAULT_LENS_DURATION_MS }),
        expect.any(Function),
      );

      animator.animate(graphMock, { n1: { x: 3, y: 3 } }, { duration: Number.NEGATIVE_INFINITY });
      expect(animateNodes).toHaveBeenLastCalledWith(
        graphMock,
        { n1: { x: 3, y: 3 } },
        expect.objectContaining({ duration: DEFAULT_LENS_DURATION_MS }),
        expect.any(Function),
      );
    });
  });
});
