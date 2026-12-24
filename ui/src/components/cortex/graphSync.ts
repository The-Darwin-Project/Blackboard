// BlackBoard/ui/src/components/cortex/graphSync.ts
// @ai-rules:
// 1. [Constraint]: Pure MultiGraph in-place diffing + WebGL probe (kept in .ts for ESLint react-refresh).
// 2. [Pattern]: Enforces all 4 LRU working-set invariants: preserve materializedNodes & pulse edges,
//    reconcile cold-start collisions, recount typeCounts & rebuildMerge on remount, atomic evictLru trim.
// 3. [Gotcha]: probeWebGLAvailability skips loseContext() on already-lost contexts to avoid noisy warnings.
// 4. [Pattern]: precomputeHullBuckets + createCachedBucketHullComputer skip non-hull nodes and cache
//    convex hulls across camera pan/zoom/hover frames via a fast numeric coordinate signature.
import type { MultiGraph } from 'graphology';
import { COMMUNITY_HULL_COLORS } from '../../constants/colors';
import { computeCommunityHulls } from '../../lib/graph/communityHulls';
import { compareCommunityIds, MAX_ORBIT_DISCS } from '../../lib/graph/fermatLayout';
import type { CommunityHull, Point2D } from '../../lib/graph/types';
import {
  DEFAULT_TYPE_BUDGET, evictLru, rebuildMerge, seedLastPulse, type KnowledgeNodeAttributes,
} from './cortex-pulse-handler';
import type { MergedGraphData } from './graphMerge';

const KNOWLEDGE_RING_TYPES = new Set(['lesson', 'memory', 'knowledge']);

export interface HullBucket {
  id: string;
  label: string;
  color: string;
  nodeIds: string[];
}

export interface WorkingSetRefs {
  materializedNodes: Map<string, KnowledgeNodeAttributes>;
  typeCounts: Map<string, number>;
  lastPulse: Map<string, number>;
}

/** Pre-mount WebGL capability probe; acquires distinct scratch contexts and releases non-lost ones. */
export function probeWebGLAvailability(requiredContexts = 3): boolean {
  const acquired: Array<WebGLRenderingContext | WebGL2RenderingContext> = [];
  try {
    for (let i = 0; i < requiredContexts; i++) {
      const canvas = document.createElement('canvas');
      const gl = (canvas.getContext('webgl2')
        ?? canvas.getContext('webgl')
        ?? canvas.getContext('experimental-webgl')) as WebGLRenderingContext | WebGL2RenderingContext | null;
      if (!gl) return false;
      acquired.push(gl);
    }
    if (acquired.some((gl) => typeof gl.isContextLost === 'function' && gl.isContextLost())) {
      return false;
    }
    return true;
  } catch {
    return false;
  } finally {
    for (const gl of acquired) {
      try {
        if (typeof gl.isContextLost === 'function' && gl.isContextLost()) continue;
        gl.getExtension?.('WEBGL_lose_context')?.loseContext();
      } catch { /* ignore cleanup errors */ }
    }
  }
}

function computeCappedCommunityHulls(
  groups: Map<string, Point2D[]>,
  communityLabels: Record<string, string>,
): CommunityHull[] {
  const activeHullEntries = [...groups.entries()]
    .sort(([a], [b]) => compareCommunityIds(a, b))
    .slice(0, MAX_ORBIT_DISCS);
  return computeCommunityHulls(
    activeHullEntries.map(([id, points]) => ({
      id,
      label: communityLabels[id] ?? id,
      points,
      color: COMMUNITY_HULL_COLORS[id] ?? '#64748b',
    })),
    1.15,
  );
}

/** Precomputes capped C0..C11 community node buckets so live hull updates skip non-hull nodes. */
export function precomputeHullBuckets(merged: MergedGraphData): HullBucket[] {
  const groups = new Map<string, string[]>();
  for (const { id, attrs } of merged.nodes) {
    if (attrs.ring === 'executive' || attrs.ring === 'skill' || attrs.ring === 'event') continue;
    const community = attrs.community;
    if (!community || community === 'global') continue;
    const list = groups.get(community);
    if (list) list.push(id); else groups.set(community, [id]);
  }
  return [...groups.entries()]
    .sort(([a], [b]) => compareCommunityIds(a, b))
    .slice(0, MAX_ORBIT_DISCS)
    .map(([id, nodeIds]) => ({
      id,
      label: merged.communityLabels[id] ?? id,
      color: COMMUNITY_HULL_COLORS[id] ?? '#64748b',
      nodeIds,
    }));
}

/** Creates a memoized live hull computer backed by precomputed community buckets. */
export function createCachedBucketHullComputer(
  buckets: readonly HullBucket[],
): (graph: Pick<MultiGraph, 'hasNode' | 'getNodeAttribute'>) => CommunityHull[] {
  let lastSig: string | null = null;
  let lastHulls: CommunityHull[] = [];
  const totalIds = buckets.reduce((sum, b) => sum + b.nodeIds.length, 0);
  const xs = new Float64Array(totalIds);
  const ys = new Float64Array(totalIds);
  const counts = new Int32Array(buckets.length);

  return (graph) => {
    let count = 0;
    let sumX = 0;
    let sumY = 0;
    let wSum = 0;
    let cursor = 0;

    for (let b = 0; b < buckets.length; b++) {
      const ids = buckets[b].nodeIds;
      let bCount = 0;
      for (let i = 0; i < ids.length; i++) {
        const id = ids[i];
        if (!graph.hasNode(id)) continue;
        const x = graph.getNodeAttribute(id, 'x') as number;
        const y = graph.getNodeAttribute(id, 'y') as number;
        if (!Number.isFinite(x) || !Number.isFinite(y)) continue;
        xs[cursor] = x;
        ys[cursor] = y;
        cursor += 1;
        bCount += 1;
        count += 1;
        sumX += x;
        sumY += y;
        wSum += count * (x * 0.31 + y * 0.73);
      }
      counts[b] = bCount;
    }

    const sig = `${count}|${sumX.toFixed(2)}|${sumY.toFixed(2)}|${wSum.toFixed(2)}`;
    if (lastSig !== null && sig === lastSig) return lastHulls;

    const groups: Array<{ id: string; label: string; points: Point2D[]; color: string }> = [];
    let offset = 0;
    for (let b = 0; b < buckets.length; b++) {
      const bCount = counts[b];
      if (bCount === 0) continue;
      const bucket = buckets[b];
      const points = new Array<Point2D>(bCount);
      for (let i = 0; i < bCount; i++) {
        points[i] = { x: xs[offset + i], y: ys[offset + i] };
      }
      offset += bCount;
      groups.push({ id: bucket.id, label: bucket.label, points, color: bucket.color });
    }

    lastSig = sig;
    lastHulls = computeCommunityHulls(groups, 1.15);
    return lastHulls;
  };
}

export function buildHullsFromGraph(
  graph: Pick<MultiGraph, 'nodes' | 'getNodeAttribute'>,
  communityLabels: Record<string, string> = {},
): CommunityHull[] {
  const groups = new Map<string, Point2D[]>();
  for (const id of graph.nodes()) {
    const ring = graph.getNodeAttribute(id, 'ring') as string | undefined;
    if (ring === 'executive' || ring === 'skill' || ring === 'event') continue;
    const community = graph.getNodeAttribute(id, 'community') as string | undefined;
    if (!community || community === 'global') continue;
    const x = graph.getNodeAttribute(id, 'x') as number | undefined;
    const y = graph.getNodeAttribute(id, 'y') as number | undefined;
    if (typeof x !== 'number' || typeof y !== 'number' || !Number.isFinite(x) || !Number.isFinite(y)) continue;
    const list = groups.get(community);
    if (list) list.push({ x, y }); else groups.set(community, [{ x, y }]);
  }
  return computeCappedCommunityHulls(groups, communityLabels);
}

export function syncGraphInPlace(
  graph: MultiGraph,
  merged: MergedGraphData,
  workingSet: WorkingSetRefs,
  budget: number = DEFAULT_TYPE_BUDGET,
): { hulls: CommunityHull[] } {
  const wasEmpty = graph.order === 0;
  const desiredNodes = new Map(merged.nodes.map((n) => [n.id, n.attrs]));

  // 1) Drop stale nodes, NEVER dropping pulse-materialized nodes
  for (const id of graph.nodes()) {
    if (!desiredNodes.has(id) && !workingSet.materializedNodes.has(id)) graph.dropNode(id);
  }

  // 2) Upsert desired nodes; cold-start wins collisions & preserves lastPulse write-if-absent
  for (const { id, attrs } of merged.nodes) {
    if (workingSet.materializedNodes.has(id)) workingSet.materializedNodes.delete(id);
    if (graph.hasNode(id)) {
      const { x, y, ...nonPos } = attrs;
      void x; void y;
      graph.mergeNodeAttributes(id, nonPos);
    } else {
      graph.addNode(id, attrs);
    }
    if (KNOWLEDGE_RING_TYPES.has(attrs.neuronType)) seedLastPulse(workingSet.lastPulse, id);
  }

  // 3) Recount typeCounts from actual graph state & restore materializedNodes on remount
  workingSet.typeCounts.clear();
  for (const id of graph.nodes()) {
    const nt = graph.getNodeAttribute(id, 'neuronType') as string | undefined;
    if (nt && KNOWLEDGE_RING_TYPES.has(nt)) workingSet.typeCounts.set(nt, (workingSet.typeCounts.get(nt) ?? 0) + 1);
  }
  if (wasEmpty && workingSet.materializedNodes.size > 0) {
    rebuildMerge(graph, workingSet.materializedNodes, workingSet.typeCounts, workingSet.lastPulse, budget);
  }

  // 4) Atomic over-budget trim via evictLru
  for (const [nt] of workingSet.typeCounts) {
    while ((workingSet.typeCounts.get(nt) ?? 0) > budget) {
      if (!evictLru(graph, nt, workingSet.typeCounts, workingSet.lastPulse, workingSet.materializedNodes, budget)) break;
    }
  }

  // Diff structural edges in place (never drop structural:false live pulse edges)
  const desiredEdgeIds = new Set(merged.edges.map((e) => e.id));
  for (const edgeId of graph.edges()) {
    if (graph.getEdgeAttribute(edgeId, 'structural') === true && !desiredEdgeIds.has(edgeId)) graph.dropEdge(edgeId);
  }
  for (const e of merged.edges) {
    if (!graph.hasNode(e.source) || !graph.hasNode(e.target)) continue;
    if (graph.hasEdge(e.id)) graph.mergeEdgeAttributes(e.id, e.attrs);
    else graph.addEdgeWithKey(e.id, e.source, e.target, e.attrs);
  }

  const groups = new Map<string, Point2D[]>();
  for (const { id, attrs } of merged.nodes) {
    const pt = attrs.community && attrs.community !== 'global' && graph.hasNode(id) ? merged.targetPositions[id] : undefined;
    if (!pt || !attrs.community) continue;
    const list = groups.get(attrs.community);
    if (list) list.push(pt); else groups.set(attrs.community, [pt]);
  }
  const hulls = computeCappedCommunityHulls(groups, merged.communityLabels);
  return { hulls };
}
