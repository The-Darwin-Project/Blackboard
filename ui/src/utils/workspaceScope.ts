// BlackBoard/ui/src/utils/workspaceScope.ts
// @ai-rules:
// 1. [Constraint]: <= 100L; pure WorkspaceScope helpers (legacy mine/all migration, G-2 read-only Global Fleet, clamping).
// 2. [Pattern]: Non-admin default_scope === 'global' clamps to private; active global selection renders read-only Global Fleet.
import type { IamMeResponse, WorkspaceScope } from '../api/types';

export const SCOPE_STORAGE_KEY = 'darwin:workspaceScope';

export interface ScopeSelection {
  scope: WorkspaceScope;
  teamSlug: string | null;
  scopeKey: string;
}

export function buildScopeSelection(scope: WorkspaceScope, teamSlug?: string | null): ScopeSelection {
  const cleanTeam = typeof teamSlug === 'string' ? teamSlug.trim() : '';
  if (scope === 'team' && cleanTeam) {
    return { scope: 'team', teamSlug: cleanTeam, scopeKey: `team:${cleanTeam}` };
  }
  if (scope === 'global') {
    return { scope: 'global', teamSlug: null, scopeKey: 'global' };
  }
  return { scope: 'private', teamSlug: null, scopeKey: 'private' };
}

export function parseStoredScope(raw: string | null | undefined): ScopeSelection | null {
  const val = typeof raw === 'string' ? raw.trim() : '';
  if (!val) return null;
  if (val === 'mine' || val === 'private') return buildScopeSelection('private');
  if (val === 'all' || val === 'global') return buildScopeSelection('global');
  if (val.startsWith('team:')) {
    const slug = val.slice(5).trim();
    return slug ? buildScopeSelection('team', slug) : null;
  }
  return null;
}

export function getAvailableTeamSlugs(me?: IamMeResponse | null): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const m of me?.team_memberships ?? []) {
    const slug = typeof m.team_slug === 'string' ? m.team_slug.trim() : '';
    if (slug && !seen.has(slug)) {
      seen.add(slug);
      out.push(slug);
    }
  }
  return out;
}

export function resolveEffectiveScope(
  stored: ScopeSelection | null,
  me?: IamMeResponse | null,
): ScopeSelection {
  if (!me || !me.iam_enabled) {
    return stored ?? buildScopeSelection('private');
  }
  const teams = getAvailableTeamSlugs(me);
  if (stored) {
    if (stored.scope === 'team') {
      return stored.teamSlug && teams.includes(stored.teamSlug)
        ? buildScopeSelection('team', stored.teamSlug)
        : buildScopeSelection('private');
    }
    return buildScopeSelection(stored.scope);
  }
  if (me.default_scope === 'global') {
    return me.is_platform_admin ? buildScopeSelection('global') : buildScopeSelection('private');
  }
  if (me.default_scope === 'team' && teams.length > 0) {
    return buildScopeSelection('team', teams[0]);
  }
  return buildScopeSelection('private');
}

export function isGlobalReadOnly(me: IamMeResponse | null | undefined, scope: WorkspaceScope): boolean {
  return scope === 'global' && !me?.is_platform_admin;
}

export function formatScopeHeaders(selection: Pick<ScopeSelection, 'scope' | 'teamSlug'>): Record<string, string> {
  if (selection.scope === 'team' && selection.teamSlug) {
    return { 'X-Darwin-Scope': 'team', 'X-Darwin-Team': selection.teamSlug };
  }
  return { 'X-Darwin-Scope': selection.scope };
}

export function scopedKey<T extends readonly unknown[]>(base: T, queryScopeKey?: string): readonly unknown[] {
  return queryScopeKey ? [...base, queryScopeKey] : base;
}
