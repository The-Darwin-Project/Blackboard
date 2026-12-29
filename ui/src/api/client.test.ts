// BlackBoard/ui/src/api/client.test.ts
import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  ApiError,
  approveEvent,
  createChatEvent,
  dispatchOpsError,
  getReports,
  getCognitiveTopology,
  headhunterItemAction,
  setOnUnauthorized,
  setScopeHeaderGetter,
  setTokenGetter,
  submitApprovalDecision,
} from './client';
import type { ReportMeta, ReportSearchResponse, CognitiveTopologyResponse } from './types';

describe('api/client fetchApi & approveEvent / submitApprovalDecision (H9, T-18)', () => {
  afterEach(() => {
    setTokenGetter(() => null);
    setScopeHeaderGetter(null);
    setOnUnauthorized(null);
    vi.restoreAllMocks();
  });

  it('T-18f: preserves structured ApiError.body and string detail on 409 response for submitApprovalDecision', async () => {
    const payload = {
      code: 'sha_drift',
      detail: 'HEAD SHA changed',
      approval_requested_sha: '1111111111111111',
      live_sha: '2222222222222222',
    };
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify(payload), {
        status: 409,
        statusText: 'Conflict',
        headers: { 'Content-Type': 'application/json' },
      })
    );

    let caught: unknown;
    try {
      await submitApprovalDecision('evt-1', { option_id: 'opt1' });
    } catch (err) {
      caught = err;
    }

    expect(fetchSpy).toHaveBeenCalledWith(
      '/queue/evt-1/decision',
      expect.objectContaining({ method: 'POST', body: JSON.stringify({ option_id: 'opt1' }) })
    );
    expect(caught).toBeInstanceOf(ApiError);
    const apiErr = caught as ApiError;
    expect(apiErr.status).toBe(409);
    expect(apiErr.detail).toBe('HEAD SHA changed');
    expect(apiErr.body).toEqual(payload);
  });

  it('sends Authorization Bearer token and invokes onUnauthorized on 401 for submitApprovalDecision', async () => {
    setTokenGetter(() => 'secret-jwt-token');
    const onUnauthorized = vi.fn();
    setOnUnauthorized(onUnauthorized);

    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: 'Token expired' }), {
        status: 401,
        statusText: 'Unauthorized',
        headers: { 'Content-Type': 'application/json' },
      })
    );

    let caught: unknown;
    try {
      await submitApprovalDecision('evt-auth', { option_id: 'opt1' });
    } catch (err) {
      caught = err;
    }

    expect(fetchSpy).toHaveBeenCalledWith(
      '/queue/evt-auth/decision',
      expect.objectContaining({
        method: 'POST',
        headers: expect.objectContaining({
          'Content-Type': 'application/json',
          Authorization: 'Bearer secret-jwt-token',
        }),
        body: JSON.stringify({ option_id: 'opt1' }),
      })
    );
    expect(onUnauthorized).toHaveBeenCalledTimes(1);
    expect(caught).toBeInstanceOf(ApiError);
    const apiErr = caught as ApiError;
    expect(apiErr.status).toBe(401);
    expect(apiErr.detail).toBe('Token expired');
  });

  it('preserves structured ApiError.body and string detail on 409 response for approveEvent', async () => {
    const payload = {
      code: 'sha_drift',
      detail: 'HEAD SHA changed',
      approval_requested_sha: '1111111111111111',
      live_sha: '2222222222222222',
    };
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify(payload), {
        status: 409,
        statusText: 'Conflict',
        headers: { 'Content-Type': 'application/json' },
      })
    );

    let caught: unknown;
    try {
      await approveEvent('evt-1');
    } catch (err) {
      caught = err;
    }

    expect(fetchSpy).toHaveBeenCalledWith(
      '/queue/evt-1/approve',
      expect.objectContaining({ method: 'POST' })
    );
    expect(fetchSpy.mock.calls[0][1]).not.toHaveProperty('body');
    expect(caught).toBeInstanceOf(ApiError);
    const apiErr = caught as ApiError;
    expect(apiErr.status).toBe(409);
    expect(apiErr.detail).toBe('HEAD SHA changed');
    expect(apiErr.body).toEqual(payload);
  });

  it('sends expected_sha JSON body when approveEvent receives expectedSha', async () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify({ status: 'approved' }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    );

    await approveEvent('evt-2', 'abcdef1234567890');
    expect(fetchSpy).toHaveBeenCalledWith(
      '/queue/evt-2/approve',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({ expected_sha: 'abcdef1234567890' }),
      })
    );
  });

  it('handles non-JSON 409 and non-string FastAPI validation detail safely without [object Object]', async () => {
    vi.spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(new Response('<html>502 Bad Gateway</html>', { status: 409, statusText: 'Conflict' }))
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: [{ msg: 'Field required' }] }), {
          status: 422,
          statusText: 'Unprocessable Entity',
          headers: { 'Content-Type': 'application/json' },
        })
      );

    await expect(approveEvent('evt-3')).rejects.toMatchObject({
      status: 409,
      detail: undefined,
      body: undefined,
    });

    await expect(approveEvent('evt-4')).rejects.toMatchObject({
      status: 422,
      detail: undefined,
      body: { detail: [{ msg: 'Field required' }] },
    });
  });
});

describe('api/client headhunterItemAction (C1-1, C2-T1)', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  const mockJsonOk = (body: Record<string, unknown> = { ok: true, debounced: false }) =>
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify(body), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    );

  it('sends project_id and strips project_path for GitLab MR', async () => {
    const fetchSpy = mockJsonOk();

    await headhunterItemAction('promote', {
      platform: 'gitlab',
      project_path: 'cnv/release-app',
      project_id: 99,
      item_number: 42,
      is_issue: false,
    });

    expect(fetchSpy).toHaveBeenCalledWith(
      '/queue/headhunter/items/promote',
      expect.objectContaining({ method: 'POST' }),
    );
    const sentBody = JSON.parse(String((fetchSpy.mock.calls[0][1] as RequestInit).body));
    expect(sentBody).toEqual({
      platform: 'gitlab',
      project_id: 99,
      item_number: 42,
      is_issue: false,
    });
    expect(sentBody).not.toHaveProperty('project_path');
  });

  it('falls back to project_path as project_id when project_id is omitted for GitLab MR and strips project_path', async () => {
    const fetchSpy = mockJsonOk();

    await headhunterItemAction('dismiss', {
      platform: 'gitlab',
      project_path: 'cnv/release-app',
      item_number: 42,
      is_issue: false,
    });

    const sentBody = JSON.parse(String((fetchSpy.mock.calls[0][1] as RequestInit).body));
    expect(sentBody).toEqual({
      platform: 'gitlab',
      project_id: 'cnv/release-app',
      item_number: 42,
      is_issue: false,
    });
    expect(sentBody).not.toHaveProperty('project_path');
  });

  it('derives owner and repo from project_path and strips project_path for GitHub PR', async () => {
    const fetchSpy = mockJsonOk();

    await headhunterItemAction('dismiss', {
      platform: 'github',
      project_path: 'org/app',
      item_number: 45,
      is_issue: false,
    });

    expect(fetchSpy).toHaveBeenCalledWith(
      '/queue/headhunter/items/dismiss',
      expect.objectContaining({ method: 'POST' }),
    );
    const sentBody = JSON.parse(String((fetchSpy.mock.calls[0][1] as RequestInit).body));
    expect(sentBody).toEqual({
      platform: 'github',
      owner: 'org',
      repo: 'app',
      item_number: 45,
      is_issue: false,
    });
    expect(sentBody).not.toHaveProperty('project_path');
  });

  it('derives owner and repo, preserves is_issue: true, and strips project_path for GitHub Issue', async () => {
    const fetchSpy = mockJsonOk();

    await headhunterItemAction('requeue', {
      platform: 'github',
      project_path: 'org/issue-repo',
      item_number: 88,
      is_issue: true,
    });

    expect(fetchSpy).toHaveBeenCalledWith(
      '/queue/headhunter/items/requeue',
      expect.objectContaining({ method: 'POST' }),
    );
    const sentBody = JSON.parse(String((fetchSpy.mock.calls[0][1] as RequestInit).body));
    expect(sentBody).toEqual({
      platform: 'github',
      owner: 'org',
      repo: 'issue-repo',
      item_number: 88,
      is_issue: true,
    });
    expect(sentBody).not.toHaveProperty('project_path');
  });
});

describe('api/client getReports (M-12)', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('unwraps {items, next_cursor, has_more} envelope and returns ReportMeta[]', async () => {
    const items: ReportMeta[] = [
      {
        event_id: 'evt-rep-1',
        service: 'darwin-store',
        source: 'aligner',
        domain: 'complicated',
        severity: 'warning',
        turns: 4,
        reason: 'OOMKilled',
        closed_at: '2026-12-14T12:00:00Z',
        indexed_at: 1765713600,
      },
    ];
    const envelope: ReportSearchResponse = {
      items,
      next_cursor: '1765713600:evt-rep-1',
      has_more: true,
    };
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify(envelope), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    );

    const result = await getReports(25, 10, 'darwin-store');

    expect(fetchSpy).toHaveBeenCalledWith(
      '/reports/list?limit=25&offset=10&service=darwin-store',
      expect.objectContaining({
        headers: expect.objectContaining({ 'Content-Type': 'application/json' }),
      }),
    );
    expect(result).toEqual(items);
  });

  it('uses default limit/offset and omits service when omitted', async () => {
    const envelope: ReportSearchResponse = {
      items: [],
      next_cursor: null,
      has_more: false,
    };
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify(envelope), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    );

    const result = await getReports();

    expect(fetchSpy).toHaveBeenCalledWith(
      '/reports/list?limit=50&offset=0',
      expect.anything(),
    );
    expect(result).toEqual([]);
  });
});

describe('api/client createChatEvent scope header override', () => {
  afterEach(() => {
    setTokenGetter(() => null);
    setScopeHeaderGetter(null);
    vi.restoreAllMocks();
  });

  it('overrides X-Darwin-Scope from global to private while preserving Authorization when creating a chat event', async () => {
    setTokenGetter(() => 'secret-jwt');
    setScopeHeaderGetter(() => ({ 'X-Darwin-Scope': 'global', 'X-Darwin-Team': 'stale-team' }));
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify({ event_id: 'evt-chat-1', status: 'created' }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    );

    await createChatEvent('Hello from global view', 'general');

    expect(fetchSpy).toHaveBeenCalledWith(
      '/chat/',
      expect.objectContaining({
        method: 'POST',
        headers: expect.objectContaining({
          'Content-Type': 'application/json',
          Authorization: 'Bearer secret-jwt',
          'X-Darwin-Scope': 'private',
        }),
      }),
    );
  });

  it('preserves Authorization, X-Darwin-Scope=team, and X-Darwin-Team when creating a chat event in team scope', async () => {
    setTokenGetter(() => 'secret-jwt');
    setScopeHeaderGetter(() => ({ 'X-Darwin-Scope': 'team', 'X-Darwin-Team': 'alpha' }));
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify({ event_id: 'evt-chat-2', status: 'created' }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    );

    await createChatEvent('Hello from team view', 'general');

    expect(fetchSpy).toHaveBeenCalledWith(
      '/chat/',
      expect.objectContaining({
        method: 'POST',
        headers: expect.objectContaining({
          'Content-Type': 'application/json',
          Authorization: 'Bearer secret-jwt',
          'X-Darwin-Scope': 'team',
          'X-Darwin-Team': 'alpha',
        }),
      }),
    );
  });
});

describe('api/client getCognitiveTopology (T-15a)', () => {
  afterEach(() => {
    setTokenGetter(() => null);
    vi.restoreAllMocks();
  });

  const mockTopology: CognitiveTopologyResponse = {
    nodes: [], edges: [], communities: [],
    stats: { node_count: 0, edge_count: 0, community_count: 0, kg_degraded: false, cache_hit: false },
    kg_degraded: false, days: 30, generated_at: 123
  };

  it('T-15a.1: default getCognitiveTopology calls /api/cognitive-graph/topology without query params', async () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify(mockTopology), { status: 200, headers: { 'Content-Type': 'application/json' } })
    );
    
    await getCognitiveTopology();
    expect(fetchSpy).toHaveBeenCalledWith('/api/cognitive-graph/topology', expect.objectContaining({
      headers: expect.objectContaining({ 'Content-Type': 'application/json' })
    }));
  });

  it('T-15a.2: getCognitiveTopology appends days and include_events query params', async () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify(mockTopology), { status: 200, headers: { 'Content-Type': 'application/json' } })
    );
    
    await getCognitiveTopology({ days: 90, includeEvents: false });
    expect(fetchSpy).toHaveBeenCalledWith('/api/cognitive-graph/topology?days=90&include_events=false', expect.objectContaining({
      headers: expect.objectContaining({ 'Content-Type': 'application/json' })
    }));
  });

  it('T-15a.3: propagates Authorization header and AbortSignal', async () => {
    setTokenGetter(() => 'secret-jwt');
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify(mockTopology), { status: 200, headers: { 'Content-Type': 'application/json' } })
    );
    const controller = new AbortController();
    await getCognitiveTopology({ signal: controller.signal });
    expect(fetchSpy).toHaveBeenCalledWith('/api/cognitive-graph/topology', expect.objectContaining({
      headers: expect.objectContaining({ Authorization: 'Bearer secret-jwt', 'Content-Type': 'application/json' }),
      signal: controller.signal
    }));
  });

  it('T-15a.4: throws ApiError on error', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: 'Not Found' }), { status: 404, headers: { 'Content-Type': 'application/json' } })
    );
    
    let caught: unknown;
    try {
      await getCognitiveTopology();
    } catch (e) {
      caught = e;
    }
    expect(caught).toBeInstanceOf(ApiError);
    expect((caught as ApiError).status).toBe(404);
  });
});

describe('api/client dispatchOpsError 409 code & metadata preservation (Step 5, T-6)', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  const captureOpsError = (err: unknown, eventId: string) => {
    let captured: Record<string, unknown> | undefined;
    const handler = (e: Event) => {
      captured = (e as CustomEvent<Record<string, unknown>>).detail;
    };
    window.addEventListener('darwin:opsError', handler);
    try {
      dispatchOpsError(err, eventId);
    } finally {
      window.removeEventListener('darwin:opsError', handler);
    }
    return captured;
  };

  it('Given HTTP 409 sha_drift with live_sha and approval_requested_sha, When dispatchOpsError runs, Then preserves sha_drift kind and SHA metadata instead of collapsing to closed', () => {
    const err = new ApiError(409, 'Conflict', '/queue/evt-drift/decision', 'HEAD SHA changed', {
      code: 'sha_drift',
      detail: 'HEAD SHA changed',
      live_sha: '2222222222222222',
      approval_requested_sha: '1111111111111111',
    });

    const detail = captureOpsError(err, 'evt-drift');
    expect(detail).toBeDefined();
    expect(detail?.eventId).toBe('evt-drift');
    expect(detail?.kind).toBe('sha_drift');
    expect(detail?.message).toBe('HEAD SHA changed');
    expect(detail?.liveSha ?? detail?.live_sha).toBe('2222222222222222');
    expect(detail?.approvalRequestedSha ?? detail?.approval_requested_sha).toBe('1111111111111111');
  });

  it('Given HTTP 409 sha_unresolvable, When dispatchOpsError runs, Then preserves sha_unresolvable kind and requested SHA metadata', () => {
    const err = new ApiError(409, 'Conflict', '/queue/evt-unres/decision', 'Live HEAD unresolvable', {
      code: 'sha_unresolvable',
      detail: 'Live HEAD unresolvable',
      approval_requested_sha: '1111111111111111',
    });

    const detail = captureOpsError(err, 'evt-unres');
    expect(detail).toBeDefined();
    expect(detail?.kind).toBe('sha_unresolvable');
    expect(detail?.approvalRequestedSha ?? detail?.approval_requested_sha).toBe('1111111111111111');
  });

  it('Given HTTP 409 closed or codeless 409, When dispatchOpsError runs, Then emits closed kind', () => {
    const closedErr = new ApiError(409, 'Conflict', '/queue/evt-c/decision', 'Event closed', { code: 'closed' });
    const plainErr = new ApiError(409, 'Conflict', '/queue/evt-p/decision', 'Conflict');

    expect(captureOpsError(closedErr, 'evt-c')?.kind).toBe('closed');
    expect(captureOpsError(plainErr, 'evt-p')?.kind).toBe('closed');
  });
});
