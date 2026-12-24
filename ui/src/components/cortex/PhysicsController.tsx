// BlackBoard/ui/src/components/cortex/PhysicsController.tsx
// @ai-rules:
// 1. [Pattern]: Headless Sigma v3 RAF physics driver for non-DAG lenses ('orbit' | 'nebulae').
// 2. [Constraint]: Throttles physics steps to <=30fps (MIN_FRAME_INTERVAL_MS = 30) without resetting the
//    frame accumulator, and cancels RAF completely while hidden, blurred, transitioning lenses, or disabled.
// 3. [Gotcha]: Cancels RAF and removes visibilitychange/blur/focus listeners on unmount (StrictMode safe).
import { useEffect, useRef, type FC, type RefObject } from 'react';
import { useSigma } from '@react-sigma/core';
import type { MultiGraph } from 'graphology';
import {
  createPhysicsWorld, isBeltCommunity, stepPhysicsWorld, syncPhysicsWorld, type PhysicsWorld,
} from '../../lib/graph/orbitalPhysics';
import type { Point2D } from '../../lib/graph/types';
import type { CortexView, MergedGraphData } from './graphMerge';
import type { WorkingSetRefs } from './graphSync';

const MIN_FRAME_INTERVAL_MS = 30;

export interface PhysicsControllerProps {
  merged: MergedGraphData;
  view: CortexView;
  enabled: boolean;
  workingSetRef: RefObject<WorkingSetRefs>;
  lensTransitionUntilRef: RefObject<number>;
  physicsWorldRef?: RefObject<PhysicsWorld>;
}

function seedWorldFromGraph(world: PhysicsWorld, graph: MultiGraph): void {
  for (const [id, state] of world.nodes) {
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

export const PhysicsController: FC<PhysicsControllerProps> = ({
  merged, view, enabled, workingSetRef, lensTransitionUntilRef, physicsWorldRef,
}) => {
  const sigma = useSigma();
  const internalWorldRef = useRef<PhysicsWorld>(createPhysicsWorld());
  const worldRef = physicsWorldRef ?? internalWorldRef;
  const prevViewRef = useRef<CortexView>(view);
  const prevEnabledRef = useRef<boolean>(enabled);

  useEffect(() => {
    if (physicsWorldRef) return;
    if (view === 'dag') { internalWorldRef.current = createPhysicsWorld(); return; }
    const world = internalWorldRef.current;
    const nodes = merged.nodes.map((n) => ({ id: n.id, x: n.attrs.x, y: n.attrs.y, community: n.attrs.community ?? 'global', ring: n.attrs.ring }));
    const edges = merged.edges.map((e) => ({ source: e.source, target: e.target, structural: e.attrs.structural }));
    syncPhysicsWorld(world, nodes, edges, view);
  }, [merged, view, physicsWorldRef]);

  useEffect(() => {
    const prevView = prevViewRef.current;
    const prevEnabled = prevEnabledRef.current;
    prevViewRef.current = view;
    prevEnabledRef.current = enabled;

    if (!enabled || view === 'dag') return;
    const graph = sigma.getGraph() as MultiGraph;
    if (!graph || typeof graph.hasNode !== 'function') return;

    const shouldSeedFromGraph = prevView === view && !prevEnabled && enabled;
    if (shouldSeedFromGraph) seedWorldFromGraph(worldRef.current, graph);

    let rafId: number | null = null;
    let lastFrameMs: number | null = null;
    let frameParity = 0;
    let cancelled = false;
    let isFocused = typeof document.hasFocus === 'function' ? document.hasFocus() : true;

    const stopRaf = () => {
      if (rafId !== null) {
        window.cancelAnimationFrame(rafId);
        rafId = null;
      }
      lastFrameMs = null;
    };

    const tick = (now: number) => {
      rafId = null;
      if (cancelled || document.hidden || !isFocused) {
        stopRaf();
        return;
      }
      if (now < (lensTransitionUntilRef.current ?? 0)) {
        lastFrameMs = null;
        rafId = window.requestAnimationFrame(tick);
        return;
      }
      if (lastFrameMs === null) {
        lastFrameMs = now;
        rafId = window.requestAnimationFrame(tick);
        return;
      }
      const elapsedMs = now - lastFrameMs;
      if (elapsedMs < MIN_FRAME_INTERVAL_MS) {
        rafId = window.requestAnimationFrame(tick);
        return;
      }
      const dt = elapsedMs / 1000;
      lastFrameMs = now;
      frameParity += 1;
      const world = worldRef.current;
      const skipBeltWrites = world.nodes.size > 600 && (frameParity & 1) === 1;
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
        let mutatedCount = 0;
        for (const [id, pt] of updated) {
          if (pinnedIds.has(id) || !graph.hasNode(id)) continue;
          const state = world.nodes.get(id);
          if (skipBeltWrites && state && isBeltCommunity(world, state.community)) continue;
          const gx = graph.getNodeAttribute(id, 'x') as number;
          const gy = graph.getNodeAttribute(id, 'y') as number;
          if (Number.isFinite(gx) && Number.isFinite(gy) && Math.abs(gx - pt.x) <= 0.04 && Math.abs(gy - pt.y) <= 0.04) {
            continue;
          }
          if (typeof graph.mergeNodeAttributes === 'function') graph.mergeNodeAttributes(id, { x: pt.x, y: pt.y });
          else { graph.setNodeAttribute(id, 'x', pt.x); graph.setNodeAttribute(id, 'y', pt.y); }
          mutatedCount += 1;
        }
        if (mutatedCount > 0) {
          if (typeof sigma.scheduleRender === 'function') sigma.scheduleRender();
          else sigma.refresh?.();
        }
      }
      rafId = window.requestAnimationFrame(tick);
    };

    const startRaf = () => {
      if (cancelled || document.hidden || !isFocused || rafId !== null) return;
      rafId = window.requestAnimationFrame(tick);
    };
    const syncActive = () => {
      if (cancelled || document.hidden || !isFocused) stopRaf();
      else startRaf();
    };
    const onBlur = () => {
      isFocused = false;
      stopRaf();
    };
    const onFocus = () => {
      isFocused = true;
      syncActive();
    };

    document.addEventListener('visibilitychange', syncActive);
    window.addEventListener('blur', onBlur);
    window.addEventListener('focus', onFocus);
    syncActive();
    return () => {
      cancelled = true;
      stopRaf();
      document.removeEventListener('visibilitychange', syncActive);
      window.removeEventListener('blur', onBlur);
      window.removeEventListener('focus', onFocus);
    };
  }, [sigma, enabled, view, workingSetRef, lensTransitionUntilRef, worldRef]);

  return null;
};
