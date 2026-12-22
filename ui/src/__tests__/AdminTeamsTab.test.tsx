// BlackBoard/ui/src/__tests__/AdminTeamsTab.test.tsx
// @ai-rules:
// 1. [Constraint]: <= 180L; covers extractIamError 422 formatting, AdminTeamsTab slug/grid UX, and AdminTeamMembersPanel picker.
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { createElement, type ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ApiError } from '../api/client';
import { extractIamError } from '../api/iam';
import AdminTeamMembersPanel from '../components/admin/AdminTeamMembersPanel';
import AdminTeamsTab from '../components/admin/AdminTeamsTab';

function makeQcWrapper() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return ({ children }: { children: ReactNode }) => createElement(QueryClientProvider, { client: qc }, children);
}

function jsonResp(data: unknown, status = 200) {
  return new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } });
}

describe('AdminTeamsTab & extractIamError', () => {
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it('extractIamError formats FastAPI 422 ApiError array body.detail', () => {
    const err = new ApiError(422, 'Unprocessable Entity', '/api/iam/teams', undefined, {
      detail: [{ loc: ['body', 'slug'], msg: "String should match pattern '^[a-z0-9][a-z0-9_-]*$'" }],
    });
    expect(extractIamError(err)).toBe("slug: String should match pattern '^[a-z0-9][a-z0-9_-]*$'");
  });

  it('auto-lowercases slug input and submits lowercase slug to POST /api/iam/teams', async () => {
    const fetchMock = vi.fn(async (url: string, opts?: RequestInit) => {
      if (url === '/api/iam/teams' && opts?.method === 'POST') {
        return jsonResp({ slug: 'vme-release', name: 'VME Release', description: '', idp_groups: [] }, 201);
      }
      if (url.startsWith('/api/iam/teams')) return jsonResp([]);
      return jsonResp({});
    });
    vi.stubGlobal('fetch', fetchMock);

    render(createElement(AdminTeamsTab, { isPlatformAdmin: true, enabled: true }), { wrapper: makeQcWrapper() });
    await waitFor(() => expect(screen.getByRole('button', { name: /\+ New Team/i })).toBeTruthy());
    fireEvent.click(screen.getByRole('button', { name: /\+ New Team/i }));

    const slugInput = screen.getByPlaceholderText('slug (lowercase, e.g. ci-release)') as HTMLInputElement;
    const nameInput = screen.getByPlaceholderText('Display name');
    fireEvent.change(slugInput, { target: { value: 'VME-Release' } });
    expect(slugInput.value).toBe('vme-release');
    fireEvent.change(nameInput, { target: { value: 'VME Release' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create' }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        '/api/iam/teams',
        expect.objectContaining({
          method: 'POST',
          body: JSON.stringify({ slug: 'vme-release', name: 'VME Release', description: '', idp_groups: [] }),
        }),
      );
    });
  });

  it('rejects invalid slug with inline alert without calling POST /api/iam/teams', async () => {
    const fetchMock = vi.fn(async (url: string) => (url.startsWith('/api/iam/teams') ? jsonResp([]) : jsonResp({})));
    vi.stubGlobal('fetch', fetchMock);

    render(createElement(AdminTeamsTab, { isPlatformAdmin: true, enabled: true }), { wrapper: makeQcWrapper() });
    await waitFor(() => expect(screen.getByRole('button', { name: /\+ New Team/i })).toBeTruthy());
    fireEvent.click(screen.getByRole('button', { name: /\+ New Team/i }));

    fireEvent.change(screen.getByPlaceholderText('slug (lowercase, e.g. ci-release)'), { target: { value: '-bad' } });
    fireEvent.change(screen.getByPlaceholderText('Display name'), { target: { value: 'Bad Team' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create' }));

    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('Team slug must start with a lowercase letter or digit');
    });
    const postCalls = fetchMock.mock.calls.filter(([, opts]) => (opts as RequestInit | undefined)?.method === 'POST');
    expect(postCalls.length).toBe(0);
  });

  it('renders Create button directly inside the 5-track responsive grid with min-w-0 inputs', async () => {
    vi.stubGlobal('fetch', vi.fn(async (url: string) => (url.startsWith('/api/iam/teams') ? jsonResp([]) : jsonResp({}))));

    const { container } = render(createElement(AdminTeamsTab, { isPlatformAdmin: true, enabled: true }), { wrapper: makeQcWrapper() });
    await waitFor(() => expect(screen.getByRole('button', { name: /\+ New Team/i })).toBeTruthy());
    fireEvent.click(screen.getByRole('button', { name: /\+ New Team/i }));

    const form = container.querySelector('form');
    expect(form).not.toBeNull();
    expect(form!.classList.contains('lg:grid-cols-[1fr_1fr_1fr_1.3fr_auto]')).toBe(true);
    const createBtn = screen.getByRole('button', { name: 'Create' });
    expect(createBtn.parentElement).toBe(form);
    const inputs = Array.from(form!.querySelectorAll('input'));
    expect(inputs.length).toBe(4);
    for (const inp of inputs) {
      expect(inp.classList.contains('min-w-0')).toBe(true);
    }
  });
});

describe('AdminTeamMembersPanel user picker', () => {
  const team = { slug: 'ci-release', name: 'CI Release', description: '', idp_groups: [] };
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

  it('loads /api/iam/users on + Add Member, excludes existing members, selects user, and PUTs member', async () => {
    const fetchMock = vi.fn(async (url: string, opts?: RequestInit) => {
      if (url === '/api/iam/teams/ci-release/members') {
        return jsonResp([{ team_slug: 'ci-release', user_email: 'existing@redhat.com', role: 'member', source: 'manual' }]);
      }
      if (url === '/api/iam/users') {
        return jsonResp([
          { email: 'existing@redhat.com', display_name: 'Existing User', full_name: 'Existing User', is_platform_admin: false, team_memberships: [] },
          { email: 'alice@redhat.com', display_name: 'Alice Smith', full_name: 'Alice Smith', is_platform_admin: false, team_memberships: [] },
        ]);
      }
      if (url === '/api/iam/teams/ci-release/members/alice%40redhat.com' && opts?.method === 'PUT') {
        return jsonResp({ team_slug: 'ci-release', user_email: 'alice@redhat.com', role: 'member', source: 'manual' });
      }
      return jsonResp([]);
    });
    vi.stubGlobal('fetch', fetchMock);

    const { container } = render(createElement(AdminTeamMembersPanel, { team, isPlatformAdmin: true }), { wrapper: makeQcWrapper() });
    await waitFor(() => expect(screen.getByText('existing@redhat.com')).toBeTruthy());
    fireEvent.click(screen.getByRole('button', { name: '+ Add Member' }));

    const picker = (await screen.findByLabelText('Existing users')) as HTMLSelectElement;
    const selectVals = Array.from(picker.querySelectorAll('option')).map(o => o.value);
    expect(selectVals).toContain('alice@redhat.com');
    expect(selectVals).not.toContain('existing@redhat.com');

    const dlVals = Array.from(container.querySelectorAll('datalist option')).map(o => (o as HTMLOptionElement).value);
    expect(dlVals).toEqual(['alice@redhat.com']);

    fireEvent.change(picker, { target: { value: 'alice@redhat.com' } });
    const emailInput = screen.getByPlaceholderText('user@redhat.com (existing or new)') as HTMLInputElement;
    expect(emailInput.value).toBe('alice@redhat.com');

    fireEvent.click(screen.getByRole('button', { name: 'Add' }));
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        '/api/iam/teams/ci-release/members/alice%40redhat.com',
        expect.objectContaining({ method: 'PUT', body: JSON.stringify({ role: 'member' }) }),
      );
    });
  });

  it('submits typed brand-new email via PUT /api/iam/teams/{slug}/members/newcomer%40redhat.com', async () => {
    const fetchMock = vi.fn(async (url: string, opts?: RequestInit) => {
      if (url === '/api/iam/teams/ci-release/members') return jsonResp([]);
      if (url === '/api/iam/users') return jsonResp([]);
      if (url === '/api/iam/teams/ci-release/members/newcomer%40redhat.com' && opts?.method === 'PUT') {
        return jsonResp({ team_slug: 'ci-release', user_email: 'newcomer@redhat.com', role: 'member', source: 'manual' });
      }
      return jsonResp([]);
    });
    vi.stubGlobal('fetch', fetchMock);

    render(createElement(AdminTeamMembersPanel, { team, isPlatformAdmin: true }), { wrapper: makeQcWrapper() });
    await waitFor(() => expect(screen.getByText('No members yet.')).toBeTruthy());
    fireEvent.click(screen.getByRole('button', { name: '+ Add Member' }));

    fireEvent.change(screen.getByPlaceholderText('user@redhat.com (existing or new)'), { target: { value: 'newcomer@redhat.com' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add' }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        '/api/iam/teams/ci-release/members/newcomer%40redhat.com',
        expect.objectContaining({ method: 'PUT', body: JSON.stringify({ role: 'member' }) }),
      );
    });
  });
});
