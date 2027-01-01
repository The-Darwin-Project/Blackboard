// BlackBoard/ui/src/hooks/useFlowHistory.ts
// @ai-rules:
// 1. [Constraint]: Scope queryKey via scopedKey(..., queryScopeKey) so IAM workspace scopes never collide in TanStack Query cache.
import { useQuery } from '@tanstack/react-query';
import { getFlowHistory } from '../api/client';
import type { FlowSnapshot } from '../api/types';
import { useWorkspaceScope } from '../contexts/WorkspaceScopeContext';
import { scopedKey } from '../utils/workspaceScope';

export const FLOW_TIME_RANGES = [
  { label: '1h', seconds: 3600 },
  { label: '6h', seconds: 21600 },
  { label: '24h', seconds: 86400 },
  { label: '7d', seconds: 604800 },
] as const;

export function useFlowHistory(rangeSeconds: number = 3600) {
  const { queryScopeKey } = useWorkspaceScope();
  return useQuery<FlowSnapshot[]>({
    queryKey: scopedKey(['flow-history', rangeSeconds], queryScopeKey),
    queryFn: () => getFlowHistory(rangeSeconds),
    refetchInterval: 30_000,
    staleTime: 30_000,
  });
}
