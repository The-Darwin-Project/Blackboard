// BlackBoard/ui/src/hooks/useShifts.ts
// @ai-rules:
// 1. [Pattern]: Follows useIncidents.ts pattern -- TanStack React Query with typed responses.
// 2. [Pattern]: useCurrentShift polls at 60s (matching useIncidents). useShiftsList has 5min stale time.
// 3. [Constraint]: Scope queryKeys via scopedKey(..., queryScopeKey) so IAM workspace scopes never collide.
import { useQuery } from '@tanstack/react-query';
import { getShiftsList, getShiftDetail, getCurrentShift } from '../api/client';
import { useWorkspaceScope } from '../contexts/WorkspaceScopeContext';
import { scopedKey } from '../utils/workspaceScope';

export function useCurrentShift() {
  const { queryScopeKey } = useWorkspaceScope();
  return useQuery({
    queryKey: scopedKey(['shifts', 'current'], queryScopeKey),
    queryFn: getCurrentShift,
    refetchInterval: 60_000,
  });
}

export function useShiftsList(week: string) {
  const { queryScopeKey } = useWorkspaceScope();
  return useQuery({
    queryKey: scopedKey(['shifts', 'list', week], queryScopeKey),
    queryFn: () => getShiftsList(week),
    staleTime: 5 * 60_000,
    enabled: !!week,
  });
}

export function useShiftDetail(date: string, window: string) {
  const { queryScopeKey } = useWorkspaceScope();
  return useQuery({
    queryKey: scopedKey(['shifts', 'detail', date, window], queryScopeKey),
    queryFn: () => getShiftDetail(date, window),
    enabled: !!date && !!window,
  });
}
