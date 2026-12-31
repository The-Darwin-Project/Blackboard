// BlackBoard/ui/src/hooks/useQueue.ts
// @ai-rules:
// 1. [Pattern]: Hybrid hydration -- REST on mount, WS for incremental, polling as safety net.
// 2. [Gotcha]: refetchInterval on activeEvents catches missed WS event_closed messages (ghost events).
// 3. [Pattern]: useHeadhunterPending, useHeadhunterStatus, useAlignerPending, and useJenkinsPending use react-query (30s poll + WS invalidation).
// 4. [Pattern]: invalidateHeadhunter() uses leading-edge + 1500ms trailing coalescing to prevent WS event storms from fanning out O(N) Redis reads.
/**
 * Queue hooks with hybrid hydration:
 * - Initial state from REST GET (on mount / reconnect)
 * - Incremental updates from WebSocket push
 * - Polling safety net (10s) to catch missed WS messages
 */
import { useCallback, useContext, useEffect, useRef } from 'react';
import { QueryClientContext, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  getActiveEvents,
  getWaitingApprovalEvents,
  getClosedEvents,
  getEventDocument,
  getHeadhunterPending,
  getHeadhunterStatus,
  triggerHeadhunterPoll,
  resetHeadhunterBreaker,
  headhunterItemAction,
  getAlignerPending,
  getJenkinsPending,
  type HeadhunterItemActionPayload,
} from '../api/client';
import type { ActiveEvent, EventDocument, EventEvidence, MessageStatus, ConversationTurn } from '../api/types';
import { useWorkspaceScope } from '../contexts/WorkspaceScopeContext';
import { scopedKey } from '../utils/workspaceScope';

export function useActiveEvents() {
  const { queryScopeKey } = useWorkspaceScope();
  return useQuery({
    queryKey: scopedKey(['activeEvents'], queryScopeKey),
    queryFn: getActiveEvents,
    // 10s polling safety net: catches ghost events when WS event_closed was
    // sent to a dead connection (e.g., page refresh during active processing).
    refetchInterval: 10_000,
    refetchOnWindowFocus: true,
  });
}

export function useClosedEvents(limit = 50) {
  const { queryScopeKey } = useWorkspaceScope();
  return useQuery({
    queryKey: scopedKey(['closedEvents', limit], queryScopeKey),
    queryFn: () => getClosedEvents(limit),
    refetchInterval: 10_000,
    refetchOnWindowFocus: true,
  });
}

export function useWaitingApprovalEvents() {
  const { queryScopeKey } = useWorkspaceScope();
  return useQuery({
    queryKey: scopedKey(['waitingApprovalEvents'], queryScopeKey),
    queryFn: getWaitingApprovalEvents,
    refetchInterval: 30_000,
    refetchOnWindowFocus: true,
  });
}

export function useEventDocument(eventId: string | null) {
  const { queryScopeKey } = useWorkspaceScope();
  return useQuery({
    queryKey: scopedKey(['eventDocument', eventId], queryScopeKey),
    queryFn: () => getEventDocument(eventId!),
    enabled: !!eventId,
    // Closed sessions are immutable (VMER-2983): stop the 5s safety-net poll once status is closed.
    refetchInterval: (query) => (query.state.data?.status === 'closed' ? false : 5_000),
    refetchOnWindowFocus: true,
    retry: (failureCount, error) => {
      if (error && 'status' in error && (error as { status?: number }).status === 404) return false;
      return failureCount < 2;
    },
  });
}

export function useHeadhunterPending() {
  const { queryScopeKey } = useWorkspaceScope();
  return useQuery({
    queryKey: scopedKey(['headhunterPending'], queryScopeKey),
    queryFn: getHeadhunterPending,
    refetchInterval: 30_000,
    refetchOnWindowFocus: true,
  });
}

export function useHeadhunterStatus() {
  const { queryScopeKey } = useWorkspaceScope();
  return useQuery({
    queryKey: scopedKey(['headhunterStatus'], queryScopeKey),
    queryFn: getHeadhunterStatus,
    refetchInterval: 30_000,
    refetchOnWindowFocus: true,
  });
}

export function useTriggerHeadhunterPoll() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => triggerHeadhunterPoll(),
    onSuccess: (data) => {
      if (data?.debounced) return;
      queryClient.invalidateQueries({ queryKey: ['headhunterPending'] });
      queryClient.invalidateQueries({ queryKey: ['headhunterStatus'] });
      queryClient.invalidateQueries({ queryKey: ['jiraMissions'] });
    },
  });
}

export function useResetHeadhunterBreaker() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (platform: 'gitlab' | 'github' | 'jira') => resetHeadhunterBreaker(platform),
    onSuccess: (data) => {
      if (data?.debounced) return;
      queryClient.invalidateQueries({ queryKey: ['headhunterPending'] });
      queryClient.invalidateQueries({ queryKey: ['headhunterStatus'] });
      queryClient.invalidateQueries({ queryKey: ['jiraMissions'] });
    },
  });
}

export function useHeadhunterItemAction() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ action, payload }: { action: 'promote' | 'dismiss' | 'requeue'; payload: HeadhunterItemActionPayload }) =>
      headhunterItemAction(action, payload),
    onSuccess: (data, variables) => {
      if (data?.debounced) return;
      queryClient.invalidateQueries({ queryKey: ['headhunterPending'] });
      queryClient.invalidateQueries({ queryKey: ['headhunterStatus'] });
      if (variables.action === 'promote') {
        queryClient.invalidateQueries({ queryKey: ['activeEvents'] });
      }
    },
  });
}

export function useAlignerPending() {
  const { queryScopeKey } = useWorkspaceScope();
  return useQuery({
    queryKey: scopedKey(['alignerPending'], queryScopeKey),
    queryFn: getAlignerPending,
    refetchInterval: 30_000,
    refetchOnWindowFocus: true,
  });
}

export function useJenkinsPending() {
  const { queryScopeKey } = useWorkspaceScope();
  return useQuery({
    queryKey: scopedKey(['jenkinsPending'], queryScopeKey),
    queryFn: getJenkinsPending,
    refetchInterval: 30_000,
    refetchOnWindowFocus: true,
  });
}

const HH_INVALIDATE_COOLDOWN_MS = 1500;

/**
 * Hook to invalidate queue queries (called by WebSocket message handler).
 */
export function useQueueInvalidation() {
  const queryClient = useContext(QueryClientContext);
  const optimisticPatchTurn = (eventId: string, turn: ConversationTurn) => {
    queryClient?.setQueriesData<EventDocument>({ queryKey: ['eventDocument', eventId] }, (old) => old ? { ...old, conversation: old.conversation.map((t: ConversationTurn) => t.turn === turn.turn ? turn : t) } : old);
  };
  const hhCooldownTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const hhPendingTrailingRef = useRef(false);
  const jiraCooldownTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const jiraPendingTrailingRef = useRef(false);

  useEffect(() => {
    return () => {
      if (hhCooldownTimerRef.current !== null) {
        clearTimeout(hhCooldownTimerRef.current);
        hhCooldownTimerRef.current = null;
      }
      hhPendingTrailingRef.current = false;
      if (jiraCooldownTimerRef.current !== null) {
        clearTimeout(jiraCooldownTimerRef.current);
        jiraCooldownTimerRef.current = null;
      }
      jiraPendingTrailingRef.current = false;
    };
  }, []);

  const invalidateHeadhunter = useCallback(() => {
    const runInvalidation = () => {
      queryClient?.invalidateQueries({ queryKey: ['headhunterPending'] });
      queryClient?.invalidateQueries({ queryKey: ['headhunterStatus'] });
    };

    if (hhCooldownTimerRef.current !== null) {
      hhPendingTrailingRef.current = true;
      return;
    }

    runInvalidation();
    hhCooldownTimerRef.current = setTimeout(() => {
      hhCooldownTimerRef.current = null;
      if (hhPendingTrailingRef.current) {
        hhPendingTrailingRef.current = false;
        runInvalidation();
      }
    }, HH_INVALIDATE_COOLDOWN_MS);
  }, [queryClient]);

  const invalidateJiraMissions = useCallback(() => {
    const runInvalidation = () => {
      queryClient?.invalidateQueries({ queryKey: ['jiraMissions'] });
    };

    if (jiraCooldownTimerRef.current !== null) {
      jiraPendingTrailingRef.current = true;
      return;
    }

    runInvalidation();
    jiraCooldownTimerRef.current = setTimeout(() => {
      jiraCooldownTimerRef.current = null;
      if (jiraPendingTrailingRef.current) {
        jiraPendingTrailingRef.current = false;
        runInvalidation();
      }
    }, HH_INVALIDATE_COOLDOWN_MS);
  }, [queryClient]);

  return {
    invalidateActive: () => queryClient?.invalidateQueries({ queryKey: ['activeEvents'] }),
    invalidateEvent: (eventId: string) => queryClient?.invalidateQueries({ queryKey: ['eventDocument', eventId] }),
    invalidateAll: () => {
      queryClient?.invalidateQueries({ queryKey: ['activeEvents'] });
      queryClient?.invalidateQueries({ queryKey: ['eventDocument'] });
    },
    invalidateClosed: () => queryClient?.invalidateQueries({ queryKey: ['closedEvents'] }),
    invalidateWaitingApproval: () => queryClient?.invalidateQueries({ queryKey: ['waitingApprovalEvents'] }),
    optimisticPatchTurn,
    invalidateHeadhunter,
    invalidateJiraMissions,
    invalidateAligner: () => queryClient?.invalidateQueries({ queryKey: ['alignerPending'] }),
    invalidateJenkins: () => queryClient?.invalidateQueries({ queryKey: ['jenkinsPending'] }),
    optimisticRemoveEvent: (eventId: string) => {
      queryClient?.setQueriesData<ActiveEvent[]>({ queryKey: ['activeEvents'] }, (old) =>
        old ? old.filter((e) => e.id !== eventId) : old,
      );
    },
    // Shallow-merges `patch` onto the matching event; `evidence` is merged one level deep so a
    // partial evidence patch (e.g. only brain_domain) preserves the sibling evidence fields.
    // An unloaded cache (undefined) stays undefined so an early WS message never masquerades as loaded data.
    optimisticPatchEvent: (
      eventId: string,
      patch: Omit<Partial<ActiveEvent>, 'evidence'> & { evidence?: Partial<EventEvidence> },
    ) => {
      queryClient?.setQueriesData<ActiveEvent[]>({ queryKey: ['activeEvents'] }, (old) => {
        if (!old) return old;
        return old.map((e) => {
          if (e.id !== eventId) return e;
          return {
            ...e,
            ...patch,
            evidence: patch.evidence && e.evidence
              ? { ...e.evidence, ...patch.evidence }
              : (patch.evidence as EventEvidence | undefined) ?? e.evidence,
          };
        });
      });
      queryClient?.setQueriesData<EventDocument>({ queryKey: ['eventDocument', eventId] }, (old) => {
        if (!old) return old;
        return {
          ...old,
          ...(patch.title !== undefined ? { title: patch.title } : {}),
          ...(patch.title_source !== undefined ? { title_source: patch.title_source } : {}),
          ...(patch.status !== undefined ? { status: patch.status as EventDocument['status'] } : {}),
          ...(patch.defer_until !== undefined ? { defer_until: patch.defer_until } : {}),
          ...(patch.defer_started_at !== undefined ? { defer_started_at: patch.defer_started_at } : {}),
        };
      });
    },
    optimisticUpdateTurnStatus: (eventId: string, status: MessageStatus, turns: number[] | 'all') => {
      queryClient?.setQueriesData<EventDocument>({ queryKey: ['eventDocument', eventId] }, (old) => {
        if (!old?.conversation) return old;
        return {
          ...old,
          conversation: old.conversation.map((t) => {
            if (turns === 'all' || turns.includes(t.turn)) {
              return { ...t, status };
            }
            return t;
          }),
        };
      });
    },
  };
}

