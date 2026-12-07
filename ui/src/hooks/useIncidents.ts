// BlackBoard/ui/src/hooks/useIncidents.ts
// @ai-rules:
// 1. [Constraint]: Scope queryKey via scopedKey(..., queryScopeKey) so IAM workspace scopes never collide in TanStack Query cache.
import { useQuery } from '@tanstack/react-query';
import { getIncidents } from '../api/client';
import { useWorkspaceScope } from '../contexts/WorkspaceScopeContext';
import { scopedKey } from '../utils/workspaceScope';

export function useIncidents() {
  const { queryScopeKey } = useWorkspaceScope();
  return useQuery({
    queryKey: scopedKey(['incidents'], queryScopeKey),
    queryFn: getIncidents,
    refetchInterval: 60_000,
  });
}
