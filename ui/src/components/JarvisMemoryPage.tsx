// BlackBoard/ui/src/components/JarvisMemoryPage.tsx
// @ai-rules:
// 1. [Pattern]: Page shell following 3-state pattern (loading, empty, populated).
// 2. [Pattern]: Fetches handoff reports + proposals on mount via TanStack Query.
// 3. [Pattern]: Live updates via WebSocket (cortex_handoff_report, cortex_proposal).
// 4. [Constraint]: Timeline cards newest-first. Handoff cards purple, proposal cards amber.
/**
 * JARVIS Memory page -- timeline of session handoff reports and enhancement proposals.
 */
import { useState, useCallback, useMemo, useRef } from 'react';
import { useQuery, useQueryClient, useMutation } from '@tanstack/react-query';
import { Brain, ChevronDown, ChevronRight, X } from 'lucide-react';
import { useWSMessage, useWSReconnect } from '../contexts/WebSocketContext';
import { useWorkspaceScope } from '../contexts/WorkspaceScopeContext';
import { scopedKey } from '../utils/workspaceScope';
import { getHandoffReports, getProposals, dismissProposals } from '../api/client';
import type { HandoffReport, EnhancementProposal } from '../api/client';
import Tabs, { TabPanel, type TabItem } from './ui/Tabs';
import { EmptyState, ErrorState, LoadingSkeleton } from './ui/EmptyErrorState';
import ConfirmDialog from './ui/ConfirmDialog';

type FilterMode = 'all' | 'handoff' | 'proposals';

function formatTime(ts: number): string {
  return new Date(ts * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
}

function formatDate(ts: number): string {
  return new Date(ts * 1000).toLocaleDateString([], { month: 'short', day: 'numeric' });
}

const SEVERITY_COLORS: Record<string, string> = {
  blocking: 'bg-red-900/40 text-red-300',
  would_improve: 'bg-amber-900/40 text-amber-300',
  nice_to_have: 'bg-slate-700/60 text-slate-300',
};

function HandoffCard({ report }: { report: HandoffReport }) {
  const [expanded, setExpanded] = useState(false);
  const preview = report.report.length > 200 && !expanded
    ? report.report.slice(0, 200) + '…' : report.report;

  return (
    <div className="border-l-[3px] border-purple-500 pl-3 py-2">
      <div className="flex items-center gap-2 mb-1">
        <span className="text-[11px] text-text-muted">{formatDate(report.timestamp)} {formatTime(report.timestamp)}</span>
        <span className="text-xs font-semibold text-purple-400">Session Handoff</span>
        {report.events_tracked && (
          <span className="text-[11px] text-text-muted bg-bg-tertiary px-1.5 py-0.5 rounded">
            {report.events_tracked}
          </span>
        )}
      </div>
      <div className="text-[13px] text-text-secondary whitespace-pre-wrap">{preview}</div>
      {report.report.length > 200 && (
        <button onClick={() => setExpanded(!expanded)}
          className="text-[11px] text-purple-400 hover:text-purple-300 mt-1 flex items-center gap-0.5">
          {expanded ? <ChevronDown className="w-3 h-3" /> : <ChevronRight className="w-3 h-3" />}
          {expanded ? 'Collapse' : 'Expand'}
        </button>
      )}
    </div>
  );
}

function ProposalCard({ proposal, onDismiss, busy }: { proposal: EnhancementProposal; onDismiss?: (proposal: EnhancementProposal) => void; busy?: boolean }) {
  const [expanded, setExpanded] = useState(false);
  const preview = proposal.description.length > 200 && !expanded
    ? proposal.description.slice(0, 200) + '…' : proposal.description;

  return (
    <div className="border-l-[3px] border-amber-500 pl-3 py-2 group">
      <div className="flex items-center gap-2 mb-1 flex-wrap">
        <span className="text-[11px] text-text-muted">{formatDate(proposal.timestamp)} {formatTime(proposal.timestamp)}</span>
        <span className="text-xs font-semibold text-amber-400">Enhancement Proposal</span>
        <span className={`text-[11px] px-1.5 py-0.5 rounded ${SEVERITY_COLORS[proposal.severity] || SEVERITY_COLORS.nice_to_have}`}>
          {proposal.severity.replace('_', ' ')}
        </span>
        {proposal.event_id && (
          <span className="text-[11px] text-text-muted bg-bg-tertiary px-1.5 py-0.5 rounded">
            {proposal.event_id}
          </span>
        )}
        {onDismiss && (
          <button
            type="button"
            disabled={busy}
            aria-label={`Dismiss proposal ${proposal.title}`}
            onClick={() => onDismiss(proposal)}
            className="ml-auto sm:opacity-0 sm:group-hover:opacity-100 focus:opacity-100 focus-within:opacity-100 transition-opacity text-[11px] text-text-muted hover:text-red-400 flex items-center gap-0.5 px-1.5 py-0.5 rounded hover:bg-red-900/20 disabled:opacity-40"
            title="Dismiss proposal"
          >
            <X className="w-3 h-3" /> Dismiss
          </button>
        )}
      </div>
      <div className="text-sm font-semibold text-text-primary mb-0.5">{proposal.title}</div>
      <div className="text-[13px] text-text-muted whitespace-pre-wrap">{preview}</div>
      {proposal.description.length > 200 && (
        <button onClick={() => setExpanded(!expanded)}
          className="text-[11px] text-amber-400 hover:text-amber-300 mt-1 flex items-center gap-0.5">
          {expanded ? <ChevronDown className="w-3 h-3" /> : <ChevronRight className="w-3 h-3" />}
          {expanded ? 'Collapse' : 'Expand'}
        </button>
      )}
    </div>
  );
}

export default function JarvisMemoryPage() {
  const [filter, setFilter] = useState<FilterMode>('all');
  const [pendingDismiss, setPendingDismiss] = useState<EnhancementProposal | null>(null);
  const dismissingRef = useRef(false);
  const queryClient = useQueryClient();
  const { queryScopeKey } = useWorkspaceScope();

  const {
    data: reports, isLoading: reportsLoading, isError: reportsError, error: reportsErrObj, refetch: refetchReports,
  } = useQuery({
    queryKey: scopedKey(['jarvis-handoff-reports'], queryScopeKey),
    queryFn: getHandoffReports,
    staleTime: 30_000,
  });

  const {
    data: proposals, isLoading: proposalsLoading, isError: proposalsError, error: proposalsErrObj, refetch: refetchProposals,
  } = useQuery({
    queryKey: scopedKey(['jarvis-proposals'], queryScopeKey),
    queryFn: getProposals,
    staleTime: 30_000,
  });

  const dismissMutation = useMutation({
    mutationFn: (timestamps: number[]) => dismissProposals(timestamps),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['jarvis-proposals'] });
    },
  });

  const handleRequestDismiss = useCallback((proposal: EnhancementProposal) => {
    if (dismissMutation.isPending || dismissingRef.current) return;
    dismissMutation.reset();
    setPendingDismiss(proposal);
  }, [dismissMutation]);

  const invalidate = useCallback(() => {
    queryClient.invalidateQueries({ queryKey: ['jarvis-handoff-reports'] });
    queryClient.invalidateQueries({ queryKey: ['jarvis-proposals'] });
  }, [queryClient]);

  useWSReconnect(invalidate);

  useWSMessage(useCallback((msg) => {
    if (msg.type === 'cortex_handoff_report') {
      queryClient.invalidateQueries({ queryKey: ['jarvis-handoff-reports'] });
    }
    if (msg.type === 'cortex_proposal') {
      queryClient.invalidateQueries({ queryKey: ['jarvis-proposals'] });
    }
  }, [queryClient]));

  const reportsRelevant = filter !== 'proposals';
  const proposalsRelevant = filter !== 'handoff';
  const showReportsLoading = reportsRelevant && reportsLoading && !reports;
  const showProposalsLoading = proposalsRelevant && proposalsLoading && !proposals;
  const reportCount = reports?.length ?? 0;
  const proposalCount = proposals?.length ?? 0;
  const totalCount = reportCount + proposalCount;

  const filterTabs = useMemo<ReadonlyArray<TabItem<FilterMode>>>(() => [
    { id: 'all', label: 'All', badge: totalCount },
    { id: 'handoff', label: 'Handoffs', badge: reportCount },
    { id: 'proposals', label: 'Proposals', badge: proposalCount },
  ], [totalCount, reportCount, proposalCount]);

  type TimelineEntry =
    | { type: 'handoff'; ts: number; data: HandoffReport }
    | { type: 'proposal'; ts: number; data: EnhancementProposal };

  const timeline: TimelineEntry[] = [];
  if (reportsRelevant && reports) {
    for (const r of reports) timeline.push({ type: 'handoff', ts: r.timestamp, data: r });
  }
  if (proposalsRelevant && proposals) {
    for (const p of proposals) timeline.push({ type: 'proposal', ts: p.timestamp, data: p });
  }
  timeline.sort((a, b) => b.ts - a.ts);

  const reportsBlockingError = reportsRelevant && reportsError && !reports;
  const proposalsBlockingError = proposalsRelevant && proposalsError && !proposals;
  const fullBlockingError = (reportsRelevant && proposalsRelevant)
    ? (reportsBlockingError && proposalsBlockingError)
    : (reportsBlockingError || proposalsBlockingError);

  const errorBanners: Array<{ key: string; message: string; onRetry: () => void }> = [];
  if (!fullBlockingError && reportsRelevant && reportsError) {
    errorBanners.push({
      key: 'handoff',
      message: reports
        ? 'Failed to refresh handoff reports. Showing last loaded entries.'
        : 'Failed to load handoff reports.',
      onRetry: () => void refetchReports(),
    });
  }
  if (!fullBlockingError && proposalsRelevant && proposalsError) {
    errorBanners.push({
      key: 'proposals',
      message: proposals
        ? 'Failed to refresh proposals. Showing last loaded entries.'
        : 'Failed to load proposals.',
      onRetry: () => void refetchProposals(),
    });
  }

  const isLoading = (showReportsLoading || showProposalsLoading) && timeline.length === 0 && errorBanners.length === 0;

  const errorDetail = reportsErrObj instanceof Error
    ? reportsErrObj.message
    : proposalsErrObj instanceof Error
      ? proposalsErrObj.message
      : undefined;

  return (
    <div className="h-full flex flex-col overflow-hidden">
      {/* Header */}
      <div className="flex-shrink-0 px-4 py-3 border-b border-border bg-bg-secondary">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Brain className="w-4 h-4 text-purple-400" />
            <h2 className="text-sm font-semibold text-text-primary">JARVIS Memory</h2>
            {totalCount > 0 && (
              <span className="text-[11px] text-text-muted bg-bg-tertiary px-1.5 py-0.5 rounded">
                {totalCount} entries
              </span>
            )}
          </div>
          <Tabs
            tabs={filterTabs}
            activeId={filter}
            onChange={setFilter}
            ariaLabel="JARVIS memory filters"
            idPrefix="jarvis-memory"
            variant="pill"
          />
        </div>
      </div>

      {/* Content */}
      <TabPanel id={filter} idPrefix="jarvis-memory" className="flex-1 overflow-y-auto px-4 py-3 space-y-3">
        {isLoading ? (
          <LoadingSkeleton rows={4} label="Loading JARVIS memory…" />
        ) : fullBlockingError ? (
          <ErrorState
            message="Failed to load JARVIS memory."
            detail={errorDetail}
            onRetry={() => {
              if (reportsRelevant && reportsError) refetchReports();
              if (proposalsRelevant && proposalsError) refetchProposals();
            }}
          />
        ) : (
          <>
            {errorBanners.map((b) => (
              <div key={b.key} role="alert" className="flex items-center justify-between gap-2 rounded-lg border border-red-500/40 bg-red-950/30 px-3 py-2 text-xs text-red-200">
                <span>{b.message}</span>
                <button
                  type="button"
                  onClick={b.onRetry}
                  className="text-red-100 underline hover:text-white cursor-pointer"
                >
                  Retry
                </button>
              </div>
            ))}
            {timeline.length === 0 ? (
              errorBanners.length === 0 && (
                <EmptyState
                  message="No JARVIS memory entries yet. Handoff reports appear after JARVIS session rotations; proposals appear when JARVIS identifies feature gaps."
                  isFiltered={filter !== 'all' && totalCount > 0}
                  filterHint={`No ${filter === 'handoff' ? 'handoff reports' : 'proposals'} recorded yet.`}
                  onClearFilter={() => setFilter('all')}
                />
              )
            ) : (
              timeline.map((entry, i) => (
                <div key={`${entry.type}-${entry.ts}-${i}`}>
                  {entry.type === 'handoff'
                    ? <HandoffCard report={entry.data as HandoffReport} />
                    : <ProposalCard proposal={entry.data as EnhancementProposal} onDismiss={handleRequestDismiss} busy={dismissMutation.isPending} />}
                </div>
              ))
            )}
          </>
        )}
      </TabPanel>

      <ConfirmDialog
        open={pendingDismiss !== null}
        title="Dismiss Proposal"
        description={pendingDismiss ? `Dismiss enhancement proposal "${pendingDismiss.title}"?` : undefined}
        confirmLabel="Dismiss"
        tone="warning"
        busy={dismissMutation.isPending}
        error={dismissMutation.isError ? 'Failed to dismiss proposal. Try again.' : null}
        onCancel={() => { if (dismissMutation.isPending || dismissingRef.current) return; dismissMutation.reset(); setPendingDismiss(null); }}
        onConfirm={() => {
          if (!pendingDismiss || dismissMutation.isPending || dismissingRef.current) return;
          const targetTs = pendingDismiss.timestamp;
          dismissingRef.current = true;
          dismissMutation.mutate([targetTs], {
            onSuccess: () => setPendingDismiss(prev => (prev?.timestamp === targetTs ? null : prev)),
            onSettled: () => { dismissingRef.current = false; },
          });
        }}
      />
    </div>
  );
}
