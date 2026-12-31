// BlackBoard/ui/src/contexts/OpsStateContext.tsx
// @ai-rules:
// 1. [Pattern]: OpsControl context — user-interaction frequency state only.
// 2. [Pattern]: selectedEventId with full sessionStorage lifecycle (hydrate/set/clear).
// 3. [Pattern]: Agent registry 10s poll with cleanup. ephemeralAgents derived via useMemo.
// 4. [Pattern]: WS: event_created (auto-select; also when followup_from === selected), event_closed (deselect + optimistic), event_status_changed, subscription_changed, domain_updated, severity_updated, kargo_*.
// 5. [Pattern]: useWSReconnect invalidates all queries + kargo + headhunter + aligner.
// 6. [Constraint]: Must be wrapped by WebSocketProvider (uses useWSMessage, useWSConnection, useWSReconnect).
// 7. [Pattern]: invalidateHeadhunter + invalidateAligner on event_created + event_closed + event_status_changed + reconnect.
// 8. [Gotcha]: waitingApprovalEvents is invalidated on BOTH event_closed (event closed while
//    parked) AND event_status_changed (park -> waiting_approval, resume -> active) -- all three
//    transitions that touch EVENT_WAITING_APPROVAL now have a WS broadcast + invalidation path,
//    not just close. Backend broadcast sites: close_event (queue.py/brain.py close paths),
//    request_user_approval (handlers_state.py, park), resume_if_parked (brain.py, resume) (#240).
// 9. [Constraint]: domain_updated / severity_updated patch ONLY evidence.brain_domain / brain_severity.
//    Base evidence.domain / severity are source-assessed and never overwritten (05-event-evidence-contract).
// 10. [Constraint]: event_closed on the selected event ALWAYS clears sessionStorage; in-memory selectedEventId is cleared
//    only OFF the workspace route (pathname === '/workspace' or under '/workspace/'; '/workspaces-x' does not match).
//    On /workspace the in-memory selection survives so the inspector stays populated, while sessionStorage never resurrects the closed event on `/`.
import { createContext, useContext, useState, useEffect, useCallback, useMemo, useRef, type ReactNode } from 'react';
import { useWSMessage, useWSConnection, useWSReconnect } from './WebSocketContext';
import { useWorkspaceScope } from './WorkspaceScopeContext';
import { useQueueInvalidation, useActiveEvents } from '../hooks/useQueue';
import { useKargoStages, useKargoStagesInvalidation } from '../hooks/useKargo';
import { getAgents, notifyOnboardingRequired } from '../api/client';
import { nonEmptyStr } from '../utils/eventFormat';
import type { AgentRegistryEntry, ApprovalErrorKind, EventEvidence, KargoStageStatus, ConversationTurn, OpsErrorState } from '../api/types';

const EVIDENCE_SEVERITIES: readonly string[] = ['info', 'warning', 'critical'];
const isEvidenceSeverity = (v: unknown): v is EventEvidence['brain_severity'] =>
  typeof v === 'string' && EVIDENCE_SEVERITIES.includes(v);

const SELECTED_EVENT_STORAGE_KEY = 'darwin:selectedEventId';
const VALID_ERROR_KINDS: readonly ApprovalErrorKind[] = [
  'sha_drift', 'sha_unresolvable', 'closed', 'stale_approval', 'not_waiting',
  'invalid_option', 'invalid_image', 'image_too_large', 'ambiguous_options',
  'auth_rejected', 'iam_unavailable', 'payload_too_large', 'invalid_payload', 'error',
];

export const AGENTS = ['architect', 'sysadmin', 'developer', 'qe'] as const;

export interface ContentTile {
  id: string;
  title: string;
  content: string;
}

export interface KargoEventResult {
  status: 'created' | 'skipped' | 'error';
  detail: string;
}

export type ApprovalErrorState = OpsErrorState;

export interface OpsControl {
  selectedEventId: string | null;
  selectEvent: (id: string) => void;
  deselectEvent: () => void;
  ephemeralAgents: AgentRegistryEntry[];
  registeredAgents: AgentRegistryEntry[];
  agents?: AgentRegistryEntry[];
  kargoStages: KargoStageStatus[];
  kargoEventResult: KargoEventResult | null;
  contentTiles: ContentTile[];
  hotspotTileId: string | null;
  setHotspot: (id: string | null) => void;
  openContentTile: (title: string, content: string) => void;
  closeContentTile: (id: string) => void;
  autoHotspot: boolean;
  toggleAutoHotspot: () => void;
  connected: boolean;
  send: (data: Record<string, unknown>) => void;
  approvalError: ApprovalErrorState | null;
  dismissApprovalError: () => void;
  confirmApprovalDrift: (targetEventId?: string, opts?: { liveSha?: string; optionId?: string; approvalId?: string }) => void;
}

const OpsControlContext = createContext<OpsControl | null>(null);

// eslint-disable-next-line react-refresh/only-export-components
export function useOpsControl(): OpsControl {
  const ctx = useContext(OpsControlContext);
  if (!ctx) throw new Error('useOpsControl must be used within OpsControlProvider');
  return ctx;
}

// eslint-disable-next-line react-refresh/only-export-components
export function useOpsControlSafe(): OpsControl | null {
  return useContext(OpsControlContext);
}

export function OpsControlProvider({ children }: { children: ReactNode }) {
  const [selectedEventId, setSelectedEventId] = useState<string | null>(
    () => sessionStorage.getItem(SELECTED_EVENT_STORAGE_KEY),
  );
  const selectedEventIdRef = useRef(selectedEventId);

  const selectEvent = useCallback((id: string) => {
    selectedEventIdRef.current = id;
    setSelectedEventId(id);
    try { sessionStorage.setItem(SELECTED_EVENT_STORAGE_KEY, id); } catch { /* quota */ }
  }, []);

  const deselectEvent = useCallback(() => {
    selectedEventIdRef.current = null;
    setSelectedEventId(null);
    sessionStorage.removeItem(SELECTED_EVENT_STORAGE_KEY);
  }, []);

  const [registeredAgents, setRegisteredAgents] = useState<AgentRegistryEntry[]>([]);
  const { queryScopeKey } = useWorkspaceScope();

  useEffect(() => {
    let cancelled = false;
    const fetchAgents = async () => {
      try {
        const agents = await getAgents();
        if (!cancelled && Array.isArray(agents)) setRegisteredAgents(agents);
      } catch { /* fire-and-forget */ }
    };
    fetchAgents();
    const id = setInterval(fetchAgents, 10_000);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, [queryScopeKey]);

  const { data: kargoStages = [] } = useKargoStages();
  const { setKargoStages, invalidateKargoStages } = useKargoStagesInvalidation();
  const [kargoEventResult, setKargoEventResult] = useState<KargoEventResult | null>(null);

  const [contentTiles, setContentTiles] = useState<ContentTile[]>([]);
  const [hotspotTileId, setHotspot] = useState<string | null>(null);
  const [autoHotspot, setAutoHotspot] = useState(
    () => localStorage.getItem('darwin:autoHotspot') === 'true',
  );

  const toggleAutoHotspot = useCallback(() => {
    setAutoHotspot(prev => {
      const next = !prev;
      localStorage.setItem('darwin:autoHotspot', String(next));
      return next;
    });
  }, []);

  const openContentTile = useCallback((title: string, content: string) => {
    setContentTiles(prev => {
      const existing = prev.find(t => t.title === title);
      if (existing) {
        setHotspot(existing.id);
        return prev.map(t => (t.title === title ? { ...t, content } : t));
      }
      const id = `content-${Date.now()}`;
      setHotspot(id);
      return [...prev, { id, title, content }];
    });
  }, []);

  const closeContentTile = useCallback((id: string) => {
    setContentTiles(prev => prev.filter(t => t.id !== id));
  }, []);

  const { connected, send } = useWSConnection();
  const [approvalError, setApprovalError] = useState<ApprovalErrorState | null>(null);
  const driftInFlightRef = useRef(false);
  const driftTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const clearDriftInFlight = useCallback(() => {
    driftInFlightRef.current = false;
    if (driftTimerRef.current) {
      clearTimeout(driftTimerRef.current);
      driftTimerRef.current = null;
    }
  }, []);
  useEffect(() => () => clearDriftInFlight(), [clearDriftInFlight]);
  const dismissApprovalError = useCallback(() => {
    clearDriftInFlight();
    setApprovalError(null);
  }, [clearDriftInFlight]);
  const confirmApprovalDrift = useCallback((
    targetEventId?: string,
    opts?: { liveSha?: string; optionId?: string; approvalId?: string },
  ) => {
    if (!connected || driftInFlightRef.current) return;
    const eventId = (typeof targetEventId === 'string' && targetEventId) ? targetEventId : approvalError?.eventId;
    const liveSha = opts?.liveSha ?? approvalError?.liveSha;
    const optionId = opts?.optionId ?? approvalError?.optionId;
    const approvalId = opts?.approvalId ?? approvalError?.approvalId;
    if (!eventId || !liveSha) return;
    driftInFlightRef.current = true;
    driftTimerRef.current = setTimeout(() => { clearDriftInFlight(); }, 10000);
    if (optionId) {
      send({
        type: 'approval_decision',
        event_id: eventId,
        option_id: optionId,
        ...(approvalId ? { approval_id: approvalId } : {}),
        expected_sha: liveSha,
      });
    } else {
      send({ type: 'approve', event_id: eventId, expected_sha: liveSha });
    }
    setApprovalError(null);
  }, [approvalError, connected, send, clearDriftInFlight]);
  const { invalidateActive, invalidateEvent, invalidateAll, invalidateClosed, invalidateWaitingApproval, invalidateHeadhunter, invalidateJiraMissions, invalidateAligner, invalidateJenkins, optimisticRemoveEvent, optimisticPatchEvent, optimisticPatchTurn } = useQueueInvalidation();
  const { data: activeEvents } = useActiveEvents();

  const ephemeralAgents = useMemo(() => {
    const list = Array.isArray(registeredAgents) ? registeredAgents : [];
    const ephemeral = list.filter((a: AgentRegistryEntry) => a.ephemeral);
    const activeIds = Array.isArray(activeEvents) ? activeEvents.map(e => e.id) : undefined;
    if (!activeIds) return ephemeral;
    return ephemeral.filter(a =>
      !a.bound_event_id
      || activeIds.includes(a.bound_event_id)
      || a.bound_event_id.startsWith('nw-sweep-')
    );
  }, [registeredAgents, activeEvents]);

  useEffect(() => {
    const onOpsError = (e: Event) => {
      const detail = (e as CustomEvent<{
        kind?: ApprovalErrorKind;
        message?: string;
        eventId?: string;
        liveSha?: string;
        live_sha?: string;
        approvalRequestedSha?: string;
        approval_requested_sha?: string;
        optionId?: string;
        option_id?: string;
        approvalId?: string;
        approval_id?: string;
      }>).detail;
      if (!detail?.message) return;
      const kind: ApprovalErrorKind = detail.kind && VALID_ERROR_KINDS.includes(detail.kind) ? detail.kind : 'auth_rejected';
      clearDriftInFlight();
      setApprovalError({
        eventId: nonEmptyStr(detail.eventId),
        kind,
        message: detail.message,
        liveSha: nonEmptyStr(detail.liveSha ?? detail.live_sha),
        approvalRequestedSha: nonEmptyStr(detail.approvalRequestedSha ?? detail.approval_requested_sha),
        optionId: nonEmptyStr(detail.optionId ?? detail.option_id),
        approvalId: nonEmptyStr(detail.approvalId ?? detail.approval_id),
      });
    };
    window.addEventListener('darwin:opsError', onOpsError);
    return () => window.removeEventListener('darwin:opsError', onOpsError);
  }, [clearDriftInFlight]);

  useWSReconnect(() => { clearDriftInFlight(); invalidateAll(); invalidateKargoStages(); invalidateHeadhunter(); invalidateJiraMissions(); invalidateAligner(); invalidateJenkins(); });

  useWSMessage((msg) => {
    if (msg.type === 'event_created' && msg.event_id) {
      // VMER-2983: a follow-up of the selected (closed) event takes over the selection.
      if (!selectedEventIdRef.current || (msg.followup_from && msg.followup_from === selectedEventIdRef.current)) {
        selectEvent(msg.event_id as string);
      }
      invalidateActive();
      invalidateHeadhunter();
      invalidateJiraMissions();
      invalidateAligner();
      invalidateJenkins();
    } else if (msg.type === 'event_closed') {
      clearDriftInFlight();
      const closedId = msg.event_id as string;
      if (closedId) {
        setApprovalError(prev => (prev?.eventId === closedId ? null : prev));
        optimisticRemoveEvent(closedId);
        invalidateEvent(closedId);
        invalidateActive();
        invalidateClosed();
        // A closed event may have been parked (waiting_approval) at close time (#240)
        // -- invalidate so the queue sidebar drops it instead of showing a zombie.
        invalidateWaitingApproval();
        invalidateHeadhunter();
        invalidateJiraMissions();
        invalidateAligner();
        invalidateJenkins();
        if (closedId === selectedEventIdRef.current) {
          // sessionStorage is always cleared so a closed event is never rehydrated when navigating back to `/`.
          // In-memory selection is kept on /workspace so the open inspector is not blanked; the Workspace
          // sessions hub owns eviction there (it observes the event leaving both active + closed lists).
          sessionStorage.removeItem(SELECTED_EVENT_STORAGE_KEY);
          const { pathname } = window.location;
          const isWorkspaceRoute = pathname === '/workspace' || pathname.startsWith('/workspace/');
          if (!isWorkspaceRoute) {
            selectedEventIdRef.current = null;
            setSelectedEventId(null);
          }
        }
      }
    } else if (msg.type === 'event_status_changed') {
      clearDriftInFlight();
      if (typeof msg.event_id === 'string' && msg.event_id) {
        setApprovalError(prev => (prev?.eventId === msg.event_id ? null : prev));
      }
      if (msg.event_id && msg.status === 'deferred' && msg.defer_until) {
        optimisticPatchEvent(msg.event_id as string, {
          status: 'deferred',
          defer_until: msg.defer_until as number,
          defer_started_at: (msg.defer_started_at as number) ?? undefined,
        });
      }
      invalidateActive();
      // Covers both directions of the waiting_approval transition: park
      // (status='waiting_approval', now broadcast by request_user_approval) and
      // resume (status='active', now broadcast by resume_if_parked). Unconditional
      // because other status_changed events (e.g. deferred) invalidating an unrelated
      // query is a harmless no-op refetch (#240).
      invalidateWaitingApproval();
      invalidateHeadhunter();
      invalidateJiraMissions();
      if (msg.event_id) invalidateEvent(msg.event_id as string);
    } else if (msg.type === 'subscription_changed') {
      invalidateActive();
    } else if (msg.type === 'turn_updated') {
      clearDriftInFlight();
      const event_id = typeof msg.event_id === 'string' ? msg.event_id : undefined;
      const turn = msg.turn && typeof msg.turn === 'object' && !Array.isArray(msg.turn) ? (msg.turn as ConversationTurn) : undefined;
      if (event_id && turn) {
        optimisticPatchTurn(event_id, turn);
        invalidateEvent(event_id);
      }
    } else if (msg.type === 'event_title_updated') {
      if (typeof msg.event_id === 'string' && typeof msg.title === 'string') {
        optimisticPatchEvent(msg.event_id, {
          title: msg.title,
          title_source: (msg.title_source as 'fallback' | 'llm' | 'user') ?? undefined,
        });
      }
      invalidateActive();
      if (msg.event_id) invalidateEvent(msg.event_id as string);
    } else if (msg.type === 'domain_updated') {
      if (typeof msg.event_id === 'string' && typeof msg.domain === 'string' && msg.domain) {
        optimisticPatchEvent(msg.event_id, { evidence: { brain_domain: msg.domain } });
      }
      invalidateActive();
      if (msg.event_id) invalidateEvent(msg.event_id as string);
    } else if (msg.type === 'severity_updated') {
      if (typeof msg.event_id === 'string' && isEvidenceSeverity(msg.severity)) {
        optimisticPatchEvent(msg.event_id, { evidence: { brain_severity: msg.severity } });
      }
      invalidateActive();
      if (msg.event_id) invalidateEvent(msg.event_id as string);
    } else if (msg.type === 'kargo_stages_update') {
      setKargoStages((msg.stages as KargoStageStatus[]) ?? []);
    } else if (msg.type === 'kargo_event_result') {
      setKargoEventResult({ status: msg.status as KargoEventResult['status'], detail: msg.detail as string });
    } else if (msg.type === 'error') {
      const kind = msg.kind as string;
      if (kind === 'onboarding_required') {
        notifyOnboardingRequired();
        return;
      }
      if (VALID_ERROR_KINDS.includes(kind as ApprovalErrorKind)) {
        clearDriftInFlight();
        setApprovalError({
          eventId: nonEmptyStr(msg.event_id),
          kind: kind as ApprovalErrorKind,
          message: nonEmptyStr(msg.message) ?? 'Approval rejected',
          liveSha: nonEmptyStr(msg.live_sha),
          approvalRequestedSha: nonEmptyStr(msg.approval_requested_sha),
          optionId: nonEmptyStr(msg.option_id),
          approvalId: nonEmptyStr(msg.approval_id),
        });
      }
    }
  });

  const value = useMemo<OpsControl>(() => ({
    selectedEventId,
    selectEvent,
    deselectEvent,
    ephemeralAgents,
    registeredAgents,
    agents: registeredAgents,
    kargoStages,
    kargoEventResult,
    contentTiles,
    hotspotTileId,
    setHotspot,
    openContentTile,
    closeContentTile,
    autoHotspot,
    toggleAutoHotspot,
    connected,
    send,
    approvalError,
    dismissApprovalError,
    confirmApprovalDrift,
  }), [
    selectedEventId, selectEvent, deselectEvent,
    ephemeralAgents, registeredAgents,
    kargoStages, kargoEventResult,
    contentTiles, hotspotTileId, setHotspot, openContentTile, closeContentTile,
    autoHotspot, toggleAutoHotspot, connected, send,
    approvalError, dismissApprovalError, confirmApprovalDrift,
  ]);

  return (
    <OpsControlContext.Provider value={value}>
      {children}
      {approvalError && (
        <div role="alert" className="fixed bottom-4 right-4 z-50 flex gap-2 rounded bg-slate-900 p-2 text-sm text-red-200">
          <span>{approvalError.message}</span>
          {approvalError.kind === 'sha_drift' && approvalError.liveSha && approvalError.eventId && (
            <button type="button" onClick={() => confirmApprovalDrift()} className="rounded bg-amber-600 px-2 py-1 text-xs text-white">
              Confirm New SHA
            </button>
          )}
          <button type="button" onClick={dismissApprovalError} className="rounded border px-2 py-1 text-xs">
            Dismiss
          </button>
        </div>
      )}
    </OpsControlContext.Provider>
  );
}
