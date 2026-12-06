// BlackBoard/ui/src/hooks/useIam.ts
// @ai-rules:
// 1. [Constraint]: <= 100L; TanStack Query hooks for /api/iam/*.
// 2. [Pattern]: useInboxCount MUST keep enabled=false when !iam_enabled or user lacks admin/team_admin scope.
import { useCallback } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  fetchIamAudit, fetchIamBindings, fetchIamHealth, fetchIamInbox,
  fetchIamMe, fetchIamTeams, fetchIamUsers, fetchInboxCount, fetchTeamMembers,
} from '../api/iam';
import { useAuth } from '../contexts/AuthContext';

export function useIamMe(enabled = true) {
  const auth = useAuth();
  const identityKey = auth?.user?.profile?.email ?? (auth?.trustedProxyEnabled ? 'trusted-proxy' : 'anon');
  return useQuery({
    queryKey: ['iam', 'me', identityKey],
    queryFn: fetchIamMe,
    enabled,
    retry: false,
    staleTime: 30_000,
    refetchInterval: (q) => (q.state.data?.iam_degraded ? 10_000 : false),
  });
}

export function useInboxCount(enabled: boolean) {
  return useQuery({
    queryKey: ['iam', 'inboxCount'],
    queryFn: fetchInboxCount,
    enabled,
    refetchInterval: enabled ? 30_000 : false,
    retry: false,
  });
}

export function useIamInbox(enabled = true) {
  return useQuery({ queryKey: ['iam', 'inbox'], queryFn: fetchIamInbox, enabled });
}

export function useIamTeams(enabled = true) {
  return useQuery({ queryKey: ['iam', 'teams'], queryFn: fetchIamTeams, enabled, retry: false });
}

export function useTeamMembers(slug: string | null) {
  return useQuery({
    queryKey: ['iam', 'teamMembers', slug],
    queryFn: () => fetchTeamMembers(slug!),
    enabled: Boolean(slug),
  });
}

export function useIamBindings(enabled = true) {
  return useQuery({ queryKey: ['iam', 'bindings'], queryFn: () => fetchIamBindings(), enabled });
}

export function useIamUsers(enabled = true) {
  return useQuery({ queryKey: ['iam', 'users'], queryFn: fetchIamUsers, enabled });
}

export function useIamHealth(enabled = true) {
  return useQuery({ queryKey: ['iam', 'health'], queryFn: fetchIamHealth, enabled });
}

export function useIamAudit(enabled = true) {
  return useQuery({ queryKey: ['iam', 'audit'], queryFn: fetchIamAudit, enabled });
}

export function useIamInvalidation() {
  const qc = useQueryClient();
  return useCallback(
    (scope?: 'me' | 'inbox' | 'teams' | 'members' | 'bindings' | 'users' | 'health' | 'audit') => {
      if (!scope) return qc.invalidateQueries({ queryKey: ['iam'] });
      if (scope === 'inbox') {
        return Promise.all([
          qc.invalidateQueries({ queryKey: ['iam', 'inbox'] }),
          qc.invalidateQueries({ queryKey: ['iam', 'inboxCount'] }),
        ]);
      }
      if (scope === 'members') return qc.invalidateQueries({ queryKey: ['iam', 'teamMembers'] });
      return qc.invalidateQueries({ queryKey: ['iam', scope] });
    },
    [qc],
  );
}
