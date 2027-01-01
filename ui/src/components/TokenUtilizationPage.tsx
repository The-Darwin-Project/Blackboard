// BlackBoard/ui/src/components/TokenUtilizationPage.tsx
// @ai-rules:
// 1. [Pattern]: Uses shared SparkCard (mode="rms"), TimeRangePicker, and EmptyErrorState primitives.
// 2. [Pattern]: Combines FlowSnapshot SparkCards with fail-open TanStack Query calls for
//    GET /telemetry/llm (By Pool & By Caller) and GET /telemetry/tokens (7d cache rollup).
// 3. [Pattern]: Query keys scoped via scopedKey(..., queryScopeKey) for IAM workspace isolation.
import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { getLlmTelemetry, getTokenRollup } from '../api/client';
import { FLOW_TIME_RANGES, useFlowHistory } from '../hooks/useFlowHistory';
import { useWorkspaceScope } from '../contexts/WorkspaceScopeContext';
import { scopedKey } from '../utils/workspaceScope';
import { formatTokenCount } from '../utils/formatTokens';
import type { HourlyTokenRollupResponse, LlmTelemetryBreakdown } from '../api/types';
import SparkCard from './ui/SparkCard';
import TimeRangePicker from './ui/TimeRangePicker';
import { EmptyState, ErrorState, LoadingSkeleton } from './ui/EmptyErrorState';
import RefreshErrorBanner from './ui/RefreshErrorBanner';

const formatCalls = (v: number): string => String(Math.round(v));

export default function TokenUtilizationPage() {
  const [rangeIdx, setRangeIdx] = useState(0);
  const { queryScopeKey } = useWorkspaceScope();
  const range = FLOW_TIME_RANGES[rangeIdx];
  const { data, isLoading, error, refetch } = useFlowHistory(range.seconds);
  const snapshotsReady = !isLoading && !error && (data?.length ?? 0) > 0;

  const { data: breakdown = null, isError: llmError, refetch: refetchLlm } = useQuery({
    queryKey: scopedKey(['telemetry-llm'], queryScopeKey),
    queryFn: async (): Promise<LlmTelemetryBreakdown> => {
      const json = await getLlmTelemetry();
      if (!json || typeof json !== 'object' || Array.isArray(json)) {
        throw new Error('Invalid LLM telemetry payload');
      }
      return json;
    },
    enabled: snapshotsReady,
    retry: false,
    refetchInterval: 30_000,
    staleTime: 15_000,
  });

  const { data: rollup = null, isError: rollupError, refetch: refetchRollup } = useQuery({
    queryKey: scopedKey(['token-rollup', 168], queryScopeKey),
    queryFn: async (): Promise<HourlyTokenRollupResponse> => {
      const json = await getTokenRollup(168);
      if (
        !json ||
        typeof json !== 'object' ||
        Array.isArray(json) ||
        !Array.isArray(json.rows) ||
        typeof json.breakeven_hit_pct !== 'number'
      ) {
        throw new Error('Invalid token rollup payload');
      }
      return json;
    },
    enabled: snapshotsReady,
    retry: false,
    refetchInterval: 60_000,
    staleTime: 30_000,
  });

  if (error) {
    return (
      <div className="h-full overflow-y-auto p-6">
        <ErrorState
          message="Token data unavailable."
          onRetry={() => void refetch()}
        />
      </div>
    );
  }

  if (isLoading) {
    return (
      <div className="h-full overflow-y-auto p-6">
        <LoadingSkeleton rows={6} heightClass="h-24" label="Loading token utilization…" />
      </div>
    );
  }

  const snapshots = data ?? [];
  if (snapshots.length === 0) {
    return (
      <div className="h-full overflow-y-auto p-6 space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-lg font-semibold text-text-primary">Token Utilization</h2>
          <TimeRangePicker ranges={FLOW_TIME_RANGES} activeIndex={rangeIdx} onChange={setRangeIdx} />
        </div>
        <EmptyState message="Collecting data... first snapshot in ~60s." />
      </div>
    );
  }

  const cumTotal = snapshots[snapshots.length - 1].token_total_cumulative ?? 0;
  const totalInput = snapshots.reduce((a, s) => a + (s.token_input_delta ?? 0), 0);
  const totalCached = snapshots.reduce((a, s) => a + (s.token_cached_delta ?? 0), 0);
  const brainInput = snapshots.reduce((a, s) => a + (s.brain_token_input_delta ?? 0), 0);
  const brainCached = snapshots.reduce((a, s) => a + (s.brain_token_cached_delta ?? 0), 0);
  const cacheHitPct = totalInput > 0 ? ((totalCached / totalInput) * 100).toFixed(1) : '0.0';
  const brainHitPct = brainInput > 0 ? ((brainCached / brainInput) * 100).toFixed(1) : '0.0';

  return (
    <div className="h-full overflow-y-auto p-6 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold text-text-primary">Token Utilization</h2>
          <p className="text-sm text-text-muted mt-0.5">
            Cumulative since boot: <span className="font-mono text-text-secondary">{formatTokenCount(cumTotal)}</span>
          </p>
        </div>
        <TimeRangePicker ranges={FLOW_TIME_RANGES} activeIndex={rangeIdx} onChange={setRangeIdx} />
      </div>

      {(llmError || rollupError) && (
        <RefreshErrorBanner
          message="Failed to refresh detailed telemetry. Showing available metrics."
          onRetry={() => {
            void refetchLlm();
            void refetchRollup();
          }}
        />
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        <SparkCard title="Total Tokens" data={snapshots} dataKey="token_total_delta" color="#60a5fa" mode="rms" formatValue={formatTokenCount} />
        <SparkCard title="Input Tokens" data={snapshots} dataKey="token_input_delta" color="#34d399" mode="rms" formatValue={formatTokenCount} />
        <SparkCard title="Output Tokens" data={snapshots} dataKey="token_output_delta" color="#f472b6" mode="rms" formatValue={formatTokenCount} />
        <SparkCard title="Thinking Tokens" data={snapshots} dataKey="token_thinking_delta" color="#a78bfa" mode="rms" formatValue={formatTokenCount} />
        <SparkCard
          title="Cached Tokens"
          data={snapshots}
          dataKey="token_cached_delta"
          color="#fbbf24"
          mode="rms"
          formatValue={formatTokenCount}
          subtitle={`${cacheHitPct}% hit (Brain: ${brainHitPct}%)`}
        />
        <SparkCard title="LLM Calls" data={snapshots} dataKey="token_calls_delta" color="#fb923c" mode="rms" formatValue={formatCalls} />
        <SparkCard
          title="Claude Tokens"
          data={snapshots}
          dataKey="claude_token_total_delta"
          color="#e879f9"
          mode="rms"
          formatValue={formatTokenCount}
          subtitle="in-process + sidecar:claude"
        />
        <SparkCard
          title="Sidecar Tokens"
          data={snapshots}
          dataKey="sidecar_token_total_delta"
          color="#38bdf8"
          mode="rms"
          formatValue={formatTokenCount}
          subtitle="sidecar:agy + sidecar:claude"
        />
      </div>

      {breakdown && (
        <div className="bg-bg-secondary border border-border rounded-lg p-4 space-y-3" data-testid="telemetry-breakdown-card">
          <h3 className="text-sm font-medium text-text-primary">By Pool &amp; By Caller</h3>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs font-mono">
            <div>
              <div className="text-text-muted mb-1">Pools (60s)</div>
              {Object.entries(breakdown.pools ?? {}).map(([pool, stats]) => (
                <div key={pool} className="flex justify-between py-0.5 text-text-secondary">
                  <span>{pool}</span>
                  <span>{formatTokenCount(stats.tokens_used_60s ?? 0)} / {formatTokenCount(stats.tpm_limit ?? 0)} ({(stats.utilization_pct ?? 0).toFixed(1)}%)</span>
                </div>
              ))}
            </div>
            <div>
              <div className="text-text-muted mb-1">Callers (since boot)</div>
              {Object.entries(breakdown.callers ?? {}).map(([caller, stats]) => (
                <div key={caller} className="flex justify-between py-0.5 text-text-secondary">
                  <span>{caller}</span>
                  <span>{formatTokenCount(stats.total_tokens ?? 0)} ({stats.calls ?? 0})</span>
                </div>
              ))}
            </div>
            {breakdown.teams && Object.keys(breakdown.teams).length > 0 && (
              <div>
                <div className="text-text-muted mb-1">Teams</div>
                {Object.entries(breakdown.teams).map(([team, stats]) => (
                  <div key={team} className="flex justify-between py-0.5 text-text-secondary">
                    <span>{team}</span>
                    <span>{formatTokenCount(stats.total_tokens ?? 0)} ({stats.calls ?? 0})</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {rollup && (
        <div className="bg-bg-secondary border border-border rounded-lg p-4 space-y-3" data-testid="token-rollup-7d">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <h3 className="text-sm font-medium text-text-primary">
              7d Cache Hit Rate <span className="text-xs text-text-muted font-mono">(break-even: {rollup.breakeven_hit_pct.toFixed(2)}%)</span>
            </h3>
            {rollup.cache_control && rollup.cache_control.entries && typeof rollup.cache_control.entries === 'object' && !Array.isArray(rollup.cache_control.entries) && (
              <div className="flex items-center gap-2 text-[10px] font-mono" data-testid="cache-control-latch-badges">
                {Object.entries(rollup.cache_control.entries).map(([key, entry]) => (
                  <span
                    key={key}
                    className="px-2 py-0.5 rounded border border-border bg-bg-tertiary text-text-secondary"
                  >
                    {key}: {entry.state}
                  </span>
                ))}
              </div>
            )}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs font-mono">
              <thead>
                <tr className="text-left text-text-muted border-b border-border">
                  <th scope="col" className="py-1.5 pr-3">Caller</th>
                  <th scope="col" className="py-1.5 pr-3">Model</th>
                  <th scope="col" className="py-1.5 pr-3">Provider</th>
                  <th scope="col" className="py-1.5 pr-3 text-right">Input</th>
                  <th scope="col" className="py-1.5 pr-3 text-right">Cached</th>
                  <th scope="col" className="py-1.5 pr-3 text-right">Hit %</th>
                  <th scope="col" className="py-1.5 pr-3 text-right">Calls</th>
                  <th scope="col" className="py-1.5 text-right">Break-even</th>
                </tr>
              </thead>
              <tbody>
                {rollup.rows.map((row) => {
                  const hitPct = row.input_tokens > 0 && Number.isFinite(row.cache_hit_pct)
                    ? row.cache_hit_pct.toFixed(1)
                    : '0.0';
                  const isBelow = row.breakeven_applicable && row.below_breakeven === true;
                  return (
                    <tr
                      key={`${row.caller}|${row.model}|${row.provider}`}
                      data-below-breakeven={row.breakeven_applicable ? String(isBelow) : undefined}
                      className={`border-b border-border/50 last:border-b-0 ${isBelow ? 'text-amber-400 bg-amber-500/5' : 'text-text-secondary'}`}
                    >
                      <td className="py-1.5 pr-3">{row.caller}</td>
                      <td className="py-1.5 pr-3">{row.model}</td>
                      <td className="py-1.5 pr-3">{row.provider}</td>
                      <td className="py-1.5 pr-3 text-right">{formatTokenCount(row.input_tokens)}</td>
                      <td className="py-1.5 pr-3 text-right">{formatTokenCount(row.cached_tokens)}</td>
                      <td className="py-1.5 pr-3 text-right">{hitPct}%</td>
                      <td className="py-1.5 pr-3 text-right">{row.calls}</td>
                      <td className="py-1.5 text-right">
                        {row.breakeven_applicable ? (
                          <span>{isBelow ? 'Below' : 'OK'}</span>
                        ) : (
                          <span className="px-1.5 py-0.5 rounded bg-bg-tertiary text-text-muted">N/A</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
