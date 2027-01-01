// BlackBoard/ui/src/hooks/useCortexData.ts
// @ai-rules:
// 1. [Pattern]: TanStack Query for REST, useWSMessage/useWSReconnect for real-time pulses and backfill.
// 2. [Constraint]: useCognitiveTopology and useRecentPulses are scope-keyed via scopedKey; placeholderData never crosses scopes.
// 3. [Pattern]: usePulseStream resets batches and advances backfillGenRef on queryScopeKey switch to drop stale scope responses.
// 4. [Pattern]: usePulseGlow stores pulse timestamps in glowMapRef and schedules a 2s auto-expiry timer to clear stale glows.
// 5. [Pattern]: useCortexStatus aborts initial REST fetch on unmount and yields to live WS cortex_status updates.
import { useQuery } from '@tanstack/react-query';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useWSMessage, useWSReconnect } from '../contexts/WebSocketContext';
import { useWorkspaceScope } from '../contexts/WorkspaceScopeContext';
import { scopedKey } from '../utils/workspaceScope';
import { getCognitiveGraph, getCortexActivity, getRecentPulses, getCognitiveTopology, fetchApi } from '../api/client';
import type { CognitiveTopologyResponse } from '../api/types';
import type {
  CognitiveGraphResponse, PulseBatch, CortexThinkingMessage,
  CortexShadowMessage, CortexStatusMessage, CortexHeartbeatMessage,
  WhisperMessage, FrictionIndicator, MessageClass,
} from '../components/cortex/types';

export function useCortexGraph() {
  return useQuery<CognitiveGraphResponse>({
    queryKey: ['cognitive-graph'],
    queryFn: getCognitiveGraph,
    staleTime: 30_000,
    refetchInterval: 30_000,
  });
}

export function useCognitiveTopology(options?: { days?: number; includeEvents?: boolean; enabled?: boolean }) {
  const { queryScopeKey } = useWorkspaceScope();
  return useQuery<CognitiveTopologyResponse>({
    queryKey: scopedKey(['cognitive-topology', options?.days, options?.includeEvents], queryScopeKey),
    queryFn: ({ signal }) => getCognitiveTopology({ days: options?.days, includeEvents: options?.includeEvents, signal }),
    staleTime: 30_000,
    refetchInterval: 30_000,
    enabled: options?.enabled ?? true,
    placeholderData: (previousData, previousQuery) => {
      const prevKey = previousQuery?.queryKey;
      const prevScope = Array.isArray(prevKey) && prevKey.length >= 4 ? prevKey[3] : undefined;
      return prevScope === (queryScopeKey || undefined) ? previousData : undefined;
    },
  });
}

export function useRecentPulses() {
  const { queryScopeKey } = useWorkspaceScope();
  return useQuery<PulseBatch[]>({
    queryKey: scopedKey(['recent-pulses'], queryScopeKey),
    queryFn: () => getRecentPulses(5 * 60),
    staleTime: 30_000,
  });
}

export function usePulseStream() {
  const { queryScopeKey } = useWorkspaceScope();
  const [state, setState] = useState<{ scope: string | undefined; batches: PulseBatch[] }>({
    scope: queryScopeKey,
    batches: [],
  });
  const [prevScope, setPrevScope] = useState(queryScopeKey);
  if (prevScope !== queryScopeKey) {
    setPrevScope(queryScopeKey);
    setState({ scope: queryScopeKey, batches: [] });
  }
  const seenIds = useRef<Set<string>>(new Set());
  const backfillGenRef = useRef(0);
  const activeScopeRef = useRef<string | undefined>(queryScopeKey);

  const recordId = useCallback((id: string): boolean => {
    if (seenIds.current.has(id)) return false;
    seenIds.current.add(id);
    if (seenIds.current.size > 500) {
      seenIds.current = new Set([...seenIds.current].slice(-300));
    }
    return true;
  }, []);

  const backfill = useCallback(() => {
    const reqScope = queryScopeKey;
    const reqGen = backfillGenRef.current;
    getCortexActivity().then(recent => {
      if (reqGen !== backfillGenRef.current || activeScopeRef.current !== reqScope) return;
      if (recent.length === 0) return;
      const fresh: PulseBatch[] = [];
      for (const b of recent) {
        const id = b._stream_id || `${b.event_id}:${b.timestamp}`;
        if (recordId(id)) fresh.push(b);
      }
      if (fresh.length === 0) return;
      setState(prev => {
        const base = prev.scope === reqScope ? prev.batches : [];
        return { scope: reqScope, batches: [...base, ...fresh].slice(-200) };
      });
    }).catch(() => {});
  }, [queryScopeKey, recordId]);

  // Backfill on mount and scope switch
  useEffect(() => {
    activeScopeRef.current = queryScopeKey;
    backfillGenRef.current += 1;
    seenIds.current.clear();
    backfill();
    return () => {
      backfillGenRef.current += 1;
    };
  }, [backfill, queryScopeKey]);

  // Backfill on WS reconnect
  useWSReconnect(backfill);

  useWSMessage(useCallback((msg) => {
    if (msg.type === 'pulse_batch' && msg.batch) {
      const batch = msg.batch as PulseBatch;
      const id = batch._stream_id || `${batch.event_id}:${batch.timestamp}`;
      if (!recordId(id)) return;
      setState(prev => ({
        scope: queryScopeKey,
        batches: [...(prev.scope === queryScopeKey ? prev.batches : []).slice(-199), batch],
      }));
    }
  }, [queryScopeKey, recordId]));

  return state.scope === queryScopeKey ? state.batches : [];
}

export function useCortexThinking() {
  const [entries, setEntries] = useState<CortexThinkingMessage[]>([]);

  useWSMessage(useCallback((msg) => {
    if (msg.type === 'cortex_thinking') {
      setEntries(prev => [...prev.slice(-100), msg as unknown as CortexThinkingMessage]);
    }
  }, []));

  return entries;
}

export function useCortexShadow() {
  const [shadows, setShadows] = useState<CortexShadowMessage[]>([]);

  useWSMessage(useCallback((msg) => {
    if (msg.type === 'cortex_shadow') {
      setShadows(prev => [...prev.slice(-50), msg as unknown as CortexShadowMessage]);
    }
  }, []));

  return shadows;
}

/** Track which neurons were recently pulsed for glow animation */
export function usePulseGlow() {
  const glowMapRef = useRef<Map<string, number>>(new Map());
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [glowTick, setGlowTick] = useState(0);

  const scheduleNextExpiryRef = useRef<() => void>(() => {});
  useEffect(() => {
    scheduleNextExpiryRef.current = () => {
      if (timerRef.current !== null) {
        clearTimeout(timerRef.current);
        timerRef.current = null;
      }
      const now = Date.now();
      let minTs = Infinity;
      for (const [id, ts] of glowMapRef.current) {
        if (now - ts >= 2000) {
          glowMapRef.current.delete(id);
        } else if (ts < minTs) {
          minTs = ts;
        }
      }
      if (minTs !== Infinity) {
        const delay = Math.max(0, minTs + 2000 - now);
        timerRef.current = setTimeout(() => {
          timerRef.current = null;
          setGlowTick(t => t + 1);
          scheduleNextExpiryRef.current();
        }, delay);
      }
    };
  }, []);

  useEffect(() => () => {
    if (timerRef.current !== null) {
      clearTimeout(timerRef.current);
      timerRef.current = null;
    }
  }, []);

  useWSMessage(useCallback((msg) => {
    if (msg.type === 'pulse_batch' && msg.batch) {
      const batch = msg.batch as PulseBatch;
      const now = Date.now();
      for (const p of batch.pulses) {
        glowMapRef.current.set(p.neuron_id, now);
      }
      setGlowTick(t => t + 1);
      scheduleNextExpiryRef.current();
    }
  }, []));

  const isGlowing = useCallback((neuronId: string) => {
    const t = glowMapRef.current.get(neuronId);
    return t ? Date.now() - t < 2000 : false;
  }, [glowTick]); // eslint-disable-line react-hooks/exhaustive-deps

  return { isGlowing, glowTick };
}

export function useCortexStatus() {
  const [status, setStatus] = useState<CortexStatusMessage | null>(null);
  const wsReceivedRef = useRef(false);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    fetchApi<{ status?: string | null; model?: string | null; shadow?: boolean | null }>('/api/cortex/status', { signal: controller.signal })
      .then((data) => {
        if (active && data.status && data.status !== 'disabled') {
          setStatus(prev => {
            if (wsReceivedRef.current) return prev;
            return {
              type: 'cortex_status',
              status: data.status as 'watching' | 'disconnected',
              model: data.model ?? '',
              shadow: data.shadow ?? false,
              timestamp: Date.now() / 1000,
            };
          });
        }
      })
      .catch(() => {});

    return () => {
      active = false;
      controller.abort();
    };
  }, []);

  useWSMessage(useCallback((msg) => {
    if (msg.type === 'cortex_status') {
      wsReceivedRef.current = true;
      setStatus(msg as unknown as CortexStatusMessage);
    }
  }, []));

  return status;
}

export function useHeartbeat() {
  const [heartbeatType, setHeartbeatType] = useState<'spike' | 'wave' | null>(null);
  const [tick, setTick] = useState(0);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useWSMessage(useCallback((msg) => {
    if (msg.type === 'cortex_heartbeat') {
      const hb = msg as unknown as CortexHeartbeatMessage;
      setHeartbeatType(hb.heartbeat);
      setTick(t => t + 1);
      if (timerRef.current) clearTimeout(timerRef.current);
      timerRef.current = setTimeout(() => setHeartbeatType(null), 3000);
    }
  }, []));

  useEffect(() => {
    return () => { if (timerRef.current) clearTimeout(timerRef.current); };
  }, []);

  return { heartbeatType, tick };
}

export function useCortexWhispers() {
  const [whispers, setWhispers] = useState<WhisperMessage[]>([]);

  useWSMessage(useCallback((msg) => {
    if (msg.type === 'whisper') {
      setWhispers(prev => [...prev.slice(-50), msg as unknown as WhisperMessage]);
    }
  }, []));

  return whispers;
}

/** Classify a cortex thinking message into a visual category */
export function classifyCortexMessage(msg: CortexThinkingMessage): MessageClass {
  if (msg.content_type === 'tool_result') return 'tool_result';
  if (msg.content_type === 'tool_call') {
    return msg.tool === 'send_event_message' ? 'delivered' : 'investigation';
  }
  if (msg.text?.startsWith('[FRIDAY]')) return 'peer_input';
  if (msg.delivered) return 'delivered';
  return 'thinking';
}

const SPIRAL_THRESHOLD = 5;
const PLATEAU_SECONDS = 1800;
// Thinking pulses stream ~every 15s; 6 consecutive with no tool/phase pulse ~= 90s of dwell.
const THINKING_DWELL_PULSES = 6;

export function useFrictionIndicators(eventId: string, batches: PulseBatch[]): FrictionIndicator[] {
  const [nowSec, setNowSec] = useState(() => Date.now() / 1000);
  useEffect(() => {
    const id = setInterval(() => setNowSec(Date.now() / 1000), 15_000);
    return () => clearInterval(id);
  }, []);

  return useMemo(() => {
    const eventBatches = batches.filter(b => b.event_id === eventId);
    if (eventBatches.length === 0) return [];

    const indicators: FrictionIndicator[] = [];

    // Spiral: same non-defer tool neuron fires 5+ times with no phase pulse
    const toolCounts = new Map<string, number>();
    let hasPhase = false;
    for (const b of eventBatches) {
      for (const p of b.pulses) {
        if (p.neuron_type === 'tool' && p.neuron_id !== 'tool:defer_event') toolCounts.set(p.neuron_id, (toolCounts.get(p.neuron_id) ?? 0) + 1);
        if (p.neuron_type === 'phase') hasPhase = true;
      }
    }
    if (!hasPhase) {
      for (const [, count] of toolCounts) {
        if (count >= SPIRAL_THRESHOLD) {
          indicators.push({ pattern: 'spiral', label: 'Spiral', color: 'red' });
          break;
        }
      }
    }

    // Plateau: active processing (not deferred) with no phase change
    const activeBatches = eventBatches.filter(
      b => b.timestamp > nowSec - PLATEAU_SECONDS && !b.pulses.some(p => p.neuron_id === 'tool:defer_event'),
    );
    const recentPhase = activeBatches.some(b => b.pulses.some(p => p.neuron_type === 'phase'));
    if (activeBatches.length > 0 && !recentPhase) {
      indicators.push({ pattern: 'plateau', label: 'Plateau', color: 'amber' });
    }

    // Agent Churn: 3+ different agents with same knowledge neurons
    const agentKnowledge = new Map<string, Set<string>>();
    for (const b of eventBatches) {
      const agents = b.pulses.filter(p => p.neuron_type === 'agent').map(p => p.neuron_id);
      const knowledge = b.pulses.filter(p => p.neuron_type === 'lesson' || p.neuron_type === 'memory' || p.neuron_type === 'knowledge').map(p => p.neuron_id);
      for (const a of agents) {
        if (!agentKnowledge.has(a)) agentKnowledge.set(a, new Set());
        for (const k of knowledge) agentKnowledge.get(a)!.add(k);
      }
    }
    if (agentKnowledge.size >= 3) {
      const allKnowledge = [...agentKnowledge.values()];
      const shared = [...allKnowledge[0]].filter(k => allKnowledge.every(s => s.has(k)));
      if (shared.length > 0) {
        indicators.push({ pattern: 'agent_churn', label: 'Agent Churn', color: 'amber' });
      }
    }

    // Thinking Dwell: consecutive thinking pulses with no tool/phase pulse since
    const chronological = [...eventBatches].sort((a, b) => a.timestamp - b.timestamp);
    let thinkingStreak = 0;
    for (const b of chronological) {
      if (b.pulses.some(p => p.neuron_type === 'tool' || p.neuron_type === 'phase')) {
        thinkingStreak = 0;
      } else if (b.pulses.some(p => p.neuron_type === 'thinking')) {
        thinkingStreak += 1;
      }
    }
    if (thinkingStreak >= THINKING_DWELL_PULSES) {
      indicators.push({ pattern: 'thinking_dwell', label: 'Thinking Dwell', color: 'amber' });
    }

    return indicators;
  }, [eventId, batches, nowSec]);
}
