// BlackBoard/ui/src/components/TokenUtilizationPage.test.tsx
import { render, screen, within, waitFor, fireEvent } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { beforeEach, afterEach, describe, it, expect, vi } from 'vitest';
import type { ReactNode } from 'react';
import TokenUtilizationPage from './TokenUtilizationPage';
import * as apiClient from '../api/client';
import { setTokenGetter } from '../api/client';
import type { FlowSnapshot } from '../api/types';

vi.mock('recharts', async (importOriginal) => {
  const actual = await importOriginal<typeof import('recharts')>();
  return {
    ...actual,
    ResponsiveContainer: ({ children }: { children: ReactNode }) => <div style={{ width: 600, height: 120 }}>{children}</div>,
    LineChart: ({ children }: { children: ReactNode }) => <div>{children}</div>,
  };
});

vi.mock('../hooks/useFlowHistory', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../hooks/useFlowHistory')>()),
  useFlowHistory: vi.fn(),
}));
import { useFlowHistory } from '../hooks/useFlowHistory';

const mockUseWorkspaceScope = vi.fn();
vi.mock('../contexts/WorkspaceScopeContext', () => ({
  useWorkspaceScope: () => mockUseWorkspaceScope(),
}));

type FlowHistoryResult = ReturnType<typeof useFlowHistory>;

function mockFlowHistory(partial: Partial<FlowHistoryResult>) {
  vi.mocked(useFlowHistory).mockReturnValue({
    data: [],
    isLoading: false,
    error: null,
    refetch: vi.fn(),
    ...partial,
  } as FlowHistoryResult);
}

function makeSnapshot(overrides: Partial<FlowSnapshot> = {}): FlowSnapshot {
  return {
    timestamp: 1_700_000_000, queue_depth: 1, active_events: 4, deferred_events: 1,
    waiting_approval_events: 0, headhunter_pending: 0, aligner_pending: 0, jenkins_pending: 0,
    jenkins_breaker_open: false, jenkins_view_unhealthy: false, wip_used: 5, wip_cap: 20,
    wip_utilization_pct: 25, wip_available: 15, busy_agents: 2, idle_agents: 1,
    active_subscriptions: 3, avg_event_age_sec: 12, avg_reconcile_ms: 8.5,
    reconcile_count_delta: 5, error_count_delta: 0, token_input_delta: 1000,
    token_output_delta: 200, token_thinking_delta: 500, token_cached_delta: 300,
    token_tool_use_delta: 0, token_total_delta: 2000, token_calls_delta: 2,
    token_total_cumulative: 100_000, ...overrides,
  };
}

function renderPage() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <TokenUtilizationPage />
    </QueryClientProvider>,
  );
}

describe('TokenUtilizationPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    mockUseWorkspaceScope.mockReturnValue({ queryScopeKey: undefined });
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false }));
  });

  afterEach(() => {
    setTokenGetter(() => null);
    localStorage.clear();
    vi.unstubAllGlobals();
  });

  it('renders correctly with populated FlowSnapshot entries (calculates aggregate and Brain hit percentages)', () => {
    mockFlowHistory({
      data: [
        makeSnapshot({
          token_input_delta: 1000,
          token_cached_delta: 600,
          brain_token_input_delta: 1000,
          brain_token_cached_delta: 900,
        }),
      ],
    });

    renderPage();
    
    expect(screen.getByText('60.0% hit (Brain: 90.0%)')).toBeInTheDocument();
  });

  it('handles pre-rollout/partial entries gracefully (undefined brain tokens)', () => {
    mockFlowHistory({
      data: [
        makeSnapshot({
          token_input_delta: 1000,
          token_cached_delta: undefined,
          brain_token_input_delta: undefined,
          brain_token_cached_delta: undefined,
        }),
      ],
    });

    renderPage();
    
    expect(screen.getByText('0.0% hit (Brain: 0.0%)')).toBeInTheDocument();
  });

  it('handles zero-input snapshots safely (avoids division by zero/NaN)', () => {
    mockFlowHistory({
      data: [
        makeSnapshot({
          token_input_delta: 0,
          token_cached_delta: 0,
          brain_token_input_delta: 0,
          brain_token_cached_delta: 0,
        }),
      ],
    });

    renderPage();
    
    expect(screen.getByText('0.0% hit (Brain: 0.0%)')).toBeInTheDocument();
  });

  it('handles loading state', () => {
    mockFlowHistory({
      data: [],
      isLoading: true,
    });

    const { container } = renderPage();
    expect(container.querySelector('.animate-pulse')).toBeInTheDocument();
  });

  it('handles error state', () => {
    mockFlowHistory({
      data: [],
      error: new Error('Failed to fetch'),
    });

    renderPage();
    expect(screen.getByText(/Token data unavailable/)).toBeInTheDocument();
  });

  it('handles empty snapshot state', () => {
    mockFlowHistory({
      data: [],
    });

    renderPage();
    expect(screen.getByText('Token Utilization')).toBeInTheDocument();
    expect(screen.getByRole('group', { name: 'Time range' })).toBeInTheDocument();
    expect(screen.getByText('Collecting data... first snapshot in ~60s.')).toBeInTheDocument();
  });

  it('T-23: renders Claude Tokens and Sidecar Tokens SparkCards plus By Pool & By Caller breakdown card', async () => {
    setTokenGetter(() => 'test-bearer-jwt');
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        pools: {
          vertex_gemini: { tokens_used_60s: 350_000, tpm_limit: 3_500_000, utilization_pct: 10.0 },
          vertex_claude: { tokens_used_60s: 800_000, tpm_limit: 2_000_000, utilization_pct: 40.0 },
        },
        callers: {
          brain: { total_tokens: 350_000, calls: 4 },
          'sidecar:claude': { total_tokens: 800_000, calls: 2 },
        },
        teams: {
          'team-alpha': { total_tokens: 150_000, calls: 1 },
        },
      }),
    });
    vi.stubGlobal('fetch', fetchMock);

    mockFlowHistory({
      data: [
        makeSnapshot({
          token_input_delta: 1000,
          token_cached_delta: 600,
          claude_token_total_delta: 1200,
          sidecar_token_total_delta: 800,
        } as Partial<FlowSnapshot>),
      ],
    });

    renderPage();

    expect(screen.getByText('Claude Tokens')).toBeInTheDocument();
    expect(screen.getByText('in-process + sidecar:claude')).toBeInTheDocument();
    expect(screen.getByText('1.2K')).toBeInTheDocument();
    expect(screen.getByText('1.2K total')).toBeInTheDocument();
    expect(screen.getByText('Sidecar Tokens')).toBeInTheDocument();
    expect(screen.getByText('sidecar:agy + sidecar:claude')).toBeInTheDocument();
    expect(screen.getByText('800')).toBeInTheDocument();
    expect(screen.getByText('800 total')).toBeInTheDocument();

    const breakdownCard = await screen.findByTestId('telemetry-breakdown-card');
    expect(breakdownCard).toBeInTheDocument();
    const breakdown = within(breakdownCard);
    expect(breakdown.getByText('By Pool & By Caller')).toBeInTheDocument();
    expect(breakdown.getByText(/vertex_gemini/)).toBeInTheDocument();
    expect(breakdown.getByText('350.0K / 3.5M (10.0%)')).toBeInTheDocument();
    expect(breakdown.getByText(/vertex_claude/)).toBeInTheDocument();
    expect(breakdown.getByText('800.0K / 2.0M (40.0%)')).toBeInTheDocument();
    expect(breakdown.getByText(/brain/)).toBeInTheDocument();
    expect(breakdown.getByText('350.0K (4)')).toBeInTheDocument();
    expect(breakdown.getByText(/sidecar:claude/)).toBeInTheDocument();
    expect(breakdown.getByText('800.0K (2)')).toBeInTheDocument();
    expect(breakdown.getByText(/team-alpha/)).toBeInTheDocument();
    expect(breakdown.getByText('150.0K (1)')).toBeInTheDocument();

    expect(fetchMock).toHaveBeenCalledWith(
      '/telemetry/llm',
      expect.objectContaining({
        headers: expect.objectContaining({
          Authorization: 'Bearer test-bearer-jwt',
        }),
      }),
    );
  });

  it('T-23: stays fail-open when /telemetry/llm fetch rejects', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('network down')));
    mockFlowHistory({
      data: [makeSnapshot({ claude_token_total_delta: 100, sidecar_token_total_delta: 50 } as Partial<FlowSnapshot>)],
    });

    renderPage();
    expect(screen.getByText('Total Tokens')).toBeInTheDocument();
    expect(screen.getByText('Claude Tokens')).toBeInTheDocument();
    expect(screen.getByText('Sidecar Tokens')).toBeInTheDocument();
  });

  it('T-6: exports getTokenRollup and renders 7d hit-rate table with breakeven highlighting, N/A badge, zero-input 0.0%, and optional cache_control omitted cleanly', async () => {
    expect(typeof (apiClient as Record<string, unknown>).getTokenRollup).toBe('function');

    setTokenGetter(() => 'test-bearer-jwt');
    const rollupPayload = {
      hours: 168,
      breakeven_hit_pct: 20.83,
      rows: [
        {
          caller: 'archivist',
          model: 'gemini-4-argon',
          provider: 'vertex_gemini',
          input_tokens: 1000,
          cached_tokens: 100,
          output_tokens: 50,
          thinking_tokens: 0,
          total_tokens: 1050,
          calls: 2,
          cache_hit_pct: 10.0,
          breakeven_applicable: true,
          below_breakeven: true,
        },
        {
          caller: 'archivist',
          model: 'claude-sonnet-5',
          provider: 'vertex_claude',
          input_tokens: 2000,
          cached_tokens: 100,
          output_tokens: 80,
          thinking_tokens: 0,
          total_tokens: 2080,
          calls: 3,
          cache_hit_pct: 5.0,
          breakeven_applicable: false,
          below_breakeven: null,
        },
        {
          caller: 'brain',
          model: 'gemini-4-neon',
          provider: 'vertex_gemini',
          input_tokens: 1000,
          cached_tokens: 500,
          output_tokens: 40,
          thinking_tokens: 0,
          total_tokens: 1040,
          calls: 4,
          cache_hit_pct: 50.0,
          breakeven_applicable: true,
          below_breakeven: false,
        },
        {
          caller: 'aligner',
          model: 'gemini-4-argon',
          provider: 'vertex_gemini',
          input_tokens: 0,
          cached_tokens: 0,
          output_tokens: 0,
          thinking_tokens: 0,
          total_tokens: 0,
          calls: 1,
          cache_hit_pct: 0.0,
          breakeven_applicable: true,
          below_breakeven: true,
        },
      ],
    };

    const fetchMock = vi.fn().mockImplementation(async (url: string) => {
      if (url.startsWith('/telemetry/tokens')) {
        return { ok: true, json: async () => rollupPayload };
      }
      return { ok: false };
    });
    vi.stubGlobal('fetch', fetchMock);

    mockFlowHistory({
      data: [makeSnapshot()],
    });

    renderPage();

    const tableCard = await screen.findByTestId('token-rollup-7d');
    const view = within(tableCard);

    expect(view.getAllByText('gemini-4-argon').length).toBeGreaterThanOrEqual(2);
    expect(view.getByText('claude-sonnet-5')).toBeInTheDocument();
    expect(view.getByText('gemini-4-neon')).toBeInTheDocument();
    expect(view.getAllByText('vertex_gemini').length).toBeGreaterThanOrEqual(3);
    expect(view.getByText('vertex_claude')).toBeInTheDocument();
    expect(view.getByText('10.0%')).toBeInTheDocument();
    expect(view.getByText('50.0%')).toBeInTheDocument();
    expect(view.getByText('0.0%')).toBeInTheDocument();
    expect(view.queryByText(/NaN/)).not.toBeInTheDocument();

    // Isolated archivist Gemini row highlighted below 20.83%; Claude row gets N/A badge and is NOT highlighted
    const gemRow = view.getByText('10.0%').closest('tr');
    const cldRow = view.getByText('claude-sonnet-5').closest('tr');
    const brainRow = view.getByText('gemini-4-neon').closest('tr');
    const alignerRow = view.getByText('0.0%').closest('tr');
    expect(gemRow).not.toBeNull();
    expect(cldRow).not.toBeNull();
    expect(brainRow).not.toBeNull();
    expect(alignerRow).not.toBeNull();
    expect(gemRow?.getAttribute('data-below-breakeven')).toBe('true');
    expect(within(gemRow as HTMLElement).getByText('Below')).toBeInTheDocument();
    expect(brainRow?.getAttribute('data-below-breakeven')).toBe('false');
    expect(within(brainRow as HTMLElement).getByText('OK')).toBeInTheDocument();
    expect(cldRow?.getAttribute('data-below-breakeven')).not.toBe('true');
    expect(within(cldRow as HTMLElement).getByText('N/A')).toBeInTheDocument();
    expect(within(alignerRow as HTMLElement).getByText('0.0%')).toBeInTheDocument();

    // Optional cache_control? omitted cleanly pre-PR-2
    expect(view.queryByTestId('cache-control-latch-badges')).not.toBeInTheDocument();

    expect(fetchMock).toHaveBeenCalledWith(
      '/telemetry/tokens?hours=168',
      expect.objectContaining({
        headers: expect.objectContaining({
          Authorization: 'Bearer test-bearer-jwt',
        }),
      }),
    );
  });

  it('renders cache_control latch badges and th scope attributes correctly', async () => {
    setTokenGetter(() => 'test-bearer-jwt');
    const rollupPayload = {
      hours: 168,
      breakeven_hit_pct: 20.83,
      rows: [],
      cache_control: {
        scope: 'process',
        policy: 'auto',
        mode: 'OFF',
        entries: {
          'global|gemini-4-argon': { state: 'open', latched_until: 1700003600, last_error_ts: 1700000000, retry_count: 1 },
          'us-central1|gemini-4-carbon': { state: 'half_open', latched_until: null, last_error_ts: null, retry_count: 0 },
        },
      },
    };

    const fetchMock = vi.fn().mockImplementation(async (url: string) => {
      if (url.startsWith('/telemetry/tokens')) {
        return { ok: true, json: async () => rollupPayload };
      }
      return { ok: false };
    });
    vi.stubGlobal('fetch', fetchMock);

    mockFlowHistory({
      data: [makeSnapshot()],
    });

    renderPage();

    const badges = await screen.findByTestId('cache-control-latch-badges');
    expect(badges).toBeInTheDocument();
    
    expect(within(badges).getByText('global|gemini-4-argon: open')).toBeInTheDocument();
    expect(within(badges).getByText('us-central1|gemini-4-carbon: half_open')).toBeInTheDocument();

    const ths = screen.getAllByRole('columnheader');
    expect(ths).toHaveLength(8);
    ths.forEach(th => {
      expect(th.getAttribute('scope')).toBe('col');
    });
  });

  it('handles unmount safely without state updates on pending requests', async () => {
    let resolveLlm: (val?: unknown) => void;
    let resolveTokens: (val?: unknown) => void;

    const fetchMock = vi.fn().mockImplementation(async (url: string) => {
      if (url.startsWith('/telemetry/llm')) {
        return new Promise(resolve => {
          resolveLlm = () => resolve({ ok: true, json: async () => ({}) });
        });
      }
      if (url.startsWith('/telemetry/tokens')) {
        return new Promise(resolve => {
          resolveTokens = () => resolve({ ok: true, json: async () => ({ hours: 168, breakeven_hit_pct: 20, rows: [] }) });
        });
      }
      return { ok: false };
    });
    vi.stubGlobal('fetch', fetchMock);

    mockFlowHistory({
      data: [makeSnapshot()],
    });

    const consoleErrorSpy = vi.spyOn(console, 'error').mockImplementation(() => {});
    const consoleWarnSpy = vi.spyOn(console, 'warn').mockImplementation(() => {});

    const { unmount } = renderPage();
    
    unmount();
    
    resolveLlm!(null);
    resolveTokens!(null);
    
    await new Promise(resolve => setTimeout(resolve, 0));
    
    expect(consoleErrorSpy).not.toHaveBeenCalled();
    expect(consoleWarnSpy).not.toHaveBeenCalled();

    consoleErrorSpy.mockRestore();
    consoleWarnSpy.mockRestore();
  });

  it('clicks Retry button to call refetch() when flow history errors', () => {
    const refetch = vi.fn();
    mockFlowHistory({ data: undefined, error: new Error('boom'), refetch });
    renderPage();
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(refetch).toHaveBeenCalledTimes(1);
  });

  it('T-6: stays fail-open when /telemetry/tokens rejects', async () => {
    const fetchMock = vi.fn().mockImplementation(async (url: string) => {
      if (url.startsWith('/telemetry/tokens')) {
        throw new Error('tokens unavailable');
      }
      return { ok: false };
    });
    vi.stubGlobal('fetch', fetchMock);
    mockFlowHistory({
      data: [makeSnapshot()],
    });

    renderPage();
    await waitFor(() => {
      expect(screen.getByText('Total Tokens')).toBeInTheDocument();
      expect(screen.queryByTestId('token-rollup-7d')).not.toBeInTheDocument();
    });
  });

  it('stays fail-open on malformed /telemetry/tokens payload without caching null as healthy', async () => {
    const fetchMock = vi.fn().mockImplementation(async (url: string) => {
      if (url.startsWith('/telemetry/tokens')) {
        return { ok: true, json: async () => ({ rows: 'bad', breakeven_hit_pct: 'nope' }) };
      }
      return { ok: false };
    });
    vi.stubGlobal('fetch', fetchMock);
    mockFlowHistory({ data: [makeSnapshot()] });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <TokenUtilizationPage />
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith('/telemetry/tokens?hours=168', expect.any(Object));
    });
    expect(screen.getByText('Total Tokens')).toBeInTheDocument();
    expect(screen.queryByTestId('token-rollup-7d')).not.toBeInTheDocument();
    const rollupQuery = qc.getQueryCache().find({ queryKey: ['token-rollup', 168] });
    expect(rollupQuery?.state.status).toBe('error');
    expect(rollupQuery?.state.data).toBeUndefined();
  });

  it('isolates /telemetry/llm and /telemetry/tokens cache across workspace scope switches', async () => {
    let activeScope = 'team:alpha';
    mockUseWorkspaceScope.mockImplementation(() => ({ queryScopeKey: activeScope }));
    const fetchMock = vi.fn().mockImplementation(async (url: string) => {
      if (url.startsWith('/telemetry/llm')) {
        return {
          ok: true,
          json: async () => ({
            pools: {},
            callers: { [activeScope === 'team:alpha' ? 'alpha-caller' : 'beta-caller']: { total_tokens: 100, calls: 1 } },
          }),
        };
      }
      if (url.startsWith('/telemetry/tokens')) {
        return { ok: true, json: async () => ({ hours: 168, breakeven_hit_pct: 20, rows: [] }) };
      }
      return { ok: false };
    });
    vi.stubGlobal('fetch', fetchMock);
    mockFlowHistory({ data: [makeSnapshot()] });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const { rerender } = render(
      <QueryClientProvider client={qc}>
        <TokenUtilizationPage />
      </QueryClientProvider>,
    );

    expect(await screen.findByText('alpha-caller')).toBeInTheDocument();

    activeScope = 'team:beta';
    rerender(
      <QueryClientProvider client={qc}>
        <TokenUtilizationPage />
      </QueryClientProvider>,
    );

    expect(await screen.findByText('beta-caller')).toBeInTheDocument();
    expect(screen.queryByText('alpha-caller')).not.toBeInTheDocument();
  });

  it('surfaces RefreshErrorBanner when optional telemetry queries fail and retries both on click', async () => {
    let shouldFail = true;
    const fetchMock = vi.fn().mockImplementation(async (url: string) => {
      if (shouldFail) {
        return { ok: false, status: 503 };
      }
      if (url.startsWith('/telemetry/llm')) {
        return {
          ok: true,
          json: async () => ({ pools: {}, callers: { brain: { total_tokens: 100, calls: 1 } } }),
        };
      }
      if (url.startsWith('/telemetry/tokens')) {
        return {
          ok: true,
          json: async () => ({ hours: 168, breakeven_hit_pct: 20, rows: [] }),
        };
      }
      return { ok: false };
    });
    vi.stubGlobal('fetch', fetchMock);
    mockFlowHistory({ data: [makeSnapshot()] });

    renderPage();

    const alert = await screen.findByRole('alert');
    expect(alert.textContent).toContain('Failed to refresh detailed telemetry.');
    expect(screen.getByText('Total Tokens')).toBeInTheDocument();

    const callsBeforeRetry = fetchMock.mock.calls.length;
    shouldFail = false;
    fireEvent.click(within(alert).getByRole('button', { name: 'Retry' }));

    await waitFor(() => {
      expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    });
    const retryUrls = fetchMock.mock.calls.slice(callsBeforeRetry).map(([u]) => String(u));
    expect(retryUrls.some((u) => u.startsWith('/telemetry/llm'))).toBe(true);
    expect(retryUrls.some((u) => u.startsWith('/telemetry/tokens'))).toBe(true);
  });
});
