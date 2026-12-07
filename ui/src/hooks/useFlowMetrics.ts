// BlackBoard/ui/src/hooks/useFlowMetrics.ts
// @ai-rules:
// 1. [Constraint]: Scope queryKey via scopedKey(..., queryScopeKey) so IAM workspace scopes never collide in TanStack Query cache.
import { useQuery } from '@tanstack/react-query';
import { getFlowMetrics } from '../api/client';
import type { FlowMetrics } from '../api/types';
import { useWorkspaceScope } from '../contexts/WorkspaceScopeContext';
import { scopedKey } from '../utils/workspaceScope';

const FLOW_POLL_INTERVAL = 10_000;

export function useFlowMetrics() {
  const { queryScopeKey } = useWorkspaceScope();
  return useQuery<FlowMetrics>({
    queryKey: scopedKey(['flow-metrics'], queryScopeKey),
    queryFn: getFlowMetrics,
    refetchInterval: FLOW_POLL_INTERVAL,
    staleTime: FLOW_POLL_INTERVAL,
    gcTime: 30_000,
  });
}
