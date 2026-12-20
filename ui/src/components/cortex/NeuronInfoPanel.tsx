// BlackBoard/ui/src/components/cortex/NeuronInfoPanel.tsx
// @ai-rules:
// 1. [Constraint]: All payload access via type-safe extractors (asString, asNumber, asStringArray) -- never raw `as` casts.
// 2. [Pattern]: Docked right-rail panel rendered inside CortexInspectorRail.
// 3. [Constraint]: Normalize neuron/topology type lowercase; never import KGServiceDetail from api/types.ts.
// 4. [Pattern]: Renders Edge Inspector (evidence quote + clickable endpoints) and Entity Inspector (directional neighbor chips + Memory Tab link).
import { memo, useMemo, type FC, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, ExternalLink, X } from 'lucide-react';
import { NEURON_COLORS, AGENT_NEURON_COLORS, DOMAIN_NEURON_COLORS, SKILL_TAG_COLORS } from '../../constants/colors';
import { NEURON_DESCRIPTIONS } from './cortex-constants';
import type { TopologyEdge, TopologyNode } from '../../api/types';
import type { Neuron } from './types';

const asString = (v: unknown): string => (typeof v === 'string' ? v : '');
const asNumber = (v: unknown): number => (typeof v === 'number' ? v : 0);
const asStringArray = (v: unknown): string[] => (Array.isArray(v) ? v.filter((i): i is string => typeof i === 'string') : []);
const stripPrefix = (id: string): string => id.replace(/^[a-z_]+:/i, '');
const describeNeuron = (id: string) => NEURON_DESCRIPTIONS[id] ?? id.replace(/^(tool|phase|agent|domain|service):/, '').replace(/_/g, ' ');

const FALLBACK_COLORS: Record<string, string> = { event: '#f59e0b', fix: '#10b981' };
const colorForType = (t: string): string => NEURON_COLORS[t] ?? FALLBACK_COLORS[t] ?? '#6b7280';

const MEMORY_TAB_HREF: Record<string, string> = {
  lesson: '/memory?tab=lessons',
  knowledge: '/memory?tab=facts',
  memory: '/memory?tab=memories',
  event: '/memory?tab=memories',
};

const Hdr: FC<{ text: string }> = ({ text }) => (
  <div className="text-[10px] text-slate-400 uppercase tracking-wider mb-1">{text}</div>
);

const Badge: FC<{ text: string; color?: string }> = ({ text, color }) => (
  <span
    className="inline-block px-1.5 py-0.5 rounded text-[10px] font-mono"
    style={{ background: `${color ?? '#334155'}25`, color: color ?? '#94a3b8' }}
  >
    {text}
  </span>
);

export interface NeuronInfoPanelProps {
  neuron?: Neuron | null;
  topologyNode?: TopologyNode | null;
  selectedEdge?: TopologyEdge | null;
  topologyNodes?: TopologyNode[];
  topologyEdges?: TopologyEdge[];
  onSelectNode?: (nodeId: string) => void;
  onClose?: () => void;
}

const NeuronInfoPanel: FC<NeuronInfoPanelProps> = ({
  neuron,
  topologyNode,
  selectedEdge,
  topologyNodes = [],
  topologyEdges = [],
  onSelectNode,
  onClose,
}) => {
  const nodeLabelMap = useMemo(() => {
    const map = new Map<string, string>();
    for (const n of topologyNodes) map.set(n.id, n.label || stripPrefix(n.id));
    return map;
  }, [topologyNodes]);

  const labelFor = (id: string) => nodeLabelMap.get(id) ?? stripPrefix(id);

  const entityId = neuron?.id ?? topologyNode?.id ?? '';
  const incidentEdges = useMemo(() => {
    if (!entityId || topologyEdges.length === 0) return { outgoing: [] as TopologyEdge[], incoming: [] as TopologyEdge[] };
    const outgoing: TopologyEdge[] = [];
    const incoming: TopologyEdge[] = [];
    for (const e of topologyEdges) {
      if (e.source === entityId) outgoing.push(e);
      if (e.target === entityId) incoming.push(e);
    }
    return { outgoing, incoming };
  }, [entityId, topologyEdges]);

  // Mode 1: Edge Inspector
  if (selectedEdge) {
    const srcLabel = labelFor(selectedEdge.source);
    const tgtLabel = labelFor(selectedEdge.target);
    return (
      <div className="h-full flex flex-col bg-[#080d17] text-slate-200">
        <div className="flex items-center justify-between px-3 py-2 border-b border-slate-800">
          <div className="flex items-center gap-2 min-w-0">
            <span className="w-2 h-2 rounded-full bg-sky-400 flex-shrink-0" />
            <span className="text-[11px] font-semibold text-slate-100 truncate">Edge Evidence</span>
          </div>
          {onClose && (
            <button type="button" onClick={onClose} aria-label="Close inspector" className="text-slate-400 hover:text-slate-100">
              <X size={13} />
            </button>
          )}
        </div>
        <div className="flex-1 overflow-y-auto px-3 py-2.5 space-y-3">
          <div>
            <Hdr text="Relationship" />
            <div className="flex flex-wrap items-center gap-1.5">
              <button
                type="button"
                onClick={() => onSelectNode?.(selectedEdge.source)}
                className="px-2 py-0.5 rounded text-[11px] font-mono bg-sky-500/15 text-sky-300 border border-sky-500/30 hover:bg-sky-500/25 transition-colors"
              >
                {srcLabel}
              </button>
              <ArrowRight size={11} className="text-slate-500" />
              <Badge text={selectedEdge.rel_type} color="#38bdf8" />
              <ArrowRight size={11} className="text-slate-500" />
              <button
                type="button"
                onClick={() => onSelectNode?.(selectedEdge.target)}
                className="px-2 py-0.5 rounded text-[11px] font-mono bg-sky-500/15 text-sky-300 border border-sky-500/30 hover:bg-sky-500/25 transition-colors"
              >
                {tgtLabel}
              </button>
            </div>
          </div>

          {selectedEdge.evidence && (
            <div>
              <Hdr text="Grounded Evidence" />
              <blockquote className="text-[11px] leading-relaxed text-slate-200 bg-slate-900/90 border-l-2 border-sky-400/70 rounded-r px-2.5 py-2 italic">
                &ldquo;{selectedEdge.evidence}&rdquo;
              </blockquote>
            </div>
          )}

          <div className="flex flex-wrap items-center gap-1.5 text-[10px] text-slate-400">
            {selectedEdge.store_origin && <Badge text={`store: ${selectedEdge.store_origin}`} color="#64748b" />}
            <Badge text={`weight: ${selectedEdge.weight}`} color="#64748b" />
            {selectedEdge.source_event_id && (
              <Badge text={`event: ${selectedEdge.source_event_id}`} color="#f59e0b" />
            )}
          </div>
        </div>
      </div>
    );
  }

  // Empty state (docked with nothing selected)
  if (!neuron && !topologyNode) {
    return (
      <div className="h-full flex items-center justify-center p-4 text-center text-[11px] text-slate-400 bg-[#080d17]">
        Select a node or relationship edge on the canvas to inspect entity details, grounded evidence, and neighbors.
      </div>
    );
  }

  // Mode 2: Entity Inspector
  const normType = (neuron?.type ?? topologyNode?.type ?? 'unknown').toLowerCase();
  const typeColor = colorForType(normType);
  const p: Record<string, unknown> = { ...(topologyNode?.properties ?? {}), ...(neuron?.payload ?? {}) };
  const headerTitle = topologyNode?.label || asString(p.label) || asString(p.title) || asString(p.topic) || stripPrefix(entityId) || entityId;
  const curateHref = MEMORY_TAB_HREF[normType];
  const heat = neuron?.heat ?? topologyNode?.heat ?? 0;

  let body: ReactNode;
  if (normType === 'lesson') {
    const title = asString(p.title);
    body = (
      <>
        {title && title !== headerTitle && <div className="text-[11px] text-slate-100 font-medium mb-1">{title}</div>}
        {asString(p.pattern) && <><Hdr text="Pattern" /><div className="text-[11px] text-slate-300 mb-2">{asString(p.pattern)}</div></>}
        {asString(p.anti_pattern) && <><Hdr text="Anti-pattern" /><div className="text-[11px] text-slate-300 mb-2">{asString(p.anti_pattern)}</div></>}
        <div className="flex flex-wrap gap-1 mb-1.5">{asStringArray(p.keywords).map(k => <Badge key={k} text={k} color={typeColor} />)}</div>
        <div className="flex items-center gap-2 text-[10px] text-slate-400">
          {asString(p.channel) && <Badge text={asString(p.channel)} />}
          <span>Verified: {asNumber(p.verification_count)}&times;</span>
        </div>
      </>
    );
  } else if (normType === 'memory' || normType === 'event') {
    body = (
      <>
        {asString(p.symptom) && <><Hdr text="Symptom" /><div className="text-[11px] text-slate-300 mb-2">{asString(p.symptom)}</div></>}
        {asString(p.root_cause) && <><Hdr text="Root Cause" /><div className="text-[11px] text-slate-300 mb-2">{asString(p.root_cause)}</div></>}
        {asString(p.fix_action) && <><Hdr text="Fix" /><div className="text-[11px] text-slate-300 mb-2">{asString(p.fix_action)}</div></>}
        <div className="flex flex-wrap items-center gap-1.5 mt-1">
          {asString(p.service) && <Badge text={asString(p.service)} color="#3b82f6" />}
          {asString(p.domain) && <Badge text={asString(p.domain)} color={typeColor} />}
          {asString(p.status) && <Badge text={asString(p.status)} />}
        </div>
        {asString(p.outcome) && <div className="text-[10px] text-slate-400 mt-1">Outcome: {asString(p.outcome)}</div>}
        {asNumber(p.duration_seconds) > 0 && <div className="text-[10px] text-slate-400">Duration: {Math.round(asNumber(p.duration_seconds) / 60)}min</div>}
      </>
    );
  } else if (normType === 'fix') {
    const summary = asString(p.fix_action) || asString(p.description) || asString(p.summary);
    body = (
      <>
        {summary && <><Hdr text="Fix Action" /><div className="text-[11px] text-slate-300 mb-2">{summary}</div></>}
        {asString(p.service) && <div className="mb-1"><Badge text={asString(p.service)} color="#3b82f6" /></div>}
        {asString(p.outcome) && <div className="text-[10px] text-slate-400">Outcome: {asString(p.outcome)}</div>}
      </>
    );
  } else if (normType === 'knowledge') {
    const topic = asString(p.topic);
    const confidence = asNumber(p.confidence);
    body = (
      <>
        {topic && topic !== headerTitle && <div className="text-[11px] text-slate-100 font-medium mb-1">{topic}</div>}
        {asString(p.fact) && <div className="text-[11px] text-slate-300 mb-2">{asString(p.fact)}</div>}
        {confidence > 0 && (
          <div className="mb-2">
            <Hdr text={`Confidence ${Math.round(confidence * 100)}%`} />
            <div className="h-1.5 rounded-full bg-slate-800 overflow-hidden">
              <div className="h-full rounded-full" style={{ width: `${Math.min(100, confidence * 100)}%`, background: typeColor }} />
            </div>
          </div>
        )}
        <div className="flex items-center gap-2 text-[10px] text-slate-400">
          {asString(p.scope) && <Badge text={asString(p.scope)} />}
          {asString(p.source) && <span>Source: {asString(p.source)}</span>}
        </div>
      </>
    );
  } else if (normType === 'skill') {
    const tagType = asString(p.tag_type);
    const tagColor = SKILL_TAG_COLORS[tagType] ?? typeColor;
    body = (
      <>
        <div className="flex flex-wrap gap-1 mb-2">
          {tagType && <Badge text={tagType} color={tagColor} />}
          {asString(p.phase_folder) && <Badge text={asString(p.phase_folder)} />}
        </div>
        {heat > 0 && <div className="text-[10px] text-slate-400">Heat: {heat}</div>}
      </>
    );
  } else if (normType === 'service') {
    const relCount = topologyNode?.degree ?? asNumber(p.relationship_count);
    const lastSeen = asString(p.last_seen);
    const propEntries = Object.entries(p).filter(
      ([k, v]) => !['label', 'relationship_count', 'last_seen'].includes(k) && (typeof v === 'string' || typeof v === 'number'),
    );
    body = (
      <>
        <div className="flex flex-wrap items-center gap-1.5 mb-2">
          <Badge text="Service" color={typeColor} />
          {relCount > 0 && <span className="text-[10px] text-slate-400">{relCount} connections</span>}
        </div>
        {lastSeen && <div className="text-[10px] text-slate-400 mb-2">Last seen: {lastSeen}</div>}
        {propEntries.length > 0 && (
          <div className="flex flex-wrap gap-1 mb-2">
            {propEntries.slice(0, 6).map(([k, v]) => <Badge key={k} text={`${k}: ${String(v)}`} />)}
          </div>
        )}
      </>
    );
  } else {
    const subName = stripPrefix(entityId);
    const accent = normType === 'agent' ? (AGENT_NEURON_COLORS[subName] ?? typeColor)
      : normType === 'domain' ? (DOMAIN_NEURON_COLORS[subName] ?? typeColor)
      : typeColor;
    body = (
      <>
        {asString(p.group) && <div className="mb-1"><Badge text={asString(p.group)} color={accent} /></div>}
        <div className="text-[11px] text-slate-300">{describeNeuron(entityId)}</div>
      </>
    );
  }

  const hasNeighbors = incidentEdges.outgoing.length > 0 || incidentEdges.incoming.length > 0;

  return (
    <div
      className="h-full flex flex-col bg-[#080d17] text-slate-200"
      style={{ borderTopColor: typeColor, borderTopWidth: 2 }}
    >
      <div className="flex items-center justify-between px-3 py-2 border-b border-slate-800 flex-shrink-0">
        <div className="flex items-center gap-2 min-w-0">
          <span className="flex-shrink-0 w-2 h-2 rounded-full" style={{ background: typeColor }} />
          <span className="text-[11px] font-semibold text-slate-100 truncate">{headerTitle}</span>
        </div>
        {onClose && (
          <button type="button" onClick={onClose} aria-label="Close inspector" className="flex-shrink-0 text-slate-400 hover:text-slate-100">
            <X size={13} />
          </button>
        )}
      </div>

      <div className="flex-1 px-3 py-2.5 overflow-y-auto space-y-3">
        <div className="flex flex-wrap items-center gap-1 text-[10px]">
          <Badge text={normType} color={typeColor} />
          {topologyNode?.store_origin && <Badge text={`store: ${topologyNode.store_origin}`} />}
          {topologyNode?.community && <Badge text={topologyNode.community} color="#38bdf8" />}
          {heat > 0 && <span className="text-slate-400 font-mono">heat {heat}</span>}
        </div>

        <div>{body}</div>

        {hasNeighbors && (
          <div className="pt-2 border-t border-slate-800/80 space-y-1.5">
            <Hdr text="Connected Neighbors" />
            <div className="flex flex-wrap gap-1">
              {incidentEdges.outgoing.map(edge => (
                <button
                  key={`out-${edge.id}`}
                  type="button"
                  title={edge.evidence || undefined}
                  onClick={() => onSelectNode?.(edge.target)}
                  className="px-1.5 py-0.5 rounded text-[10px] font-mono bg-slate-900 text-sky-300 border border-slate-700/80 hover:border-sky-400/60 transition-colors"
                >
                  &rarr; {edge.rel_type} {labelFor(edge.target)}
                </button>
              ))}
              {incidentEdges.incoming.map(edge => (
                <button
                  key={`in-${edge.id}`}
                  type="button"
                  title={edge.evidence || undefined}
                  onClick={() => onSelectNode?.(edge.source)}
                  className="px-1.5 py-0.5 rounded text-[10px] font-mono bg-slate-900 text-amber-300 border border-slate-700/80 hover:border-amber-400/60 transition-colors"
                >
                  &larr; {edge.rel_type} {labelFor(edge.source)}
                </button>
              ))}
            </div>
          </div>
        )}

        {curateHref && (
          <div className="pt-2 border-t border-slate-800/80">
            <Link
              to={curateHref}
              className="inline-flex items-center gap-1.5 text-[11px] font-medium text-sky-400 hover:text-sky-300 transition-colors"
            >
              <span>Edit / Curate in Memory Tab &rarr;</span>
              <ExternalLink size={11} />
            </Link>
          </div>
        )}
      </div>
    </div>
  );
};

export default memo(NeuronInfoPanel);
