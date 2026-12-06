// BlackBoard/ui/src/api/iamOnboarding.ts
// @ai-rules:
// 1. [Constraint]: <= 100L; typed API client for /api/iam/onboarding, /api/iam/me/preferences, and /api/iam/me/requests.
// 2. [Pattern]: Delegates to fetchApi() using snake_case Section 5.3.1 wire payloads.
import { fetchApi } from './client';
import type {
  MyPendingRequestsResponse,
  OnboardingSubmitPayload,
  OnboardingSubmitResponse,
  PreferencesPatchPayload,
  PreferencesPatchResponse,
} from './types';

export type {
  MyPendingRequestsResponse,
  OnboardingSubmitPayload,
  OnboardingSubmitResponse,
  PreferencesPatchPayload,
  PreferencesPatchResponse,
};

export const DEFAULT_LOGIN_DISCLAIMER =
  'This system uses AI to autonomously manage infrastructure. AI-generated actions should be reviewed before acting on them.';

export const fetchMyPendingRequests = (): Promise<MyPendingRequestsResponse> =>
  fetchApi('/api/iam/me/requests');

export const submitOnboarding = (body: OnboardingSubmitPayload): Promise<OnboardingSubmitResponse> =>
  fetchApi('/api/iam/onboarding', { method: 'POST', body: JSON.stringify(body) });

export const patchMyPreferences = (body: PreferencesPatchPayload): Promise<PreferencesPatchResponse> =>
  fetchApi('/api/iam/me/preferences', { method: 'PATCH', body: JSON.stringify(body) });
