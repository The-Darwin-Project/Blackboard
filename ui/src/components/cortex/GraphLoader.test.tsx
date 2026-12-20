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
  HullLayerController: () => null,
}));

import { useSigma } from '@react-sigma/core';
import { animateNodes } from 'sigma/utils';
import { GraphLoader } from './GraphLoader';
import type { MergedGraphData } from './graphMerge';
import type { WorkingSetRefs } from './graphSync';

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
});
