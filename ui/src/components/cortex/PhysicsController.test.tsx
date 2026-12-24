// BlackBoard/ui/src/components/cortex/PhysicsController.test.tsx
// @ai-rules:
// 1. [Pattern]: Unit tests for PhysicsController RAF loop, pinning, lens-transition pause,
//    visibilitychange safety, and StrictMode cleanup.
import { StrictMode, createRef } from 'react';
import { render, cleanup } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { MultiGraph } from 'graphology';
import * as orbitalPhysics from '../../lib/graph/orbitalPhysics';
import { GraphLoader } from './GraphLoader';
import { PhysicsController } from './PhysicsController';
import type { MergedGraphData } from './graphMerge';
import type { WorkingSetRefs } from './graphSync';

vi.mock('@react-sigma/core', () => ({
  useSigma: vi.fn(),
}));

vi.mock('./HullLayerController', () => ({
  HullLayerController: () => null,
}));

import { useSigma } from '@react-sigma/core';

interface RafHarness {
  pending: Map<number, FrameRequestCallback>;
  rafSpy: ReturnType<typeof vi.spyOn>;
  cafSpy: ReturnType<typeof vi.spyOn>;
  step: (nowMs: number) => void;
}

function createRafHarness(): RafHarness {
  let nextId = 1;
  const pending = new Map<number, FrameRequestCallback>();
  const rafSpy = vi.spyOn(window, 'requestAnimationFrame').mockImplementation((cb) => {
    const id = nextId++;
    pending.set(id, cb);
    return id;
  });
  const cafSpy = vi.spyOn(window, 'cancelAnimationFrame').mockImplementation((id) => {
    pending.delete(id);
  });
  const step = (nowMs: number) => {
    const batch = [...pending.entries()];
    pending.clear();
    for (const [, cb] of batch) cb(nowMs);
  };
  return { pending, rafSpy, cafSpy, step };
}

function makeWorkingSet(): WorkingSetRefs {
  return {
    materializedNodes: new Map(),
    typeCounts: new Map(),
    lastPulse: new Map(),
  };
}

function makeMerged(): { merged: MergedGraphData; graph: MultiGraph } {
  const graph = new MultiGraph();
  const merged: MergedGraphData = {
    nodes: [
      {
        id: 'service:a',
        attrs: { x: 670, y: 0, size: 8, trueBaseSize: 8, color: '#3b82f6', label: 'a', type: 'border', neuronType: 'service', community: 'C0', ring: 'knowledge' },
      },
      {
        id: 'service:b',
        attrs: { x: 670, y: 30, size: 8, trueBaseSize: 8, color: '#3b82f6', label: 'b', type: 'border', neuronType: 'service', community: 'C0', ring: 'knowledge' },
      },
    ],
    edges: [
      {
        id: 'e-ab',
        source: 'service:a',
        target: 'service:b',
        attrs: { structural: true, type: 'line', color: '#475569', size: 1 },
      },
    ],
    aliasToCanonicalMap: new Map(),
    targetPositions: { 'service:a': { x: 670, y: 0 }, 'service:b': { x: 670, y: 30 } },
    communityLabels: { C0: 'C0 · a, b' },
  };
  for (const n of merged.nodes) graph.addNode(n.id, { ...n.attrs });
  for (const e of merged.edges) graph.addEdgeWithKey(e.id, e.source, e.target, { ...e.attrs });
  return { merged, graph };
}

function mockSigma(graph: MultiGraph) {
  const scheduleRender = vi.fn();
  const refresh = vi.fn();
  const setSetting = vi.fn();
  vi.mocked(useSigma).mockReturnValue({
    getGraph: () => graph,
    scheduleRender,
    refresh,
    setSetting,
  } as unknown as ReturnType<typeof useSigma>);
  return { scheduleRender, refresh, setSetting };
}

let hiddenState = false;
let hasFocusSpy: ReturnType<typeof vi.spyOn>;

beforeEach(() => {
  hiddenState = false;
  Object.defineProperty(document, 'hidden', {
    configurable: true,
    get: () => hiddenState,
  });
  hasFocusSpy = vi.spyOn(document, 'hasFocus').mockReturnValue(true);
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe('PhysicsController', () => {
  it('advances MultiGraph coordinates and calls scheduleRender on RAF frames', () => {
    const raf = createRafHarness();
    const { merged, graph } = makeMerged();
    const { scheduleRender } = mockSigma(graph);
    const wsRef = createRef<WorkingSetRefs>() as { current: WorkingSetRefs };
    wsRef.current = makeWorkingSet();
    const transitionRef = { current: 0 };

    const startA = { x: graph.getNodeAttribute('service:a', 'x') as number, y: graph.getNodeAttribute('service:a', 'y') as number };

    render(
      <PhysicsController
        merged={merged}
        view="orbit"
        enabled
        workingSetRef={wsRef}
        lensTransitionUntilRef={transitionRef}
      />,
    );

    expect(raf.pending.size).toBe(1);
    // First frame seeds lastFrameMs; subsequent >=30ms frames step physics
    raf.step(1000);
    raf.step(1033);
    raf.step(1066);
    raf.step(1099);

    const endA = { x: graph.getNodeAttribute('service:a', 'x') as number, y: graph.getNodeAttribute('service:a', 'y') as number };
    expect(Math.hypot(endA.x - startA.x, endA.y - startA.y)).toBeGreaterThan(0);
    expect(scheduleRender).toHaveBeenCalled();
  });

  it('does not schedule RAF when enabled is false or view is dag', () => {
    const raf = createRafHarness();
    const { merged, graph } = makeMerged();
    mockSigma(graph);
    const wsRef = { current: makeWorkingSet() };
    const transitionRef = { current: 0 };

    const { rerender } = render(
      <PhysicsController
        merged={merged}
        view="orbit"
        enabled={false}
        workingSetRef={wsRef}
        lensTransitionUntilRef={transitionRef}
      />,
    );
    expect(raf.rafSpy).not.toHaveBeenCalled();
    expect(raf.pending.size).toBe(0);

    rerender(
      <PhysicsController
        merged={merged}
        view="dag"
        enabled
        workingSetRef={wsRef}
        lensTransitionUntilRef={transitionRef}
      />,
    );
    expect(raf.rafSpy).not.toHaveBeenCalled();
    expect(raf.pending.size).toBe(0);
  });

  it('preserves position of dragging: true pinned node while cluster peer moves', () => {
    const raf = createRafHarness();
    const { merged, graph } = makeMerged();
    mockSigma(graph);
    const wsRef = { current: makeWorkingSet() };
    const transitionRef = { current: 0 };

    graph.setNodeAttribute('service:a', 'dragging', true);
    graph.setNodeAttribute('service:a', 'x', 500);
    graph.setNodeAttribute('service:a', 'y', -250);
    const startB = { x: graph.getNodeAttribute('service:b', 'x') as number, y: graph.getNodeAttribute('service:b', 'y') as number };

    render(
      <PhysicsController
        merged={merged}
        view="orbit"
        enabled
        workingSetRef={wsRef}
        lensTransitionUntilRef={transitionRef}
      />,
    );

    raf.step(1000);
    for (let t = 1033; t <= 1165; t += 33) raf.step(t);

    expect(graph.getNodeAttribute('service:a', 'x')).toBe(500);
    expect(graph.getNodeAttribute('service:a', 'y')).toBe(-250);
    const endB = { x: graph.getNodeAttribute('service:b', 'x') as number, y: graph.getNodeAttribute('service:b', 'y') as number };
    expect(Math.hypot(endB.x - startB.x, endB.y - startB.y)).toBeGreaterThan(0);
  });

  it('pauses stepping during lensTransitionUntilRef window and resumes smoothly afterward', () => {
    const raf = createRafHarness();
    const { merged, graph } = makeMerged();
    const { scheduleRender } = mockSigma(graph);
    const wsRef = { current: makeWorkingSet() };
    const transitionRef = { current: 2000 };
    const startA = { x: graph.getNodeAttribute('service:a', 'x') as number, y: graph.getNodeAttribute('service:a', 'y') as number };

    render(
      <PhysicsController
        merged={merged}
        view="orbit"
        enabled
        workingSetRef={wsRef}
        lensTransitionUntilRef={transitionRef}
      />,
    );

    raf.step(1000);
    raf.step(1500);
    raf.step(1999);
    expect(scheduleRender).not.toHaveBeenCalled();
    expect(graph.getNodeAttribute('service:a', 'x')).toBe(startA.x);
    expect(graph.getNodeAttribute('service:a', 'y')).toBe(startA.y);

    // First post-transition frame resets lastFrameMs; next >=30ms frame steps smoothly
    raf.step(2000);
    expect(scheduleRender).not.toHaveBeenCalled();
    raf.step(2033);
    expect(scheduleRender).toHaveBeenCalledTimes(1);
    const afterX = graph.getNodeAttribute('service:a', 'x') as number;
    const afterY = graph.getNodeAttribute('service:a', 'y') as number;
    expect(Math.hypot(afterX - startA.x, afterY - startA.y)).toBeGreaterThan(0);
    expect(Math.hypot(afterX - startA.x, afterY - startA.y)).toBeLessThan(20);
  });

  it('handles document.hidden and visibilitychange safely without giant jump', () => {
    const raf = createRafHarness();
    const { merged, graph } = makeMerged();
    const { scheduleRender } = mockSigma(graph);
    const wsRef = { current: makeWorkingSet() };
    const transitionRef = { current: 0 };

    render(
      <PhysicsController
        merged={merged}
        view="orbit"
        enabled
        workingSetRef={wsRef}
        lensTransitionUntilRef={transitionRef}
      />,
    );

    raf.step(1000);
    raf.step(1033);
    expect(scheduleRender).toHaveBeenCalledTimes(1);

    const beforeHide = { x: graph.getNodeAttribute('service:a', 'x') as number, y: graph.getNodeAttribute('service:a', 'y') as number };
    hiddenState = true;
    document.dispatchEvent(new Event('visibilitychange'));
    raf.step(10_000);
    expect(scheduleRender).toHaveBeenCalledTimes(1);

    // Return visible after long gap: first frame resets lastFrameMs, next >=30ms frame steps normally
    hiddenState = false;
    document.dispatchEvent(new Event('visibilitychange'));
    raf.step(60_000);
    expect(scheduleRender).toHaveBeenCalledTimes(1);
    raf.step(60_033);
    expect(scheduleRender).toHaveBeenCalledTimes(2);
    const afterShow = { x: graph.getNodeAttribute('service:a', 'x') as number, y: graph.getNodeAttribute('service:a', 'y') as number };
    expect(Math.hypot(afterShow.x - beforeHide.x, afterShow.y - beforeHide.y)).toBeLessThan(10);
  });

  it('StrictMode double-mount cancels RAF and removes visibilitychange listener cleanly', () => {
    const raf = createRafHarness();
    const addSpy = vi.spyOn(document, 'addEventListener');
    const removeSpy = vi.spyOn(document, 'removeEventListener');
    const { merged, graph } = makeMerged();
    mockSigma(graph);
    const wsRef = { current: makeWorkingSet() };
    const transitionRef = { current: 0 };

    const { unmount } = render(
      <StrictMode>
        <PhysicsController
          merged={merged}
          view="orbit"
          enabled
          workingSetRef={wsRef}
          lensTransitionUntilRef={transitionRef}
        />
      </StrictMode>,
    );

    const visAdds = addSpy.mock.calls.filter(([t]) => t === 'visibilitychange').length;
    const visRemovesBeforeUnmount = removeSpy.mock.calls.filter(([t]) => t === 'visibilitychange').length;
    expect(visAdds).toBe(2);
    expect(visRemovesBeforeUnmount).toBe(1);
    expect(raf.pending.size).toBe(1);

    unmount();
    expect(raf.pending.size).toBe(0);
    expect(raf.cafSpy).toHaveBeenCalledTimes(2);
    const visRemovesAfterUnmount = removeSpy.mock.calls.filter(([t]) => t === 'visibilitychange').length;
    expect(visRemovesAfterUnmount).toBe(2);
  });

  it('resets physics world on orbit -> dag -> orbit so positions start from targetPositions without pre-DAG teleport', () => {
    const raf = createRafHarness();
    const { merged, graph } = makeMerged();
    mockSigma(graph);
    const wsRef = { current: makeWorkingSet() };
    const transitionRef = { current: 0 };
    const seedA = merged.targetPositions['service:a'];

    const { rerender } = render(
      <PhysicsController
        merged={merged}
        view="orbit"
        enabled
        workingSetRef={wsRef}
        lensTransitionUntilRef={transitionRef}
      />,
    );

    // Advance far enough that pre-DAG coordinates diverge noticeably from seed
    raf.step(1000);
    for (let t = 1033; t <= 4000; t += 33) raf.step(t);
    const preDagA = {
      x: graph.getNodeAttribute('service:a', 'x') as number,
      y: graph.getNodeAttribute('service:a', 'y') as number,
    };
    expect(Math.hypot(preDagA.x - seedA.x, preDagA.y - seedA.y)).toBeGreaterThan(20);

    // Switch orbit -> dag (resets physics world)
    rerender(
      <PhysicsController
        merged={merged}
        view="dag"
        enabled
        workingSetRef={wsRef}
        lensTransitionUntilRef={transitionRef}
      />,
    );
    expect(raf.pending.size).toBe(0);

    // Simulate GraphLoader placing nodes back at merged.targetPositions on return to orbit
    graph.mergeNodeAttributes('service:a', { x: seedA.x, y: seedA.y });
    graph.mergeNodeAttributes('service:b', { x: merged.targetPositions['service:b'].x, y: merged.targetPositions['service:b'].y });

    rerender(
      <PhysicsController
        merged={merged}
        view="orbit"
        enabled
        workingSetRef={wsRef}
        lensTransitionUntilRef={transitionRef}
      />,
    );

    raf.step(5000);
    raf.step(5033);
    const afterReturnA = {
      x: graph.getNodeAttribute('service:a', 'x') as number,
      y: graph.getNodeAttribute('service:a', 'y') as number,
    };
    expect(Math.hypot(afterReturnA.x - seedA.x, afterReturnA.y - seedA.y)).toBeLessThan(5);
    expect(Math.hypot(afterReturnA.x - preDagA.x, afterReturnA.y - preDagA.y)).toBeGreaterThan(15);
  });

  it('seeds physics state from live graph coordinates when resuming motion after a paused drag', () => {
    const raf = createRafHarness();
    const { merged, graph } = makeMerged();
    mockSigma(graph);
    const wsRef = { current: makeWorkingSet() };
    const transitionRef = { current: 0 };

    const { rerender } = render(
      <PhysicsController
        merged={merged}
        view="orbit"
        enabled
        workingSetRef={wsRef}
        lensTransitionUntilRef={transitionRef}
      />,
    );

    raf.step(1000);
    raf.step(1033);
    const prePauseA = {
      x: graph.getNodeAttribute('service:a', 'x') as number,
      y: graph.getNodeAttribute('service:a', 'y') as number,
    };

    // Pause motion and drag node far from pre-pause position
    rerender(
      <PhysicsController
        merged={merged}
        view="orbit"
        enabled={false}
        workingSetRef={wsRef}
        lensTransitionUntilRef={transitionRef}
      />,
    );
    expect(raf.pending.size).toBe(0);

    const draggedA = { x: 1200, y: 500 };
    graph.mergeNodeAttributes('service:a', draggedA);

    // Resume motion: first step seeds lastFrameMs, second >=30ms step integrates from live dragged position
    rerender(
      <PhysicsController
        merged={merged}
        view="orbit"
        enabled
        workingSetRef={wsRef}
        lensTransitionUntilRef={transitionRef}
      />,
    );

    raf.step(2000);
    raf.step(2033);

    const afterResumeA = {
      x: graph.getNodeAttribute('service:a', 'x') as number,
      y: graph.getNodeAttribute('service:a', 'y') as number,
    };
    const distFromDragged = Math.hypot(afterResumeA.x - draggedA.x, afterResumeA.y - draggedA.y);
    const distFromPrePause = Math.hypot(afterResumeA.x - prePauseA.x, afterResumeA.y - prePauseA.y);
    expect(distFromDragged).toBeGreaterThan(0);
    // Single 33ms step at 30fps moves ~55px under spring force from a 530px drag
    expect(distFromDragged).toBeLessThan(70);
    expect(distFromPrePause).toBeGreaterThan(400);
  });

  it('does not overwrite new nebulae seed coordinates with stale orbit graph coords on enabled lens switch', () => {
    const raf = createRafHarness();
    const { merged: orbitMerged, graph } = makeMerged();
    const { scheduleRender } = mockSigma(graph);
    const wsRef = { current: makeWorkingSet() };
    const transitionRef = { current: 0 };

    const { rerender } = render(
      <PhysicsController
        merged={orbitMerged}
        view="orbit"
        enabled
        workingSetRef={wsRef}
        lensTransitionUntilRef={transitionRef}
      />,
    );

    raf.step(1000);
    raf.step(1033);
    const oldOrbitA = {
      x: graph.getNodeAttribute('service:a', 'x') as number,
      y: graph.getNodeAttribute('service:a', 'y') as number,
    };
    const renderCallsBeforeSwitch = scheduleRender.mock.calls.length;

    const nebulaTargetA = { x: -200, y: 150 };
    const nebulaTargetB = { x: -170, y: 150 };
    const nebulaeMerged: MergedGraphData = {
      ...orbitMerged,
      nodes: orbitMerged.nodes.map((n) => ({
        ...n,
        attrs: {
          ...n.attrs,
          ...(n.id === 'service:a' ? nebulaTargetA : nebulaTargetB),
        },
      })),
      targetPositions: {
        'service:a': nebulaTargetA,
        'service:b': nebulaTargetB,
      },
    };

    // Graph still holds old orbit coordinates while transition window blocks ticks
    transitionRef.current = 3000;
    rerender(
      <PhysicsController
        merged={nebulaeMerged}
        view="nebulae"
        enabled
        workingSetRef={wsRef}
        lensTransitionUntilRef={transitionRef}
      />,
    );

    raf.step(2000);
    raf.step(2500);
    raf.step(2999);
    expect(scheduleRender.mock.calls.length).toBe(renderCallsBeforeSwitch);
    expect(graph.getNodeAttribute('service:a', 'x')).toBe(oldOrbitA.x);
    expect(graph.getNodeAttribute('service:a', 'y')).toBe(oldOrbitA.y);

    // Once transition expires: first frame sets lastFrameMs, second >=30ms frame steps from nebulae targets
    raf.step(3000);
    expect(scheduleRender.mock.calls.length).toBe(renderCallsBeforeSwitch);
    raf.step(3033);
    expect(scheduleRender.mock.calls.length).toBe(renderCallsBeforeSwitch + 1);

    const afterSwitchA = {
      x: graph.getNodeAttribute('service:a', 'x') as number,
      y: graph.getNodeAttribute('service:a', 'y') as number,
    };
    expect(Math.hypot(afterSwitchA.x - nebulaTargetA.x, afterSwitchA.y - nebulaTargetA.y)).toBeLessThan(10);
    expect(Math.hypot(afterSwitchA.x - oldOrbitA.x, afterSwitchA.y - oldOrbitA.y)).toBeGreaterThan(500);
  });

  it('places paused mid-orbit newcomer at rotated t=elapsed slot without snapping peers to t=0 via shared physicsWorldRef', () => {
    const raf = createRafHarness();
    const { merged, graph } = makeMerged();
    const freshGraph = new MultiGraph();
    void graph;
    mockSigma(freshGraph);
    const wsRef = { current: makeWorkingSet() };
    const transitionRef = { current: 0 };
    const physicsWorldRef = { current: orbitalPhysics.createPhysicsWorld() };
    const glowingIds = new Set<string>();

    const { rerender } = render(
      <>
        <GraphLoader
          merged={merged}
          workingSetRef={wsRef}
          view="orbit"
          neurons={[]}
          glowingIds={glowingIds}
          lensTransitionUntilRef={transitionRef}
          physicsEnabled
          physicsWorldRef={physicsWorldRef}
        />
        <PhysicsController
          merged={merged}
          view="orbit"
          enabled
          workingSetRef={wsRef}
          lensTransitionUntilRef={transitionRef}
          physicsWorldRef={physicsWorldRef}
        />
      </>,
    );

    // Orbit forward so world.elapsed > 0 and nodes rotate significantly away from t=0 seed
    raf.step(1000);
    for (let t = 1033; t <= 4000; t += 33) raf.step(t);
    expect(physicsWorldRef.current.elapsed).toBeGreaterThan(1);

    const peerBeforePause = {
      x: freshGraph.getNodeAttribute('service:a', 'x') as number,
      y: freshGraph.getNodeAttribute('service:a', 'y') as number,
    };
    const seedA = merged.targetPositions['service:a'];
    expect(Math.hypot(peerBeforePause.x - seedA.x, peerBeforePause.y - seedA.y)).toBeGreaterThan(20);

    // Pause motion
    rerender(
      <>
        <GraphLoader
          merged={merged}
          workingSetRef={wsRef}
          view="orbit"
          neurons={[]}
          glowingIds={glowingIds}
          lensTransitionUntilRef={transitionRef}
          physicsEnabled={false}
          physicsWorldRef={physicsWorldRef}
        />
        <PhysicsController
          merged={merged}
          view="orbit"
          enabled={false}
          workingSetRef={wsRef}
          lensTransitionUntilRef={transitionRef}
          physicsWorldRef={physicsWorldRef}
        />
      </>,
    );

    // Same-lens poll adds lesson:new in C0 while paused
    const newMerged: MergedGraphData = {
      ...merged,
      nodes: [
        ...merged.nodes,
        {
          id: 'lesson:new',
          attrs: { x: 685, y: 15, size: 5, trueBaseSize: 5, color: '#10b981', label: 'new', type: 'circle', neuronType: 'lesson', community: 'C0', ring: 'knowledge' },
        },
      ],
      targetPositions: {
        ...merged.targetPositions,
        'lesson:new': { x: 685, y: 15 },
      },
    };

    rerender(
      <>
        <GraphLoader
          merged={newMerged}
          workingSetRef={wsRef}
          view="orbit"
          neurons={[]}
          glowingIds={glowingIds}
          lensTransitionUntilRef={transitionRef}
          physicsEnabled={false}
          physicsWorldRef={physicsWorldRef}
        />
        <PhysicsController
          merged={newMerged}
          view="orbit"
          enabled={false}
          workingSetRef={wsRef}
          lensTransitionUntilRef={transitionRef}
          physicsWorldRef={physicsWorldRef}
        />
      </>,
    );

    const rest = orbitalPhysics.getWorldRestPositions(physicsWorldRef.current);
    const newPos = {
      x: freshGraph.getNodeAttribute('lesson:new', 'x') as number,
      y: freshGraph.getNodeAttribute('lesson:new', 'y') as number,
    };
    expect(newPos.x).toBeCloseTo(rest['lesson:new'].x, 2);
    expect(newPos.y).toBeCloseTo(rest['lesson:new'].y, 2);
    // Rotated t=elapsed slot differs noticeably from unrotated t=0 seed
    expect(Math.hypot(newPos.x - 685, newPos.y - 15)).toBeGreaterThan(20);
    // Existing peer stays at rotated slot (not snapped to t=0)
    const peerAfterAdd = {
      x: freshGraph.getNodeAttribute('service:a', 'x') as number,
      y: freshGraph.getNodeAttribute('service:a', 'y') as number,
    };
    expect(Math.hypot(peerAfterAdd.x - seedA.x, peerAfterAdd.y - seedA.y)).toBeGreaterThan(20);

    // Resume motion -> advances smoothly from paused rotated state
    rerender(
      <>
        <GraphLoader
          merged={newMerged}
          workingSetRef={wsRef}
          view="orbit"
          neurons={[]}
          glowingIds={glowingIds}
          lensTransitionUntilRef={transitionRef}
          physicsEnabled
          physicsWorldRef={physicsWorldRef}
        />
        <PhysicsController
          merged={newMerged}
          view="orbit"
          enabled
          workingSetRef={wsRef}
          lensTransitionUntilRef={transitionRef}
          physicsWorldRef={physicsWorldRef}
        />
      </>,
    );

    raf.step(5000);
    raf.step(5033);
    const resumedNewPos = {
      x: freshGraph.getNodeAttribute('lesson:new', 'x') as number,
      y: freshGraph.getNodeAttribute('lesson:new', 'y') as number,
    };
    expect(Math.hypot(resumedNewPos.x - newPos.x, resumedNewPos.y - newPos.y)).toBeLessThan(20);
  });

  it('skips graph writes and scheduleRender when physics delta is <= 0.04px', () => {
    const raf = createRafHarness();
    const { merged, graph } = makeMerged();
    const { scheduleRender } = mockSigma(graph);
    const wsRef = { current: makeWorkingSet() };
    const transitionRef = { current: 0 };

    const stepSpy = vi.spyOn(orbitalPhysics, 'stepPhysicsWorld').mockImplementation(() => new Map([
      ['service:a', { x: 670.03, y: -0.02 }],
      ['service:b', { x: 670.04, y: 30.04 }],
    ]));

    render(
      <PhysicsController
        merged={merged}
        view="orbit"
        enabled
        workingSetRef={wsRef}
        lensTransitionUntilRef={transitionRef}
      />,
    );

    raf.step(1000);
    raf.step(1033);
    expect(stepSpy).toHaveBeenCalledTimes(1);
    expect(scheduleRender).not.toHaveBeenCalled();
    expect(graph.getNodeAttribute('service:a', 'x')).toBe(670);

    stepSpy.mockImplementationOnce(() => new Map([
      ['service:a', { x: 670.2, y: 0 }],
    ]));
    raf.step(1066);
    expect(scheduleRender).toHaveBeenCalledTimes(1);
    expect(graph.getNodeAttribute('service:a', 'x')).toBe(670.2);
  });

  // T-10: 30fps VSync-safe throttle without resetting accumulator
  it('Given 60Hz RAF frames, When frames arrive <30ms apart, Then skips them without resetting accumulator and renders twice across [1000,1016,1033,1049,1066]', () => {
    const raf = createRafHarness();
    const { merged, graph } = makeMerged();
    const { scheduleRender } = mockSigma(graph);
    const wsRef = { current: makeWorkingSet() };
    const transitionRef = { current: 0 };
    const stepSpy = vi.spyOn(orbitalPhysics, 'stepPhysicsWorld');
    const startA = {
      x: graph.getNodeAttribute('service:a', 'x') as number,
      y: graph.getNodeAttribute('service:a', 'y') as number,
    };

    render(
      <PhysicsController
        merged={merged}
        view="orbit"
        enabled
        workingSetRef={wsRef}
        lensTransitionUntilRef={transitionRef}
      />,
    );

    // Seed frame
    raf.step(1000);
    expect(scheduleRender).not.toHaveBeenCalled();

    // 16ms < 30ms: skipped without resetting lastFrameMs
    raf.step(1016);
    expect(scheduleRender).not.toHaveBeenCalled();
    expect(stepSpy).not.toHaveBeenCalled();
    expect(graph.getNodeAttribute('service:a', 'x')).toBe(startA.x);
    expect(graph.getNodeAttribute('service:a', 'y')).toBe(startA.y);

    // 33ms >= 30ms: steps using accumulated dt (~0.033s)
    raf.step(1033);
    expect(scheduleRender).toHaveBeenCalledTimes(1);
    expect(stepSpy).toHaveBeenCalledTimes(1);
    expect(stepSpy.mock.calls[0][1]).toBeCloseTo(0.033, 3);
    const posAt1033 = {
      x: graph.getNodeAttribute('service:a', 'x') as number,
      y: graph.getNodeAttribute('service:a', 'y') as number,
    };
    expect(Math.hypot(posAt1033.x - startA.x, posAt1033.y - startA.y)).toBeGreaterThan(0);

    // 16ms < 30ms: skipped without resetting lastFrameMs
    raf.step(1049);
    expect(scheduleRender).toHaveBeenCalledTimes(1);
    expect(stepSpy).toHaveBeenCalledTimes(1);
    expect(graph.getNodeAttribute('service:a', 'x')).toBe(posAt1033.x);
    expect(graph.getNodeAttribute('service:a', 'y')).toBe(posAt1033.y);

    // 33ms >= 30ms: steps again using accumulated dt (~0.033s)
    raf.step(1066);
    expect(scheduleRender).toHaveBeenCalledTimes(2);
    expect(stepSpy).toHaveBeenCalledTimes(2);
    expect(stepSpy.mock.calls[1][1]).toBeCloseTo(0.033, 3);
    const posAt1066 = {
      x: graph.getNodeAttribute('service:a', 'x') as number,
      y: graph.getNodeAttribute('service:a', 'y') as number,
    };
    expect(Math.hypot(posAt1066.x - posAt1033.x, posAt1066.y - posAt1033.y)).toBeGreaterThan(0);
  });

  // T-11a: Full RAF cancellation on document.hidden and smooth resume
  it('Given active orbital physics, When document becomes hidden and later visible, Then cancels pending RAF while hidden and resumes smoothly without jump', () => {
    const raf = createRafHarness();
    const { merged, graph } = makeMerged();
    const { scheduleRender } = mockSigma(graph);
    const wsRef = { current: makeWorkingSet() };
    const transitionRef = { current: 0 };

    render(
      <PhysicsController
        merged={merged}
        view="orbit"
        enabled
        workingSetRef={wsRef}
        lensTransitionUntilRef={transitionRef}
      />,
    );

    raf.step(1000);
    raf.step(1033);
    expect(scheduleRender).toHaveBeenCalledTimes(1);
    const beforeHide = {
      x: graph.getNodeAttribute('service:a', 'x') as number,
      y: graph.getNodeAttribute('service:a', 'y') as number,
    };

    hiddenState = true;
    document.dispatchEvent(new Event('visibilitychange'));
    expect(raf.pending.size).toBe(0);
    expect(raf.cafSpy).toHaveBeenCalled();

    hiddenState = false;
    document.dispatchEvent(new Event('visibilitychange'));
    expect(raf.pending.size).toBe(1);

    raf.step(60_000);
    expect(scheduleRender).toHaveBeenCalledTimes(1);
    raf.step(60_033);
    expect(scheduleRender).toHaveBeenCalledTimes(2);
    const afterShow = {
      x: graph.getNodeAttribute('service:a', 'x') as number,
      y: graph.getNodeAttribute('service:a', 'y') as number,
    };
    const disp = Math.hypot(afterShow.x - beforeHide.x, afterShow.y - beforeHide.y);
    expect(disp).toBeGreaterThan(0);
    expect(disp).toBeLessThan(10);
  });

  // T-11b: Full RAF cancellation on window.blur and smooth resume on window.focus
  it('Given active orbital physics, When window blurs and later regains focus, Then cancels pending RAF while blurred and resumes smoothly without jump', () => {
    const raf = createRafHarness();
    const { merged, graph } = makeMerged();
    const { scheduleRender } = mockSigma(graph);
    const wsRef = { current: makeWorkingSet() };
    const transitionRef = { current: 0 };

    render(
      <PhysicsController
        merged={merged}
        view="orbit"
        enabled
        workingSetRef={wsRef}
        lensTransitionUntilRef={transitionRef}
      />,
    );

    raf.step(1000);
    raf.step(1033);
    expect(scheduleRender).toHaveBeenCalledTimes(1);
    const beforeBlur = {
      x: graph.getNodeAttribute('service:a', 'x') as number,
      y: graph.getNodeAttribute('service:a', 'y') as number,
    };

    hasFocusSpy.mockReturnValue(false);
    window.dispatchEvent(new Event('blur'));
    expect(raf.pending.size).toBe(0);
    expect(raf.cafSpy).toHaveBeenCalled();

    hasFocusSpy.mockReturnValue(true);
    window.dispatchEvent(new Event('focus'));
    expect(raf.pending.size).toBe(1);

    raf.step(60_000);
    expect(scheduleRender).toHaveBeenCalledTimes(1);
    raf.step(60_033);
    expect(scheduleRender).toHaveBeenCalledTimes(2);
    const afterFocus = {
      x: graph.getNodeAttribute('service:a', 'x') as number,
      y: graph.getNodeAttribute('service:a', 'y') as number,
    };
    const disp = Math.hypot(afterFocus.x - beforeBlur.x, afterFocus.y - beforeBlur.y);
    expect(disp).toBeGreaterThan(0);
    expect(disp).toBeLessThan(10);
  });

  // T-11c: Unfocused initial mount does not schedule RAF until window.focus fires
  it('Given document is initially unfocused, When PhysicsController mounts, Then schedules zero RAF until window focus fires', () => {
    hasFocusSpy.mockReturnValue(false);
    const raf = createRafHarness();
    const { merged, graph } = makeMerged();
    const { scheduleRender } = mockSigma(graph);
    const wsRef = { current: makeWorkingSet() };
    const transitionRef = { current: 0 };

    render(
      <PhysicsController
        merged={merged}
        view="orbit"
        enabled
        workingSetRef={wsRef}
        lensTransitionUntilRef={transitionRef}
      />,
    );

    expect(raf.rafSpy).not.toHaveBeenCalled();
    expect(raf.pending.size).toBe(0);

    hasFocusSpy.mockReturnValue(true);
    window.dispatchEvent(new Event('focus'));
    expect(raf.pending.size).toBe(1);

    raf.step(1000);
    raf.step(1033);
    expect(scheduleRender).toHaveBeenCalledTimes(1);
  });

  // T-13: StrictMode double-mount cleans up visibilitychange, blur, focus listeners and RAF
  it('Given React StrictMode double-mounts PhysicsController, When it unmounts, Then removes visibilitychange, blur, and focus listeners and cancels RAF cleanly', () => {
    const raf = createRafHarness();
    const docAddSpy = vi.spyOn(document, 'addEventListener');
    const docRemoveSpy = vi.spyOn(document, 'removeEventListener');
    const winAddSpy = vi.spyOn(window, 'addEventListener');
    const winRemoveSpy = vi.spyOn(window, 'removeEventListener');
    const { merged, graph } = makeMerged();
    mockSigma(graph);
    const wsRef = { current: makeWorkingSet() };
    const transitionRef = { current: 0 };

    const { unmount } = render(
      <StrictMode>
        <PhysicsController
          merged={merged}
          view="orbit"
          enabled
          workingSetRef={wsRef}
          lensTransitionUntilRef={transitionRef}
        />
      </StrictMode>,
    );

    const countEvents = (spy: ReturnType<typeof vi.spyOn>, name: string) =>
      spy.mock.calls.filter(([t]) => t === name).length;

    expect(countEvents(docAddSpy, 'visibilitychange')).toBe(2);
    expect(countEvents(docRemoveSpy, 'visibilitychange')).toBe(1);
    expect(countEvents(winAddSpy, 'blur')).toBe(2);
    expect(countEvents(winRemoveSpy, 'blur')).toBe(1);
    expect(countEvents(winAddSpy, 'focus')).toBe(2);
    expect(countEvents(winRemoveSpy, 'focus')).toBe(1);
    expect(raf.pending.size).toBe(1);

    unmount();
    expect(raf.pending.size).toBe(0);
    expect(countEvents(docRemoveSpy, 'visibilitychange')).toBe(countEvents(docAddSpy, 'visibilitychange'));
    expect(countEvents(winRemoveSpy, 'blur')).toBe(countEvents(winAddSpy, 'blur'));
    expect(countEvents(winRemoveSpy, 'focus')).toBe(countEvents(winAddSpy, 'focus'));
  });
});
