// BlackBoard/ui/src/__tests__/OnboardingWizard.test.tsx
// @ai-rules:
// 1. [Constraint]: Typed React Testing Library + Vitest specs for T-15 (AuthGate, TrustedProxy pre-:94 hydration, OnboardingWizard, landing redirect) and T-17 (403 & WS onboarding_required).
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor, cleanup, act, renderHook } from '@testing-library/react';
import { createElement, type ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter, Link } from 'react-router-dom';
import type { ComponentType } from 'react';
import type { IamMeResponse } from '../api/types';

function jsonResp(data: unknown, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

function makeMe(overrides: Partial<IamMeResponse> = {}): IamMeResponse {
  return {
    user_id: 'u1',
    email: 'ada@redhat.com',
    display_name: 'Ada',
    full_name: 'Ada Lovelace',
    iam_enabled: true,
    resolution: 'l1',
    iam_degraded: false,
    break_glass_eligible: false,
    is_platform_admin: false,
    is_platform_admin_source: null,
    enforce_onboarding: true,
    contact_email: 'admin@redhat.com',
    onboarding_completed_at: null,
    ai_governance_ack_at: null,
    github_username: null,
    gitlab_username: null,
    default_view: 'workspace',
    default_scope: 'private',
    team_memberships: [],
    managed_team_slugs: [],
    ...overrides,
  };
}

describe('OnboardingWizard & AuthGate T-15', () => {
  beforeEach(() => {
    sessionStorage.clear();
    localStorage.clear();
    window.history.pushState({}, '', '/');
    vi.restoreAllMocks();
  });

  afterEach(async () => {
    cleanup();
    sessionStorage.clear();
    localStorage.clear();
    window.history.pushState({}, '', '/');
    vi.unstubAllGlobals();
    vi.doUnmock('../contexts/AuthContext');
    vi.doUnmock('../contexts/OpsStateContext');
    vi.doUnmock('../contexts/WebSocketContext');
    vi.doUnmock('../contexts/ActiveStreamsContext');
    vi.doUnmock('../components/Layout');
    vi.doUnmock('../components/workspace/WorkspaceLayout');
    vi.doUnmock('../components/cortex/CortexPage');
    vi.doUnmock('../hooks/useKargo');
    vi.doUnmock('../hooks/useQueue');
    vi.doUnmock('../api/client');
    vi.resetModules();
  });

  it('AuthContext hydrates iamEnabled, trustedProxyEnabled, and loginDisclaimer pre-:94 when Dex is off', async () => {
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      if (url === '/config') {
        return jsonResp({
          contactEmail: '',
          feedbackFormUrl: '',
          appVersion: '1.0',
          trustedProxyEnabled: true,
          loginDisclaimer: 'Corporate AI Governance Policy',
          auth: { enabled: false },
          iam: { enabled: true, enforceOnboarding: true },
        });
      }
      return jsonResp({});
    }));

    const { AuthProvider, useAuth } = await import('../contexts/AuthContext');
    const wrapper = ({ children }: { children: ReactNode }) => createElement(AuthProvider, null, children);
    const { result } = renderHook(() => useAuth(), { wrapper });

    await waitFor(() => expect(result.current.isLoading).toBe(false));
    expect(result.current.iamEnabled).toBe(true);
    expect(result.current.trustedProxyEnabled).toBe(true);
    expect(result.current.loginDisclaimer).toBe('Corporate AI Governance Policy');
  });

  it('OnboardingWizard pre-fills default_view from iamMe, omits global for non-admins, uses loginDisclaimer fallback, and submits exact wire keys', async () => {
    const mockUseAuth = vi.fn(() => ({
      user: { profile: { email: 'ada@redhat.com', name: 'Ada' } },
      isAuthenticated: true,
      isLoading: false,
      isRenewing: false,
      authConfig: { enabled: true },
      iamEnabled: true,
      trustedProxyEnabled: false,
      loginDisclaimer: '',
      postLoginRedirect: '/',
      login: vi.fn(),
      logout: vi.fn(),
      getAccessToken: () => 'tok-123',
      renewToken: vi.fn(),
    }));
    vi.doMock('../contexts/AuthContext', () => ({ useAuth: () => mockUseAuth() }));

    let submittedBody: Record<string, unknown> | null = null;
    vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
      if (url.startsWith('/api/iam/teams')) {
        return jsonResp([{ slug: 'cnv-qe', name: 'CNV QE', description: '', idp_groups: [] }]);
      }
      if (url === '/api/iam/onboarding' && init?.method === 'POST') {
        submittedBody = JSON.parse(String(init.body)) as Record<string, unknown>;
        return jsonResp({
          user: makeMe({ display_name: 'Ada Lovelace', onboarding_completed_at: '2026-12-06T00:00:00Z', ai_governance_ack_at: '2026-12-06T00:00:00Z' }),
          created_join_requests: [],
          created_assistance_request: null,
        });
      }
      return jsonResp({});
    }));

    const onboardingWizardMod = '../components/onboarding/' + 'OnboardingWizard';
    const mod = (await import(/* @vite-ignore */ onboardingWizardMod)) as {
      default: ComponentType<{ iamMe: IamMeResponse }>;
    };
    const OnboardingWizard = mod.default;
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const adminMe = makeMe({ is_platform_admin: true, default_view: 'ops' });

    const { rerender } = render(
      createElement(
        QueryClientProvider,
        { client: qc },
        createElement(OnboardingWizard, { iamMe: makeMe({ is_platform_admin: false, default_view: 'workspace' }) }),
      ),
    );

    await waitFor(() => expect(screen.getByDisplayValue('Ada')).toBeInTheDocument());
    const scopeSelect = screen.getByLabelText(/default scope/i) as HTMLSelectElement;
    expect(Array.from(scopeSelect.options).map((o) => o.value)).not.toContain('global');
    expect((screen.getByLabelText(/default view/i) as HTMLSelectElement).value).toBe('workspace');
    // Fallback AI governance disclaimer text is rendered when loginDisclaimer is empty
    expect(screen.getByText(/governance|ai/i)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/display name/i), { target: { value: 'Ada Lovelace' } });
    fireEvent.change(screen.getByLabelText(/github/i), { target: { value: '@Ada-GH' } });
    fireEvent.change(screen.getByLabelText(/gitlab/i), { target: { value: '@_ada.gl_1' } });
    fireEvent.click(screen.getByRole('checkbox', { name: /governance|acknowledge/i }));
    fireEvent.click(screen.getByRole('button', { name: /complete|continue|submit/i }));

    await waitFor(() => expect(submittedBody).not.toBeNull());
    expect(Object.keys(submittedBody!).sort()).toEqual([
      'ai_governance_ack',
      'assistance_message',
      'default_scope',
      'default_view',
      'display_name',
      'github_username',
      'gitlab_username',
      'join_team_slugs',
      'request_assistance',
    ]);

    // Platform admin keeps default_view='ops' and sees 'global' option
    rerender(
      createElement(
        QueryClientProvider,
        { client: qc },
        createElement(OnboardingWizard, { iamMe: adminMe }),
      ),
    );
    await waitFor(() => expect((screen.getByLabelText(/default view/i) as HTMLSelectElement).value).toBe('ops'));
    const adminScope = screen.getByLabelText(/default scope/i) as HTMLSelectElement;
    expect(Array.from(adminScope.options).map((o) => o.value)).toContain('global');
  });

  it('AuthGate holds loading before /me, gates / -> /workspace redirect on resolution & onboarding_completed_at || enforce_onboarding, and preserves deep-link /admin -> /', async () => {
    const authFetchCalls: Array<{ url: string; authHeader: string | null }> = [];
    window.history.pushState({}, '', '/admin');

    vi.doMock('../components/Layout', () => ({
      default: () => createElement('div', { 'data-testid': 'ops-layout' }, createElement(Link, { to: '/' }, 'Go Home')),
    }));
    vi.doMock('../components/workspace/WorkspaceLayout', () => ({
      default: () => createElement('div', { 'data-testid': 'ws-layout' }),
    }));
    vi.doMock('../components/cortex/CortexPage', () => ({
      default: () => createElement('div', { 'data-testid': 'cortex-page' }),
    }));
    vi.doMock('../contexts/WebSocketContext', () => ({
      WebSocketProvider: ({ children }: { children: ReactNode }) => createElement('div', { 'data-testid': 'ws-provider' }, children),
      useWSMessage: () => {},
      useWSReconnect: () => {},
      useWSConnection: () => ({ connected: true, reconnecting: false, connectionDegraded: false, send: vi.fn(), reconnect: vi.fn() }),
    }));
    vi.doMock('../contexts/OpsStateContext', () => ({
      OpsControlProvider: ({ children }: { children: ReactNode }) => createElement('div', null, children),
    }));
    vi.doMock('../contexts/ActiveStreamsContext', () => ({
      ActiveStreamsProvider: ({ children }: { children: ReactNode }) => createElement('div', null, children),
    }));

    const mockAuthState = {
      user: null as { access_token?: string; profile: { email: string; name: string } } | null,
      isAuthenticated: false,
      isLoading: true,
      isRenewing: false,
      authConfig: { enabled: true },
      iamEnabled: true,
      trustedProxyEnabled: false,
      loginDisclaimer: '',
      postLoginRedirect: '/',
      login: vi.fn(),
      logout: vi.fn(),
      getAccessToken: () => mockAuthState.user?.access_token ?? null,
      renewToken: vi.fn(),
    };
    vi.doMock('../contexts/AuthContext', () => ({
      AuthProvider: ({ children }: { children: ReactNode }) => createElement('div', null, children),
      useAuth: () => mockAuthState,
    }));

    vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
      const headers = (init?.headers ?? {}) as Record<string, string>;
      if (url.startsWith('/api/iam/me')) {
        authFetchCalls.push({ url, authHeader: headers['Authorization'] ?? null });
        return jsonResp(makeMe({ enforce_onboarding: false, onboarding_completed_at: '2026-12-06T00:00:00Z', resolution: 'l1' }));
      }
      return jsonResp({});
    }));

    const { default: App } = await import('../App');

    const { rerender } = render(createElement(App));
    // While AuthContext isLoading=true, 0 /api/iam/me calls fired and WS provider is not mounted
    expect(authFetchCalls).toHaveLength(0);
    expect(screen.queryByTestId('ws-provider')).not.toBeInTheDocument();

    // Finish Dex load with token
    mockAuthState.isLoading = false;
    mockAuthState.isAuthenticated = true;
    mockAuthState.user = { access_token: 'dex-tok-1', profile: { email: 'ada@redhat.com', name: 'Ada' } };
    rerender(createElement(App));

    await waitFor(() => expect(authFetchCalls.length).toBeGreaterThanOrEqual(1));
    await waitFor(() => expect(screen.getByTestId('ops-layout')).toBeInTheDocument());
    expect(authFetchCalls.every((c) => c.authHeader === 'Bearer dex-tok-1')).toBe(true);

    // Deep-link /admin -> navigating to '/' in-app must NOT redirect to /workspace
    fireEvent.click(screen.getByRole('link', { name: 'Go Home' }));
    expect(screen.getByTestId('ops-layout')).toBeInTheDocument();
    expect(window.location.pathname).toBe('/');

    // Fresh mount at '/' with onboarded workspace preference + resolution='l1' redirects to '/workspace'
    cleanup();
    vi.resetModules();
    window.history.pushState({}, '', '/');
    const { default: AppRootRedirect } = await import('../App');
    render(createElement(AppRootRedirect));
    await waitFor(() => expect(screen.getByTestId('ws-layout')).toBeInTheDocument());
    void createElement(MemoryRouter);
  }, 15_000);

  it('M-5/S-2 non-redirect at /, TrustedProxy null-email Retry -> /workspace, and AuthGate notifyOnboardingRequired unmounts ws-provider', async () => {
    const stubAppShell = () => {
      vi.doMock('../components/Layout', () => ({ default: () => createElement('div', { 'data-testid': 'ops-layout' }) }));
      vi.doMock('../components/workspace/WorkspaceLayout', () => ({ default: () => createElement('div', { 'data-testid': 'ws-layout' }) }));
      vi.doMock('../components/cortex/CortexPage', () => ({ default: () => createElement('div', { 'data-testid': 'cortex-page' }) }));
      vi.doMock('../contexts/WebSocketContext', () => ({
        WebSocketProvider: ({ children }: { children: ReactNode }) => createElement('div', { 'data-testid': 'ws-provider' }, children),
        useWSMessage: () => {},
        useWSReconnect: () => {},
        useWSConnection: () => ({ connected: true, reconnecting: false, connectionDegraded: false, send: vi.fn(), reconnect: vi.fn() }),
      }));
      vi.doMock('../contexts/OpsStateContext', () => ({ OpsControlProvider: ({ children }: { children: ReactNode }) => createElement('div', null, children) }));
      vi.doMock('../contexts/ActiveStreamsContext', () => ({ ActiveStreamsProvider: ({ children }: { children: ReactNode }) => createElement('div', null, children) }));
    };

    // 1. M-5 & S-2: non-redirect at '/' for un-onboarded enforce=false, iam_degraded=true, and resolution='stateless'
    const authBase = {
      user: { access_token: 'tok', profile: { email: 'ada@redhat.com', name: 'Ada' } },
      isAuthenticated: true, isLoading: false, isRenewing: false,
      authConfig: { enabled: true }, iamEnabled: true, trustedProxyEnabled: false,
      loginDisclaimer: '', postLoginRedirect: '/', login: vi.fn(), logout: vi.fn(), getAccessToken: () => 'tok', renewToken: vi.fn(),
    };
    for (const ov of [
      { enforce_onboarding: false, onboarding_completed_at: null, resolution: 'l1' as const },
      { iam_degraded: true, resolution: 'degraded' as const, onboarding_completed_at: '2026-12-06T00:00:00Z', ai_governance_ack_at: '2026-12-06T00:00:00Z' },
      { resolution: 'stateless' as const, onboarding_completed_at: '2026-12-06T00:00:00Z', ai_governance_ack_at: '2026-12-06T00:00:00Z' },
    ]) {
      cleanup();
      vi.resetModules();
      window.history.pushState({}, '', '/');
      stubAppShell();
      vi.doMock('../contexts/AuthContext', () => ({ AuthProvider: ({ children }: { children: ReactNode }) => createElement('div', null, children), useAuth: () => authBase }));
      vi.stubGlobal('fetch', vi.fn(async (u: string) => (u.startsWith('/api/iam/me') ? jsonResp(makeMe({ default_view: 'workspace', ...ov })) : jsonResp({}))));
      const { default: AppNoRedir } = await import('../App');
      render(createElement(AppNoRedir));
      await waitFor(() => expect(screen.getByTestId('ops-layout')).toBeInTheDocument());
      expect(window.location.pathname).toBe('/');
    }

    // 2. TrustedProxy email: null Retry -> /workspace redirect
    cleanup();
    vi.resetModules();
    window.history.pushState({}, '', '/');
    stubAppShell();
    vi.doMock('../contexts/AuthContext', () => ({
      AuthProvider: ({ children }: { children: ReactNode }) => createElement('div', null, children),
      useAuth: () => ({ ...authBase, user: null, isAuthenticated: false, authConfig: { enabled: false }, trustedProxyEnabled: true, getAccessToken: () => null }),
    }));
    let tpRetry = false;
    vi.stubGlobal('fetch', vi.fn(async (u: string) => {
      if (u.startsWith('/api/iam/me')) {
        return jsonResp(tpRetry ? makeMe({ default_view: 'workspace', onboarding_completed_at: '2026-12-06T00:00:00Z', ai_governance_ack_at: '2026-12-06T00:00:00Z' }) : makeMe({ email: null }));
      }
      return jsonResp({});
    }));
    const { default: AppTp } = await import('../App');
    render(createElement(AppTp));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument());
    tpRetry = true;
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    await waitFor(() => expect(screen.getByTestId('ws-layout')).toBeInTheDocument());
    expect(window.location.pathname).toBe('/workspace');

    // 3. AuthGate notifyOnboardingRequired() -> mounts OnboardingWizard & unmounts ws-provider
    cleanup();
    vi.resetModules();
    window.history.pushState({}, '', '/workspace');
    stubAppShell();
    vi.doMock('../contexts/AuthContext', () => ({ AuthProvider: ({ children }: { children: ReactNode }) => createElement('div', null, children), useAuth: () => authBase }));
    let expired = false;
    vi.stubGlobal('fetch', vi.fn(async (u: string) => {
      if (u.startsWith('/api/iam/teams')) return jsonResp([]);
      if (u.startsWith('/api/iam/me')) {
        return jsonResp(makeMe({ enforce_onboarding: true, onboarding_completed_at: expired ? null : '2026-12-06T00:00:00Z', ai_governance_ack_at: '2026-12-06T00:00:00Z' }));
      }
      return jsonResp({});
    }));
    const clientMod = await import('../api/client');
    const { default: AppNotify } = await import('../App');
    render(createElement(AppNotify));
    await waitFor(() => expect(screen.getByTestId('ws-provider')).toBeInTheDocument());
    expired = true;
    act(() => { clientMod.notifyOnboardingRequired(); });
    await waitFor(() => expect(screen.getByRole('button', { name: /complete|continue|submit/i })).toBeInTheDocument());
    expect(screen.queryByTestId('ws-provider')).not.toBeInTheDocument();
  }, 15_000);
});

describe('403 & WS onboarding_required Handling T-17', () => {
  beforeEach(() => {
    sessionStorage.clear();
    localStorage.clear();
    window.history.pushState({}, '', '/');
    vi.restoreAllMocks();
  });

  afterEach(async () => {
    cleanup();
    sessionStorage.clear();
    localStorage.clear();
    window.history.pushState({}, '', '/');
    vi.unstubAllGlobals();
    vi.doUnmock('../contexts/AuthContext');
    vi.doUnmock('../contexts/OpsStateContext');
    vi.doUnmock('../contexts/WebSocketContext');
    vi.doUnmock('../contexts/ActiveStreamsContext');
    vi.doUnmock('../components/Layout');
    vi.doUnmock('../components/workspace/WorkspaceLayout');
    vi.doUnmock('../components/cortex/CortexPage');
    vi.doUnmock('../hooks/useKargo');
    vi.doUnmock('../hooks/useQueue');
    vi.doUnmock('../api/client');
    vi.resetModules();
    (await import('../api/client')).setOnOnboardingRequired(null);
  });

  it('fetchApi, dispatchOpsError, and generateObservationsReport invoke notifyOnboardingRequired on 403 onboarding_required', async () => {
    const clientMod = await import('../api/client');
    const onRequired = vi.fn();
    clientMod.setOnOnboardingRequired(onRequired);

    const opsErrSpy = vi.fn();
    window.addEventListener('darwin:opsError', opsErrSpy);
    try {
      // 1. fetchApi 403 onboarding_required
      vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(jsonResp({ detail: 'onboarding_required' }, 403)));
      await expect(clientMod.fetchApi('/chat/', { method: 'POST', body: '{}' })).rejects.toThrow();
      expect(onRequired).toHaveBeenCalledTimes(1);

      // 2. dispatchOpsError 403 onboarding_required -> invokes notifyOnboardingRequired without darwin:opsError
      const err403 = new clientMod.ApiError(403, 'Forbidden', '/queue/e1/approve', 'onboarding_required');
      clientMod.dispatchOpsError(err403, 'e1');
      expect(onRequired).toHaveBeenCalledTimes(2);
      expect(opsErrSpy).not.toHaveBeenCalled();

      // 3. generateObservationsReport 403 onboarding_required (G-7)
      vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(jsonResp({ detail: 'onboarding_required' }, 403)));
      await expect(clientMod.generateObservationsReport(['obs-1'])).rejects.toThrow();
      expect(onRequired).toHaveBeenCalledTimes(3);
    } finally {
      window.removeEventListener('darwin:opsError', opsErrSpy);
      clientMod.setOnOnboardingRequired(null);
    }
  });

  it('OpsStateContext handles WS kind === onboarding_required via notifyOnboardingRequired without setting approvalError', async () => {
    type WSHandler = (msg: Record<string, unknown>) => void;
    let wsHandler: WSHandler | null = null;
    const notifySpy = vi.fn();

    vi.doMock('../contexts/WebSocketContext', () => ({
      useWSMessage: (h: WSHandler) => { wsHandler = h; },
      useWSReconnect: () => {},
      useWSConnection: () => ({ connected: true, reconnecting: false, send: vi.fn() }),
    }));
    vi.doMock('../hooks/useKargo', () => ({
      useKargoStages: () => ({ data: [] }),
      useKargoStagesInvalidation: () => ({ setKargoStages: vi.fn(), invalidateKargoStages: vi.fn() }),
    }));
    vi.doMock('../hooks/useQueue', async (orig) => {
      const real = await orig<typeof import('../hooks/useQueue')>();
      return { ...real, useActiveEvents: () => ({ data: [] }) };
    });
    vi.doMock('../api/client', () => ({
      getAgents: vi.fn().mockResolvedValue([]),
      getActiveEvents: vi.fn().mockResolvedValue([]),
      getWSAuthFailureCallback: () => () => {},
      notifyOnboardingRequired: notifySpy,
    }));

    const { OpsControlProvider, useOpsControl } = await import('../contexts/OpsStateContext');
    const qc = new QueryClient();
    const wrapper = ({ children }: { children: ReactNode }) =>
      createElement(QueryClientProvider, { client: qc }, createElement(OpsControlProvider, null, children));
    const { result } = renderHook(() => useOpsControl(), { wrapper });

    act(() => {
      wsHandler?.({ type: 'error', kind: 'onboarding_required', event_id: 'e1', message: 'Onboarding required' });
    });

    expect(notifySpy).toHaveBeenCalledTimes(1);
    expect(result.current.approvalError).toBeNull();
  });
});
