// BlackBoard/ui/src/hooks/useArgoCDInstances.ts
// @ai-rules:
// 1. [Constraint]: <= 100L; TanStack Query hooks for /api/admin/argocd-instances.
// 2. [Pattern]: Always gate useArgoCDInstances(canManage) so non-admins/loading states never trigger 403 fetches.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  createArgoCDInstance,
  deleteArgoCDInstance,
  fetchArgoCDInstances,
  testArgoCDInstance,
  updateArgoCDInstance,
} from '../api/argocd';
import type { ArgoCDInstanceCreateInput, ArgoCDInstanceUpdateInput } from '../api/types';

export const ARGOCD_INSTANCES_KEY = ['admin', 'argocdInstances'] as const;

export function useArgoCDInstances(enabled: boolean) {
  return useQuery({
    queryKey: ARGOCD_INSTANCES_KEY,
    queryFn: fetchArgoCDInstances,
    enabled,
    retry: false,
  });
}

export function useCreateArgoCDInstance() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: ArgoCDInstanceCreateInput) => createArgoCDInstance(body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ARGOCD_INSTANCES_KEY }),
  });
}

export function useUpdateArgoCDInstance() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ slug, body }: { slug: string; body: ArgoCDInstanceUpdateInput }) =>
      updateArgoCDInstance(slug, body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ARGOCD_INSTANCES_KEY }),
  });
}

export function useDeleteArgoCDInstance() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (slug: string) => deleteArgoCDInstance(slug),
    onSuccess: () => qc.invalidateQueries({ queryKey: ARGOCD_INSTANCES_KEY }),
  });
}

export function useTestArgoCDInstance() {
  return useMutation({
    mutationFn: (slug: string) => testArgoCDInstance(slug),
  });
}
