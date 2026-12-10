// BlackBoard/ui/src/hooks/useTimeKeeper.ts
// @ai-rules:
// 1. [Constraint]: Scope useSchedules queryKey via scopedKey(..., queryScopeKey); mutations invalidate prefix QUERY_KEY across scopes.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  createSchedule,
  deleteSchedule,
  getSchedules,
  refineInstructions,
  toggleSchedule,
  updateSchedule,
} from '../api/client';
import type { ScheduleCreatePayload } from '../api/client';
import { useWorkspaceScope } from '../contexts/WorkspaceScopeContext';
import { scopedKey } from '../utils/workspaceScope';

const QUERY_KEY = ['timekeeper-schedules'];

export function useSchedules() {
  const { queryScopeKey } = useWorkspaceScope();
  return useQuery({
    queryKey: scopedKey(QUERY_KEY, queryScopeKey),
    queryFn: getSchedules,
    refetchInterval: 30_000,
  });
}

export function useCreateSchedule() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: ScheduleCreatePayload) => createSchedule(payload),
    onSuccess: () => qc.invalidateQueries({ queryKey: QUERY_KEY }),
  });
}

export function useUpdateSchedule() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: ScheduleCreatePayload }) =>
      updateSchedule(id, payload),
    onSuccess: () => qc.invalidateQueries({ queryKey: QUERY_KEY }),
  });
}

export function useDeleteSchedule() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => deleteSchedule(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: QUERY_KEY }),
  });
}

export function useToggleSchedule() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => toggleSchedule(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: QUERY_KEY }),
  });
}

export function useRefineInstructions() {
  return useMutation({
    mutationFn: (payload: {
      raw_intent: string;
      repo_url?: string | null;
      mr_url?: string | null;
      service?: string | null;
    }) => refineInstructions(payload),
  });
}
