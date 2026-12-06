// BlackBoard/ui/src/hooks/useOnboarding.ts
// @ai-rules:
// 1. [Constraint]: <= 100L; TanStack Query hooks for onboarding submission, profile preferences, and pending requests.
// 2. [Pattern]: Updates ['iam', 'me'] cache by prefix and invalidates ['iam', 'me'] so AuthGate & headers sync immediately.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  fetchMyPendingRequests,
  patchMyPreferences,
  submitOnboarding,
} from '../api/iamOnboarding';
import { useAuth } from '../contexts/AuthContext';
import type {
  IamMeResponse,
  OnboardingSubmitPayload,
  PreferencesPatchPayload,
} from '../api/types';

export function useMyPendingRequests(enabled = true) {
  const auth = useAuth();
  const identityKey = auth?.user?.profile?.email ?? (auth?.trustedProxyEnabled ? 'trusted-proxy' : 'anon');
  return useQuery({
    queryKey: ['iam', 'myRequests', identityKey],
    queryFn: fetchMyPendingRequests,
    enabled,
    retry: false,
  });
}

export function useSubmitOnboarding() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: OnboardingSubmitPayload) => submitOnboarding(payload),
    onSuccess: async (res) => {
      qc.setQueriesData<IamMeResponse>(
        { queryKey: ['iam', 'me'] },
        (prev) => (prev ? { ...prev, ...res.user } : prev),
      );
      await Promise.all([
        qc.invalidateQueries({ queryKey: ['iam', 'me'] }),
        qc.invalidateQueries({ queryKey: ['iam', 'myRequests'] }),
      ]);
    },
  });
}

export function usePatchPreferences() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: PreferencesPatchPayload) => patchMyPreferences(payload),
    onSuccess: async (res) => {
      qc.setQueriesData<IamMeResponse>(
        { queryKey: ['iam', 'me'] },
        (prev) => (prev ? { ...prev, ...res.user } : prev),
      );
      await qc.invalidateQueries({ queryKey: ['iam', 'me'] });
    },
  });
}
