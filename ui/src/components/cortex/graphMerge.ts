// BlackBoard/ui/src/components/cortex/graphMerge.ts
// @ai-rules:
// 1. [Constraint]: Pure data prep (zero Sigma/DOM). Normalizes PascalCase TopologyNode.type to lowercase;
//    strips synthetic 'global' hub node and its spoke edges.
// 2. [Pattern]: Builds aliasToCanonicalMap (qdrant_alias -> event:{id}); suppresses event/fix/memory:* when !includeEvents.
// 3. [Gotcha]: Service nodes MUST set explicit non-#000000 borderColor (NodeBorderProgram defaults to #000000).
// 4. [Constraint]: DAG mode pre-filters via selectColdStartDagNodes (focused) or degree>0 (all), never coldStart:true.
import { NEURON_COLORS, AGENT_NEURON_COLORS, DOMAIN_NEURON_COLORS, SKILL_TAG_COLORS } from '../../constants/colors';
import { getExecutiveNeurons, getStructuralEdges, eventColor, PHASE_SKILL_FOLDERS } from './cortex-constants';
import { computeFermatLayout, DUST_BELT_OUTER_R, ORBIT_EVEN_TIER_R, ORBIT_ODD_TIER_R } from '../../lib/graph/fermatLayout';
import { buildCausalDagLevels, selectColdStartDagNodes } from '../../lib/graph/causalDag';
import { assignParallelEdgeCurves } from '../../lib/graph/edgeCurves';
import { dimHexColor, STAGE_BG_HEX } from '../../lib/graph/colorDim';
import type { ActiveEvent, CognitiveTopologyResponse, TopologyCommunity } from '../../api/types';
import type { DagDirection, GraphKernelEdge, GraphKernelNode } from '../../lib/graph/types';
import type { Neuron } from './types';

export type CortexView = 'orbit' | 'nebulae' | 'dag';
export const RING = { executive: 280, skills: 460, knowledge: { min: ORBIT_EVEN_TIER_R, max: ORBIT_ODD_TIER_R }, events: DUST_BELT_OUTER_R + 120 } as const;
const SERVICE_BORDER_COLOR = '#93c5fd';
const EXEC_TYPES = new Set(['tool', 'phase', 'agent', 'domain', 'thinking']);

export function computeActiveEventRadius(view: CortexView, maxPosRadius: number): number {
  if (view === 'nebulae' && Number.isFinite(maxPosRadius) && maxPosRadius > 0) {
    return Math.max(RING.events, Math.ceil(maxPosRadius + 140));
  }
  return RING.events;
}

function softenGlobalDust(rawSize: number, rawColor: string, community: string, nt: string): { size: number; color: string } {
  if (community === 'global' && nt !== 'service' && nt !== 'event') {
    return {
      size: Math.max(2, Math.round(rawSize * 0.72 * 10) / 10),
      color: dimHexColor(rawColor, 0.28, STAGE_BG_HEX),
    };
  }
  return { size: rawSize, color: rawColor };
}

export interface MergeGraphInput {
  neurons: Neuron[]; executiveHeat?: Record<string, number>; topology?: CognitiveTopologyResponse | null;
  activeEvents?: ActiveEvent[]; view: CortexView; includeEvents: boolean; dagDirection?: DagDirection;
  dagScope?: 'focused' | 'all'; activeNodeId?: string | null; searchQuery?: string; communityId?: string | null;
}
export interface MergedNodeAttrs {
  x: number; y: number; size: number; trueBaseSize: number; color: string; label: string; type: string;
  neuronType: string; community?: string; borderColor?: string; fixed?: boolean; weight?: number;
  ring?: 'executive' | 'skill' | 'knowledge' | 'event';
}
export interface MergedNode { id: string; attrs: MergedNodeAttrs; }
export interface MergedEdge {
  id: string; source: string; target: string;
  attrs: { structural: boolean; type: 'line' | 'curved'; color: string; size: number; curvature?: number; rel_type?: string; weight?: number; evidence?: string; store_origin?: string; };
}
export interface MergedGraphData {
  nodes: MergedNode[]; edges: MergedEdge[];
  aliasToCanonicalMap: Map<string, string>; targetPositions: Record<string, { x: number; y: number }>;
  communityLabels: Record<string, string>;
}

export const normalizeTopologyType = (type: string): string => type.trim().toLowerCase();
export const resolveCanonicalPulseId = (id: string, aliasMap: ReadonlyMap<string, string>): string => aliasMap.get(id) ?? id;

export function formatCommunityLabel(community: TopologyCommunity | undefined, id: string): string {
  if (!community) return id;
  const raw = (community.label || '').trim();
  if (raw && raw !== community.id) {
    return raw.startsWith(community.id) ? raw : `${community.id} · ${raw}`;
  }
  const svcs = (community.services ?? [])
    .filter((s) => Boolean(s) && s !== 'global')
    .map((s) => s.replace(/^service:/, ''));
  if (svcs.length === 0) return community.id;
  return svcs.length <= 2 ? `${community.id} · ${svcs.join(', ')}` : `${community.id} · ${svcs[0]} +${svcs.length - 1}`;
}

export function getNeuronColor(neuron: { type: string; id: string }): string {
  if (neuron.type === 'agent') return AGENT_NEURON_COLORS[neuron.id.replace('agent:', '')] ?? NEURON_COLORS.agent;
  if (neuron.type === 'domain') return DOMAIN_NEURON_COLORS[neuron.id.replace('domain:', '')] ?? NEURON_COLORS.domain;
  return NEURON_COLORS[neuron.type] ?? '#6b7280';
}

export function getNeuronSize(heat: number, type: string): number {
  const base = type === 'service' ? 8 : type === 'agent' ? 6 : (type === 'phase' || type === 'domain' || type === 'event' || type === 'thinking') ? 5 : type === 'tool' ? 4 : 3;
  return base + (heat > 0 ? Math.min(Math.log(heat + 1), type === 'skill' ? 2 : 4) : 0);
}

function neuronLabel(n: Neuron): string {
  if (n.type === 'memory') {
    const s = n.payload?.symptom as string | undefined;
    return s ? s.slice(0, 30) : ((n.payload?.service as string | undefined) || n.id.slice(0, 12));
  }
  if (n.type === 'knowledge') {
    const t = n.payload?.topic as string | undefined;
    const sc = n.payload?.scope as string | undefined;
    return t ? (sc ? `${t.slice(0, 25)} [${sc}]` : t.slice(0, 25)) : n.id.slice(0, 12);
  }
  return (n.payload?.label as string) ?? (n.payload?.title as string) ?? n.id.slice(0, 15);
}

export function buildMergedGraphData(input: MergeGraphInput): MergedGraphData {
  const { neurons, executiveHeat, topology, activeEvents = [], view, includeEvents } = input;
  const aliasToCanonicalMap = new Map<string, string>();
  const serviceCommMap = new Map<string, string>();
  const candidates = new Map<string, { id: string; degree: number; heat: number; community: string; communityId?: string; attrs: Omit<MergedNodeAttrs, 'x' | 'y'> }>();

  for (const tn of topology?.nodes ?? []) {
    if (tn.id === 'global') continue;
    if (tn.qdrant_alias) aliasToCanonicalMap.set(tn.qdrant_alias, tn.id);
    const nt = normalizeTopologyType(tn.type);
    const community = tn.community || 'global';
    if (nt === 'service') serviceCommMap.set(tn.id, community);
    if (!includeEvents && (nt === 'event' || nt === 'fix')) continue;
    const { size, color } = softenGlobalDust(getNeuronSize(tn.heat ?? 0, nt), NEURON_COLORS[nt] ?? '#6b7280', community, nt);
    const shape = nt === 'service' ? 'border' : nt === 'event' ? 'diamond' : 'circle';
    candidates.set(tn.id, {
      id: tn.id, degree: tn.degree ?? 0, heat: tn.heat ?? 0, community, communityId: tn.community_id,
      attrs: {
        size, trueBaseSize: size, color, label: tn.label || tn.id.split(':')[1]?.slice(0, 20) || tn.id.slice(0, 15),
        type: shape, neuronType: nt, community, fixed: true, ring: 'knowledge',
        ...(nt === 'service' ? { borderColor: SERVICE_BORDER_COLOR } : {}),
      },
    });
  }

  for (const n of neurons) {
    if (EXEC_TYPES.has(n.type) || n.type === 'skill') continue;
    if (!includeEvents && n.type === 'memory') continue;
    if (includeEvents && aliasToCanonicalMap.has(n.id)) continue;
    const existing = candidates.get(n.id);
    if (existing) {
      if (n.heat > existing.heat) {
        existing.heat = n.heat;
        const { size: nextSize } = softenGlobalDust(
          getNeuronSize(existing.heat, existing.attrs.neuronType),
          existing.attrs.color,
          existing.community,
          existing.attrs.neuronType,
        );
        existing.attrs.size = nextSize;
        existing.attrs.trueBaseSize = nextSize;
      }
      continue;
    }
    const rawSvc = typeof n.payload?.service === 'string' ? n.payload.service : '';
    const svcKey = rawSvc ? (rawSvc.startsWith('service:') ? rawSvc : `service:${rawSvc}`) : '';
    const community = (svcKey && serviceCommMap.get(svcKey)) || 'global';
    const { size, color } = softenGlobalDust(getNeuronSize(n.heat, n.type), getNeuronColor(n), community, n.type);
    candidates.set(n.id, {
      id: n.id, degree: 0, heat: n.heat, community,
      attrs: { size, trueBaseSize: size, color, label: neuronLabel(n), type: 'circle', neuronType: n.type, community, fixed: true, ring: 'knowledge' },
    });
  }

  const validTopEdges = (topology?.edges ?? []).filter((e) => candidates.has(e.source) && candidates.has(e.target));
  const kNodes: GraphKernelNode[] = [...candidates.values()].map(({ id, degree, heat, community, communityId }) => ({ id, degree, heat, community, communityId }));
  const kEdges: GraphKernelEdge[] = validTopEdges.map(({ id, source, target }) => ({ id, source, target }));
  let posMap = new Map<string, { x: number; y: number }>();
  let allowedIds: Set<string> | null = null;

  if (view === 'dag') {
    const conn = new Set<string>();
    for (const e of kEdges) { conn.add(e.source); conn.add(e.target); }
    const sel = (input.dagScope ?? 'focused') === 'all'
      ? kNodes.filter((n) => conn.has(n.id))
      : selectColdStartDagNodes(kNodes, kEdges, { activeNodeId: input.activeNodeId, searchQuery: input.searchQuery, communityId: input.communityId });
    const dag = buildCausalDagLevels(sel, kEdges, { direction: input.dagDirection ?? 'LR' });
    allowedIds = new Set(dag.nodes.map((n) => n.id));
    for (const dn of dag.nodes) posMap.set(dn.id, { x: dn.x, y: dn.y });
  } else {
    posMap = computeFermatLayout(kNodes, { mode: view });
  }

  const nodes: MergedNode[] = [];
  const targetPositions: Record<string, { x: number; y: number }> = {};
  const nodeIds = new Set<string>();
  const pushNode = (id: string, attrs: MergedNodeAttrs) => {
    if (nodeIds.has(id)) return;
    nodeIds.add(id);
    nodes.push({ id, attrs });
    targetPositions[id] = { x: attrs.x, y: attrs.y };
  };

  for (const c of candidates.values()) {
    if (allowedIds && !allowedIds.has(c.id)) continue;
    const pt = posMap.get(c.id) ?? { x: 0, y: 0 };
    pushNode(c.id, { ...c.attrs, x: pt.x, y: pt.y });
  }

  const heatMap = new Map(neurons.map((n) => [n.id, n.heat]));
  const execList = getExecutiveNeurons().map((e) => ({ ...e, heat: Math.max(heatMap.get(e.id) ?? 0, executiveHeat?.[e.id] ?? 0) }));
  const skillList = neurons.filter((n) => n.type === 'skill');
  execList.forEach((n, i) => {
    const a = (i / Math.max(execList.length, 1)) * 2 * Math.PI - Math.PI / 2;
    const size = getNeuronSize(n.heat, n.type);
    pushNode(n.id, { x: RING.executive * Math.cos(a), y: RING.executive * Math.sin(a), size, trueBaseSize: size, color: getNeuronColor(n), label: neuronLabel(n), type: 'circle', neuronType: n.type, fixed: true, ring: 'executive' });
  });
  skillList.forEach((n, i) => {
    const a = (i / Math.max(skillList.length, 1)) * 2 * Math.PI - Math.PI / 2;
    const rawCol = SKILL_TAG_COLORS[(n.payload as { tag_type?: string })?.tag_type ?? ''] ?? NEURON_COLORS.skill;
    const size = getNeuronSize(n.heat, 'skill');
    pushNode(n.id, { x: RING.skills * Math.cos(a), y: RING.skills * Math.sin(a), size, trueBaseSize: size, color: n.heat === 0 ? dimHexColor(rawCol, 0.6, STAGE_BG_HEX) : rawCol, label: '', type: 'circle', neuronType: 'skill', fixed: true, ring: 'skill' });
  });
  let maxPosRadius = 0;
  if (view === 'nebulae' && posMap.size > 0) {
    for (const pt of posMap.values()) {
      const r = Math.hypot(pt.x, pt.y);
      if (r > maxPosRadius) maxPosRadius = r;
    }
  }
  const activeEventRadius = computeActiveEventRadius(view, maxPosRadius);
  activeEvents.forEach((evt, i) => {
    const a = (i / Math.max(activeEvents.length, 1)) * 2 * Math.PI - Math.PI / 2;
    pushNode(evt.id, { x: activeEventRadius * Math.cos(a), y: activeEventRadius * Math.sin(a), size: 5, trueBaseSize: 5, color: eventColor(evt.id), label: evt.id.slice(0, 12), type: 'square', neuronType: 'event', fixed: true, ring: 'event' });
  });

  const edges: MergedEdge[] = [];
  const edgeIds = new Set<string>();
  const pushEdge = (e: MergedEdge) => {
    if (edgeIds.has(e.id) || !nodeIds.has(e.source) || !nodeIds.has(e.target)) return;
    edgeIds.add(e.id);
    edges.push(e);
  };
  const activeTopEdges = validTopEdges.filter((e) => nodeIds.has(e.source) && nodeIds.has(e.target));
  const curveMap = new Map(assignParallelEdgeCurves(activeTopEdges.map(({ id, source, target }) => ({ id, source, target }))).map((c) => [c.edgeId, c]));
  for (const te of activeTopEdges) {
    const cv = curveMap.get(te.id);
    pushEdge({ id: te.id, source: te.source, target: te.target, attrs: { structural: true, type: cv?.type ?? 'line', curvature: cv?.curvature, color: '#475569', size: Math.min(3, Math.max(1, te.weight ?? 1)), rel_type: te.rel_type, weight: te.weight, evidence: te.evidence, store_origin: te.store_origin } });
  }
  for (const se of getStructuralEdges()) {
    pushEdge({ id: `struct:${se.source}:${se.target}`, source: se.source, target: se.target, attrs: { structural: true, type: 'line', color: '#334155', size: 1 } });
  }
  for (const [phase, folders] of Object.entries(PHASE_SKILL_FOLDERS)) {
    for (const sk of skillList) {
      const folder = (sk.payload as { phase_folder?: string })?.phase_folder;
      if (folder && folders.includes(folder)) pushEdge({ id: `struct:phase:${phase}:${sk.id}`, source: `phase:${phase}`, target: sk.id, attrs: { structural: true, type: 'line', color: '#334155', size: 0.8 } });
    }
  }
  const svcCounts = new Map<string, number>();
  for (const evt of activeEvents) {
    if (!evt.service) continue;
    const svcId = `service:${evt.service}`;
    const c = svcCounts.get(svcId) ?? 0;
    if (c >= 3) continue;
    svcCounts.set(svcId, c + 1);
    pushEdge({ id: `svc-evt:${svcId}:${evt.id}`, source: svcId, target: evt.id, attrs: { structural: true, type: 'line', color: '#926217', size: 1 } });
  }

  const communityLabels: Record<string, string> = {};
  for (const c of topology?.communities ?? []) {
    if (c.id && c.id !== 'global' && !c.is_global) {
      communityLabels[c.id] = formatCommunityLabel(c, c.id);
    }
  }

  return { nodes, edges, aliasToCanonicalMap, targetPositions, communityLabels };
}
