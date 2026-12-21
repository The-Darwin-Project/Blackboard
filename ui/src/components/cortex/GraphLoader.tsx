// BlackBoard/ui/src/components/cortex/GraphLoader.tsx
// @ai-rules:
// 1. [Pattern]: Syncs MergedGraphData into Sigma's live MultiGraph in-place via syncGraphInPlace,
//    owns syncing the shared PhysicsWorld ref before reading rest positions, animates lens transitions
//    via createLensAnimator, and renders HullLayerController underlay with cached bucket hulls (M3).
// 2. [Constraint]: Same-lens heat-only polls preserve live/paused coordinates. When paused and the
//    knowledge layout signature changes (node add/remove/community move), newcomers snap to world
//    rest slots and non-dragging peers animate to updated rest slots (M1). When physics is enabled,
//    newcomers immediately adopt their rotated world slot without snapping peers.
// 3. [Constraint]: Installs merged nodeReducer (hiding exec/skills outside orbit, RGB #080d17 dim of color & borderColor,
//    glowingIds highlight + skill label reveal) and edgeReducer (hiding exec/skill edges, active edge highlight).
import { useCallback, useEffect, useMemo, useRef, type FC, type RefObject } from 'react';
import { useSigma } from '@react-sigma/core';
import type Sigma from 'sigma';
import type { MultiGraph } from 'graphology';
import { dimHexColor, STAGE_BG_HEX } from '../../lib/graph/colorDim';
import {
  createPhysicsWorld, getWorldRestPositions, syncPhysicsWorld, type PhysicsWorld,
} from '../../lib/graph/orbitalPhysics';
import { HullLayerController } from './HullLayerController';
import { createLensAnimator, DEFAULT_LENS_DURATION_MS } from './lensAnimator';
import type { CortexView, MergedGraphData } from './graphMerge';
import {
  buildHullsFromGraph, createCachedBucketHullComputer, precomputeHullBuckets, syncGraphInPlace, type WorkingSetRefs,
} from './graphSync';
import type { Neuron } from './types';

export interface GraphLoaderProps {
  merged: MergedGraphData;
  workingSetRef: RefObject<WorkingSetRefs>;
  view: CortexView;
  neurons: Neuron[];
  glowingIds: Set<string>;
  dimmedIds?: Set<string>;
  selectedNodeId?: string | null;
  selectedEdgeId?: string | null;
  lensTransitionUntilRef?: RefObject<number>;
  physicsEnabled?: boolean;
  physicsWorldRef?: RefObject<PhysicsWorld>;
}

function writeNodePosition(graph: MultiGraph, id: string, x: number, y: number): void {
  if (typeof graph.mergeNodeAttributes === 'function') graph.mergeNodeAttributes(id, { x, y });
  else {
    graph.setNodeAttribute(id, 'x', x);
    graph.setNodeAttribute(id, 'y', y);
  }
}

export const GraphLoader: FC<GraphLoaderProps> = ({
  merged, workingSetRef, view, neurons, glowingIds, dimmedIds, selectedNodeId, selectedEdgeId,
  lensTransitionUntilRef, physicsEnabled = true, physicsWorldRef,
}) => {
  const sigma = useSigma();
  const animatorRef = useRef<ReturnType<typeof createLensAnimator> | null>(null);
  const internalWorldRef = useRef<PhysicsWorld>(createPhysicsWorld());
  const worldRef = physicsWorldRef ?? internalWorldRef;
  const prevViewRef = useRef<CortexView>(view);
  const prevPhysicsEnabledRef = useRef<boolean>(physicsEnabled);
  const prevLayoutSigRef = useRef<string | null>(null);
  const prevNodeIdsRef = useRef<Set<string>>(new Set());

  const hullComputer = useMemo(
    () => createCachedBucketHullComputer(precomputeHullBuckets(merged)),
    [merged],
  );

  useEffect(() => {
    const animator = (animatorRef.current ??= createLensAnimator());
    return () => animator.cancel();
  }, []);

  useEffect(() => {
    const graph = sigma.getGraph() as MultiGraph;
    if (!graph || typeof graph.addNode !== 'function') return;
    const hadNodes = graph.order > 0;
    const viewChanged = prevViewRef.current !== view;
    const prevPhysicsEnabled = prevPhysicsEnabledRef.current;
    const nextLayoutSig = merged.nodes
      .filter((n) => n.attrs.ring === undefined || n.attrs.ring === 'knowledge')
      .map((n) => `${n.id}:${n.attrs.community ?? 'global'}`)
      .sort()
      .join('|');
    const layoutSigChanged = prevLayoutSigRef.current !== null && prevLayoutSigRef.current !== nextLayoutSig;
    const prevNodeIds = prevNodeIdsRef.current;

    syncGraphInPlace(graph, merged, workingSetRef.current);

    if (view === 'dag') {
      worldRef.current = createPhysicsWorld();
    } else {
      const nodeSeeds = merged.nodes.map((n) => ({
        id: n.id, x: n.attrs.x, y: n.attrs.y, community: n.attrs.community ?? 'global', ring: n.attrs.ring,
      }));
      const edgeSeeds = merged.edges.map((e) => ({
        source: e.source, target: e.target, structural: e.attrs.structural,
      }));
      syncPhysicsWorld(worldRef.current, nodeSeeds, edgeSeeds, view);
    }

    if (hadNodes && Object.keys(merged.targetPositions).length > 0) {
      if (viewChanged || view === 'dag') {
        const animator = (animatorRef.current ??= createLensAnimator());
        animator.animate(graph, merged.targetPositions, { duration: DEFAULT_LENS_DURATION_MS });
        if (lensTransitionUntilRef && lensTransitionUntilRef.current !== undefined) {
          lensTransitionUntilRef.current = performance.now() + DEFAULT_LENS_DURATION_MS + 50;
        }
      } else if (!physicsEnabled) {
        if (layoutSigChanged) {
          const rest = getWorldRestPositions(worldRef.current);
          const animTargets: Record<string, { x: number; y: number }> = {};
          for (const n of merged.nodes) {
            if (!graph.hasNode(n.id) || graph.getNodeAttribute(n.id, 'dragging') === true) continue;
            const isKnowledge = n.attrs.ring === undefined || n.attrs.ring === 'knowledge';
            const target = isKnowledge ? rest[n.id] : merged.targetPositions[n.id];
            if (!target) continue;
            if (!prevNodeIds.has(n.id)) writeNodePosition(graph, n.id, target.x, target.y);
            animTargets[n.id] = target;
          }
          if (Object.keys(animTargets).length > 0) {
            const animator = (animatorRef.current ??= createLensAnimator());
            animator.animate(graph, animTargets, { duration: DEFAULT_LENS_DURATION_MS });
            if (lensTransitionUntilRef && lensTransitionUntilRef.current !== undefined) {
              lensTransitionUntilRef.current = performance.now() + DEFAULT_LENS_DURATION_MS + 50;
            }
          }
        } else if (typeof sigma.scheduleRender === 'function') {
          sigma.scheduleRender();
        } else {
          sigma.refresh({ schedule: true });
        }
      } else {
        if (!prevPhysicsEnabled) {
          animatorRef.current?.cancel();
          if (lensTransitionUntilRef && lensTransitionUntilRef.current !== undefined) {
            lensTransitionUntilRef.current = 0;
          }
        }
        for (const n of merged.nodes) {
          if (prevNodeIds.has(n.id) || !graph.hasNode(n.id)) continue;
          const state = worldRef.current.nodes.get(n.id);
          if (state) writeNodePosition(graph, n.id, state.x, state.y);
        }
        if (typeof sigma.scheduleRender === 'function') sigma.scheduleRender();
        else sigma.refresh({ schedule: true });
      }
    } else {
      sigma.refresh({ schedule: true });
    }
    prevViewRef.current = view;
    prevPhysicsEnabledRef.current = physicsEnabled;
    prevLayoutSigRef.current = nextLayoutSig;
    prevNodeIdsRef.current = new Set(merged.nodes.map((n) => n.id));
  }, [sigma, merged, view, workingSetRef, lensTransitionUntilRef, physicsEnabled, worldRef]);

  const computeLiveHulls = useCallback(
    (graph: ReturnType<Sigma['getGraph']>) => {
      if (typeof graph.getNodeAttribute !== 'function') return [];
      if (merged.nodes.length === 0) {
        return buildHullsFromGraph(graph as unknown as MultiGraph, merged.communityLabels);
      }
      return hullComputer(graph as unknown as MultiGraph);
    },
    [merged.nodes.length, merged.communityLabels, hullComputer],
  );

  useEffect(() => {
    const graph = sigma.getGraph() as MultiGraph;
    if (!graph) return;
    const neuronById = new Map(neurons.map((n) => [n.id, n]));

    sigma.setSetting('nodeReducer', (node, data) => {
      if (view !== 'orbit' && (data.ring === 'executive' || data.ring === 'skill')) return { ...data, hidden: true };
      if (view === 'dag' && (data.ring === 'event' || !Object.prototype.hasOwnProperty.call(merged.targetPositions, node))) {
        return { ...data, hidden: true };
      }
      if (dimmedIds?.has(node)) {
        const dimmed: Record<string, unknown> = { ...data, color: dimHexColor((data.color as string) || '#475569', 0.78, STAGE_BG_HEX), label: '' };
        if (typeof data.borderColor === 'string') dimmed.borderColor = dimHexColor(data.borderColor, 0.78, STAGE_BG_HEX);
        return dimmed;
      }
      if (glowingIds.has(node)) {
        const glowData: Record<string, unknown> = { ...data, color: '#fbbf24', size: ((data.trueBaseSize as number) || (data.size as number) || 4) * 1.8 };
        if (node.startsWith('skill:')) {
          const n = neuronById.get(node);
          if (n) glowData.label = (n.payload?.label as string) ?? node.slice(6);
        }
        return glowData;
      }
      return selectedNodeId && node === selectedNodeId ? { ...data, highlighted: true, zIndex: 2 } : data;
    });

    sigma.setSetting('edgeReducer', (edge, data) => {
      if (typeof graph.source === 'function' && typeof graph.target === 'function' && graph.hasEdge?.(edge)) {
        const src = graph.source(edge);
        const tgt = graph.target(edge);
        if (view !== 'orbit') {
          const sR = graph.getNodeAttribute(src, 'ring');
          const tR = graph.getNodeAttribute(tgt, 'ring');
          if (sR === 'executive' || sR === 'skill' || tR === 'executive' || tR === 'skill') return { ...data, hidden: true };
          if (
            view === 'dag' && (
              sR === 'event' || tR === 'event'
              || !Object.prototype.hasOwnProperty.call(merged.targetPositions, src)
              || !Object.prototype.hasOwnProperty.call(merged.targetPositions, tgt)
            )
          ) {
            return { ...data, hidden: true };
          }
        }
        if (selectedEdgeId && edge === selectedEdgeId) return { ...data, color: '#fbbf24', size: Math.max(2.5, (data.size as number) || 1.5), zIndex: 2 };
        if (dimmedIds && dimmedIds.size > 0 && (dimmedIds.has(src) || dimmedIds.has(tgt))) {
          return { ...data, color: dimHexColor((data.color as string) || '#334155', 0.78, STAGE_BG_HEX) };
        }
      }
      return data;
    });

    sigma.refresh({ schedule: true });
  }, [sigma, view, merged, neurons, glowingIds, dimmedIds, selectedNodeId, selectedEdgeId]);

  return <HullLayerController computeLiveHulls={computeLiveHulls} visible={view !== 'dag'} />;
};
