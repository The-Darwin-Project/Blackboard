// BlackBoard/ui/src/hooks/useJira.ts
// @ai-rules:
// 1. [Pattern]: Same react-query polling pattern as useHeadhunterPending (10s interval).
// 2. [Pattern]: useJiraActions wraps postJiraAction in useMutation; returns JiraActionResponse (including debounced) and invalidates jiraMissions + activeEvents.
// 3. [Constraint]: No optimistic updates -- Jira API latency makes stale reads acceptable. Never swallow errors; guard concurrent actions with inFlightRef (TanStack v5 resets state on new mutate).
import { useRef } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { getJiraMissions, postJiraAction, type JiraActionResponse } from '../api/client';
import { useWorkspaceScope } from '../contexts/WorkspaceScopeContext';
import { scopedKey } from '../utils/workspaceScope';

export type JiraActionType = 'approve' | 'reanalyze' | 'dismiss' | 'retry';

export function useJiraMissions() {
  const { queryScopeKey } = useWorkspaceScope();
  return useQuery({
    queryKey: scopedKey(['jiraMissions'], queryScopeKey),
    queryFn: getJiraMissions,
    refetchInterval: 10_000,
    refetchOnWindowFocus: true,
  });
}

export function useJiraActions() {
  const queryClient = useQueryClient();
  const inFlightRef = useRef(false);
  const mutation = useMutation<JiraActionResponse, unknown, { key: string; action: JiraActionType }>({
    mutationFn: ({ key, action }) => postJiraAction(key, action),
    onSuccess: (data) => {
      if (data?.debounced) return;
      queryClient.invalidateQueries({ queryKey: ['jiraMissions'] });
      queryClient.invalidateQueries({ queryKey: ['activeEvents'] });
    },
  });

  const runAction = (key: string, action: JiraActionType): Promise<JiraActionResponse> => {
    if (inFlightRef.current) {
      return Promise.resolve({ status: 'in_flight', key });
    }
    inFlightRef.current = true;
    return mutation.mutateAsync({ key, action }).finally(() => {
      inFlightRef.current = false;
    });
  };

  return {
    runAction,
    approve: (key: string) => runAction(key, 'approve'),
    reanalyze: (key: string) => runAction(key, 'reanalyze'),
    dismiss: (key: string) => runAction(key, 'dismiss'),
    retry: (key: string) => runAction(key, 'retry'),
    isPending: mutation.isPending,
    error: mutation.error,
    reset: mutation.reset,
  };
}
