// BlackBoard/ui/src/components/cortex/GraphLoader.test.tsx
// @ai-rules:
// 1. [Pattern]: Regression tests verifying same-lens background polls never animate nodes
//    back to targetPositions (preserving paused/orbiting coordinates), while lens switches animate.
import { render, cleanup } from '@testing-library/react';
import { describe, it, expect, vi, afterEach } from 'vitest';
import { MultiGraph } from 'graphology';

vi.mock('@react-sigma/core', () => ({
  useSigma: vi.fn(),
}));

vi.mock('sigma/utils', async (importOriginal) => {
  const actual = await importOriginal<typeof import('sigma/utils')>();
  return {
    ...actual,
    animateNodes: vi.fn(() => vi.fn()),
  };
});

vi.mock('./HullLayerController', () => ({
  HullLayerController: (props: { computeLiveHulls: (graph: MultiGraph) => unknown[] }) => {
    latestComputeLiveHulls = props.computeLiveHulls;
    return null;
  },
}));

let latestComputeLiveHulls: ((graph: MultiGraph) => unknown[]) | null = null;

import { useSigma } from '@react-sigma/core';
import { animateNodes } from 'sigma/utils';
import { GraphLoader } from './GraphLoader';
import type { MergedGraphData } from './graphMerge';
import type { WorkingSetRefs } from './graphSync';
import type { CommunityHull } from '../../lib/graph/types';

function makeMerged(x: number, y: number, label = 'svc-a'): MergedGraphData {
  return {
    nodes: [
      {
        id: 'service:a',
        attrs: { x, y, size: 8, trueBaseSize: 8, color: '#3b82f6', label, type: 'border', neuronType: 'service', community: 'C0', ring: 'knowledge' },
      },
    ],
    edges: [],
    aliasToCanonicalMap: new Map(),
    targetPositions: { 'service:a': { x, y } },
    communityLabels: { C0: 'C0 · a' },
  };
}

function makeWorkingSet(): WorkingSetRefs {
  return { materializedNodes: new Map(), typeCounts: new Map(), lastPulse: new Map() };
}

afterEach(() => {
  cleanup();
  latestComputeLiveHulls = null;
  vi.clearAllMocks();
});

describe('GraphLoader', () => {
  it('preserves paused/orbiting node coordinates and skips animateNodes on same-lens merged update', () => {
    const graph = new MultiGraph();
    const scheduleRender = vi.fn();
    const refresh = vi.fn();
    const setSetting = vi.fn();
    vi.mocked(useSigma).mockReturnValue({
      getGraph: () => graph,
      scheduleRender,
      refresh,
      setSetting,
    } as unknown as ReturnType<typeof useSigma>);

    const wsRef = { current: makeWorkingSet() };
    const transitionRef = { current: 0 };
    const glowingIds = new Set<string>();

    const { rerender } = render(
      <GraphLoader
        merged={makeMerged(670, 0, 'v1')}
        workingSetRef={wsRef}
        view="orbit"
        neurons={[]}
        glowingIds={glowingIds}
        lensTransitionUntilRef={transitionRef}
      />,
    );

    // Simulate node moved while orbiting or paused
    graph.mergeNodeAttributes('service:a', { x: 520, y: 180 });
    vi.mocked(animateNodes).mockClear();
    scheduleRender.mockClear();

    // Same-lens background poll arrives with updated label & original targetPositions
    rerender(
      <GraphLoader
        merged={makeMerged(670, 0, 'v2')}
        workingSetRef={wsRef}
        view="orbit"
        neurons={[]}
        glowingIds={glowingIds}
        lensTransitionUntilRef={transitionRef}
      />,
    );

    expect(animateNodes).not.toHaveBeenCalled();
    expect(scheduleRender).toHaveBeenCalled();
    expect(graph.getNodeAttribute('service:a', 'x')).toBe(520);
    expect(graph.getNodeAttribute('service:a', 'y')).toBe(180);
    expect(graph.getNodeAttribute('service:a', 'label')).toBe('v2');
    expect(transitionRef.current).toBe(0);

    // Switching view animates to new targetPositions and stamps lensTransitionUntilRef
    rerender(
      <GraphLoader
        merged={makeMerged(100, -50, 'v2')}
        workingSetRef={wsRef}
        view="nebulae"
        neurons={[]}
        glowingIds={glowingIds}
        lensTransitionUntilRef={transitionRef}
      />,
    );

    expect(animateNodes).toHaveBeenCalledTimes(1);
    expect(transitionRef.current).toBeGreaterThan(0);
  });

  it('skips animateNodes and preserves coordinates on same-lens heat-only poll with physicsEnabled=false', () => {
    const graph = new MultiGraph();
    const scheduleRender = vi.fn();
    const refresh = vi.fn();
    vi.mocked(useSigma).mockReturnValue({
      getGraph: () => graph,
      scheduleRender,
      refresh,
      setSetting: vi.fn(),
    } as unknown as ReturnType<typeof useSigma>);

    const wsRef = { current: makeWorkingSet() };
    const transitionRef = { current: 0 };
    const glowingIds = new Set<string>();

    const { rerender } = render(
      <GraphLoader
        merged={makeMerged(670, 0, 'v1')}
        workingSetRef={wsRef}
        view="orbit"
        physicsEnabled={false}
        neurons={[]}
        glowingIds={glowingIds}
        lensTransitionUntilRef={transitionRef}
      />,
    );

    graph.mergeNodeAttributes('service:a', { x: 510, y: 190 });
    vi.mocked(animateNodes).mockClear();
    scheduleRender.mockClear();

    rerender(
      <GraphLoader
        merged={makeMerged(670, 0, 'v1-hot')}
        workingSetRef={wsRef}
        view="orbit"
        physicsEnabled={false}
        neurons={[]}
        glowingIds={glowingIds}
        lensTransitionUntilRef={transitionRef}
      />,
    );

    expect(animateNodes).not.toHaveBeenCalled();
    expect(scheduleRender).toHaveBeenCalled();
    expect(graph.getNodeAttribute('service:a', 'x')).toBe(510);
    expect(graph.getNodeAttribute('service:a', 'y')).toBe(190);
    expect(graph.getNodeAttribute('service:a', 'label')).toBe('v1-hot');
  });

  it('places newcomers and animates non-dragging peers to updated Fermat slots on paused node-addition/reassignment poll (M1)', () => {
    const graph = new MultiGraph();
    const scheduleRender = vi.fn();
    const refresh = vi.fn();
    vi.mocked(useSigma).mockReturnValue({
      getGraph: () => graph,
      scheduleRender,
      refresh,
      setSetting: vi.fn(),
    } as unknown as ReturnType<typeof useSigma>);

    const wsRef = { current: makeWorkingSet() };
    const transitionRef = { current: 0 };
    const glowingIds = new Set<string>();

    const initial: MergedGraphData = {
      nodes: [
        {
          id: 'service:a',
          attrs: { x: 670, y: 0, size: 8, trueBaseSize: 8, color: '#3b82f6', label: 'a', type: 'border', neuronType: 'service', community: 'C0', ring: 'knowledge' },
        },
        {
          id: 'service:drag',
          attrs: { x: 640, y: 20, size: 8, trueBaseSize: 8, color: '#3b82f6', label: 'drag', type: 'border', neuronType: 'service', community: 'C0', ring: 'knowledge' },
        },
      ],
      edges: [],
      aliasToCanonicalMap: new Map(),
      targetPositions: { 'service:a': { x: 670, y: 0 }, 'service:drag': { x: 640, y: 20 } },
      communityLabels: { C0: 'C0 · a' },
    };

    const { rerender } = render(
      <GraphLoader
        merged={initial}
        workingSetRef={wsRef}
        view="orbit"
        physicsEnabled={false}
        neurons={[]}
        glowingIds={glowingIds}
        lensTransitionUntilRef={transitionRef}
      />,
    );

    graph.setNodeAttribute('service:drag', 'dragging', true);
    graph.mergeNodeAttributes('service:drag', { x: 999, y: -333 });
    vi.mocked(animateNodes).mockClear();

    const updated: MergedGraphData = {
      nodes: [
        {
          id: 'service:a',
          attrs: { x: 650, y: 25, size: 8, trueBaseSize: 8, color: '#3b82f6', label: 'a', type: 'border', neuronType: 'service', community: 'C0', ring: 'knowledge' },
        },
        {
          id: 'service:drag',
          attrs: { x: 610, y: -15, size: 8, trueBaseSize: 8, color: '#3b82f6', label: 'drag', type: 'border', neuronType: 'service', community: 'C1', ring: 'knowledge' },
        },
        {
          id: 'lesson:new',
          attrs: { x: 690, y: 40, size: 5, trueBaseSize: 5, color: '#10b981', label: 'new', type: 'circle', neuronType: 'lesson', community: 'C0', ring: 'knowledge' },
        },
      ],
      edges: [],
      aliasToCanonicalMap: new Map(),
      targetPositions: {
        'service:a': { x: 650, y: 25 },
        'service:drag': { x: 610, y: -15 },
        'lesson:new': { x: 690, y: 40 },
      },
      communityLabels: { C0: 'C0 · a', C1: 'C1 · drag' },
    };

    rerender(
      <GraphLoader
        merged={updated}
        workingSetRef={wsRef}
        view="orbit"
        physicsEnabled={false}
        neurons={[]}
        glowingIds={glowingIds}
        lensTransitionUntilRef={transitionRef}
      />,
    );

    expect(graph.getNodeAttribute('lesson:new', 'x')).toBeCloseTo(690, 2);
    expect(graph.getNodeAttribute('lesson:new', 'y')).toBeCloseTo(40, 2);
    expect(graph.getNodeAttribute('service:drag', 'x')).toBe(999);
    expect(graph.getNodeAttribute('service:drag', 'y')).toBe(-333);
    expect(animateNodes).toHaveBeenCalledTimes(1);
    const animTargets = vi.mocked(animateNodes).mock.calls[0][1] as Record<string, { x: number; y: number }>;
    expect(animTargets['service:a']).toBeDefined();
    expect(animTargets['lesson:new']).toBeDefined();
    expect(animTargets['service:drag']).toBeUndefined();
  });

  it('caches computeLiveHulls across identical frames, invalidates on coordinate change, and caps at C0..C11', () => {
    const graph = new MultiGraph();
    vi.mocked(useSigma).mockReturnValue({
      getGraph: () => graph,
      scheduleRender: vi.fn(),
      refresh: vi.fn(),
      setSetting: vi.fn(),
    } as unknown as ReturnType<typeof useSigma>);

    const nodes = Array.from({ length: 15 }, (_, c) => [0, 1, 2].map((i) => ({
      id: `service:c${c}-${i}`,
      attrs: {
        x: c * 100 + i * 20,
        y: (i % 2 === 0 ? 1 : -1) * 15 + c * 10,
        size: 8,
        trueBaseSize: 8,
        color: '#3b82f6',
        label: `c${c}-${i}`,
        type: 'border',
        neuronType: 'service',
        community: `C${c}`,
        ring: 'knowledge' as const,
      },
    }))).flat();
    const targetPositions = Object.fromEntries(nodes.map((n) => [n.id, { x: n.attrs.x, y: n.attrs.y }]));
    const communityLabels = Object.fromEntries(Array.from({ length: 15 }, (_, c) => [`C${c}`, `C${c} label`]));

    render(
      <GraphLoader
        merged={{ nodes, edges: [], aliasToCanonicalMap: new Map(), targetPositions, communityLabels }}
        workingSetRef={{ current: makeWorkingSet() }}
        view="orbit"
        neurons={[]}
        glowingIds={new Set()}
        lensTransitionUntilRef={{ current: 0 }}
      />,
    );

    expect(latestComputeLiveHulls).toBeTypeOf('function');
    const first = latestComputeLiveHulls!(graph) as CommunityHull[];
    const second = latestComputeLiveHulls!(graph) as CommunityHull[];
    expect(second).toBe(first);
    expect(first.length).toBe(12);
    expect(first.some((h) => h.id === 'C12' || h.id === 'C13' || h.id === 'C14')).toBe(false);

    graph.mergeNodeAttributes('service:c0-0', { x: 150, y: 120 });
    const third = latestComputeLiveHulls!(graph) as CommunityHull[];
    expect(third).not.toBe(first);
  });

  it('cancels in-flight paused layout animation and resets lensTransitionUntilRef on unpause (C1)', () => {
    const graph = new MultiGraph();
    vi.mocked(useSigma).mockReturnValue({
      getGraph: () => graph,
      scheduleRender: vi.fn(),
      refresh: vi.fn(),
      setSetting: vi.fn(),
    } as unknown as ReturnType<typeof useSigma>);

    const cancelFn = vi.fn();
    vi.mocked(animateNodes).mockImplementation(() => cancelFn);

    const wsRef = { current: makeWorkingSet() };
    const transitionRef = { current: 0 };
    const glowingIds = new Set<string>();
    const initial = makeMerged(670, 0, 'a');

    const { rerender } = render(
      <GraphLoader
        merged={initial}
        workingSetRef={wsRef}
        view="orbit"
        physicsEnabled={false}
        neurons={[]}
        glowingIds={glowingIds}
        lensTransitionUntilRef={transitionRef}
      />,
    );

    const updated: MergedGraphData = {
      ...initial,
      nodes: [
        ...initial.nodes,
        {
          id: 'lesson:new',
          attrs: { x: 690, y: 30, size: 5, trueBaseSize: 5, color: '#10b981', label: 'new', type: 'circle', neuronType: 'lesson', community: 'C0', ring: 'knowledge' },
        },
      ],
      targetPositions: { ...initial.targetPositions, 'lesson:new': { x: 690, y: 30 } },
    };

    // Paused same-lens layoutSigChanged poll launches animateNodes and stamps lensTransitionUntilRef
    rerender(
      <GraphLoader
        merged={updated}
        workingSetRef={wsRef}
        view="orbit"
        physicsEnabled={false}
        neurons={[]}
        glowingIds={glowingIds}
        lensTransitionUntilRef={transitionRef}
      />,
    );

    expect(animateNodes).toHaveBeenCalledTimes(1);
    expect(transitionRef.current).toBeGreaterThan(0);
    expect(cancelFn).not.toHaveBeenCalled();

    // Unpause immediately (same merged reference) -> cancels in-flight animation and resets transition window
    rerender(
      <GraphLoader
        merged={updated}
        workingSetRef={wsRef}
        view="orbit"
        physicsEnabled
        neurons={[]}
        glowingIds={glowingIds}
        lensTransitionUntilRef={transitionRef}
      />,
    );

    expect(cancelFn).toHaveBeenCalledTimes(1);
    expect(transitionRef.current).toBe(0);
  });

  it('schedules reducer updates via sigma.refresh({ schedule: true }) instead of synchronous refresh()', () => {
    const graph = new MultiGraph();
    const refresh = vi.fn();
    vi.mocked(useSigma).mockReturnValue({
      getGraph: () => graph,
      scheduleRender: vi.fn(),
      refresh,
      setSetting: vi.fn(),
    } as unknown as ReturnType<typeof useSigma>);

    const wsRef = { current: makeWorkingSet() };
    const { rerender } = render(
      <GraphLoader
        merged={makeMerged(670, 0, 'a')}
        workingSetRef={wsRef}
        view="orbit"
        neurons={[]}
        glowingIds={new Set()}
      />,
    );

    refresh.mockClear();
    rerender(
      <GraphLoader
        merged={makeMerged(670, 0, 'a')}
        workingSetRef={wsRef}
        view="orbit"
        neurons={[]}
        glowingIds={new Set(['service:a'])}
      />,
    );

    expect(refresh).toHaveBeenCalledTimes(1);
    expect(refresh).toHaveBeenCalledWith({ schedule: true });
  });
});
