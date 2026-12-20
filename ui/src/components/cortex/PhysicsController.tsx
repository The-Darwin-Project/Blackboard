// BlackBoard/ui/src/components/cortex/PhysicsController.tsx
// @ai-rules:
// 1. [Pattern]: Headless Sigma v3 RAF physics driver for non-DAG lenses ('orbit' | 'nebulae').
// 2. [Constraint]: Pauses cleanly (resets lastFrameMs = null) while hidden, transitioning lenses, or disabled.
// 3. [Gotcha]: Cancels RAF and removes visibilitychange listener on unmount (StrictMode safe).
import { useEffect, useRef, type FC, type RefObject } from 'react';
import { useSigma } from '@react-sigma/core';
import type { MultiGraph } from 'graphology';
import { createPhysicsWorld, stepPhysicsWorld, syncPhysicsWorld, type PhysicsWorld } from '../../lib/graph/orbitalPhysics';
import type { Point2D } from '../../lib/graph/types';
import type { CortexView, MergedGraphData } from './graphMerge';
import type { WorkingSetRefs } from './graphSync';

export interface PhysicsControllerProps {
  merged: MergedGraphData;
  view: CortexView;
  enabled: boolean;
  workingSetRef: RefObject<WorkingSetRefs>;
  lensTransitionUntilRef: RefObject<number>;
}

export const PhysicsController: FC<PhysicsControllerProps> = ({ merged, view, enabled, workingSetRef, lensTransitionUntilRef }) => {
  const sigma = useSigma();
  const worldRef = useRef<PhysicsWorld | null>(null);
  const prevViewRef = useRef<CortexView>(view);
  const prevEnabledRef = useRef<boolean>(enabled);

  useEffect(() => {
    if (view === 'dag') { worldRef.current = createPhysicsWorld(); return; }
    const world = (worldRef.current ??= createPhysicsWorld());
    const nodes = merged.nodes.map((n) => ({ id: n.id, x: n.attrs.x, y: n.attrs.y, community: n.attrs.community ?? 'global', ring: n.attrs.ring }));
    const edges = merged.edges.map((e) => ({ source: e.source, target: e.target, structural: e.attrs.structural }));
    syncPhysicsWorld(world, nodes, edges, view);
  }, [merged, view]);

  useEffect(() => {
    const prevView = prevViewRef.current;
    const prevEnabled = prevEnabledRef.current;
    prevViewRef.current = view;
    prevEnabledRef.current = enabled;

    if (!enabled || view === 'dag') return;
    const graph = sigma.getGraph() as MultiGraph;
    if (!graph || typeof graph.hasNode !== 'function') return;

    const shouldSeedFromGraph = prevView === view && !prevEnabled && enabled;
    const initialWorld = worldRef.current;
    if (shouldSeedFromGraph && initialWorld) {
      for (const [id, state] of initialWorld.nodes) {
        if (!graph.hasNode(id)) continue;
        const gx = graph.getNodeAttribute(id, 'x') as number;
        const gy = graph.getNodeAttribute(id, 'y') as number;
        if (Number.isFinite(gx) && Number.isFinite(gy)) {
          state.x = gx;
          state.y = gy;
          state.vx = 0;
          state.vy = 0;
        }
      }
    }

    let rafId: number | null = null;
    let lastFrameMs: number | null = null;
    let cancelled = false;
    const onVisibilityChange = () => { if (document.hidden) lastFrameMs = null; };

    const tick = (now: number) => {
      if (cancelled) return;
      if (document.hidden || now < (lensTransitionUntilRef.current ?? 0)) {
        lastFrameMs = null;
        rafId = window.requestAnimationFrame(tick);
        return;
      }
      if (lastFrameMs === null) {
        lastFrameMs = now;
        rafId = window.requestAnimationFrame(tick);
        return;
      }
      const dt = (now - lastFrameMs) / 1000;
      lastFrameMs = now;
      const world = (worldRef.current ??= createPhysicsWorld());
      const pinnedIds = new Set<string>();
      const pinnedPositions = new Map<string, Point2D>();
      for (const id of world.nodes.keys()) {
        if (graph.hasNode(id) && graph.getNodeAttribute(id, 'dragging') === true) {
          pinnedIds.add(id);
          pinnedPositions.set(id, {
            x: graph.getNodeAttribute(id, 'x') as number,
            y: graph.getNodeAttribute(id, 'y') as number,
          });
        }
      }
      const updated = stepPhysicsWorld(world, dt, {
        pinnedIds, pinnedPositions, lastPulseMs: workingSetRef.current?.lastPulse, nowMs: Date.now(),
      });
      if (updated.size > 0) {
        for (const [id, pt] of updated) {
          if (pinnedIds.has(id) || !graph.hasNode(id)) continue;
          if (typeof graph.mergeNodeAttributes === 'function') graph.mergeNodeAttributes(id, { x: pt.x, y: pt.y });
          else { graph.setNodeAttribute(id, 'x', pt.x); graph.setNodeAttribute(id, 'y', pt.y); }
        }
        if (typeof sigma.scheduleRender === 'function') sigma.scheduleRender();
        else sigma.refresh?.();
      }
      rafId = window.requestAnimationFrame(tick);
    };

    document.addEventListener('visibilitychange', onVisibilityChange);
    rafId = window.requestAnimationFrame(tick);
    return () => {
      cancelled = true;
      if (rafId !== null) window.cancelAnimationFrame(rafId);
      document.removeEventListener('visibilitychange', onVisibilityChange);
    };
  }, [sigma, enabled, view, workingSetRef, lensTransitionUntilRef]);

  return null;
};
