// BlackBoard/ui/src/components/cortex/CortexPage.tsx
// @ai-rules:
// 1. [Pattern]: Unified 3-lens Cortex page (?view=orbit|nebulae|dag&focus=<id>) with CortexToolbar, CortexGraph, and 3-tab CortexInspectorRail.
// 2. [Pattern]: URL ?focus= is the single source of truth for position-less node selection; canonicalizes memory:{uuid5} via topology qdrant_alias -> event:{id}.
// 3. [Constraint]: Uses useCortexGraph + useCognitiveTopology({ days: 30, includeEvents }); legacy useKG* hooks are retired.
// 4. [Pattern]: Off-ring lookup (knowledge|lesson|memory|event) resolves scrolled-past nodes via GET /queue/admin/* without mutating ring samples.
import { useState, useMemo, useCallback, useEffect, useRef, type FC } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Loader2, Brain } from 'lucide-react';
import {
  useCortexGraph,
  useCognitiveTopology,
  usePulseStream,
  usePulseGlow,
  useCortexThinking,
  useCortexShadow,
  useCortexWhispers,
  useCortexStatus,
  useHeartbeat,
} from '../../hooks/useCortexData';
import { useActiveEvents } from '../../hooks/useQueue';
import { getEventReport, getKnowledgeById, getLessonById, getMemory } from '../../api/client';
import LazyMarkdownViewer from '../LazyMarkdownViewer';
import CortexGraph from './CortexGraph';
import CortexToolbar, { type CortexViewLens, type DagDirection, type DagScope, type OffRingCollection } from './CortexToolbar';
import CortexInspectorRail, { type InspectorRailTab } from './CortexInspectorRail';
import { getExecutiveNeurons } from './cortex-constants';
import { normalizeTopologyType, resolveCanonicalPulseId } from './graphMerge';
import type { Neuron } from './types';

const EXEC_TYPES = new Set(['tool', 'phase', 'agent', 'domain', 'thinking']);

function parseViewParam(raw: string | null): CortexViewLens {
  return raw === 'orbit' || raw === 'nebulae' || raw === 'dag' ? raw : 'orbit';
}

function isOffRingCollection(value: string): value is OffRingCollection {
  return value === 'knowledge' || value === 'lesson' || value === 'memory' || value === 'event';
}

function isValidOffRingId(id: string): boolean {
  return !/^\.{1,2}$/.test(id) && !id.includes('..') && /^[A-Za-z0-9][A-Za-z0-9._:@-]{0,127}$/.test(id);
}

async function fetchOffRingNeuron(collection: OffRingCollection, id: string): Promise<Neuron> {
  if (collection === 'knowledge') {
    const point = await getKnowledgeById(id);
    return { id: `knowledge:${point.id}`, type: 'knowledge', heat: 0, payload: point.payload as unknown as Record<string, unknown> };
  }
  if (collection === 'lesson') {
    const lesson = await getLessonById(id);
    return { id: `lesson:${lesson.id}`, type: 'lesson', heat: 0, payload: lesson.payload as unknown as Record<string, unknown> };
  }
  const memory = await getMemory(id);
  if (collection === 'event') {
    return { id: `event:${id}`, type: 'event', heat: 0, payload: memory.payload as unknown as Record<string, unknown> };
  }
  return { id: `memory:${memory.id}`, type: 'memory', heat: 0, payload: memory.payload as unknown as Record<string, unknown> };
}

function extractNeuronSearchText(n: Neuron): string {
  const p = n.payload ?? {};
  return [p.label, p.title, p.topic, p.symptom, p.service, p.scope]
    .filter((v): v is string => typeof v === 'string')
    .join(' ')
    .toLowerCase();
}

function isEventFocus(id: string | null): boolean {
  return Boolean(id && (id.startsWith('event:') || id.startsWith('memory:') || id.startsWith('fix:')));
}

const CortexPage: FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const view = parseViewParam(searchParams.get('view'));
  const rawFocusParam = searchParams.get('focus');
  const [includeEvents, setIncludeEvents] = useState(() => isEventFocus(rawFocusParam));
  const [lastFocusParam, setLastFocusParam] = useState(rawFocusParam);
  if (rawFocusParam !== lastFocusParam) {
    setLastFocusParam(rawFocusParam);
    if (isEventFocus(rawFocusParam)) setIncludeEvents(true);
  }
  const [dagDirection, setDagDirection] = useState<DagDirection>('LR');
  const [dagScope, setDagScope] = useState<DagScope>('focused');
  const [physicsEnabled, setPhysicsEnabled] = useState<boolean>(() => !(typeof window !== 'undefined' && typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches));
  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return;
    const mql = window.matchMedia('(prefers-reduced-motion: reduce)');
    if (!mql || typeof mql.addEventListener !== 'function') return;
    const onChange = (event: MediaQueryListEvent) => setPhysicsEnabled(!event.matches);
    mql.addEventListener('change', onChange);
    return () => {
      if (typeof mql.removeEventListener === 'function') mql.removeEventListener('change', onChange);
    };
  }, []);
  const [searchQuery, setSearchQuery] = useState('');
  const [typeFilter, setTypeFilter] = useState('all');
  const [selectedCommunity, setSelectedCommunity] = useState<string | null>(null);

  const { data: graphData, isLoading, error } = useCortexGraph();
  const { data: topology, isLoading: topologyLoading } = useCognitiveTopology({ days: 30, includeEvents });
  const liveBatches = usePulseStream();
  const { isGlowing, glowTick } = usePulseGlow();
  const thinkingEntries = useCortexThinking();
  const shadowEntries = useCortexShadow();
  const whisperEntries = useCortexWhispers();
  const cortexStatus = useCortexStatus();
  const { heartbeatType, tick: heartbeatTick } = useHeartbeat();
  const { data: activeEvents } = useActiveEvents();

  const aliasToCanonicalMap = useMemo(() => {
    const map = new Map<string, string>();
    for (const tn of topology?.nodes ?? []) {
      if (tn.qdrant_alias) map.set(tn.qdrant_alias, tn.id);
    }
    return map;
  }, [topology]);

  const urlFocusId = useMemo(
    () => (rawFocusParam ? resolveCanonicalPulseId(rawFocusParam, aliasToCanonicalMap) : null),
    [rawFocusParam, aliasToCanonicalMap],
  );

  const [selectedEdgeId, setSelectedEdgeId] = useState<string | null>(null);
  const [selectedEventId, setSelectedEventId] = useState<string | null>(null);
  const [railOpen, setRailOpen] = useState(() => (typeof window === 'undefined' ? true : window.innerWidth >= 900));
  const [activeTab, setActiveTab] = useState<InspectorRailTab>(() => (urlFocusId ? 'inspector' : 'feed'));
  const [reportViewer, setReportViewer] = useState<{ eventId: string; title: string; content: string } | null>(null);
  const [lookupNeuron, setLookupNeuron] = useState<Neuron | null>(null);
  const [failedLookupId, setFailedLookupId] = useState<string | null>(null);
  const [lookupCollection, setLookupCollection] = useState<OffRingCollection>('knowledge');
  const [lookupId, setLookupId] = useState('');
  const [lookupError, setLookupError] = useState<string | null>(null);

  const mountedRef = useRef(true);
  const reportSeqRef = useRef(0);
  const lookupSeqRef = useRef(0);
  const lookupReqRef = useRef<{ seq: number; id: string } | null>(null);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      reportSeqRef.current += 1;
      lookupReqRef.current = null;
      lookupSeqRef.current += 1;
    };
  }, []);

  const cancelPendingLookup = useCallback(() => {
    lookupReqRef.current = null;
    lookupSeqRef.current += 1;
  }, []);

  const neurons: Neuron[] = useMemo(() => graphData?.neurons ?? [], [graphData?.neurons]);
  const executiveHeat = graphData?.executive_heat;

  const mergedNeurons = useMemo(() => {
    const executive = getExecutiveNeurons();
    const heatMap = new Map(neurons.map(n => [n.id, n.heat]));
    for (const n of executive) {
      n.heat = Math.max(heatMap.get(n.id) ?? 0, executiveHeat?.[n.id] ?? 0);
    }
    return [...neurons, ...executive];
  }, [neurons, executiveHeat]);

  const knownNodeIds = useMemo(() => {
    const ids = new Set<string>();
    for (const n of mergedNeurons) ids.add(n.id);
    for (const tn of topology?.nodes ?? []) ids.add(tn.id);
    for (const evt of activeEvents ?? []) ids.add(evt.id);
    return ids;
  }, [mergedNeurons, topology, activeEvents]);

  // Derive selectedNodeId from URL ?focus=; defer stale-selection cleanup until both queries settle
  const selectedNodeId = useMemo(() => {
    if (!urlFocusId) return null;
    if (isLoading || topologyLoading) return urlFocusId;
    if (knownNodeIds.has(urlFocusId) || lookupNeuron?.id === urlFocusId) return urlFocusId;
    const [prefix, ...rest] = urlFocusId.split(':');
    const rawId = rest.join(':');
    if (isValidOffRingId(rawId) && isOffRingCollection(prefix) && failedLookupId !== urlFocusId) {
      return urlFocusId;
    }
    return null;
  }, [urlFocusId, isLoading, topologyLoading, knownNodeIds, lookupNeuron, failedLookupId]);

  const glowingIds = useMemo(() => {
    const ids = new Set<string>();
    for (const n of mergedNeurons) {
      if (isGlowing(n.id)) ids.add(resolveCanonicalPulseId(n.id, aliasToCanonicalMap));
    }
    for (const tn of topology?.nodes ?? []) {
      if (isGlowing(tn.id) || (tn.qdrant_alias && isGlowing(tn.qdrant_alias))) {
        ids.add(tn.id);
      }
    }
    for (const evt of activeEvents ?? []) {
      if (isGlowing(evt.id)) ids.add(evt.id);
    }
    for (const batch of liveBatches) {
      for (const p of batch.pulses) {
        if (isGlowing(p.neuron_id)) {
          ids.add(resolveCanonicalPulseId(p.neuron_id, aliasToCanonicalMap));
        }
      }
    }
    return ids;
  }, [mergedNeurons, topology, activeEvents, liveBatches, aliasToCanonicalMap, isGlowing, glowTick]); // eslint-disable-line react-hooks/exhaustive-deps

  const updateFocusParam = useCallback((nextFocus: string | null) => {
    setSearchParams(prev => {
      const next = new URLSearchParams(prev);
      if (nextFocus) next.set('focus', nextFocus);
      else next.delete('focus');
      return next;
    }, { replace: true });
  }, [setSearchParams]);

  const handleViewChange = useCallback((nextView: CortexViewLens) => {
    setSearchParams(prev => {
      const next = new URLSearchParams(prev);
      next.set('view', nextView);
      return next;
    }, { replace: true });
  }, [setSearchParams]);

  const triggerOffRingResolve = useCallback((canonicalId: string, collection: OffRingCollection, rawId: string) => {
    const seq = ++lookupSeqRef.current;
    lookupReqRef.current = { seq, id: canonicalId };
    fetchOffRingNeuron(collection, rawId)
      .then(neuron => {
        if (!mountedRef.current || lookupReqRef.current?.seq !== seq) return;
        lookupReqRef.current = null;
        const resolved = neuron.id === canonicalId ? neuron : { ...neuron, id: canonicalId };
        setFailedLookupId(null);
        setLookupNeuron(resolved);
        setSelectedEdgeId(null);
        setRailOpen(true);
        setActiveTab('inspector');
        updateFocusParam(canonicalId);
      })
      .catch(() => {
        if (!mountedRef.current || lookupReqRef.current?.seq !== seq) return;
        lookupReqRef.current = null;
        setFailedLookupId(canonicalId);
        setLookupError(`No ${collection} found for "${rawId}"`);
      });
  }, [updateFocusParam]);

  // Resolve off-ring ?focus= deep links (e.g. scrolled-past event:evt-old) once queries settle
  useEffect(() => {
    if (!urlFocusId || isLoading || topologyLoading) return;
    if (knownNodeIds.has(urlFocusId) || lookupNeuron?.id === urlFocusId) return;
    if (lookupReqRef.current?.id === urlFocusId || failedLookupId === urlFocusId) return;
    const [prefix, ...rest] = urlFocusId.split(':');
    const rawId = rest.join(':');
    if (isValidOffRingId(rawId) && isOffRingCollection(prefix)) {
      triggerOffRingResolve(urlFocusId, prefix, rawId);
    }
  }, [urlFocusId, isLoading, topologyLoading, knownNodeIds, lookupNeuron, failedLookupId, triggerOffRingResolve]);

  const handleSelectEvent = useCallback((id: string) => {
    if (selectedEventId === id) {
      setSelectedEventId(null);
    } else {
      setSelectedEventId(id);
      setRailOpen(true);
      setActiveTab('drilldown');
    }
  }, [selectedEventId]);

  const handleSelectNode = useCallback((nodeId: string) => {
    const canonicalId = resolveCanonicalPulseId(nodeId, aliasToCanonicalMap);
    if (isEventFocus(canonicalId)) setIncludeEvents(true);
    setLookupError(null);
    setFailedLookupId(null);
    if (knownNodeIds.has(canonicalId) || lookupNeuron?.id === canonicalId) {
      cancelPendingLookup();
      setSelectedEdgeId(null);
      setRailOpen(true);
      setActiveTab('inspector');
      updateFocusParam(canonicalId);
      return;
    }
    const [prefix, ...rest] = canonicalId.split(':');
    const rawId = rest.join(':');
    if (isValidOffRingId(rawId) && isOffRingCollection(prefix)) {
      triggerOffRingResolve(canonicalId, prefix, rawId);
    }
  }, [aliasToCanonicalMap, knownNodeIds, lookupNeuron, cancelPendingLookup, updateFocusParam, triggerOffRingResolve]);

  const handleClickNeuron = useCallback((id: string | null) => {
    if (id === null) {
      cancelPendingLookup();
      setSelectedEdgeId(null);
      updateFocusParam(null);
      return;
    }
    if (activeEvents?.some(e => e.id === id)) {
      handleSelectEvent(id);
      const seq = ++reportSeqRef.current;
      getEventReport(id)
        .then(data => {
          if (!mountedRef.current || reportSeqRef.current !== seq) return;
          setReportViewer({ eventId: id, title: `Report: ${id.slice(0, 12)}`, content: data.markdown });
        })
        .catch(() => {});
      return;
    }
    const canonicalId = resolveCanonicalPulseId(id, aliasToCanonicalMap);
    if (selectedNodeId === canonicalId) {
      cancelPendingLookup();
      setSelectedEdgeId(null);
      updateFocusParam(null);
      return;
    }
    handleSelectNode(canonicalId);
  }, [activeEvents, aliasToCanonicalMap, selectedNodeId, cancelPendingLookup, handleSelectEvent, handleSelectNode, updateFocusParam]);

  const handleClickEdge = useCallback((edgeId: string | null) => {
    if (edgeId === null) {
      setSelectedEdgeId(null);
      return;
    }
    if (!topology?.edges.some(e => e.id === edgeId)) return;
    cancelPendingLookup();
    setSelectedEdgeId(edgeId);
    updateFocusParam(null);
    setRailOpen(true);
    setActiveTab('inspector');
  }, [topology, cancelPendingLookup, updateFocusParam]);

  const handleCloseInspector = useCallback(() => {
    cancelPendingLookup();
    setSelectedEdgeId(null);
    updateFocusParam(null);
  }, [cancelPendingLookup, updateFocusParam]);

  const handleTraceCausalDag = useCallback((eventId: string) => {
    const canonicalFocus = eventId.startsWith('event:') ? eventId : `event:${eventId}`;
    cancelPendingLookup();
    setFailedLookupId(null);
    setSelectedEdgeId(null);
    setIncludeEvents(true);
    setRailOpen(true);
    setActiveTab('inspector');
    setSearchParams(prev => {
      const next = new URLSearchParams(prev);
      next.set('view', 'dag');
      next.set('focus', canonicalFocus);
      return next;
    }, { replace: true });
  }, [cancelPendingLookup, setSearchParams]);

  const handleTogglePhysics = useCallback(() => setPhysicsEnabled(prev => !prev), []);
  const handleLookupCollectionChange = useCallback((col: OffRingCollection) => {
    setLookupCollection(col);
    setLookupError(null);
  }, []);
  const handleLookupIdChange = useCallback((val: string) => {
    setLookupId(val);
    setLookupError(null);
  }, []);

  const handleLookup = useCallback(async () => {
    const id = lookupId.trim();
    if (!id) return;
    if (!isValidOffRingId(id)) {
      setLookupError(`Invalid ${lookupCollection} ID "${id}"`);
      return;
    }
    setLookupError(null);
    setFailedLookupId(null);
    const seq = ++lookupSeqRef.current;
    lookupReqRef.current = { seq, id: `${lookupCollection}:${id}` };
    try {
      const neuron = await fetchOffRingNeuron(lookupCollection, id);
      if (!mountedRef.current || lookupReqRef.current?.seq !== seq) return;
      lookupReqRef.current = null;
      const canonicalId = resolveCanonicalPulseId(neuron.id, aliasToCanonicalMap);
      if (lookupCollection === 'event' || lookupCollection === 'memory' || isEventFocus(canonicalId)) {
        setIncludeEvents(true);
      }
      setLookupNeuron(canonicalId === neuron.id ? neuron : { ...neuron, id: canonicalId });
      setSelectedEdgeId(null);
      setRailOpen(true);
      setActiveTab('inspector');
      updateFocusParam(canonicalId);
    } catch {
      if (!mountedRef.current || lookupReqRef.current?.seq !== seq) return;
      lookupReqRef.current = null;
      setLookupError(`No ${lookupCollection} found for "${id}"`);
    }
  }, [lookupId, lookupCollection, aliasToCanonicalMap, updateFocusParam]);

  const selectedTopologyNode = useMemo(
    () => (selectedNodeId ? (topology?.nodes.find(n => n.id === selectedNodeId) ?? null) : null),
    [selectedNodeId, topology],
  );

  const selectedEdge = useMemo(
    () => (selectedEdgeId ? (topology?.edges.find(e => e.id === selectedEdgeId) ?? null) : null),
    [selectedEdgeId, topology],
  );

  const selectedNeuron = useMemo(() => {
    if (!selectedNodeId) return null;
    const direct = mergedNeurons.find(n => n.id === selectedNodeId);
    if (direct) return direct;
    if (selectedTopologyNode?.qdrant_alias) {
      const viaAlias = mergedNeurons.find(n => n.id === selectedTopologyNode.qdrant_alias);
      if (viaAlias) return { ...viaAlias, id: selectedTopologyNode.id };
    }
    if (lookupNeuron?.id === selectedNodeId) return lookupNeuron;
    return null;
  }, [selectedNodeId, mergedNeurons, selectedTopologyNode, lookupNeuron]);

  const effectiveSelectedCommunity = useMemo(
    () => (selectedCommunity && (selectedCommunity === 'global' || !topology || topology.communities.some(c => c.id === selectedCommunity)) ? selectedCommunity : null),
    [selectedCommunity, topology],
  );

  const hasSpotlight = Boolean(
    searchQuery.trim()
    || typeFilter !== 'all'
    || effectiveSelectedCommunity !== null
    || selectedNodeId !== null
    || selectedEdge !== null,
  );

  const handleClearSpotlight = useCallback(() => {
    cancelPendingLookup();
    setSearchQuery('');
    setTypeFilter('all');
    setSelectedCommunity(null);
    setSelectedEdgeId(null);
    updateFocusParam(null);
  }, [cancelPendingLookup, updateFocusParam]);

  const dimmedIds = useMemo(() => {
    const dimmed = new Set<string>();
    if (!hasSpotlight) return dimmed;

    const q = searchQuery.trim().toLowerCase();
    let spotlightKeep: Set<string> | null = null;
    if (selectedNodeId) {
      spotlightKeep = new Set<string>([selectedNodeId]);
      for (const e of topology?.edges ?? []) {
        if (e.source === selectedNodeId) spotlightKeep.add(e.target);
        if (e.target === selectedNodeId) spotlightKeep.add(e.source);
      }
    } else if (selectedEdge) {
      spotlightKeep = new Set<string>([selectedEdge.source, selectedEdge.target]);
    }

    const serviceCommMap = new Map<string, string>();
    const candidates = new Map<string, { normType: string; text: string; community: string }>();
    for (const tn of topology?.nodes ?? []) {
      const nt = normalizeTopologyType(tn.type);
      const comm = tn.community || 'global';
      if (nt === 'service') serviceCommMap.set(tn.id, comm);
      candidates.set(tn.id, {
        normType: nt,
        text: `${tn.label || ''} ${tn.id}`.toLowerCase(),
        community: comm,
      });
    }
    for (const n of mergedNeurons) {
      const cid = resolveCanonicalPulseId(n.id, aliasToCanonicalMap);
      const extraText = extractNeuronSearchText(n);
      const existing = candidates.get(cid);
      if (existing) {
        if (extraText) existing.text = `${existing.text} ${extraText}`;
        continue;
      }
      const rawSvc = typeof n.payload?.service === 'string' ? n.payload.service : '';
      const svcKey = rawSvc ? (rawSvc.startsWith('service:') ? rawSvc : `service:${rawSvc}`) : '';
      const community = (svcKey && serviceCommMap.get(svcKey)) || 'global';
      candidates.set(cid, {
        normType: n.type.toLowerCase(),
        text: `${extraText} ${cid}`.toLowerCase(),
        community,
      });
    }
    for (const evt of activeEvents ?? []) {
      if (!candidates.has(evt.id)) {
        candidates.set(evt.id, {
          normType: 'event',
          text: `${evt.id} ${evt.service ?? ''}`.toLowerCase(),
          community: 'global',
        });
      }
    }

    for (const [id, meta] of candidates) {
      const okSearch = !q || meta.text.includes(q);
      const okType = typeFilter === 'all'
        || (typeFilter === 'executive' ? EXEC_TYPES.has(meta.normType) : meta.normType === typeFilter);
      const okComm = !effectiveSelectedCommunity || meta.community === effectiveSelectedCommunity;
      const okSpot = !spotlightKeep || spotlightKeep.has(id);
      if (!(okSearch && okType && okComm && okSpot)) dimmed.add(id);
    }
    return dimmed;
  }, [hasSpotlight, searchQuery, typeFilter, effectiveSelectedCommunity, selectedNodeId, selectedEdge, topology, mergedNeurons, activeEvents, aliasToCanonicalMap]);

  if (isLoading) {
    return (
      <div className="h-full flex items-center justify-center text-text-muted">
        <Loader2 size={20} className="animate-spin mr-2" />
        Loading neural topology…
      </div>
    );
  }

  if (error) {
    return (
      <div className="h-full flex items-center justify-center text-red-400 text-sm">
        Failed to load cognitive graph: {(error as Error).message}
      </div>
    );
  }

  const nodeCount = (topology?.stats?.node_count ?? 0) > 0
    ? topology!.stats.node_count
    : (topology?.nodes.length || mergedNeurons.length);
  const edgeCount = topology?.stats?.edge_count ?? topology?.edges.length ?? 0;
  const communityCount = topology?.stats?.community_count ?? topology?.communities.length ?? 0;

  return (
    <div className="h-full flex flex-col overflow-hidden bg-cortex-canvas">
      <CortexToolbar
        view={view}
        onViewChange={handleViewChange}
        nodeCount={nodeCount}
        edgeCount={edgeCount}
        communityCount={communityCount}
        activeEventCount={activeEvents?.length ?? 0}
        kgDegraded={Boolean(topology?.kg_degraded || topology?.stats?.kg_degraded)}
        dagDirection={dagDirection}
        onDagDirectionChange={setDagDirection}
        dagScope={dagScope}
        onDagScopeChange={setDagScope}
        includeEvents={includeEvents}
        onIncludeEventsChange={setIncludeEvents}
        physicsEnabled={physicsEnabled}
        onPhysicsToggle={handleTogglePhysics}
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        typeFilter={typeFilter}
        onTypeFilterChange={setTypeFilter}
        communities={topology?.communities ?? []}
        selectedCommunity={effectiveSelectedCommunity}
        onCommunityChange={setSelectedCommunity}
        hasSpotlight={hasSpotlight}
        onClearSpotlight={handleClearSpotlight}
        lookupCollection={lookupCollection}
        onLookupCollectionChange={handleLookupCollectionChange}
        lookupId={lookupId}
        onLookupIdChange={handleLookupIdChange}
        onLookupSubmit={handleLookup}
        lookupError={lookupError}
      />

      <div className="flex-1 flex overflow-hidden min-h-0 relative">
        {/* Center: Graph + active events bar */}
        <div className="flex-1 flex flex-col overflow-hidden min-w-0 relative">
          <CortexGraph
            neurons={neurons}
            executiveHeat={executiveHeat}
            topology={topology}
            glowingIds={glowingIds}
            activeEvents={activeEvents ?? []}
            liveBatches={liveBatches}
            view={view}
            includeEvents={includeEvents}
            physicsEnabled={physicsEnabled}
            dagDirection={dagDirection}
            dagScope={dagScope}
            focusNodeId={selectedNodeId}
            selectedEdgeId={selectedEdge?.id ?? null}
            searchQuery={searchQuery}
            communityId={effectiveSelectedCommunity}
            dimmedIds={dimmedIds}
            className="flex-1 min-h-0"
            onClickNeuron={handleClickNeuron}
            onClickEdge={handleClickEdge}
          />

          {reportViewer && (
            <LazyMarkdownViewer
              resetKey={reportViewer.eventId}
              filename={reportViewer.title}
              content={reportViewer.content}
              loadingLabel="Loading report…"
              errorLabel="Failed to load report viewer."
              onClose={() => {
                reportSeqRef.current += 1;
                setReportViewer(null);
              }}
            />
          )}

          {/* Active events bar */}
          <div className="flex-shrink-0 border-t border-border bg-bg-secondary px-3 py-1.5 flex items-center gap-1.5 overflow-x-auto">
            <Brain size={12} className="text-text-muted flex-shrink-0" />
            {(!activeEvents || activeEvents.length === 0) && (
              <span className="text-[10px] text-text-muted">No active events</span>
            )}
            {activeEvents?.map(evt => {
              const isActive = selectedEventId === evt.id;
              const hasPulse = liveBatches.some(b => b.event_id === evt.id);
              const hasShadow = shadowEntries.some(s => s.event_id === evt.id);
              const hasWhisper = whisperEntries.some(w => w.event_id === evt.id);
              const hasAlert = whisperEntries.some(w => w.event_id === evt.id && w.severity === 'alert');
              return (
                <button
                  key={evt.id}
                  type="button"
                  aria-pressed={isActive}
                  onClick={() => handleSelectEvent(evt.id)}
                  className={`relative px-2 py-1 rounded text-[10px] font-mono transition-colors flex-shrink-0 ${
                    isActive
                      ? 'bg-accent/20 text-accent-text border border-accent/40'
                      : 'bg-bg-tertiary text-text-secondary hover:bg-bg-primary border border-transparent'
                  }`}
                >
                  {evt.id.slice(0, 8)}
                  {hasPulse && <span className="ml-1 inline-block w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />}
                  {(hasShadow || hasWhisper) && (
                    <span className={`absolute -top-1 -right-1 w-2 h-2 rounded-full ${
                      hasAlert ? 'bg-red-500' : hasWhisper ? 'bg-red-400' : 'bg-amber-400'
                    }`} />
                  )}
                </button>
              );
            })}
          </div>
        </div>

        <CortexInspectorRail
          open={railOpen}
          onToggleOpen={() => setRailOpen(prev => !prev)}
          activeTab={activeTab}
          onTabChange={setActiveTab}
          selectedNeuron={selectedNeuron}
          selectedTopologyNode={selectedTopologyNode}
          selectedEdge={selectedEdge}
          topologyNodes={topology?.nodes}
          topologyEdges={topology?.edges}
          onSelectNode={handleSelectNode}
          onCloseInspector={handleCloseInspector}
          selectedEventId={selectedEventId}
          onCloseEventDrillDown={() => setSelectedEventId(null)}
          onTraceCausalDag={handleTraceCausalDag}
          allNeurons={neurons}
          liveBatches={liveBatches}
          thinkingEntries={thinkingEntries}
          shadowEntries={shadowEntries}
          whisperEntries={whisperEntries}
          cortexStatus={cortexStatus}
          heartbeatType={heartbeatType}
          heartbeatTick={heartbeatTick}
          glowingIds={glowingIds}
        />
      </div>
    </div>
  );
};

export default CortexPage;
