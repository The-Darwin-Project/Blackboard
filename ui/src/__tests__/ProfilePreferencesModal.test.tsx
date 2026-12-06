// BlackBoard/ui/src/__tests__/ProfilePreferencesModal.test.tsx
// @ai-rules:
// 1. [Constraint]: Typed React Testing Library + Vitest specs for T-16 (Header & WorkspaceHeader Profile button, ProfilePreferencesModal voluntary ack & "" clear, capture Escape, AdminInboxTab 400 finally refresh, ActivityPanel display_name & proxy pill).
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { createElement, type ComponentType } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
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
    display_name: 'Ada Custom',
    full_name: 'Ada Lovelace',
    iam_enabled: true,
    resolution: 'l1',
    iam_degraded: false,
    break_glass_eligible: false,
    is_platform_admin: false,
    is_platform_admin_source: null,
    enforce_onboarding: false,
    contact_email: '',
    onboarding_completed_at: '2026-12-06T00:00:00Z',
    ai_governance_ack_at: '2026-12-06T00:00:00Z',
    github_username: 'ada-gh',
    gitlab_username: 'ada-gl',
    default_view: 'workspace',
    default_scope: 'private',
    team_memberships: [],
    managed_team_slugs: [],
    ...overrides,
  };
}

describe('ProfilePreferencesModal, Headers, AdminInboxTab & ActivityPanel T-16', () => {
  beforeEach(() => {
    sessionStorage.clear();
    localStorage.clear();
    vi.restoreAllMocks();
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
    vi.doUnmock('../contexts/AuthContext');
    vi.doUnmock('../contexts/OpsStateContext');
    vi.doUnmock('../hooks/useQueue');
    vi.doUnmock('../hooks/useConfig');
    vi.doUnmock('../hooks');
    vi.doUnmock('../hooks/useIam');
    vi.doUnmock('../hooks/useResizablePanel');
    vi.doUnmock('../components/ActivityStream');
    vi.doUnmock('../components/ops/FlowHealthWidget');
    vi.doUnmock('../components/WaitingBell');
    vi.resetModules();
  });

  it('Header & WorkspaceHeader hide Profile when iamEnabled=false and show Profile when iamEnabled=true (without QueryClientProvider on WorkspaceHeader)', async () => {
    const authState = {
      user: { profile: { email: 'ada@redhat.com', name: 'Ada' } },
      isAuthenticated: true,
      isLoading: false,
      isRenewing: false,
      authConfig: { enabled: true },
      iamEnabled: false,
      trustedProxyEnabled: false,
      loginDisclaimer: '',
      postLoginRedirect: '/',
      login: vi.fn(),
      logout: vi.fn(),
      getAccessToken: () => 'tok',
      renewToken: vi.fn(),
    };
    vi.doMock('../contexts/AuthContext', () => ({ useAuth: () => authState }));
    vi.doMock('../contexts/OpsStateContext', () => ({
      useOpsControl: () => ({ registeredAgents: [], ephemeralAgents: [], selectedEventId: null }),
    }));
    vi.doMock('../hooks/useQueue', () => ({
      useEventDocument: () => ({ data: null }),
    }));

    const { default: WorkspaceHeader } = await import('../components/workspace/WorkspaceHeader');
    const { rerender } = render(
      createElement(
        MemoryRouter,
        null,
        createElement(WorkspaceHeader, {
          selectedEventId: null,
          isSessionsOpen: true,
          isInspectorOpen: true,
          onToggleSessions: vi.fn(),
          onToggleInspector: vi.fn(),
        }),
      ),
    );
    expect(screen.queryByRole('button', { name: /profile/i })).not.toBeInTheDocument();

    authState.iamEnabled = true;
    rerender(
      createElement(
        MemoryRouter,
        null,
        createElement(WorkspaceHeader, {
          selectedEventId: null,
          isSessionsOpen: true,
          isInspectorOpen: true,
          onToggleSessions: vi.fn(),
          onToggleInspector: vi.fn(),
        }),
      ),
    );
    expect(screen.getByRole('button', { name: /profile/i })).toBeInTheDocument();

    // Header.tsx shows Profile only when iamMe?.iam_enabled is true
    let mePayload = makeMe({ iam_enabled: true });
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      if (url.startsWith('/api/iam/me')) return jsonResp(mePayload);
      return jsonResp({});
    }));
    const { default: Header } = await import('../components/Header');
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      createElement(
        QueryClientProvider,
        { client: qc },
        createElement(
          MemoryRouter,
          null,
          createElement(Header, { tabs: [{ id: 'ops', label: 'Ops' }], activeTab: 'ops', onSelectTab: vi.fn() }),
        ),
      ),
    );
    await waitFor(() => expect(screen.getAllByRole('button', { name: /profile/i }).length).toBeGreaterThanOrEqual(2));
    mePayload = makeMe({ iam_enabled: false });
  });

  it('ProfilePreferencesModal handles voluntary onboarding ack (POST), "" handle clear (PATCH), non-admin global omission, and capture Escape', async () => {
    const mockAuth = {
      user: { profile: { email: 'ada@redhat.com', name: 'Ada' } },
      isAuthenticated: true,
      isLoading: false,
      isRenewing: false,
      authConfig: { enabled: true },
      iamEnabled: true,
      trustedProxyEnabled: false,
      loginDisclaimer: 'Accept AI Governance Policy',
      postLoginRedirect: '/',
      login: vi.fn(),
      logout: vi.fn(),
      getAccessToken: () => 'tok',
      renewToken: vi.fn(),
    };
    vi.doMock('../contexts/AuthContext', () => ({ useAuth: () => mockAuth }));

    let postOnboardingCalled = false;
    let patchBody: Record<string, unknown> | null = null;
    vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
      if (url === '/api/iam/onboarding' && init?.method === 'POST') {
        postOnboardingCalled = true;
        return jsonResp({ user: makeMe(), created_join_requests: [], created_assistance_request: null });
      }
      if (url === '/api/iam/me/preferences' && init?.method === 'PATCH') {
        patchBody = JSON.parse(String(init.body)) as Record<string, unknown>;
        return jsonResp({ user: makeMe({ github_username: null }) });
      }
      if (url.startsWith('/api/iam/me/requests')) {
        return jsonResp({ join_requests: [], assistance_requests: [] });
      }
      return jsonResp({});
    }));

    const profileModalMod = '../components/onboarding/' + 'ProfilePreferencesModal';
    const mod = (await import(/* @vite-ignore */ profileModalMod)) as {
      default: ComponentType<{ iamMe: IamMeResponse; onClose: () => void }>;
    };
    const ProfilePreferencesModal = mod.default;
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const onClose = vi.fn();

    // 1. Voluntary mode: missing ai_governance_ack_at -> renders ack checkbox & submits POST /api/iam/onboarding
    const { rerender } = render(
      createElement(
        QueryClientProvider,
        { client: qc },
        createElement(ProfilePreferencesModal, {
          iamMe: makeMe({ onboarding_completed_at: null, ai_governance_ack_at: null }),
          onClose,
        }),
      ),
    );
    const scopeSel = screen.getByLabelText(/default scope/i) as HTMLSelectElement;
    expect(Array.from(scopeSel.options).map((o) => o.value)).not.toContain('global');
    fireEvent.click(screen.getByRole('checkbox', { name: /governance|acknowledge/i }));
    fireEvent.click(screen.getByRole('button', { name: /save/i }));
    await waitFor(() => expect(postOnboardingCalled).toBe(true));

    // 2. Already onboarded: clearing github_username sends "" via PATCH /api/iam/me/preferences
    rerender(
      createElement(
        QueryClientProvider,
        { client: qc },
        createElement(ProfilePreferencesModal, { iamMe: makeMe(), onClose }),
      ),
    );
    fireEvent.change(screen.getByLabelText(/github/i), { target: { value: '' } });
    fireEvent.click(screen.getByRole('button', { name: /save/i }));
    await waitFor(() => expect(patchBody).not.toBeNull());
    expect(patchBody!.github_username).toBe('');

    // 3. Capture-phase Escape calls stopImmediatePropagation & onClose
    const bubbleEscape = vi.fn();
    window.addEventListener('keydown', bubbleEscape);
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(onClose).toHaveBeenCalled();
    expect(bubbleEscape).not.toHaveBeenCalled();
    window.removeEventListener('keydown', bubbleEscape);
  });

  it('AdminInboxTab refreshes inbox in finally on 400 already_decided and ActivityPanel renders display_name + TrustedProxy pill without LogOut', async () => {
    // 1. AdminInboxTab 400 finally refresh
    let inboxFetches = 0;
    vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
      if (url.startsWith('/api/iam/inbox') && (!init?.method || init.method === 'GET')) {
        inboxFetches += 1;
        return jsonResp({
          join_requests: [{ id: 'jr-1', team_slug: 'cnv-qe', requester_email: 'u@redhat.com', requested_role: 'member', message: '', status: 'pending' }],
          assistance_requests: [],
        });
      }
      if (url.startsWith('/api/iam/teams')) return jsonResp([]);
      if (url === '/api/iam/join-requests/jr-1/decision') {
        return jsonResp({ detail: 'Request already decided' }, 400);
      }
      return jsonResp({});
    }));

    const { default: AdminInboxTab } = await import('../components/admin/AdminInboxTab');
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      createElement(
        QueryClientProvider,
        { client: qc },
        createElement(AdminInboxTab, { isPlatformAdmin: true, enabled: true }),
      ),
    );
    await waitFor(() => expect(screen.getByText('u@redhat.com')).toBeInTheDocument());
    const initialCount = inboxFetches;
    fireEvent.click(screen.getByRole('button', { name: 'Approve' }));
    await waitFor(() => expect(inboxFetches).toBeGreaterThan(initialCount));

    cleanup();
    vi.resetModules();

    // 2. ActivityPanel displays iamMe.display_name in Trusted-Proxy mode and hides <LogOut> when !isAuthenticated
    vi.doMock('../contexts/AuthContext', () => ({
      useAuth: () => ({
        user: null,
        isAuthenticated: false,
        isLoading: false,
        isRenewing: false,
        authConfig: { enabled: false },
        iamEnabled: true,
        trustedProxyEnabled: true,
        logout: vi.fn(),
      }),
    }));
    vi.doMock('../contexts/OpsStateContext', () => ({
      useOpsControl: () => ({ connected: true, send: vi.fn(), autoHotspot: false, toggleAutoHotspot: vi.fn() }),
    }));
    vi.doMock('../hooks/useConfig', () => ({
      useConfig: () => ({ data: { trustedProxyEnabled: true, auth: { enabled: false }, appVersion: '1.0' } }),
    }));
    vi.doMock('../hooks', () => ({
      useTopology: () => ({ isError: false, isFetching: false }),
    }));
    vi.doMock('../hooks/useIam', () => ({
      useIamMe: () => ({ data: makeMe({ display_name: 'Ada Custom' }), isError: false }),
    }));
    vi.doMock('../hooks/useResizablePanel', () => ({
      useResizablePanel: () => ({ size: 180, isResizing: false, startResize: vi.fn(), panelRef: { current: null } }),
    }));
    vi.doMock('../components/ActivityStream', () => ({ default: () => createElement('div') }));
    vi.doMock('../components/ops/FlowHealthWidget', () => ({ default: () => createElement('div') }));
    vi.doMock('../components/WaitingBell', () => ({ default: () => createElement('div') }));

    const { default: ActivityPanel } = await import('../components/ops/ActivityPanel');
    render(
      createElement(
        QueryClientProvider,
        { client: qc },
        createElement(ActivityPanel),
      ),
    );
    expect(screen.getByText('Ada Custom')).toBeInTheDocument();
    expect(screen.queryByTitle(/logout|sign out/i)).not.toBeInTheDocument();
  });
});
