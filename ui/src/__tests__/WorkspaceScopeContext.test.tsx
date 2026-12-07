// BlackBoard/ui/src/__tests__/WorkspaceScopeContext.test.tsx
// @ai-rules:
// 1. [Constraint]: <= 255L; Farley 4-layer ATDD specs for T-15 (WorkspaceScopeContext, ScopeSwitcher, AdminTeamChannelCard, scoped QueryKeys, client headers, WS set_scope).
// 2. [Hygiene]: Always call localStorage.clear() in both beforeEach and afterEach.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor, cleanup, renderHook, act } from '@testing-library/react';
import { createElement, type ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import type { ActiveEvent, IamMeResponse, IamTeam } from '../api/types';

const jsonResp = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } });
const makeMe = (over: Partial<IamMeResponse> = {}): IamMeResponse => ({
  user_id: 'u1', email: 'ada@redhat.com', display_name: 'Ada', full_name: 'Ada Lovelace',
  iam_enabled: true, resolution: 'l1', iam_degraded: false, break_glass_eligible: false,
  is_platform_admin: false, is_platform_admin_source: null, enforce_onboarding: true, contact_email: 'admin@redhat.com',
  onboarding_completed_at: '2026-12-06T00:00:00Z', ai_governance_ack_at: '2026-12-06T00:00:00Z',
  github_username: null, gitlab_username: null, default_view: 'workspace', default_scope: 'private',
  team_memberships: [{ team_slug: 'alpha', role: 'member', source: 'manual' }], managed_team_slugs: [], ...over,
});
const makeTeam = (over: Partial<IamTeam> = {}): IamTeam => ({ slug: 'alpha', name: 'Alpha Team', description: 'Core team', idp_groups: ['alpha-group'], ...over });
const makeEvent = (id: string, over: Record<string, unknown> = {}): ActiveEvent =>
  ({ id, source: 'chat', service: 'svc-alpha', status: 'active', reason: '', turns: 0, created: '2026-12-07T10:00:00Z', evidence: { display_text: 'x', source_type: 't', domain: 'clear', severity: 'info' }, ...over }) as unknown as ActiveEvent;
const createQc = () => new QueryClient({ defaultOptions: { queries: { retry: false } } });

function mockAuthAndWs(wsSend = vi.fn(), iamEnabled = true) {
  vi.doMock('../contexts/AuthContext', () => ({
    useAuth: () => ({
      user: { profile: { email: 'ada@redhat.com', name: 'Ada' } }, isAuthenticated: true, isLoading: false, isRenewing: false,
      authConfig: { enabled: true }, iamEnabled, trustedProxyEnabled: false, loginDisclaimer: '', postLoginRedirect: '/',
      login: vi.fn(), logout: vi.fn(), getAccessToken: () => 'tok', renewToken: vi.fn(),
    }),
  }));
  vi.doMock('../contexts/WebSocketContext', () => ({
    useWSConnection: () => ({ connected: true, reconnecting: false, connectionDegraded: false, send: wsSend, reconnect: vi.fn() }),
    useWSMessage: vi.fn(), useWSReconnect: vi.fn(),
  }));
}

function stubIamFetch(getMe: () => IamMeResponse, extra?: (url: string, init?: RequestInit) => Response | null) {
  const fetchSpy = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === 'string' ? input : input.toString();
    const handled = extra?.(url, init);
    if (handled) return handled;
    if (url.startsWith('/api/iam/me')) return jsonResp(getMe());
    if (url.startsWith('/api/iam/inbox/count')) return jsonResp({ count: 0 });
    if (url.startsWith('/topology/graph')) return jsonResp({ nodes: [], edges: [], ghost_nodes: [] });
    return jsonResp([]);
  });
  vi.stubGlobal('fetch', fetchSpy);
  return fetchSpy;
}

describe('WorkspaceScopeContext & Scoped UI ATDD (T-15)', () => {
  beforeEach(() => { localStorage.clear(); sessionStorage.clear(); vi.restoreAllMocks(); });
  afterEach(() => {
    cleanup(); localStorage.clear(); sessionStorage.clear(); vi.unstubAllGlobals();
    vi.doUnmock('../contexts/AuthContext'); vi.doUnmock('../contexts/WebSocketContext');
    vi.doUnmock('../contexts/OpsStateContext'); vi.doUnmock('../hooks/useQueue'); vi.resetModules();
  });

  it('Given legacy mine/all preferences and /auth/me default_scope When resolving scope Then legacy values migrate cleanly and non-admins remain clamped', async () => {
    const scopeMod = await import('../utils/workspaceScope');
    expect(scopeMod.SCOPE_STORAGE_KEY).toBe('darwin:workspaceScope');
    expect(scopeMod.parseStoredScope('mine')).toEqual({ scope: 'private', teamSlug: null, scopeKey: 'private' });
    expect(scopeMod.parseStoredScope('all')).toEqual({ scope: 'global', teamSlug: null, scopeKey: 'global' });
    const me = makeMe({ default_scope: 'team', team_memberships: [{ team_slug: 'alpha', role: 'member', source: 'manual' }] });
    expect(scopeMod.resolveEffectiveScope(null, me)).toEqual({ scope: 'team', teamSlug: 'alpha', scopeKey: 'team:alpha' });
    expect(scopeMod.isGlobalReadOnly(me, 'global')).toBe(true);
    expect(scopeMod.isGlobalReadOnly(makeMe({ is_platform_admin: true }), 'global')).toBe(false);
    expect(scopeMod.formatScopeHeaders({ scope: 'team', teamSlug: 'alpha', scopeKey: 'team:alpha' })).toEqual({ 'X-Darwin-Scope': 'team', 'X-Darwin-Team': 'alpha' });
  });

  it('Given a non-admin vs platform_admin When rendering ScopeSwitcher and WorkspaceHeader Then G-2 labels reflect Read-Only Global Fleet vs Global (All) and disable global mutations', async () => {
    let currentMe = makeMe();
    mockAuthAndWs(vi.fn(), true); stubIamFetch(() => currentMe);
    vi.doMock('../contexts/OpsStateContext', () => ({ useOpsControl: () => ({ registeredAgents: [], ephemeralAgents: [], selectedEventId: 'evt-global-1' }) }));
    vi.doMock('../hooks/useQueue', () => ({ useEventDocument: () => ({ data: { id: 'evt-global-1', service: 'infra', title: 'Global Alert', workspace_scope: 'global' } }) }));

    const { WorkspaceScopeProvider } = await import('../contexts/WorkspaceScopeContext');
    const { default: ScopeSwitcher } = await import('../components/ScopeSwitcher');
    const { default: WorkspaceHeader } = await import('../components/workspace/WorkspaceHeader');
    const qc = createQc();
    const wrap = (node: ReactNode) => createElement(QueryClientProvider, { client: qc }, createElement(MemoryRouter, null, createElement(WorkspaceScopeProvider, null, node)));
    const hProps = { selectedEventId: 'evt-global-1', isSessionsOpen: true, isInspectorOpen: true, onToggleSessions: vi.fn(), onToggleInspector: vi.fn() };

    const { rerender } = render(wrap(createElement('div', null, createElement(ScopeSwitcher), createElement(WorkspaceHeader, hProps))));
    await waitFor(() => expect(screen.getAllByText(/Global Fleet/i).length).toBeGreaterThan(0));
    expect(screen.getAllByText(/Private/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Team:\s*alpha/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Read-Only/i).length).toBeGreaterThan(0);

    fireEvent.change(screen.getAllByRole('combobox')[0], { target: { value: 'global' } });
    await waitFor(() => expect(screen.getByRole('button', { name: /Rename Event/i })).toBeDisabled());

    currentMe = makeMe({ is_platform_admin: true });
    await qc.invalidateQueries({ queryKey: ['iam', 'me'] });
    rerender(wrap(createElement('div', null, createElement(ScopeSwitcher), createElement(WorkspaceHeader, hProps))));
    await waitFor(() => expect(screen.getAllByText(/Global \(All\)/i).length).toBeGreaterThan(0));
    expect(screen.getByRole('button', { name: /Rename Event/i })).not.toBeDisabled();
  });

  it('Given a user loses membership in their active team When iamMe refreshes Then active scope clamps away from the revoked team', async () => {
    let currentMe = makeMe({ team_memberships: [{ team_slug: 'alpha', role: 'member', source: 'manual' }, { team_slug: 'beta', role: 'member', source: 'manual' }] });
    mockAuthAndWs(vi.fn(), true); stubIamFetch(() => currentMe);
    localStorage.setItem('darwin:workspaceScope', 'team:beta');
    const { WorkspaceScopeProvider, useWorkspaceScope } = await import('../contexts/WorkspaceScopeContext');
    const qc = createQc();
    const wrapper = ({ children }: { children: ReactNode }) => createElement(QueryClientProvider, { client: qc }, createElement(WorkspaceScopeProvider, null, children));
    const { result } = renderHook(() => useWorkspaceScope(), { wrapper });

    await waitFor(() => expect(result.current.teamSlug).toBe('beta'));
    expect(result.current.scope).toBe('team');
    currentMe = makeMe({ team_memberships: [{ team_slug: 'alpha', role: 'member', source: 'manual' }] });
    await act(async () => { await qc.invalidateQueries({ queryKey: ['iam', 'me'] }); });
    await waitFor(() => expect(result.current.teamSlug).not.toBe('beta'));
    expect(result.current.scope).toBe('private');
  });

  it('Given active team scope When calling fetchApi and generateObservationsReport and switching scope Then outbound headers and WS set_scope stay synchronized', async () => {
    const wsSend = vi.fn();
    mockAuthAndWs(wsSend, true);
    const fetchSpy = stubIamFetch(() => makeMe(), (url) => (url.startsWith('/api/observations/manage/report') ? new Response('ok', { status: 200 }) : null));
    localStorage.setItem('darwin:workspaceScope', 'team:alpha');
    const { WorkspaceScopeProvider, useWorkspaceScope } = await import('../contexts/WorkspaceScopeContext');
    const clientMod = await import('../api/client');
    expect(typeof (clientMod as Record<string, unknown>).setScopeHeaderGetter).toBe('function');

    const qc = createQc();
    const wrapper = ({ children }: { children: ReactNode }) => createElement(QueryClientProvider, { client: qc }, createElement(WorkspaceScopeProvider, null, children));
    const { result } = renderHook(() => useWorkspaceScope(), { wrapper });
    await waitFor(() => expect(result.current.scopeKey).toBe('team:alpha'));
    await waitFor(() => expect(wsSend).toHaveBeenCalledWith({ type: 'set_scope', scope: 'team', team_id: 'alpha' }));

    await clientMod.fetchApi('/queue/active');
    await clientMod.generateObservationsReport(['obs-latency']);
    const calls = fetchSpy.mock.calls.filter(([u]) => String(u) === '/queue/active' || String(u) === '/api/observations/manage/report');
    expect(calls).toHaveLength(2);
    for (const [, init] of calls) {
      const hdrs = init?.headers as Record<string, string>;
      expect(hdrs['X-Darwin-Scope']).toBe('team'); expect(hdrs['X-Darwin-Team']).toBe('alpha');
    }
    act(() => result.current.setScopeSelection('private', null));
    await waitFor(() => expect(wsSend).toHaveBeenCalledWith({ type: 'set_scope', scope: 'private', team_id: null }));
  });

  it('Given a team_admin in AdminTeamsTab When updating, clearing, or switching team on AdminTeamChannelCard Then channel updates and drafts never leak', async () => {
    mockAuthAndWs(vi.fn(), true);
    let teamData = makeTeam({ slack_channel_id: null });
    const patchBodies: Array<Record<string, unknown>> = [];
    stubIamFetch(
      () => makeMe({ managed_team_slugs: ['alpha', 'beta'], team_memberships: [{ team_slug: 'alpha', role: 'team_admin', source: 'manual' }, { team_slug: 'beta', role: 'team_admin', source: 'manual' }] }),
      (url, init) => {
        if (url === '/api/iam/teams' && (!init?.method || init.method === 'GET')) return jsonResp([teamData]);
        if (url === '/api/iam/teams/alpha/members') return jsonResp([]);
        if (url === '/api/iam/teams/alpha' && init?.method === 'PATCH') {
          const parsed = JSON.parse(String(init.body || '{}')) as Record<string, unknown>;
          patchBodies.push(parsed); teamData = makeTeam({ slack_channel_id: (parsed.slack_channel_id as string | null) ?? null });
          return jsonResp(teamData);
        }
        return null;
      },
    );

    const { default: AdminTeamsTab } = await import('../components/admin/AdminTeamsTab');
    const { default: AdminTeamChannelCard } = await import('../components/admin/AdminTeamChannelCard');
    const qc = createQc();
    const { unmount } = render(createElement(QueryClientProvider, { client: qc }, createElement(AdminTeamsTab, { isPlatformAdmin: false, enabled: true })));
    fireEvent.click(await screen.findByRole('button', { name: /alpha/i }));
    await waitFor(() => expect(screen.getByText(/#darwin-infra/i)).toBeInTheDocument());

    fireEvent.change(screen.getByLabelText(/slack channel/i), { target: { value: 'C09876XYZ' } });
    fireEvent.click(screen.getByRole('button', { name: /save/i }));
    await waitFor(() => expect(patchBodies[0]).toEqual({ slack_channel_id: 'C09876XYZ' }));
    fireEvent.click(screen.getByRole('button', { name: /clear/i }));
    await waitFor(() => expect(patchBodies[1]).toEqual({ slack_channel_id: null }));
    unmount();

    const teamA = makeTeam({ slug: 'alpha', name: 'Alpha Team', slack_channel_id: null });
    const teamB = makeTeam({ slug: 'beta', name: 'Beta Team', slack_channel_id: 'C01BETA99' });
    const wrapCard = (team: IamTeam) => createElement(QueryClientProvider, { client: qc }, createElement(AdminTeamChannelCard, { team, isPlatformAdmin: false }));
    const { rerender } = render(wrapCard(teamA));
    fireEvent.change(screen.getByLabelText(/slack channel/i), { target: { value: 'C99LEAK' } });
    expect((screen.getByLabelText(/slack channel/i) as HTMLInputElement).value).toBe('C99LEAK');
    rerender(wrapCard(teamB));
    expect((screen.getByLabelText(/slack channel/i) as HTMLInputElement).value).toBe('C01BETA99');
  });

  it('Given Header, WorkspaceSessionsHub, useGraph, and useQueue When IAM is enabled vs absent Then ScopeSwitcher renders, queryScopeKey isolates cache, setQueriesData updates scoped keys, and provider-less fallback is safe', async () => {
    mockAuthAndWs(vi.fn(), true); stubIamFetch(() => makeMe());
    vi.doMock('../contexts/OpsStateContext', () => ({ useOpsControl: () => ({ selectedEventId: null, selectEvent: vi.fn() }) }));

    const { WorkspaceScopeProvider, useWorkspaceScope } = await import('../contexts/WorkspaceScopeContext');
    const { result: fallbackRes } = renderHook(() => useWorkspaceScope());
    expect(fallbackRes.current).toMatchObject({ iamEnabled: false, scope: 'private', teamSlug: null, scopeKey: 'private', queryScopeKey: undefined, isReadOnlyGlobal: false, availableTeams: [] });
    expect(typeof fallbackRes.current.setScopeSelection).toBe('function');

    const { default: Header } = await import('../components/Header');
    const { default: WorkspaceSessionsHub } = await import('../components/workspace/WorkspaceSessionsHub');
    const qc = createQc();
    const wrap = (node: ReactNode, client = qc) => createElement(QueryClientProvider, { client }, createElement(MemoryRouter, null, createElement(WorkspaceScopeProvider, null, node)));
    render(wrap(createElement('div', null, createElement(Header, { tabs: [{ id: 'ops', label: 'Ops' }], activeTab: 'ops', onSelectTab: vi.fn() }), createElement(WorkspaceSessionsHub, { isOpen: true, onNewTask: vi.fn() }))));
    await waitFor(() => expect(screen.getAllByText(/Team:\s*alpha/i).length).toBeGreaterThanOrEqual(2));

    const { useGraph } = await import('../hooks/useGraph');
    const { useQueueInvalidation } = await import('../hooks/useQueue');
    localStorage.setItem('darwin:workspaceScope', 'team:alpha');
    const qc2 = createQc();
    qc2.setQueryData(['activeEvents', 'team:alpha'], [makeEvent('evt-scoped-1')]);
    const { result: hookRes } = renderHook(() => ({ graph: useGraph(), inv: useQueueInvalidation() }), { wrapper: ({ children }: { children: ReactNode }) => wrap(children, qc2) });
    await waitFor(() => expect(qc2.getQueryCache().find({ queryKey: ['topology', 'graph', 'team:alpha'] })).toBeDefined());
    act(() => hookRes.current.inv.optimisticPatchEvent('evt-scoped-1', { status: 'deferred' }));
    expect(qc2.getQueryData<ActiveEvent[]>(['activeEvents', 'team:alpha'])?.[0].status).toBe('deferred');
    act(() => hookRes.current.inv.optimisticRemoveEvent('evt-scoped-1'));
    expect(qc2.getQueryData<ActiveEvent[]>(['activeEvents', 'team:alpha'])).toEqual([]);
  });
});
