// BlackBoard/ui/src/api/iam.ts
// @ai-rules:
// 1. [Constraint]: <= 100L; all IAM API calls delegate to fetchApi() using snake_case contracts.
// 2. [Pattern]: Exports all 23 /api/iam/* endpoints consumed by Header, ActivityPanel, and AdminPage.
import { ApiError, fetchApi } from './client';
import type {
  IamAssistanceRequest, IamAuditEntry, IamHealthResponse, IamInboxCountResponse,
  IamInboxResponse, IamJoinRequest, IamMeResponse, IamResourceBinding,
  IamTeam, IamTeamMember, IamUser, ResourceType, TeamRole,
} from './types';

export const TEAM_ROLES: readonly TeamRole[] = ['viewer', 'member', 'maintainer', 'team_admin'];
export const RESOURCE_TYPES: readonly ResourceType[] = [
  'service', 'gitlab_repo', 'github_repo', 'kargo_project', 'argocd_app', 'argocd_instance', 'ci_job', 'jira_project',
];
const formatValidation = (d: unknown): string | null => {
  if (!Array.isArray(d)) return null;
  const msgs = d.map(item => {
    if (!item || typeof item !== 'object') return '';
    const { loc, msg } = item as { loc?: unknown; msg?: unknown };
    const f = Array.isArray(loc) && loc.length ? String(loc[loc.length - 1]) : '';
    return typeof msg === 'string' ? (f ? `${f}: ${msg}` : msg) : '';
  }).filter(Boolean);
  return msgs.length ? msgs.join('; ') : null;
};
export const extractIamError = (err: unknown): string =>
  err instanceof ApiError ? (err.detail || formatValidation(err.body?.detail) || err.message) : (err instanceof Error ? err.message : String(err || 'Request failed'));

const enc = encodeURIComponent;
const mut = <T>(path: string, method: string, body?: unknown): Promise<T> =>
  fetchApi<T>(path, { method, ...(body !== undefined ? { body: JSON.stringify(body) } : {}) });

export const fetchIamMe = (): Promise<IamMeResponse> => fetchApi('/api/iam/me');
export const fetchInboxCount = (): Promise<IamInboxCountResponse> => fetchApi('/api/iam/inbox/count');
export const fetchIamInbox = (): Promise<IamInboxResponse> => fetchApi('/api/iam/inbox');

export const createJoinRequest = (body: { team_slug: string; requested_role?: TeamRole; message?: string }): Promise<IamJoinRequest> =>
  mut('/api/iam/join-requests', 'POST', body);

export const decideJoinRequest = (requestId: string, body: { approve: boolean; role?: TeamRole }): Promise<IamJoinRequest> =>
  mut(`/api/iam/join-requests/${enc(requestId)}/decision`, 'POST', body);

export const createAssistanceRequest = (body: { message: string }): Promise<IamAssistanceRequest> =>
  mut('/api/iam/assistance-request', 'POST', body);

export const resolveAssistanceRequest = (requestId: string, body: { assigned_team_slug?: string | null; role?: TeamRole }): Promise<IamAssistanceRequest> =>
  mut(`/api/iam/assistance-requests/${enc(requestId)}/resolve`, 'POST', body);

export const fetchIamTeams = (): Promise<IamTeam[]> => fetchApi('/api/iam/teams');

export const createIamTeam = (body: { slug: string; name: string; description?: string; idp_groups?: string[] }): Promise<IamTeam> =>
  mut('/api/iam/teams', 'POST', body);

export const updateIamTeam = (
  slug: string,
  body: { name?: string; description?: string; idp_groups?: string[]; slack_channel_id?: string | null },
): Promise<IamTeam> =>
  mut(`/api/iam/teams/${enc(slug)}`, 'PATCH', body);

export const deleteIamTeam = (slug: string): Promise<{ deleted: string }> =>
  mut(`/api/iam/teams/${enc(slug)}`, 'DELETE');

export const fetchTeamMembers = (slug: string): Promise<IamTeamMember[]> =>
  fetchApi(`/api/iam/teams/${enc(slug)}/members`);

export const upsertTeamMember = (slug: string, email: string, role: TeamRole): Promise<IamTeamMember> =>
  mut(`/api/iam/teams/${enc(slug)}/members/${enc(email)}`, 'PUT', { role });

export const removeTeamMember = (slug: string, email: string): Promise<{ removed: string }> =>
  mut(`/api/iam/teams/${enc(slug)}/members/${enc(email)}`, 'DELETE');

export const fetchIamBindings = (teamSlug?: string): Promise<IamResourceBinding[]> =>
  fetchApi(`/api/iam/bindings${teamSlug ? `?team_slug=${enc(teamSlug)}` : ''}`);

export const createIamBinding = (body: { team_slug: string; resource_type: ResourceType; resource_key: string }): Promise<IamResourceBinding> =>
  mut('/api/iam/bindings', 'POST', body);

export const updateIamBinding = (bindingId: string, body: { team_slug: string }): Promise<IamResourceBinding> =>
  mut(`/api/iam/bindings/${enc(bindingId)}`, 'PATCH', body);

export const deleteIamBinding = (bindingId: string): Promise<{ deleted: string }> =>
  mut(`/api/iam/bindings/${enc(bindingId)}`, 'DELETE');

export const fetchIamUsers = (): Promise<IamUser[]> => fetchApi('/api/iam/users');

export const setPlatformAdmin = (email: string, isAdmin: boolean): Promise<IamUser> =>
  mut(`/api/iam/users/${enc(email)}/platform-admin`, 'PATCH', { is_platform_admin: isAdmin });

export const bustUserCache = (email: string): Promise<{ busted: string }> =>
  mut(`/api/iam/users/${enc(email)}/bust-cache`, 'POST');

export const fetchIamHealth = (): Promise<IamHealthResponse> => fetchApi('/api/iam/health');
export const fetchIamAudit = (): Promise<IamAuditEntry[]> => fetchApi('/api/iam/audit');
