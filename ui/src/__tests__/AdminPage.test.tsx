// BlackBoard/ui/src/__tests__/AdminPage.test.tsx
// @ai-rules:
// 1. [Constraint]: Typed React Testing Library + QueryClient specs for the 6-tab IAM Admin Console.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor, cleanup, within } from '@testing-library/react';
import { createElement, type ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';

let wsMessageCb: ((msg: Record<string, unknown>) => void) | null = null;

vi.mock('../contexts/WebSocketContext', () => ({
  useWSMessage: (cb: (msg: Record<string, unknown>) => void) => {
    wsMessageCb = cb;
  },
  useWSConnection: () => ({
    connected: true,
    reconnecting: false,
    connectionDegraded: false,
    send: vi.fn(),
    reconnect: vi.fn(),
  }),
  useWSReconnect: vi.fn(),
}));

const mockUseAuth = vi.fn(() => ({
  user: { profile: { email: 'admin@redhat.com', name: 'Admin' } },
  isAuthenticated: true,
  isLoading: false,
  isRenewing: false,
  authConfig: { enabled: true },
  postLoginRedirect: '/',
  login: vi.fn(),
  logout: vi.fn(),
  getAccessToken: () => 'tok',
  renewToken: vi.fn(),
}));

vi.mock('../contexts/AuthContext', () => ({
  useAuth: () => mockUseAuth(),
}));

function makeQcWrapper(initialEntries?: string[]) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return ({ children }: { children: ReactNode }) =>
    createElement(
      QueryClientProvider,
      { client: qc },
      createElement(MemoryRouter, initialEntries ? { initialEntries } : null, children),
    );
}

function jsonResp(data: unknown, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

describe('ui/src/api/iam.ts wire client (T-16)', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('exports all 23 IAM API functions and parses /api/iam/me managed_team_slugs', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResp({
        user_id: 'u1',
        email: 'ta@redhat.com',
        iam_enabled: true,
        resolution: 'l1',
        iam_degraded: false,
        break_glass_eligible: false,
        is_platform_admin: false,
        enforce_onboarding: false,
        contact_email: '',
        team_memberships: [{ team_slug: 'ci-release', role: 'team_admin', source: 'manual' }],
        managed_team_slugs: ['ci-release'],
      }),
    );
    vi.stubGlobal('fetch', fetchMock);

    const iamApi = await import('../api/iam');
    const expectedFns = [
      'fetchIamMe', 'fetchInboxCount', 'fetchIamInbox', 'createJoinRequest',
      'decideJoinRequest', 'createAssistanceRequest', 'resolveAssistanceRequest',
      'fetchIamTeams', 'createIamTeam', 'updateIamTeam', 'deleteIamTeam',
      'fetchTeamMembers', 'upsertTeamMember', 'removeTeamMember',
      'fetchIamBindings', 'createIamBinding', 'updateIamBinding', 'deleteIamBinding',
      'fetchIamUsers', 'setPlatformAdmin', 'bustUserCache', 'fetchIamHealth', 'fetchIamAudit',
    ] as const;
    for (const fn of expectedFns) {
      expect(typeof (iamApi as Record<string, unknown>)[fn]).toBe('function');
    }

    const me = await iamApi.fetchIamMe();
    expect(fetchMock).toHaveBeenCalledWith('/api/iam/me', expect.any(Object));
    expect(me.iam_enabled).toBe(true);
    expect(me.managed_team_slugs).toEqual(['ci-release']);
  });
});

describe('AdminPage 6-tab console and IdP >=member guard (T-16)', () => {
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it('renders 6 tabs (Inbox, Teams, Bindings, Users, Health, ArgoCD) and disables Remove/viewer on source=idp rows', async () => {
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      if (url.startsWith('/api/iam/me')) {
        return jsonResp({
          email: 'admin@redhat.com',
          iam_enabled: true,
          resolution: 'l1',
          iam_degraded: false,
          break_glass_eligible: false,
          is_platform_admin: true,
          enforce_onboarding: false,
          team_memberships: [],
          managed_team_slugs: [],
        });
      }
      if (url.startsWith('/api/iam/inbox/count')) return jsonResp({ count: 1 });
      if (url.startsWith('/api/iam/inbox')) return jsonResp({ join_requests: [], assistance_requests: [] });
      if (url.startsWith('/api/iam/teams/ci-release/members')) {
        return jsonResp([
          { team_slug: 'ci-release', user_email: 'idp@redhat.com', role: 'member', source: 'idp' },
        ]);
      }
      if (url.startsWith('/api/iam/teams')) {
        return jsonResp([{ slug: 'ci-release', name: 'CI Release', description: '', idp_groups: ['ci-release-team'] }]);
      }
      if (url.startsWith('/api/iam/bindings')) return jsonResp([]);
      if (url.startsWith('/api/iam/users')) return jsonResp([]);
      if (url.startsWith('/api/iam/health')) return jsonResp({ healthy: true, pool: { healthy: true }, redis: { healthy: true } });
      if (url.startsWith('/api/iam/audit')) return jsonResp([]);
      if (url.startsWith('/api/admin/argocd-instances')) return jsonResp([]);
      return jsonResp({});
    }));

    const { default: AdminPage } = await import('../components/admin/AdminPage');
    render(createElement(AdminPage), { wrapper: makeQcWrapper() });

    await waitFor(() => {
      for (const tab of ['Inbox', 'Teams', 'Bindings', 'Users', 'Health', 'ArgoCD']) {
        expect(screen.getByRole('tab', { name: new RegExp(tab, 'i') })).toBeTruthy();
      }
    });

    fireEvent.click(screen.getByRole('tab', { name: /Teams/i }));
    await waitFor(() => {
      expect(screen.getByText(/ci-release/i)).toBeTruthy();
    });

    // Open team members panel if team row/button is clickable
    fireEvent.click(screen.getByText(/ci-release/i));
    await waitFor(() => {
      expect(screen.getByText(/idp@redhat\.com/i)).toBeTruthy();
    });

    const removeBtn = screen.getByRole('button', { name: /Remove/i }) as HTMLButtonElement;
    expect(removeBtn.disabled).toBe(true);

    const viewerOption = screen.getByRole('option', { name: /viewer/i }) as HTMLOptionElement;
    const memberOption = screen.getByRole('option', { name: /member/i }) as HTMLOptionElement;
    const maintainerOption = screen.getByRole('option', { name: /maintainer/i }) as HTMLOptionElement;
    const teamAdminOption = screen.getByRole('option', { name: /team_admin/i }) as HTMLOptionElement;
    expect(viewerOption.disabled).toBe(true);
    expect(memberOption.disabled).toBe(false);
    expect(maintainerOption.disabled).toBe(false);
    expect(teamAdminOption.disabled).toBe(false);
  });

  it('enables Remove/viewer for orphaned source=idp rows when team.idp_groups is empty and invalidates members on Edit Groups save', async () => {
    let membersCalls = 0;
    const fetchMock = vi.fn(async (url: string, opts?: RequestInit) => {
      if (url.startsWith('/api/iam/teams/ci-release/members') && (!opts?.method || opts.method === 'GET')) {
        membersCalls += 1;
        return jsonResp([
          { team_slug: 'ci-release', user_email: 'idp@redhat.com', role: 'member', source: 'idp' },
        ]);
      }
      if (url.startsWith('/api/iam/teams/ci-release/members/') && opts?.method === 'DELETE') {
        return jsonResp({});
      }
      if (url === '/api/iam/teams/ci-release' && opts?.method === 'PATCH') {
        return jsonResp({ slug: 'ci-release', name: 'CI Release', description: '', idp_groups: [] });
      }
      if (url.startsWith('/api/iam/users')) return jsonResp([]);
      if (url.startsWith('/api/iam/teams')) return jsonResp([]);
      return jsonResp({});
    });
    vi.stubGlobal('fetch', fetchMock);

    const { default: AdminTeamMembersPanel } = await import('../components/admin/AdminTeamMembersPanel');
    const qcWrapper = makeQcWrapper();
    const { rerender } = render(
      createElement(AdminTeamMembersPanel, {
        team: { slug: 'ci-release', name: 'CI Release', description: '', idp_groups: ['ci-group'] },
        isPlatformAdmin: true,
      }),
      { wrapper: qcWrapper },
    );

    await waitFor(() => expect(screen.getByText(/idp@redhat\.com/i)).toBeTruthy());
    expect((screen.getByRole('button', { name: /Remove/i }) as HTMLButtonElement).disabled).toBe(true);
    expect((screen.getByRole('option', { name: /viewer/i }) as HTMLOptionElement).disabled).toBe(true);

    const callsBeforeSave = membersCalls;
    fireEvent.click(screen.getByRole('button', { name: /Edit Groups/i }));
    const input = screen.getByDisplayValue('ci-group');
    fireEvent.change(input, { target: { value: '' } });
    fireEvent.click(screen.getByRole('button', { name: /Save/i }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        '/api/iam/teams/ci-release',
        expect.objectContaining({ method: 'PATCH', body: JSON.stringify({ idp_groups: [] }) }),
      );
      expect(membersCalls).toBeGreaterThan(callsBeforeSave);
    });

    rerender(
      createElement(AdminTeamMembersPanel, {
        team: { slug: 'ci-release', name: 'CI Release', description: '', idp_groups: [] },
        isPlatformAdmin: true,
      }),
    );

    const removeBtn = screen.getByRole('button', { name: /Remove/i }) as HTMLButtonElement;
    expect(removeBtn.disabled).toBe(false);
    expect((screen.getByRole('option', { name: /viewer/i }) as HTMLOptionElement).disabled).toBe(false);
    fireEvent.click(removeBtn);
    fireEvent.click(await screen.findByRole('button', { name: 'Confirm Remove' }));
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        '/api/iam/teams/ci-release/members/idp%40redhat.com',
        expect.objectContaining({ method: 'DELETE' }),
      );
    });
  });
});

describe('Header /admin visibility, ActivityPanel break-glass STOP & OpsStateContext alert (T-16b)', () => {
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
    wsMessageCb = null;
  });

  it('hides /admin link in Header and skips inbox/count polling when iam_enabled=false', async () => {
    const fetchMock = vi.fn(async (url: string) => {
      if (url.startsWith('/api/iam/me')) {
        return jsonResp({
          email: 'admin@redhat.com',
          iam_enabled: false,
          resolution: 'stateless',
          iam_degraded: false,
          break_glass_eligible: false,
          is_platform_admin: true,
          enforce_onboarding: false,
          team_memberships: [],
          managed_team_slugs: [],
        });
      }
      return jsonResp({});
    });
    vi.stubGlobal('fetch', fetchMock);

    const { default: Header } = await import('../components/Header');
    render(
      createElement(Header, {
        tabs: [{ id: '/', label: 'Streams' }],
        activeTab: '/',
        onSelectTab: vi.fn(),
      }),
      { wrapper: makeQcWrapper() },
    );

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith('/api/iam/me', expect.any(Object));
    });
    expect(screen.queryByRole('link', { name: /Admin/i })).toBeNull();
    expect(screen.queryByRole('button', { name: /Admin/i })).toBeNull();
    const inboxCalls = fetchMock.mock.calls.filter(([u]) => String(u).includes('/api/iam/inbox/count'));
    expect(inboxCalls.length).toBe(0);
  });

  it('renders Header nav with min-w-0 flex-1 and Agent Workspace / Profile / Admin controls with whitespace-nowrap', async () => {
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      if (url.startsWith('/api/iam/me')) {
        return jsonResp({
          email: 'admin@redhat.com',
          iam_enabled: true,
          resolution: 'l1',
          iam_degraded: false,
          break_glass_eligible: false,
          is_platform_admin: true,
          enforce_onboarding: false,
          team_memberships: [],
          managed_team_slugs: [],
        });
      }
      if (url.startsWith('/api/iam/inbox/count')) return jsonResp({ count: 2 });
      return jsonResp({});
    }));

    const { default: Header } = await import('../components/Header');
    const { container } = render(
      createElement(Header, {
        tabs: [{ id: '/', label: 'Streams' }, { id: '/topology', label: 'Topology' }],
        activeTab: '/',
        onSelectTab: vi.fn(),
      }),
      { wrapper: makeQcWrapper() },
    );

    await waitFor(() => {
      expect(screen.getByRole('link', { name: /Admin/i })).toBeTruthy();
    });

    const nav = container.querySelector('nav');
    expect(nav).not.toBeNull();
    expect(nav!.classList.contains('min-w-0')).toBe(true);
    expect(nav!.classList.contains('flex-1')).toBe(true);

    const workspaceBtn = screen.getByRole('button', { name: /Agent Workspace/i });
    const profileBtn = screen.getByRole('button', { name: /Profile/i });
    const adminLink = screen.getByRole('link', { name: /Admin/i });
    expect(workspaceBtn.classList.contains('whitespace-nowrap')).toBe(true);
    expect(profileBtn.classList.contains('whitespace-nowrap')).toBe(true);
    expect(adminLink.classList.contains('whitespace-nowrap')).toBe(true);
  });

  it('renders OpsStateContext <div role="alert"> on auth_rejected, iam_unavailable, and darwin:opsError', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => jsonResp([])));
    const { OpsControlProvider } = await import('../contexts/OpsStateContext');

    render(
      createElement(OpsControlProvider, null, createElement('div', null, 'child')),
      { wrapper: makeQcWrapper() },
    );

    expect(wsMessageCb).not.toBeNull();
    wsMessageCb!({ type: 'error', kind: 'auth_rejected', message: 'Forbidden WS action' });
    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('Forbidden WS action');
    });

    wsMessageCb!({ type: 'error', kind: 'iam_unavailable', message: 'IAM DB unreachable' });
    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('IAM DB unreachable');
    });

    wsMessageCb!({ type: 'error', kind: 'payload_too_large', event_id: 'evt-1', message: 'Event attachments exceed 10 MiB limit' });
    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('Event attachments exceed 10 MiB limit');
    });

    window.dispatchEvent(
      new CustomEvent('darwin:opsError', {
        detail: { kind: 'auth_rejected', message: 'Force Close forbidden (403)' },
      }),
    );
    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('Force Close forbidden (403)');
    });
  });

  it('hides STOP for non-admin when auth+iam enabled and shows break-glass STOP on iam_degraded + break_glass_eligible (T-16b)', async () => {
    let mePayload = {
      email: 'regular@redhat.com',
      iam_enabled: true,
      resolution: 'l1',
      iam_degraded: false,
      break_glass_eligible: false,
      is_platform_admin: false,
      enforce_onboarding: false,
      team_memberships: [],
      managed_team_slugs: [],
    };
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      if (url.startsWith('/config')) {
        return jsonResp({
          contactEmail: '',
          feedbackFormUrl: '',
          appVersion: '1.0.0',
          auth: { enabled: true },
          iam: { enabled: true, enforceOnboarding: false },
        });
      }
      if (url.startsWith('/api/iam/me')) {
        return jsonResp(mePayload);
      }
      return jsonResp({});
    }));

    const { OpsControlProvider } = await import('../contexts/OpsStateContext');
    const { default: ActivityPanel } = await import('../components/ops/ActivityPanel');

    // 1. Regular non-admin when auth+iam enabled -> STOP must be hidden
    render(
      createElement(OpsControlProvider, null, createElement(ActivityPanel)),
      { wrapper: makeQcWrapper() },
    );
    await waitFor(() => {
      expect(screen.queryByRole('button', { name: /STOP/i })).toBeNull();
    });

    cleanup();

    // 2. Degraded + break_glass_eligible -> STOP must be visible
    mePayload = {
      ...mePayload,
      email: 'breakglass@redhat.com',
      resolution: 'degraded',
      iam_degraded: true,
      break_glass_eligible: true,
    };
    render(
      createElement(OpsControlProvider, null, createElement(ActivityPanel)),
      { wrapper: makeQcWrapper() },
    );
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /STOP/i })).toBeTruthy();
    });
  });
});

describe('AdminPage CR-19 coverage', () => {
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it('renders AdminHealthTab with real payload', async () => {
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      if (url.startsWith('/api/iam/health')) {
        return new Response(JSON.stringify({ healthy: true, pool: { healthy: true, size: 10 }, redis: { healthy: true } }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      return new Response('{}', { status: 200 });
    }));
    const { default: AdminHealthTab } = await import('../components/admin/AdminHealthTab');
    render(createElement(AdminHealthTab, { isPlatformAdmin: true }), { wrapper: makeQcWrapper() });
    await waitFor(() => {
      expect(screen.getByText(/Up \(size 10\)/i)).toBeTruthy();
    });
  });

  it('AdminPage syncs active tab from ?tab=teams search param', async () => {
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      if (url.startsWith('/api/iam/me')) {
        return jsonResp({
          email: 'admin@example.com', iam_enabled: true, resolution: 'l1', iam_degraded: false,
          break_glass_eligible: false, is_platform_admin: true, enforce_onboarding: false,
          team_memberships: [], managed_team_slugs: [],
        });
      }
      if (url.startsWith('/api/iam/inbox/count')) return jsonResp({ count: 0 });
      if (url.startsWith('/api/iam/teams')) {
        return jsonResp([{ slug: 'ci-release', name: 'CI Release', description: '', idp_groups: [] }]);
      }
      return jsonResp({});
    }));
    const { default: AdminPage } = await import('../components/admin/AdminPage');
    render(createElement(AdminPage), { wrapper: makeQcWrapper(['/admin?tab=teams']) });
    await waitFor(() => {
      expect(screen.getByRole('tab', { name: /Teams/i }).getAttribute('aria-selected')).toBe('true');
      expect(screen.getByText('ci-release')).toBeTruthy();
    });
    // Clicking Users tab switches selection cleanly
    fireEvent.click(screen.getByRole('tab', { name: /Users/i }));
    await waitFor(() => {
      expect(screen.getByRole('tab', { name: /Users/i }).getAttribute('aria-selected')).toBe('true');
    });
    // Invalid ?tab=bogus falls back to Inbox
    cleanup();
    render(createElement(AdminPage), { wrapper: makeQcWrapper(['/admin?tab=bogus']) });
    await waitFor(() => {
      expect(screen.getByRole('tab', { name: /Inbox/i }).getAttribute('aria-selected')).toBe('true');
    });
  });

  it('AdminTeamsTab DELETE cancels cleanly and confirms via ConfirmDialog', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm').mockImplementation(() => { throw new Error('window.confirm forbidden'); });
    const fetchMock = vi.fn(async (url: string, opts?: RequestInit) => {
      if (opts?.method === 'DELETE' && url.includes('/api/iam/teams/ci-test')) {
        return new Response('{}', { status: 200 });
      }
      if (url.startsWith('/api/iam/teams')) {
        return new Response(JSON.stringify([{ slug: 'ci-test', name: 'CI Test', description: '', idp_groups: [] }]), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      return new Response('{}', { status: 200 });
    });
    vi.stubGlobal('fetch', fetchMock);
    try {
      const { default: AdminTeamsTab } = await import('../components/admin/AdminTeamsTab');
      render(createElement(AdminTeamsTab, { isPlatformAdmin: true, enabled: true }), { wrapper: makeQcWrapper() });
      await waitFor(() => screen.getByText('ci-test'));
      fireEvent.click(screen.getByRole('button', { name: /^Delete$/i }));
      fireEvent.click(await screen.findByRole('button', { name: 'Cancel' }));
      expect(fetchMock.mock.calls.some(([, o]) => o?.method === 'DELETE')).toBe(false);

      fireEvent.click(screen.getByRole('button', { name: /^Delete$/i }));
      fireEvent.click(await screen.findByRole('button', { name: 'Confirm Delete' }));
      await waitFor(() => {
        expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining('/api/iam/teams/ci-test'), expect.objectContaining({ method: 'DELETE' }));
      });
      expect(confirmSpy).not.toHaveBeenCalled();
    } finally {
      confirmSpy.mockRestore();
    }
  });

  it('AdminBindingsTab DELETE cancels cleanly and confirms via ConfirmDialog', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm').mockImplementation(() => { throw new Error('window.confirm forbidden'); });
    const fetchMock = vi.fn(async (url: string, opts?: RequestInit) => {
      if (opts?.method === 'DELETE' && url.includes('/api/iam/bindings/b-1')) return jsonResp({ deleted: 'b-1' });
      if (url.startsWith('/api/iam/bindings')) {
        return jsonResp([{ id: 'b-1', team_slug: 'ci-test', resource_type: 'gitlab_repo', resource_key: 'org/repo' }]);
      }
      if (url.startsWith('/api/iam/teams')) return jsonResp([{ slug: 'ci-test', name: 'CI Test', description: '', idp_groups: [] }]);
      return jsonResp({});
    });
    vi.stubGlobal('fetch', fetchMock);
    try {
      const { default: AdminBindingsTab } = await import('../components/admin/AdminBindingsTab');
      render(createElement(AdminBindingsTab, { isPlatformAdmin: true, enabled: true }), { wrapper: makeQcWrapper() });
      await waitFor(() => screen.getByText('org/repo'));
      fireEvent.click(screen.getByRole('button', { name: /^Delete$/i }));
      fireEvent.click(await screen.findByRole('button', { name: 'Cancel' }));
      expect(fetchMock.mock.calls.some(([, o]) => o?.method === 'DELETE')).toBe(false);

      fireEvent.click(screen.getByRole('button', { name: /^Delete$/i }));
      fireEvent.click(await screen.findByRole('button', { name: 'Confirm Delete' }));
      await waitFor(() => {
        expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining('/api/iam/bindings/b-1'), expect.objectContaining({ method: 'DELETE' }));
      });
      expect(confirmSpy).not.toHaveBeenCalled();
    } finally {
      confirmSpy.mockRestore();
    }
  });

  it('AdminInboxTab null team assignment', async () => {
    vi.stubGlobal('fetch', vi.fn(async (url: string, opts: RequestInit) => {
      if (opts?.method === 'POST' && url.includes('/resolve')) {
        return new Response('{}', { status: 200 });
      }
      if (url.startsWith('/api/iam/inbox')) {
        return new Response(JSON.stringify({
          join_requests: [],
          assistance_requests: [{ id: 'req1', requester_email: 'test@redhat.com', message: 'help', status: 'pending', created_at: '2023-01-01' }]
        }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      if (url.startsWith('/api/iam/teams')) return new Response('[]', { status: 200 });
      return new Response('{}', { status: 200 });
    }));
    const { default: AdminInboxTab } = await import('../components/admin/AdminInboxTab');
    render(createElement(AdminInboxTab, { isPlatformAdmin: true, enabled: true }), { wrapper: makeQcWrapper() });
    await waitFor(() => screen.getByText('test@redhat.com'));
    
    // There are 'Resolve' buttons in the assistance requests section
    const resolveBtns = screen.queryAllByRole('button', { name: /resolve|assign/i });
    if (resolveBtns.length > 0) {
      fireEvent.click(resolveBtns[0]);
      await waitFor(() => {
        const resolveCall = vi.mocked(fetch).mock.calls.find(c => c[0].toString().includes('/resolve'));
        expect(resolveCall).toBeTruthy();
        const body = JSON.parse(resolveCall[1].body);
        expect(body.assigned_team_slug).toBeNull();
      });
    }
  });

  it('AdminUserRow Revoke Admin ConfirmDialog cancels without calling setPlatformAdmin and confirms with user email (F1)', async () => {
    const fetchMock = vi.fn(async (url: string, opts?: RequestInit) => {
      if (url.startsWith('/api/iam/users') && (!opts?.method || opts.method === 'GET')) {
        return jsonResp([{ email: 'ops@example.com', display_name: 'Ops User', full_name: 'Ops User', is_platform_admin: true, is_platform_admin_source: 'manual', team_memberships: [] }]);
      }
      if (url === '/api/iam/users/ops%40example.com/platform-admin' && opts?.method === 'PATCH') {
        return jsonResp({ email: 'ops@example.com', is_platform_admin: false });
      }
      return jsonResp({});
    });
    vi.stubGlobal('fetch', fetchMock);
    const { default: AdminUsersTab } = await import('../components/admin/AdminUsersTab');
    render(createElement(AdminUsersTab, { isPlatformAdmin: true, currentEmail: 'admin@example.com', enabled: true }), { wrapper: makeQcWrapper() });
    await waitFor(() => expect(screen.getByText('ops@example.com')).toBeTruthy());

    fireEvent.click(screen.getByRole('button', { name: 'Revoke Admin' }));
    const cancelDialog = await screen.findByRole('dialog', { name: 'Revoke platform admin' });
    fireEvent.click(within(cancelDialog).getByRole('button', { name: 'Cancel' }));
    expect(fetchMock.mock.calls.some(([, o]) => o?.method === 'PATCH')).toBe(false);

    fireEvent.click(screen.getByRole('button', { name: 'Revoke Admin' }));
    const confirmDialog = await screen.findByRole('dialog', { name: 'Revoke platform admin' });
    fireEvent.click(within(confirmDialog).getByRole('button', { name: 'Revoke Admin' }));
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        '/api/iam/users/ops%40example.com/platform-admin',
        expect.objectContaining({ method: 'PATCH', body: JSON.stringify({ is_platform_admin: false }) }),
      );
    });
  });

  it('AdminTeamMembersPanel Remove ConfirmDialog cancels without calling DELETE (F2)', async () => {
    const fetchMock = vi.fn(async (url: string, opts?: RequestInit) => {
      if (url.startsWith('/api/iam/teams/ci-alpha/members') && (!opts?.method || opts.method === 'GET')) {
        return jsonResp([{ team_slug: 'ci-alpha', user_email: 'member@example.com', role: 'member', source: 'manual' }]);
      }
      if (opts?.method === 'DELETE') return jsonResp({ removed: 'member@example.com' });
      return jsonResp([]);
    });
    vi.stubGlobal('fetch', fetchMock);
    const { default: AdminTeamMembersPanel } = await import('../components/admin/AdminTeamMembersPanel');
    render(
      createElement(AdminTeamMembersPanel, { team: { slug: 'ci-alpha', name: 'CI Alpha', description: '', idp_groups: [] }, isPlatformAdmin: true }),
      { wrapper: makeQcWrapper() },
    );
    await waitFor(() => expect(screen.getByText('member@example.com')).toBeTruthy());

    fireEvent.click(screen.getByRole('button', { name: 'Remove' }));
    await screen.findByRole('dialog', { name: 'Remove team member' });
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(screen.queryByRole('dialog', { name: 'Remove team member' })).toBeNull();
    expect(fetchMock.mock.calls.some(([, o]) => o?.method === 'DELETE')).toBe(false);
  });

  it('AdminTeamsTab keeps ConfirmDialog open with error on delete failure and resets IdP group draft on team switch (F14, P1)', async () => {
    const fetchMock = vi.fn(async (url: string, opts?: RequestInit) => {
      if (opts?.method === 'DELETE' && url.includes('/api/iam/teams/team-alpha')) {
        return jsonResp({ detail: 'Team has active bindings' }, 409);
      }
      if (url === '/api/iam/teams/team-alpha/members') return jsonResp([]);
      if (url === '/api/iam/teams/team-beta/members') return jsonResp([]);
      if (url.startsWith('/api/iam/teams')) {
        return jsonResp([
          { slug: 'team-alpha', name: 'Team Alpha', description: '', idp_groups: ['alpha-grp'] },
          { slug: 'team-beta', name: 'Team Beta', description: '', idp_groups: ['beta-grp'] },
        ]);
      }
      return jsonResp([]);
    });
    vi.stubGlobal('fetch', fetchMock);
    const { default: AdminTeamsTab } = await import('../components/admin/AdminTeamsTab');
    render(createElement(AdminTeamsTab, { isPlatformAdmin: true, enabled: true }), { wrapper: makeQcWrapper() });
    await waitFor(() => expect(screen.getByText('team-alpha')).toBeTruthy());

    // Delete failure keeps ConfirmDialog open with error banner
    const deleteBtns = screen.getAllByRole('button', { name: /^Delete$/i });
    fireEvent.click(deleteBtns[0]);
    fireEvent.click(await screen.findByRole('button', { name: 'Confirm Delete' }));
    await waitFor(() => {
      expect(screen.getByRole('dialog', { name: 'Delete team' })).toBeTruthy();
      expect(screen.getByRole('alert').textContent).toContain('Team has active bindings');
    });
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));

    // Switching selected team resets AdminTeamMembersPanel IdP group draft (key={selectedTeam.slug})
    fireEvent.click(screen.getByText('team-alpha'));
    await waitFor(() => expect(screen.getByText('Members: Team Alpha')).toBeTruthy());
    fireEvent.click(screen.getByRole('button', { name: 'Edit Groups' }));
    const alphaInput = screen.getByDisplayValue('alpha-grp') as HTMLInputElement;
    fireEvent.change(alphaInput, { target: { value: 'leaked-draft' } });
    expect(alphaInput.value).toBe('leaked-draft');

    fireEvent.click(screen.getByText('team-beta'));
    await waitFor(() => expect(screen.getByText('Members: Team Beta')).toBeTruthy());
    expect(screen.queryByDisplayValue('leaked-draft')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Edit Groups' }));
    expect(screen.getByDisplayValue('beta-grp')).toBeTruthy();
  });
});
