// BlackBoard/ui/src/components/FlowHistoryPage.tsx
// @ai-rules:
// 1. [Pattern]: Uses shared SparkCard, TimeRangePicker, and EmptyErrorState primitives.
// 2. [Pattern]: Time range selector drives useFlowHistory hook (React Query 30s polling).
// 3. [Constraint]: No external ErrorBoundary dep — parent wraps with ErrorBoundary.
// 4. [Gotcha]: Downsampled data has same FlowSnapshot shape — transparent to charts.
/**
 * WIP tab: time-series flow health visualizations.
 */
import { useState } from 'react';
import { useFlowHistory } from '../hooks/useFlowHistory';
import TpmUsagePanel from './TpmUsagePanel';
import SparkCard from './ui/SparkCard';
import TimeRangePicker from './ui/TimeRangePicker';
import { EmptyState, ErrorState, LoadingSkeleton } from './ui/EmptyErrorState';

export const FLOW_TIME_RANGES = [
  { label: '1h', seconds: 3600 },
  { label: '6h', seconds: 21600 },
  { label: '24h', seconds: 86400 },
  { label: '7d', seconds: 604800 },
] as const;

export default function FlowHistoryPage() {
  const [rangeIdx, setRangeIdx] = useState(0);
  const range = FLOW_TIME_RANGES[rangeIdx];
  const { data, isLoading, error, refetch } = useFlowHistory(range.seconds);

  if (error) {
    return (
      <div className="h-full overflow-y-auto p-6">
        <ErrorState
          message="Flow history unavailable."
          onRetry={() => void refetch()}
        />
      </div>
    );
  }

  if (isLoading) {
    return (
      <div className="h-full overflow-y-auto p-6">
        <LoadingSkeleton rows={6} heightClass="h-24" label="Loading flow history…" />
      </div>
    );
  }

  const snapshots = data ?? [];
  const header = (
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h2 className="text-lg font-semibold text-text-primary">Flow Health</h2>
      <TimeRangePicker ranges={FLOW_TIME_RANGES} activeIndex={rangeIdx} onChange={setRangeIdx} />
    </div>
  );

  if (snapshots.length === 0) {
    return (
      <div className="h-full overflow-y-auto p-6 space-y-4">
        {header}
        <EmptyState message="Collecting data... first snapshot in ~60s." />
      </div>
    );
  }

  return (
    <div className="h-full overflow-y-auto p-6 space-y-4">
      {header}

      <TpmUsagePanel snapshots={snapshots} />

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <SparkCard title="Queue Depth" data={snapshots} dataKey="queue_depth" color="#3b82f6" />
        <SparkCard title="Active Events" data={snapshots} dataKey="active_events" color="#22c55e" />
        <SparkCard title="Deferred Events" data={snapshots} dataKey="deferred_events" color="#f59e0b" />
        <SparkCard title="Waiting Approval" data={snapshots} dataKey="waiting_approval_events" color="#f97316" />
        <SparkCard title="WIP Utilization" data={snapshots} dataKey="wip_utilization_pct" color="#14b8a6" unit="%" />
        <SparkCard title="Interactive Sessions" data={snapshots} dataKey="active_user_sessions" color="#a855f7" />
        <SparkCard title="Avg Event Age" data={snapshots} dataKey="avg_event_age_sec" color="#8b5cf6" unit="s" />
        <SparkCard title="Agent Utilization" data={snapshots} dataKey="busy_agents" color="#06b6d4" />
        <SparkCard title="Reconcile Latency" data={snapshots} dataKey="avg_reconcile_ms" color="#ec4899" unit="ms" />
        <SparkCard title="Subscriptions" data={snapshots} dataKey="active_subscriptions" color="#64748b" />
        <SparkCard title="Dispatch Success %" data={snapshots} dataKey="dispatch_success_rate_pct" color="#22c55e" unit="%" />
        <SparkCard title="Spawn Latency" data={snapshots} dataKey="avg_spawn_latency_sec" color="#64748b" unit="s" />
        <SparkCard title="Infra Failures" data={snapshots} dataKey="dispatch_infra_fails" color="#ef4444" />
        <SparkCard title="HH Pending" data={snapshots} dataKey="headhunter_pending" color="#ef4444" />
        <SparkCard title="Aligner Pending" data={snapshots} dataKey="aligner_pending" color="#EF7B4D" />
        <SparkCard title="Jenkins Pending" data={snapshots} dataKey="jenkins_pending" color="#D33833" />
      </div>
    </div>
  );
}
