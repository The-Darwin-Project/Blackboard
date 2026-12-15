// BlackBoard/ui/src/__tests__/AdminTeamsTab.test.tsx
// @ai-rules:
// 1. [Constraint]: <= 120L; covers extractIamError 422 formatting and AdminTeamsTab slug UX & form grid layout.
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { createElement, type ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ApiError } from '../api/client';
import { extractIamError } from '../api/iam';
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
