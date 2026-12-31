// BlackBoard/ui/src/__tests__/AdminArgoCDTab.test.tsx
// @ai-rules:
// 1. [Constraint]: Typed RTL + QueryClient 4-layer ATDD specs for AdminArgoCDTab, RESOURCE_TYPES, and C-4 zero-403 gating.
// 2. [Pattern]: Exercises real AdminPage -> AdminArgoCDTab -> useArgoCDInstances -> fetch('/api/admin/argocd-instances') path.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor, cleanup, within } from '@testing-library/react';
import { createElement, type ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';

vi.mock('../contexts/WebSocketContext', () => ({
  useWSMessage: vi.fn(),
  useWSConnection: () => ({
    connected: true,
    reconnecting: false,
    connectionDegraded: false,
    send: vi.fn(),
    reconnect: vi.fn(),
  }),
  useWSReconnect: vi.fn(),
}));

const defaultAuthState = {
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
};

const mockUseAuth = vi.fn(() => defaultAuthState);

vi.mock('../contexts/AuthContext', () => ({
  useAuth: () => mockUseAuth(),
}));

function makeQcWrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return ({ children }: { children: ReactNode }) =>
    createElement(
      QueryClientProvider,
      { client: qc },
      createElement(MemoryRouter, null, children),
    );
}

function jsonResp(data: unknown, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

const SAMPLE_INSTANCES = [
  {
    slug: 'openshift-gitops',
    display_name: 'OpenShift GitOps',
    server_url: 'https://openshift-gitops-server.openshift-gitops.svc:443',
    secret_name: 'darwin-argocd-creds',
    insecure_tls: true,
    access_mode: 'readwrite',
    enabled: true,
    alerting_enabled: true,
    app_namespace_filter: '',
    created_at: '2026-12-31T10:00:00Z',
    updated_at: '2026-12-31T10:00:00Z',
    runtime: {
      status: 'connected',
      last_sync_ts: 1735640000,
      app_count: 42,
      service_count: 18,
      last_error: null,
    },
  },
  {
    slug: 'cnv-eng-gitops',
    display_name: 'CNV Eng GitOps',
    server_url: 'https://argocd.cnv-eng.example.com',
    secret_name: 'cnv-eng-argocd-creds',
    insecure_tls: false,
    access_mode: 'readonly',
    enabled: true,
    alerting_enabled: false,
    app_namespace_filter: 'cnv-prod,cnv-stage',
    created_at: '2026-12-31T11:00:00Z',
    updated_at: '2026-12-31T11:00:00Z',
    runtime: {
      status: 'degraded',
      last_sync_ts: 1735639900,
      app_count: 12,
      service_count: 5,
      last_error: 'stream_disconnected',
    },
  },
];

function stubAdminFetch(
  mePayload: Record<string, unknown>,
  argocdHandler?: (url: string, opts?: RequestInit) => Response | Promise<Response>,
) {
  return vi.fn(async (url: string, opts?: RequestInit) => {
    if (url.startsWith('/api/iam/me')) return jsonResp(mePayload);
    if (url.startsWith('/api/iam/inbox/count')) return jsonResp({ count: 0 });
    if (url.startsWith('/api/iam/inbox')) return jsonResp({ join_requests: [], assistance_requests: [] });
    if (url.startsWith('/api/iam/teams')) return jsonResp([]);
    if (url.startsWith('/api/iam/bindings')) return jsonResp([]);
    if (url.startsWith('/api/iam/users')) return jsonResp([]);
    if (url.startsWith('/api/iam/health')) return jsonResp({ healthy: true, pool: { healthy: true }, redis: { healthy: true } });
    if (url.startsWith('/api/iam/audit')) return jsonResp([]);
    if (url.startsWith('/api/admin/argocd-instances')) {
      return argocdHandler ? argocdHandler(url, opts) : jsonResp(SAMPLE_INSTANCES);
    }
    return jsonResp({});
  });
}

function argoCalls(fetchMock: ReturnType<typeof vi.fn>) {
  return fetchMock.mock.calls.filter(([u]) => String(u).startsWith('/api/admin/argocd-instances'));
}

async function openArgoCDTab() {
  const { default: AdminPage } = await import('../components/admin/AdminPage');
  render(createElement(AdminPage), { wrapper: makeQcWrapper() });
  const argoTab = await screen.findByRole('button', { name: /^ArgoCD$/i });
  fireEvent.click(argoTab);
}

describe('AdminArgoCDTab ResourceType sync & C-4 zero-403 gating (T-14)', () => {
  beforeEach(() => {
    mockUseAuth.mockReturnValue(defaultAuthState);
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('includes argocd_instance in RESOURCE_TYPES so AdminBindingsTab exposes it', async () => {
    const { RESOURCE_TYPES } = await import('../api/iam');
    expect(RESOURCE_TYPES).toContain('argocd_instance');
  });

  it('Given auth/IAM me is still loading (isLoading=true), When opening ArgoCD tab, Then /api/admin/argocd-instances is NOT fetched (C-4)', async () => {
    mockUseAuth.mockReturnValue({ ...defaultAuthState, isLoading: true });
    const fetchMock = vi.fn((url: string) => {
      if (url.startsWith('/api/iam/me')) {
        return new Promise<Response>(() => {});
      }
      return Promise.resolve(jsonResp([]));
    });
    vi.stubGlobal('fetch', fetchMock);

    await openArgoCDTab();
    await new Promise(r => setTimeout(r, 20));
    expect(argoCalls(fetchMock)).toHaveLength(0);
  });

  it('Given a team_admin (is_platform_admin=false, iam_enabled=true, iam_degraded=false), When opening ArgoCD tab, Then /api/admin/argocd-instances is NOT fetched (C-4)', async () => {
    const fetchMock = stubAdminFetch({
      email: 'teamadmin@redhat.com',
      iam_enabled: true,
      resolution: 'l1',
      iam_degraded: false,
      break_glass_eligible: false,
      is_platform_admin: false,
      enforce_onboarding: false,
      team_memberships: [{ team_slug: 'ci-release', role: 'team_admin', source: 'manual' }],
      managed_team_slugs: ['ci-release'],
    });
    vi.stubGlobal('fetch', fetchMock);

    await openArgoCDTab();
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith('/api/iam/me', expect.any(Object));
    });
    await new Promise(r => setTimeout(r, 20));
    expect(argoCalls(fetchMock)).toHaveLength(0);
  });

  it('Given iam_enabled=false and is_platform_admin=false, When opening ArgoCD tab, Then /api/admin/argocd-instances is NOT fetched (C-4)', async () => {
    const fetchMock = stubAdminFetch({
      email: 'user@redhat.com',
      iam_enabled: false,
      resolution: 'stateless',
      iam_degraded: false,
      break_glass_eligible: false,
      is_platform_admin: false,
      enforce_onboarding: false,
      team_memberships: [],
      managed_team_slugs: [],
    });
    vi.stubGlobal('fetch', fetchMock);

    await openArgoCDTab();
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith('/api/iam/me', expect.any(Object));
    });
    await new Promise(r => setTimeout(r, 20));
    expect(argoCalls(fetchMock)).toHaveLength(0);
  });

  it('Given iam_degraded=true and break_glass_eligible=true, When backend returns 503, Then query runs and renders 503 error banner cleanly (C-4)', async () => {
    const fetchMock = stubAdminFetch(
      {
        email: 'breakglass@redhat.com',
        iam_enabled: true,
        resolution: 'degraded',
        iam_degraded: true,
        break_glass_eligible: true,
        is_platform_admin: false,
        enforce_onboarding: false,
        team_memberships: [],
        managed_team_slugs: [],
      },
      () => jsonResp({ detail: 'argocd_store_unavailable' }, 503),
    );
    vi.stubGlobal('fetch', fetchMock);

    await openArgoCDTab();
    await waitFor(() => {
      expect(argoCalls(fetchMock).length).toBeGreaterThan(0);
      expect(screen.getByRole('alert').textContent).toMatch(/argocd_store_unavailable|503/i);
    });
  });
});

describe('AdminArgoCDTab platform admin CRUD, test connection & G1 secret pointer UX (T-14)', () => {
  const platformAdminMe = {
    email: 'admin@redhat.com',
    iam_enabled: true,
    resolution: 'l1',
    iam_degraded: false,
    break_glass_eligible: false,
    is_platform_admin: true,
    enforce_onboarding: false,
    team_memberships: [],
    managed_team_slugs: [],
  };

  beforeEach(() => {
    mockUseAuth.mockReturnValue(defaultAuthState);
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('Given platform admin with registered instances, When opening ArgoCD tab, Then renders status/access_mode badges and enabled/alerting toggles', async () => {
    const fetchMock = stubAdminFetch(platformAdminMe, (url, opts) => {
      if (url === '/api/admin/argocd-instances/openshift-gitops' && opts?.method === 'PATCH') {
        const body = JSON.parse(String(opts.body));
        return jsonResp({ ...SAMPLE_INSTANCES[0], ...body });
      }
      return jsonResp(SAMPLE_INSTANCES);
    });
    vi.stubGlobal('fetch', fetchMock);

    await openArgoCDTab();
    await waitFor(() => {
      expect(screen.getByText('openshift-gitops')).toBeTruthy();
      expect(screen.getByText('cnv-eng-gitops')).toBeTruthy();
    });

    expect(screen.getByText(/connected/i)).toBeTruthy();
    expect(screen.getByText(/degraded/i)).toBeTruthy();
    expect(screen.getByText(/readwrite/i)).toBeTruthy();
    expect(screen.getByText(/readonly/i)).toBeTruthy();

    const primaryRow = screen.getByText('openshift-gitops').closest('tr, [data-testid], div.rounded') as HTMLElement;
    expect(primaryRow).toBeTruthy();
    const toggles = within(primaryRow).queryAllByRole('checkbox');
    const switchToggles = within(primaryRow).queryAllByRole('switch');
    expect(toggles.length + switchToggles.length).toBeGreaterThanOrEqual(2);
  });

  it('Given platform admin clicks Test Connection, When backend responds ok then error, Then posts to /test and shows feedback banner with app_count and redacted error', async () => {
    let callCount = 0;
    const fetchMock = stubAdminFetch(platformAdminMe, (url, opts) => {
      if (url === '/api/admin/argocd-instances/openshift-gitops/test' && opts?.method === 'POST') {
        callCount += 1;
        if (callCount === 1) {
          return jsonResp({
            ok: true,
            latency_ms: 42,
            server_version: 'v2.12.0',
            app_count: 42,
            auth_mode: 'password',
            error: null,
          });
        }
        return jsonResp({
          ok: false,
          latency_ms: 18,
          server_version: null,
          app_count: 0,
          auth_mode: null,
          error: 'secret_not_found',
        });
      }
      return jsonResp(SAMPLE_INSTANCES);
    });
    vi.stubGlobal('fetch', fetchMock);

    await openArgoCDTab();
    await waitFor(() => expect(screen.getByText('openshift-gitops')).toBeTruthy());

    const testBtns = screen.getAllByRole('button', { name: /test connection/i });
    fireEvent.click(testBtns[0]);
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        '/api/admin/argocd-instances/openshift-gitops/test',
        expect.objectContaining({ method: 'POST' }),
      );
      expect(document.body.textContent).toMatch(/42/);
      expect(document.body.textContent).toMatch(/ok|connected|success/i);
    });

    fireEvent.click(testBtns[0]);
    await waitFor(() => {
      expect(document.body.textContent).toMatch(/secret_not_found/i);
    });
  });

  it('Given platform admin opens Create form, Then shows secret_name pointer only (no password/token input), displays G1 label guidance, and POSTs new instance', async () => {
    const fetchMock = stubAdminFetch(platformAdminMe, (url, opts) => {
      if (url === '/api/admin/argocd-instances' && opts?.method === 'POST') {
        const body = JSON.parse(String(opts.body));
        return jsonResp({
          ...body,
          created_at: '2026-12-31T12:00:00Z',
          updated_at: '2026-12-31T12:00:00Z',
          runtime: { status: 'starting', last_sync_ts: null, app_count: 0, service_count: 0, last_error: null },
        }, 201);
      }
      return jsonResp(SAMPLE_INSTANCES);
    });
    vi.stubGlobal('fetch', fetchMock);

    await openArgoCDTab();
    await waitFor(() => expect(screen.getByText('openshift-gitops')).toBeTruthy());

    fireEvent.click(screen.getByRole('button', { name: /new instance|add instance/i }));

    // G1 inline operator guidance
    await waitFor(() => {
      expect(document.body.textContent).toMatch(/darwin\.io\/secret-type:\s*argocd/i);
      expect(document.body.textContent).toMatch(/auth-token/i);
      expect(document.body.textContent).toMatch(/server/i);
    });

    const form = document.querySelector('form') as HTMLFormElement;
    expect(form).not.toBeNull();

    // No plaintext password or token inputs
    expect(form.querySelector('input[type="password"]')).toBeNull();
    const inputs = Array.from(form.querySelectorAll('input'));
    for (const inp of inputs) {
      const descriptor = `${inp.name} ${inp.placeholder} ${inp.getAttribute('aria-label') ?? ''}`;
      expect(descriptor).not.toMatch(/password|auth[-_ ]?token|bearer/i);
    }

    const slugInput = within(form).getByPlaceholderText(/slug/i);
    const displayNameInput = within(form).getByPlaceholderText(/display/i);
    const serverUrlInput = within(form).getByPlaceholderText(/server|https:\/\//i);
    const secretNameInput = within(form).getByPlaceholderText(/secret/i);

    fireEvent.change(slugInput, { target: { value: 'prod-eu-gitops' } });
    fireEvent.change(displayNameInput, { target: { value: 'Prod EU GitOps' } });
    fireEvent.change(serverUrlInput, { target: { value: 'https://argocd.eu.example.com' } });
    fireEvent.change(secretNameInput, { target: { value: 'prod-eu-argocd-creds' } });

    fireEvent.click(within(form).getByRole('button', { name: /^create$|^save$/i }));

    await waitFor(() => {
      const postCall = fetchMock.mock.calls.find(
        ([u, o]) => String(u) === '/api/admin/argocd-instances' && (o as RequestInit | undefined)?.method === 'POST',
      );
      expect(postCall).toBeTruthy();
      const body = JSON.parse(String((postCall![1] as RequestInit).body));
      expect(body.slug).toBe('prod-eu-gitops');
      expect(body.secret_name).toBe('prod-eu-argocd-creds');
      expect(body.server_url).toBe('https://argocd.eu.example.com');
      expect(body.insecure_tls).toBe(false);
      expect(body.password).toBeUndefined();
      expect(body.auth_token).toBeUndefined();
      expect(body.token).toBeUndefined();
    });
  });

  it('Given platform admin edits an existing insecure_tls=true instance, Then checkbox stays checked and PATCH preserves insecure_tls=true', async () => {
    const fetchMock = stubAdminFetch(platformAdminMe, (url, opts) => {
      if (url === '/api/admin/argocd-instances/openshift-gitops' && opts?.method === 'PATCH') {
        const body = JSON.parse(String(opts.body));
        return jsonResp({ ...SAMPLE_INSTANCES[0], ...body });
      }
      return jsonResp(SAMPLE_INSTANCES);
    });
    vi.stubGlobal('fetch', fetchMock);

    await openArgoCDTab();
    await waitFor(() => expect(screen.getByText('openshift-gitops')).toBeTruthy());

    fireEvent.click(screen.getByRole('button', { name: 'Edit openshift-gitops' }));

    const form = document.querySelector('form') as HTMLFormElement;
    expect(form).not.toBeNull();
    const insecureBox = within(form).getByLabelText(/insecure tls/i) as HTMLInputElement;
    expect(insecureBox.checked).toBe(true);

    fireEvent.click(within(form).getByRole('button', { name: /^save$/i }));

    await waitFor(() => {
      const patchCall = fetchMock.mock.calls.find(
        ([u, o]) =>
          String(u) === '/api/admin/argocd-instances/openshift-gitops' &&
          (o as RequestInit | undefined)?.method === 'PATCH',
      );
      expect(patchCall).toBeTruthy();
      const body = JSON.parse(String((patchCall![1] as RequestInit).body));
      expect(body.insecure_tls).toBe(true);
    });
  });

  it('Given platform admin confirms delete, When clicking Delete on an instance, Then sends DELETE /api/admin/argocd-instances/{slug}', async () => {
    vi.stubGlobal('confirm', vi.fn(() => true));
    const fetchMock = stubAdminFetch(platformAdminMe, (url, opts) => {
      if (url === '/api/admin/argocd-instances/cnv-eng-gitops' && opts?.method === 'DELETE') {
        return jsonResp({ status: 'deleted', deleted: 'cnv-eng-gitops' });
      }
      return jsonResp(SAMPLE_INSTANCES);
    });
    vi.stubGlobal('fetch', fetchMock);

    await openArgoCDTab();
    await waitFor(() => expect(screen.getByText('cnv-eng-gitops')).toBeTruthy());

    const deleteBtns = screen.getAllByRole('button', { name: /delete/i });
    fireEvent.click(deleteBtns[1]);
    const confirmBtn = screen.queryByRole('button', { name: /confirm|yes/i });
    if (confirmBtn) fireEvent.click(confirmBtn);

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        '/api/admin/argocd-instances/cnv-eng-gitops',
        expect.objectContaining({ method: 'DELETE' }),
      );
    });
  });

  it('C9-1 pending Test Connection on row A leaves row B enabled', async () => {
    let resolveTest: ((v: Response) => void) | undefined;
    const fetchMock = stubAdminFetch(platformAdminMe, (url, opts) => {
      if (url === '/api/admin/argocd-instances/openshift-gitops/test' && opts?.method === 'POST') {
        return new Promise<Response>(res => { resolveTest = res; });
      }
      return jsonResp(SAMPLE_INSTANCES);
    });
    vi.stubGlobal('fetch', fetchMock);

    await openArgoCDTab();
    await waitFor(() => expect(screen.getByText('openshift-gitops')).toBeTruthy());
    
    const testBtns = screen.getAllByRole('button', { name: /test connection/i });
    fireEvent.click(testBtns[0]);
    
    await waitFor(() => {
      const currentBtns = screen.getAllByRole('button', { name: /test connection|testing/i });
      expect(currentBtns[0].hasAttribute('disabled') || currentBtns[0].getAttribute('aria-disabled') === 'true').toBeTruthy();
      expect(currentBtns[1].hasAttribute('disabled') || currentBtns[1].getAttribute('aria-disabled') === 'true').toBeFalsy();
    });
    
    resolveTest?.(jsonResp({ ok: true }));
  });

  it('C9-6 verify aria-label buttons', async () => {
    const fetchMock = stubAdminFetch(platformAdminMe);
    vi.stubGlobal('fetch', fetchMock);

    await openArgoCDTab();
    await waitFor(() => expect(screen.getByText('openshift-gitops')).toBeTruthy());
    
    const editBtns = SAMPLE_INSTANCES.map(inst => screen.getByRole('button', { name: `Edit ${inst.slug}` }));
    const delBtns = SAMPLE_INSTANCES.map(inst => screen.getByRole('button', { name: `Delete ${inst.slug}` }));
    expect(editBtns).toHaveLength(SAMPLE_INSTANCES.length);
    expect(delBtns).toHaveLength(SAMPLE_INSTANCES.length);
  });

  it('C9-8 dismissing load error hides ErrorBanner', async () => {
    const fetchMock = stubAdminFetch(
      platformAdminMe,
      () => jsonResp({ detail: 'argocd_store_unavailable' }, 503)
    );
    vi.stubGlobal('fetch', fetchMock);

    await openArgoCDTab();
    
    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toMatch(/argocd_store_unavailable/i);
    
    const closeBtn = within(alert).queryByRole('button', { name: /close|dismiss/i }) || within(alert).getAllByRole('button')[0];
    if (closeBtn) {
      fireEvent.click(closeBtn);
      await waitFor(() => {
        expect(screen.queryByRole('alert')).toBeNull();
      });
    }
  });
});
