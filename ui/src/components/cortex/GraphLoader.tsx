// BlackBoard/ui/src/components/cortex/GraphLoader.tsx
// @ai-rules:
// 1. [Pattern]: Syncs MergedGraphData into Sigma's live MultiGraph in-place via syncGraphInPlace,
//    animates lens coordinate transitions via createLensAnimator, and renders HullLayerController underlay.
// 2. [Constraint]: Same-lens updates preserve live/paused coordinates — only (viewChanged || view === 'dag') triggers animation.
// 3. [Constraint]: Installs merged nodeReducer (hiding exec/skills outside orbit, RGB #080d17 dim of color & borderColor,
//    glowingIds highlight + skill label reveal) and edgeReducer (hiding exec/skill edges, active edge highlight).
import { useCallback, useEffect, useRef, type FC, type RefObject } from 'react';
import { useSigma } from '@react-sigma/core';
import type Sigma from 'sigma';
import type { MultiGraph } from 'graphology';
import { dimHexColor, STAGE_BG_HEX } from '../../lib/graph/colorDim';
import { HullLayerController } from './HullLayerController';
import { createLensAnimator, DEFAULT_LENS_DURATION_MS } from './lensAnimator';
import type { CortexView, MergedGraphData } from './graphMerge';
import { buildHullsFromGraph, syncGraphInPlace, type WorkingSetRefs } from './graphSync';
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
}

export const GraphLoader: FC<GraphLoaderProps> = ({
  merged, workingSetRef, view, neurons, glowingIds, dimmedIds, selectedNodeId, selectedEdgeId,
  lensTransitionUntilRef,
}) => {
  const sigma = useSigma();
  const animatorRef = useRef<ReturnType<typeof createLensAnimator> | null>(null);
  const prevViewRef = useRef<CortexView>(view);

  useEffect(() => {
    const animator = (animatorRef.current ??= createLensAnimator());
    return () => animator.cancel();
  }, []);

  useEffect(() => {
    const graph = sigma.getGraph() as MultiGraph;
    if (!graph || typeof graph.addNode !== 'function') return;
    const hadNodes = graph.order > 0;
    const viewChanged = prevViewRef.current !== view;
    syncGraphInPlace(graph, merged, workingSetRef.current);
    if (hadNodes && Object.keys(merged.targetPositions).length > 0) {
      if (viewChanged || view === 'dag') {
        const animator = (animatorRef.current ??= createLensAnimator());
        animator.animate(graph, merged.targetPositions, { duration: DEFAULT_LENS_DURATION_MS });
        if (lensTransitionUntilRef && lensTransitionUntilRef.current !== undefined) {
          lensTransitionUntilRef.current = performance.now() + DEFAULT_LENS_DURATION_MS + 50;
        }
      } else if (typeof sigma.scheduleRender === 'function') {
        sigma.scheduleRender();
      } else {
        sigma.refresh();
      }
    } else {
      sigma.refresh();
    }
    prevViewRef.current = view;
  }, [sigma, merged, view, workingSetRef, lensTransitionUntilRef]);

  const computeLiveHulls = useCallback(
    (graph: ReturnType<Sigma['getGraph']>) => {
      if (typeof graph.getNodeAttribute !== 'function') return [];
      return buildHullsFromGraph(graph as unknown as MultiGraph, merged.communityLabels);
    },
    [merged.communityLabels],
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

    sigma.refresh();
  }, [sigma, view, merged, neurons, glowingIds, dimmedIds, selectedNodeId, selectedEdgeId]);

  return <HullLayerController computeLiveHulls={computeLiveHulls} visible={view !== 'dag'} />;
};
