// BlackBoard/ui/src/components/cortex/graphSync.test.ts
// @ai-rules:
// 1. [Pattern]: Pure unit tests (zero useSigma/DOM) covering T-13c contracts for graphMerge.ts and graphSync.ts.
// 2. [Constraint]: Verifies lowercase TopologyNode.type normalization, qdrant_alias canonical mapping,
//    includeEvents=false memory:* suppression, non-relationship knowledge anchoring, service borderColor,
//    DAG All Chains degree-0 filtering (without coldStart: true), and all 4 in-place MultiGraph LRU invariants.
import { describe, it, expect } from 'vitest';
import { MultiGraph } from 'graphology';
import {
  NEURON_DESCRIPTIONS,
  PHASE_TOOL_PRIORITY,
  TOOL_GROUPS,
  getExecutiveNeurons,
  getStructuralEdges,
} from './cortex-constants';
import {
  normalizeTopologyType,
  resolveCanonicalPulseId,
  buildMergedGraphData,
  formatCommunityLabel,
  RING,
} from './graphMerge';
import {
  buildHullsFromGraph,
  createCachedBucketHullComputer,
  precomputeHullBuckets,
  syncGraphInPlace,
  type WorkingSetRefs,
} from './graphSync';
import type { KnowledgeNodeAttributes } from './cortex-pulse-handler';
import type { Neuron } from './types';
import type { CognitiveTopologyResponse, TopologyNode, TopologyEdge } from '../../api/types';

function makeWorkingSet(): WorkingSetRefs {
  return {
    materializedNodes: new Map<string, KnowledgeNodeAttributes>(),
    typeCounts: new Map<string, number>(),
    lastPulse: new Map<string, number>(),
  };
}

function makeTopology(nodes: TopologyNode[], edges: TopologyEdge[] = []): CognitiveTopologyResponse {
  return {
    nodes,
    edges,
    communities: [
      { id: 'C0', label: 'C0', node_count: nodes.filter((n) => n.community === 'C0').length, services: ['service:kargo'], is_global: false },
      { id: 'C1', label: 'C1', node_count: nodes.filter((n) => n.community === 'C1').length, services: ['service:argocd'], is_global: false },
    ],
    stats: { node_count: nodes.length, edge_count: edges.length, community_count: 2, kg_degraded: false, cache_hit: false },
    kg_degraded: false,
    days: 30,
    generated_at: 1700000000,
  };
}

describe('graphMerge & graphSync pure invariants (T-13c)', () => {
  describe('normalizeTopologyType & resolveCanonicalPulseId', () => {
    it.each([
      ['Service', 'service'],
      ['Event', 'event'],
      ['Fix', 'fix'],
      ['Lesson', 'lesson'],
      ['Knowledge', 'knowledge'],
    ])('normalizes PascalCase TopologyNode.type %s -> %s', (raw, expected) => {
      expect(normalizeTopologyType(raw)).toBe(expected);
    });

    it('maps memory:{uuid5} -> event:{id} via qdrant_alias and passes unmapped ids through', () => {
      const aliasMap = new Map<string, string>([['memory:uuid-42', 'event:evt-42']]);
      expect(resolveCanonicalPulseId('memory:uuid-42', aliasMap)).toBe('event:evt-42');
      expect(resolveCanonicalPulseId('knowledge:fact-1', aliasMap)).toBe('knowledge:fact-1');
    });
  });

  describe('buildMergedGraphData', () => {
    it('normalizes topology types, deduplicates qdrant_alias, and sets explicit borderColor on service nodes', () => {
      const topology = makeTopology([
        { id: 'service:kargo', type: 'Service', label: 'kargo', properties: {}, heat: 2, degree: 2, community: 'C0', community_id: '0', store_origin: 'pg' },
        { id: 'event:evt-42', type: 'Event', label: 'evt-42', properties: {}, heat: 1, degree: 1, community: 'C0', community_id: '0', qdrant_alias: 'memory:uuid-42', store_origin: 'pg' },
        { id: 'fix:fix-1', type: 'Fix', label: 'Restart pod', properties: {}, heat: 0, degree: 1, community: 'C0', community_id: '0', store_origin: 'pg' },
      ]);
      const neurons: Neuron[] = [
        { id: 'memory:uuid-42', type: 'memory', heat: 3, payload: { event_id: 'evt-42', symptom: 'CrashLoop' } },
      ];

      const merged = buildMergedGraphData({
        neurons,
        topology,
        view: 'nebulae',
        includeEvents: true,
      });

      expect(merged.aliasToCanonicalMap.get('memory:uuid-42')).toBe('event:evt-42');
      // Canonical event exists, aliased memory duplicate is suppressed
      expect(merged.nodes.some((n) => n.id === 'event:evt-42')).toBe(true);
      expect(merged.nodes.some((n) => n.id === 'memory:uuid-42')).toBe(false);

      const svc = merged.nodes.find((n) => n.id === 'service:kargo')!;
      expect(svc.attrs.neuronType).toBe('service');
      expect(svc.attrs.type).toBe('border');
      expect(svc.attrs.borderColor).toBeTruthy();
      expect(svc.attrs.borderColor).not.toBe('#000000');
      expect(svc.attrs.size).toBeGreaterThanOrEqual(7);

      const evt = merged.nodes.find((n) => n.id === 'event:evt-42')!;
      expect(evt.attrs.neuronType).toBe('event');
      expect(evt.attrs.type).toBe('diamond');

      const fix = merged.nodes.find((n) => n.id === 'fix:fix-1')!;
      expect(fix.attrs.neuronType).toBe('fix');
    });

    it('suppresses event, fix, and memory:* neurons (and incident edges) when includeEvents is false even with empty aliasMap', () => {
      const topology = makeTopology(
        [
          { id: 'service:kargo', type: 'Service', label: 'kargo', properties: {}, heat: 0, degree: 1, community: 'C0', community_id: '0', store_origin: 'pg' },
          { id: 'event:evt-1', type: 'Event', label: 'evt-1', properties: {}, heat: 1, degree: 2, community: 'C0', community_id: '0', store_origin: 'pg' },
          { id: 'fix:evt-1', type: 'Fix', label: 'Restart pod', properties: {}, heat: 0, degree: 1, community: 'C0', community_id: '0', store_origin: 'pg' },
        ],
        [
          { id: 'e-svc-evt', source: 'service:kargo', target: 'event:evt-1', rel_type: 'AFFECTS', weight: 1, evidence: 'x', source_event_id: 'evt-1', store_origin: 'pg' },
          { id: 'e-evt-fix', source: 'event:evt-1', target: 'fix:evt-1', rel_type: 'FIXED_BY', weight: 1, evidence: 'y', source_event_id: 'evt-1', store_origin: 'pg' },
        ],
      );
      const neurons: Neuron[] = [
        { id: 'memory:raw-1', type: 'memory', heat: 1, payload: { symptom: 'OOM' } },
        { id: 'memory:raw-2', type: 'memory', heat: 0, payload: { symptom: 'Timeout' } },
        { id: 'lesson:les-1', type: 'lesson', heat: 1, payload: { title: 'Keep limits' } },
      ];

      const merged = buildMergedGraphData({
        neurons,
        topology,
        view: 'nebulae',
        includeEvents: false,
      });

      expect(merged.aliasToCanonicalMap.size).toBe(0);
      expect(merged.nodes.some((n) => n.id === 'event:evt-1')).toBe(false);
      expect(merged.nodes.some((n) => n.id === 'fix:evt-1')).toBe(false);
      expect(merged.nodes.some((n) => n.id === 'memory:raw-1')).toBe(false);
      expect(merged.nodes.some((n) => n.id === 'memory:raw-2')).toBe(false);
      expect(merged.edges.some((e) => e.id === 'e-svc-evt' || e.id === 'e-evt-fix')).toBe(false);
      expect(merged.nodes.some((n) => n.id === 'service:kargo')).toBe(true);
      expect(merged.nodes.some((n) => n.id === 'lesson:les-1')).toBe(true);
    });

    it('merges non-relationship knowledge facts from useCortexGraph() and anchors to service community or global', () => {
      const topology = makeTopology([
        { id: 'service:kargo', type: 'Service', label: 'kargo', properties: {}, heat: 0, degree: 1, community: 'C0', community_id: '0', store_origin: 'pg' },
      ]);
      const neurons: Neuron[] = [
        { id: 'knowledge:fact-conv', type: 'knowledge', heat: 0, payload: { topic: 'Naming', scope: 'convention', service: 'kargo' } },
        { id: 'knowledge:fact-own', type: 'knowledge', heat: 0, payload: { topic: 'Owner', scope: 'ownership' } },
        { id: 'knowledge:fact-hist', type: 'knowledge', heat: 0, payload: { topic: 'Migration', scope: 'historical', service: 'unknown-svc' } },
      ];

      const merged = buildMergedGraphData({
        neurons,
        topology,
        view: 'nebulae',
        includeEvents: true,
      });

      const conv = merged.nodes.find((n) => n.id === 'knowledge:fact-conv');
      const own = merged.nodes.find((n) => n.id === 'knowledge:fact-own');
      const hist = merged.nodes.find((n) => n.id === 'knowledge:fact-hist');

      expect(conv).toBeDefined();
      expect(conv!.attrs.community).toBe('C0');
      expect(own).toBeDefined();
      expect(own!.attrs.community).toBe('global');
      expect(hist).toBeDefined();
      expect(hist!.attrs.community).toBe('global');
    });

    it('filters degree-0 isolates in DAG All Chains mode without coldStart: true dropping non-C0 connected chains', () => {
      const topology = makeTopology(
        [
          { id: 'service:kargo', type: 'Service', label: 'kargo', properties: {}, heat: 0, degree: 1, community: 'C0', community_id: '0', store_origin: 'pg' },
          { id: 'event:evt-c0', type: 'Event', label: 'evt-c0', properties: {}, heat: 0, degree: 1, community: 'C0', community_id: '0', store_origin: 'pg' },
          { id: 'service:argocd', type: 'Service', label: 'argocd', properties: {}, heat: 0, degree: 1, community: 'C1', community_id: '1', store_origin: 'pg' },
          { id: 'event:evt-c1', type: 'Event', label: 'evt-c1', properties: {}, heat: 0, degree: 1, community: 'C1', community_id: '1', store_origin: 'pg' },
          { id: 'knowledge:isolate', type: 'Knowledge', label: 'orphan', properties: {}, heat: 0, degree: 0, community: 'global', community_id: 'global', store_origin: 'qdrant' },
        ],
        [
          { id: 'e1', source: 'service:kargo', target: 'event:evt-c0', rel_type: 'AFFECTS', weight: 1, evidence: 'c0', source_event_id: 'evt-c0', store_origin: 'pg' },
          { id: 'e2', source: 'service:argocd', target: 'event:evt-c1', rel_type: 'AFFECTS', weight: 1, evidence: 'c1', source_event_id: 'evt-c1', store_origin: 'pg' },
        ],
      );

      const merged = buildMergedGraphData({
        neurons: [],
        topology,
        view: 'dag',
        dagDirection: 'LR',
        dagScope: 'all',
        includeEvents: true,
      });

      const ids = merged.nodes.map((n) => n.id);
      // Both C0 and C1 connected chains survive (proves coldStart: true was NOT used)
      expect(ids).toContain('service:kargo');
      expect(ids).toContain('event:evt-c0');
      expect(ids).toContain('service:argocd');
      expect(ids).toContain('event:evt-c1');
      // Degree-0 isolate is filtered out
      expect(ids).not.toContain('knowledge:isolate');
    });
  });

  describe('syncGraphInPlace (4 LRU & in-place diff invariants)', () => {
    it('1) preserves nodes in materializedNodes and non-structural pulse edges across 30s polls', () => {
      const graph = new MultiGraph();
      const ws = makeWorkingSet();

      const matAttrs: KnowledgeNodeAttributes = {
        x: 600, y: 100, size: 4, trueBaseSize: 4, color: '#06b6d4',
        label: 'pulsed-1', type: 'circle', neuronType: 'knowledge', fixed: true,
      };
      graph.addNode('knowledge:pulsed-1', matAttrs);
      graph.addNode('service:kargo', { x: 0, y: 0, size: 5, trueBaseSize: 5, color: '#3b82f6', label: 'kargo', type: 'border', borderColor: '#93c5fd', neuronType: 'service', fixed: true });
      graph.addEdgeWithKey('pulse-edge-1', 'service:kargo', 'knowledge:pulsed-1', { structural: false, color: '#fbbf24' });
      ws.materializedNodes.set('knowledge:pulsed-1', matAttrs);
      ws.typeCounts.set('knowledge', 1);
      ws.lastPulse.set('knowledge:pulsed-1', 5000);

      const merged = buildMergedGraphData({
        neurons: [],
        topology: makeTopology([
          { id: 'service:kargo', type: 'Service', label: 'kargo', properties: {}, heat: 1, degree: 0, community: 'C0', community_id: '0', store_origin: 'pg' },
        ]),
        view: 'nebulae',
        includeEvents: true,
      });

      syncGraphInPlace(graph, merged, ws);

      expect(graph.hasNode('knowledge:pulsed-1')).toBe(true);
      expect(ws.materializedNodes.has('knowledge:pulsed-1')).toBe(true);
      expect(graph.hasEdge('pulse-edge-1')).toBe(true);
    });

    it('2) reconciles cold-start collision: cold-start wins, removes from materializedNodes, preserves lastPulse write-if-absent', () => {
      const graph = new MultiGraph();
      const ws = makeWorkingSet();

      const matAttrs: KnowledgeNodeAttributes = {
        x: 600, y: 100, size: 4, trueBaseSize: 4, color: '#06b6d4',
        label: 'old-materialized', type: 'circle', neuronType: 'knowledge', fixed: true,
      };
      graph.addNode('knowledge:collides', matAttrs);
      ws.materializedNodes.set('knowledge:collides', matAttrs);
      ws.typeCounts.set('knowledge', 1);
      ws.lastPulse.set('knowledge:collides', 99_000);

      const merged = buildMergedGraphData({
        neurons: [
          { id: 'knowledge:collides', type: 'knowledge', heat: 5, payload: { topic: 'Fresh Cold-Start', scope: 'convention' } },
        ],
        topology: makeTopology([]),
        view: 'nebulae',
        includeEvents: true,
      });

      syncGraphInPlace(graph, merged, ws);

      expect(graph.hasNode('knowledge:collides')).toBe(true);
      expect(graph.getNodeAttribute('knowledge:collides', 'label')).toContain('Fresh Cold-Start');
      expect(ws.materializedNodes.has('knowledge:collides')).toBe(false);
      expect(ws.typeCounts.get('knowledge')).toBe(1);
      expect(ws.lastPulse.get('knowledge:collides')).toBe(99_000);
    });

    it('3) recounts typeCounts on node drops and restores materializedNodes via rebuildMerge on fresh-graph remount', () => {
      const graph = new MultiGraph();
      const ws = makeWorkingSet();

      // Poll 1: two cold-start knowledge nodes
      const poll1 = buildMergedGraphData({
        neurons: [
          { id: 'knowledge:k1', type: 'knowledge', heat: 0, payload: { topic: 'K1', scope: 'convention' } },
          { id: 'knowledge:k2', type: 'knowledge', heat: 0, payload: { topic: 'K2', scope: 'convention' } },
        ],
        topology: makeTopology([]),
        view: 'nebulae',
        includeEvents: true,
      });
      syncGraphInPlace(graph, poll1, ws);
      expect(ws.typeCounts.get('knowledge')).toBe(2);

      // Poll 2: k2 disappears -> dropped and typeCounts decremented
      const poll2 = buildMergedGraphData({
        neurons: [
          { id: 'knowledge:k1', type: 'knowledge', heat: 0, payload: { topic: 'K1', scope: 'convention' } },
        ],
        topology: makeTopology([]),
        view: 'nebulae',
        includeEvents: true,
      });
      syncGraphInPlace(graph, poll2, ws);
      expect(graph.hasNode('knowledge:k2')).toBe(false);
      expect(ws.typeCounts.get('knowledge')).toBe(1);

      // Simulate SigmaContainer remount with fresh empty MultiGraph & lifted workingSet containing a materialized node
      const matAttrs: KnowledgeNodeAttributes = {
        x: 610, y: 20, size: 4, trueBaseSize: 4, color: '#06b6d4',
        label: 'mat-survives', type: 'circle', neuronType: 'knowledge', fixed: true,
      };
      ws.materializedNodes.set('knowledge:mat-survives', matAttrs);
      ws.lastPulse.set('knowledge:mat-survives', 12345);

      const remountedGraph = new MultiGraph();
      syncGraphInPlace(remountedGraph, poll2, ws);

      expect(remountedGraph.hasNode('knowledge:k1')).toBe(true);
      expect(remountedGraph.hasNode('knowledge:mat-survives')).toBe(true);
      expect(ws.typeCounts.get('knowledge')).toBe(2);
    });

    it('4) trims atomically via evictLru when diff additions push a neuronType over budget', () => {
      const graph = new MultiGraph();
      const ws = makeWorkingSet();
      ws.lastPulse.set('knowledge:coldest', 0);
      ws.lastPulse.set('knowledge:warm-1', 100);
      ws.lastPulse.set('knowledge:warm-2', 200);
      ws.lastPulse.set('knowledge:warm-3', 300);

      const merged = buildMergedGraphData({
        neurons: [
          { id: 'knowledge:coldest', type: 'knowledge', heat: 0, payload: { topic: 'Coldest', scope: 'convention' } },
          { id: 'knowledge:warm-1', type: 'knowledge', heat: 0, payload: { topic: 'W1', scope: 'convention' } },
          { id: 'knowledge:warm-2', type: 'knowledge', heat: 0, payload: { topic: 'W2', scope: 'convention' } },
          { id: 'knowledge:warm-3', type: 'knowledge', heat: 0, payload: { topic: 'W3', scope: 'convention' } },
        ],
        topology: makeTopology([]),
        view: 'nebulae',
        includeEvents: true,
      });

      syncGraphInPlace(graph, merged, ws, 3);

      expect(graph.hasNode('knowledge:coldest')).toBe(false);
      expect(ws.materializedNodes.has('knowledge:coldest')).toBe(false);
      expect(ws.lastPulse.has('knowledge:coldest')).toBe(false);
      expect(ws.typeCounts.get('knowledge')).toBe(3);
      expect(graph.hasNode('knowledge:warm-3')).toBe(true);
    });
  });

  describe('Orbit visual fidelity: nebula labels, global exclusion, and RING separation', () => {
    it('formats human-readable C0 · <service> / custom labels without double-prefixing and excludes global hulls', () => {
      expect(formatCommunityLabel({ id: 'C0', label: 'C0', node_count: 3, services: ['service:kargo'], is_global: false }, 'C0')).toBe('C0 · kargo');
      expect(formatCommunityLabel({ id: 'C1', label: 'Checkout & Payments', node_count: 4, services: ['service:pay'], is_global: false }, 'C1')).toBe('C1 · Checkout & Payments');
      expect(formatCommunityLabel({ id: 'C2', label: 'C2 · GitOps', node_count: 2, services: [], is_global: false }, 'C2')).toBe('C2 · GitOps');

      const topology = makeTopology([
        { id: 'service:kargo', type: 'Service', label: 'kargo', properties: {}, heat: 1, degree: 2, community: 'C0', community_id: '0', store_origin: 'pg' },
        { id: 'event:e1', type: 'Event', label: 'e1', properties: {}, heat: 1, degree: 1, community: 'C0', community_id: '0', store_origin: 'pg' },
        { id: 'fix:f1', type: 'Fix', label: 'f1', properties: {}, heat: 0, degree: 1, community: 'C0', community_id: '0', store_origin: 'pg' },
        { id: 'knowledge:g1', type: 'Knowledge', label: 'g1', properties: {}, heat: 0, degree: 0, community: 'global', community_id: 'global', store_origin: 'qdrant' },
        { id: 'knowledge:g2', type: 'Knowledge', label: 'g2', properties: {}, heat: 0, degree: 0, community: 'global', community_id: 'global', store_origin: 'qdrant' },
        { id: 'knowledge:g3', type: 'Knowledge', label: 'g3', properties: {}, heat: 0, degree: 0, community: 'global', community_id: 'global', store_origin: 'qdrant' },
      ]);

      const merged = buildMergedGraphData({
        neurons: [],
        topology,
        activeEvents: [{ id: 'evt-active-1', status: 'active', service: 'kargo' } as never],
        view: 'orbit',
        includeEvents: true,
      });

      expect(RING.events).toBe(1340);
      expect(merged.communityLabels.C0).toBe('C0 · kargo');
      expect(merged.communityLabels.global).toBeUndefined();

      const graph = new MultiGraph();
      const ws = makeWorkingSet();
      const { hulls } = syncGraphInPlace(graph, merged, ws);
      const c0Hull = hulls.find((h) => h.id === 'C0');
      expect(c0Hull).toBeDefined();
      expect(c0Hull!.label).toBe('C0 · kargo');
      expect(hulls.some((h) => h.id === 'global')).toBe(false);

      // buildHullsFromGraph tracks live graph (x, y) coordinates and preserves labels
      const liveHulls = buildHullsFromGraph(graph, merged.communityLabels);
      expect(liveHulls.find((h) => h.id === 'C0')?.label).toBe('C0 · kargo');
      expect(liveHulls.some((h) => h.id === 'global')).toBe(false);

      // Active event ring sits cleanly outside orbiting knowledge discs
      const activePt = merged.targetPositions['evt-active-1'];
      expect(Math.hypot(activePt.x, activePt.y)).toBeCloseTo(RING.events, 3);
      expect(Math.hypot(merged.targetPositions['service:kargo'].x, merged.targetPositions['service:kargo'].y)).toBeLessThan(RING.events);
    });

    it('caps rendered community hulls to MAX_ORBIT_DISCS (12) when an older backend returns >12 communities', () => {
      const nodes = Array.from({ length: 15 }, (_, i) => [0, 1, 2].map((j) => ({
        id: `service:svc-${i}-${j}`,
        type: 'Service' as const,
        label: `svc-${i}-${j}`,
        properties: {},
        heat: 0,
        degree: 1,
        community: `C${i}`,
        community_id: String(i),
        store_origin: 'pg' as const,
      }))).flat();
      const merged = buildMergedGraphData({
        neurons: [],
        topology: makeTopology(nodes),
        view: 'orbit',
        includeEvents: false,
      });
      const graph = new MultiGraph();
      const ws = makeWorkingSet();
      const { hulls } = syncGraphInPlace(graph, merged, ws);
      expect(hulls.length).toBe(12);
      expect(hulls.some((h) => h.id === 'C12' || h.id === 'C13' || h.id === 'C14')).toBe(false);

      const liveHulls = buildHullsFromGraph(graph, merged.communityLabels);
      expect(liveHulls.length).toBe(12);
      expect(liveHulls.some((h) => h.id === 'C12' || h.id === 'C13' || h.id === 'C14')).toBe(false);
    });

    it('places activeEvents at least 100px outside the outermost nebulae node when view is nebulae', () => {
      const nodes = Array.from({ length: 12 }, (_, i) => [0, 1, 2, 3].map((j) => ({
        id: `service:svc-${i}-${j}`,
        type: 'Service' as const,
        label: `svc-${i}-${j}`,
        properties: {},
        heat: 0,
        degree: 1,
        community: `C${i}`,
        community_id: String(i),
        store_origin: 'pg' as const,
      }))).flat();
      const merged = buildMergedGraphData({
        neurons: [],
        topology: makeTopology(nodes),
        activeEvents: [{ id: 'evt-active-neb', status: 'active', service: 'svc-0-0' } as never],
        view: 'nebulae',
        includeEvents: true,
      });

      const maxKnowledgeRadius = Math.max(
        ...merged.nodes
          .filter((n) => n.attrs.ring === 'knowledge')
          .map((n) => Math.hypot(n.attrs.x, n.attrs.y)),
      );
      const activePt = merged.targetPositions['evt-active-neb'];
      expect(Math.hypot(activePt.x, activePt.y)).toBeGreaterThanOrEqual(maxKnowledgeRadius + 100);
    });

    it('strips synthetic global hub node and -> global spoke edges while softening unclustered global starfield nodes', () => {
      const topology = makeTopology(
        [
          { id: 'global', type: 'Service', label: 'global', properties: {}, heat: 0, degree: 2, community: 'global', community_id: 'global', store_origin: 'pg' },
          { id: 'lesson:clustered', type: 'Lesson', label: 'Clustered Lesson', properties: {}, heat: 2, degree: 1, community: 'C0', community_id: '0', store_origin: 'pg' },
          { id: 'lesson:orphan', type: 'Lesson', label: 'Orphan Lesson', properties: {}, heat: 2, degree: 1, community: 'global', community_id: 'global', store_origin: 'pg' },
          { id: 'knowledge:gfact', type: 'Knowledge', label: 'Global Fact', properties: {}, heat: 0, degree: 1, community: 'global', community_id: 'global', store_origin: 'qdrant' },
        ],
        [
          { id: 'e-les-global', source: 'lesson:orphan', target: 'global', rel_type: 'APPLIES_TO', weight: 1, evidence: 'x', source_event_id: 'e1', store_origin: 'pg' },
          { id: 'e-know-global', source: 'knowledge:gfact', target: 'global', rel_type: 'APPLIES_TO', weight: 1, evidence: 'y', source_event_id: 'e2', store_origin: 'qdrant' },
        ],
      );
      const neurons: Neuron[] = [
        { id: 'knowledge:neuron-global', type: 'knowledge', heat: 0, payload: { topic: 'Unclustered', scope: 'ownership' } },
      ];

      const merged = buildMergedGraphData({
        neurons,
        topology,
        view: 'orbit',
        includeEvents: true,
      });

      expect(merged.nodes.some((n) => n.id === 'global')).toBe(false);
      expect(merged.edges.some((e) => e.id === 'e-les-global' || e.id === 'e-know-global')).toBe(false);
      expect(merged.edges.some((e) => e.source === 'global' || e.target === 'global')).toBe(false);

      const clusteredLesson = merged.nodes.find((n) => n.id === 'lesson:clustered')!;
      const orphanLesson = merged.nodes.find((n) => n.id === 'lesson:orphan')!;
      const gfact = merged.nodes.find((n) => n.id === 'knowledge:gfact')!;
      const nGlobal = merged.nodes.find((n) => n.id === 'knowledge:neuron-global')!;

      expect(orphanLesson.attrs.community).toBe('global');
      expect(orphanLesson.attrs.size).toBeLessThan(clusteredLesson.attrs.size);
      expect(orphanLesson.attrs.color).not.toBe(clusteredLesson.attrs.color);
      expect(gfact.attrs.community).toBe('global');
      expect(nGlobal.attrs.community).toBe('global');
      expect(nGlobal.attrs.size).toBeLessThanOrEqual(3);
    });

    it('dynamically expands activeEvents radius to Math.ceil(maxPosRadius + 140) > RING.events on 12x60 nebulae layout', () => {
      const nodes = Array.from({ length: 12 }, (_, c) => Array.from({ length: 60 }, (_, i) => ({
        id: `service:svc-${c}-${i}`,
        type: 'Service' as const,
        label: `svc-${c}-${i}`,
        properties: {},
        heat: 0,
        degree: 1,
        community: `C${c}`,
        community_id: String(c),
        store_origin: 'pg' as const,
      }))).flat();

      const merged = buildMergedGraphData({
        neurons: [],
        topology: makeTopology(nodes),
        activeEvents: [{ id: 'evt-big-neb', status: 'active', service: 'svc-0-0' } as never],
        view: 'nebulae',
        includeEvents: true,
      });

      const maxPosRadius = Math.max(
        ...merged.nodes
          .filter((n) => n.attrs.ring === 'knowledge')
          .map((n) => Math.hypot(n.attrs.x, n.attrs.y)),
      );
      const evt = merged.targetPositions['evt-big-neb'];
      const evtRadius = Math.hypot(evt.x, evt.y);
      expect(evtRadius).toBeGreaterThan(RING.events);
      expect(evtRadius).toBeCloseTo(Math.ceil(maxPosRadius + 140), 5);
    });

    it('computes and caches 2,500-node bucket hulls under strict time budget', () => {
      const nodes = Array.from({ length: 2500 }, (_, i) => {
        const comm = i < 1200 ? `C${i % 12}` : 'global';
        return {
          id: `knowledge:n-${i}`,
          type: 'Knowledge' as const,
          label: `n-${i}`,
          properties: {},
          heat: 0,
          degree: 1,
          community: comm,
          community_id: comm === 'global' ? 'global' : String(i % 12),
          store_origin: 'qdrant' as const,
        };
      });

      const merged = buildMergedGraphData({
        neurons: [],
        topology: makeTopology(nodes),
        view: 'orbit',
        includeEvents: false,
      });

      const graph = new MultiGraph();
      for (const n of merged.nodes) graph.addNode(n.id, { ...n.attrs });

      const computer = createCachedBucketHullComputer(precomputeHullBuckets(merged));

      // Warm up JIT / GC like orbitalPhysics benchmark does (60-step average)
      const firstCold = computer(graph);
      const firstCached = computer(graph);
      expect(firstCold.length).toBe(12);
      expect(firstCached).toBe(firstCold);

      const t0 = performance.now();
      let cold = firstCold;
      for (let i = 0; i < 10; i++) {
        graph.setNodeAttribute('knowledge:n-0', 'x', 500 + i);
        cold = computer(graph);
      }
      const coldAvgMs = (performance.now() - t0) / 10;

      const t1 = performance.now();
      let cached = cold;
      for (let i = 0; i < 50; i++) {
        cached = computer(graph);
      }
      const cachedAvgMs = (performance.now() - t1) / 50;

      console.log(`[hull-bench] 2500 nodes: coldAvg=${coldAvgMs.toFixed(3)}ms cachedAvg=${cachedAvgMs.toFixed(3)}ms hulls=${cold.length}`);
      expect(cold.length).toBe(12);
      expect(coldAvgMs).toBeLessThan(5);
      expect(cached).toBe(cold);
      expect(cachedAvgMs).toBeLessThan(0.5);
    });
  });

  describe('cortex-constants Jira attachment parity (C1-8)', () => {
    it('registers tool:attach_jira_file in descriptions, executive neurons, and dispatch edges', () => {
      expect(NEURON_DESCRIPTIONS['tool:attach_jira_file']).toBeTruthy();
      expect(getExecutiveNeurons().some((n) => n.id === 'tool:attach_jira_file')).toBe(true);
      expect(getStructuralEdges()).toContainEqual({
        source: 'phase:dispatch',
        target: 'tool:attach_jira_file',
      });
    });

    it('has zero dangling tool or executive edges across PHASE_TOOL_PRIORITY and TOOL_GROUPS (43 tools)', () => {
      const executiveIds = new Set(getExecutiveNeurons().map((n) => n.id));
      const allGroupedTools = Object.values(TOOL_GROUPS).flat();
      expect(allGroupedTools).toHaveLength(43);
      expect(new Set(allGroupedTools).size).toBe(43);

      for (const tool of allGroupedTools) {
        const toolId = `tool:${tool}`;
        expect(executiveIds.has(toolId)).toBe(true);
        expect(NEURON_DESCRIPTIONS[toolId]).toBeTruthy();
      }

      for (const [phase, tools] of Object.entries(PHASE_TOOL_PRIORITY)) {
        expect(executiveIds.has(`phase:${phase}`)).toBe(true);
        for (const tool of tools) {
          expect(executiveIds.has(`tool:${tool}`)).toBe(true);
        }
      }

      for (const edge of getStructuralEdges()) {
        expect(executiveIds.has(edge.source)).toBe(true);
        expect(executiveIds.has(edge.target)).toBe(true);
      }

      expect(NEURON_DESCRIPTIONS['agent:sysadmin']).not.toMatch(/Gemini CLI/i);
      expect(NEURON_DESCRIPTIONS['agent:explorer']).not.toMatch(/Gemini Flash Lite/i);
    });
  });
});
