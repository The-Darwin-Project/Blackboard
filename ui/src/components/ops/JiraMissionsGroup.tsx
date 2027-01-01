// BlackBoard/ui/src/components/ops/JiraMissionsGroup.tsx
// @ai-rules:
// 1. [Pattern]: Self-contained Jira Missions tree group mirroring HeadhunterQueueGroup.tsx.
// 2. [Pattern]: Progressive row click: selectEvent(event_id) -> openContentTile(analysis) -> safeOpen(issue_url).
// 3. [Pattern]: Renders 7 semantic phase badges, WIP tag when wip_blocked, degraded Jira CB banner (Reset('jira') + Poll Now),
//    debounced role="status" notice, and dismissible role="alert" error banner surfacing 409 ApiError body.event_id.
// 4. [Constraint]: Never pass extra args to resetHhBreaker.mutate('jira') or triggerHhPoll.mutate().
import { useState, useEffect, useRef } from 'react';
import { X } from 'lucide-react';
import { ApiError, type JiraActionResponse } from '../../api/client';
import type { JiraMission, JiraMissionPhase } from '../../api/types';
import {
  useHeadhunterStatus,
  useTriggerHeadhunterPoll,
  useResetHeadhunterBreaker,
} from '../../hooks/useQueue';
import { useJiraActions } from '../../hooks/useJira';
import SourceIcon from '../SourceIcon';
import { TreeGroup, EmptyLabel } from './TreePrimitives';
import { jiraMissionMenuItems } from './sidebarMenus';
import { safeOpen } from '../../utils/safeOpen';
import type { ContextMenuItem } from './ContextMenu';

const PHASE_STYLES: Record<JiraMissionPhase, { label: string; color: string; bg: string }> = {
  pending_analysis: { label: 'pending analysis', color: '#94a3b8', bg: '#64748b20' },
  reanalyze_requested: { label: 'reanalyze requested', color: '#f59e0b', bg: '#f59e0b20' },
  analyzed: { label: 'analyzed', color: '#22c55e', bg: '#22c55e20' },
  queued_wip: { label: 'queued wip', color: '#a855f7', bg: '#a855f720' },
  waiting_approval: { label: 'waiting approval', color: '#f59e0b', bg: '#f59e0b25' },
  executing: { label: 'executing', color: '#3b82f6', bg: '#3b82f620' },
  stalled: { label: 'stalled', color: '#ef4444', bg: '#ef444420' },
};

function formatJiraError(err: unknown): string {
  if (err instanceof ApiError) {
    const conflictEventId = typeof err.body?.event_id === 'string' && err.body.event_id.trim()
      ? err.body.event_id.trim()
      : null;
    const base = err.detail || err.message || 'Jira action failed';
    return conflictEventId && !base.includes(conflictEventId)
      ? `${base} (${conflictEventId})`
      : base;
  }
  if (err instanceof Error && err.message) return err.message;
  if (err && typeof err === 'object' && 'message' in err && typeof (err as { message?: unknown }).message === 'string') {
    return (err as { message: string }).message;
  }
  return String(err || 'Jira action failed');
}

export interface JiraMissionsGroupProps {
  missions: JiraMission[];
  isError?: boolean;
  forceCollapsed: boolean;
  selectEvent: (eventId: string) => void;
  openContentTile: (title: string, content: string) => void;
  onOpenContextMenu: (menu: { x: number; y: number; items: ContextMenuItem[] }) => void;
  onCloseContextMenu?: () => void;
}

export default function JiraMissionsGroup({
  missions,
  isError = false,
  forceCollapsed,
  selectEvent,
  openContentTile,
  onOpenContextMenu,
  onCloseContextMenu,
}: JiraMissionsGroupProps) {
  const [dismissedErrors, setDismissedErrors] = useState<{
    jira: unknown;
    breaker: unknown;
    poll: unknown;
  }>({ jira: null, breaker: null, poll: null });
  const [debouncedNotice, setDebouncedNotice] = useState<string | null>(null);
  const [dismissedPartialError, setDismissedPartialError] = useState<string | null>(null);
  const [prevPartialError, setPrevPartialError] = useState<string | null>(null);

  const { data: hhStatus } = useHeadhunterStatus();
  const triggerHhPoll = useTriggerHeadhunterPoll();
  const resetHhBreaker = useResetHeadhunterBreaker();
  const jiraActions = useJiraActions();
  const prevPendingRef = useRef(jiraActions.isPending);

  useEffect(() => {
    if (!prevPendingRef.current && jiraActions.isPending) {
      onCloseContextMenu?.();
    }
    prevPendingRef.current = jiraActions.isPending;
  }, [jiraActions.isPending, onCloseContextMenu]);

  const pollData = triggerHhPoll.data;
  const breakerData = resetHhBreaker.data;
  const [prevPollData, setPrevPollData] = useState<typeof pollData>(undefined);
  const [prevBreakerData, setPrevBreakerData] = useState<typeof breakerData>(undefined);
  if (pollData !== prevPollData) {
    setPrevPollData(pollData);
    if (pollData?.debounced) setDebouncedNotice('Poll request debounced — try again shortly.');
  }
  if (breakerData !== prevBreakerData) {
    setPrevBreakerData(breakerData);
    if (breakerData?.debounced) setDebouncedNotice('Breaker reset debounced — try again shortly.');
  }

  useEffect(() => {
    if (!debouncedNotice) return;
    const timer = window.setTimeout(() => setDebouncedNotice(null), 5000);
    return () => window.clearTimeout(timer);
  }, [debouncedNotice]);

  const jiraErr = jiraActions.error != null && jiraActions.error !== dismissedErrors.jira ? jiraActions.error : null;
  const breakerErr = resetHhBreaker.error != null && resetHhBreaker.error !== dismissedErrors.breaker ? resetHhBreaker.error : null;
  const pollErr = triggerHhPoll.error != null && triggerHhPoll.error !== dismissedErrors.poll ? triggerHhPoll.error : null;
  const visibleError = jiraErr ?? breakerErr ?? pollErr ?? null;

  const dismissError = () => {
    if (jiraErr != null) {
      setDismissedErrors((prev) => ({ ...prev, jira: jiraErr }));
      jiraActions.reset?.();
    } else if (breakerErr != null) {
      setDismissedErrors((prev) => ({ ...prev, breaker: breakerErr }));
      resetHhBreaker.reset?.();
    } else if (pollErr != null) {
      setDismissedErrors((prev) => ({ ...prev, poll: pollErr }));
      triggerHhPoll.reset?.();
    }
  };

  const jiraBreakerState = hhStatus?.platforms?.jira?.breaker?.state;
  const isBreakerDegraded = jiraBreakerState === 'open' || jiraBreakerState === 'half_open';
  const jiraPartialError = hhStatus?.platforms?.jira?.partial_error?.trim() || null;
  if (jiraPartialError !== prevPartialError) {
    setPrevPartialError(jiraPartialError);
    if (dismissedPartialError !== null) {
      setDismissedPartialError(null);
    }
  }

  const wrapAction = (fn: (key: string) => Promise<JiraActionResponse | void> | void) => (key: string) => {
    setDismissedErrors((prev) => ({ ...prev, jira: null }));
    Promise.resolve(fn(key))
      .then((resp) => {
        if (resp && resp.debounced) {
          setDebouncedNotice('Jira action debounced — try again shortly.');
        }
      })
      .catch(() => {
        // Rejection is captured by useMutation and rendered via jiraActions.error.
      });
  };

  const menuActions = {
    approve: wrapAction(jiraActions.approve),
    reanalyze: wrapAction(jiraActions.reanalyze),
    dismiss: wrapAction(jiraActions.dismiss),
    retry: wrapAction(jiraActions.retry),
    isPending: jiraActions.isPending,
  };

  const isEventNavigable = (m: JiraMission) =>
    Boolean(m.event_id && !(m.phase === 'stalled' && m.close_reason === 'event_missing'));

  const handleRowClick = (m: JiraMission) => {
    if (m.event_id && !(m.phase === 'stalled' && m.close_reason === 'event_missing')) {
      selectEvent(m.event_id);
    } else if (m.analysis) {
      openContentTile(`${m.key}: Analysis`, m.analysis);
    } else {
      safeOpen(m.issue_url);
    }
  };

  return (
    <TreeGroup
      icon={<SourceIcon source="headhunter" subjectType="jira" size={16} />}
      label="Jira Missions"
      count={missions.length}
      countColor={missions.length > 0 ? '#2684FF' : '#64748b'}
      forceCollapsed={forceCollapsed}
    >
      {visibleError && (
        <div
          role="alert"
          className="mx-2 my-1 px-2 py-1 rounded border border-red-500/30 bg-red-500/10 text-[11px] text-red-400 flex items-start justify-between gap-1.5"
        >
          <span className="break-words min-w-0">{formatJiraError(visibleError)}</span>
          <button
            type="button"
            onClick={dismissError}
            aria-label="Dismiss error"
            className="flex-shrink-0 p-0.5 rounded hover:bg-red-500/20 text-red-400"
          >
            <X size={12} />
          </button>
        </div>
      )}

      {debouncedNotice && (
        <div
          role="status"
          className="mx-2 my-1 px-2 py-1 rounded border border-amber-500/30 bg-amber-500/10 text-[11px] text-amber-300 flex items-center justify-between gap-1.5"
        >
          <span className="min-w-0">{debouncedNotice}</span>
          <button
            type="button"
            onClick={() => setDebouncedNotice(null)}
            aria-label="Dismiss notice"
            className="flex-shrink-0 p-0.5 rounded hover:bg-amber-500/20 text-amber-300"
          >
            <X size={12} />
          </button>
        </div>
      )}

      {isBreakerDegraded && (
        <div className="mx-2 my-1 p-1.5 rounded border border-amber-500/30 bg-amber-500/10 text-[11px] space-y-1">
          <div className="flex items-center justify-between gap-1.5">
            <span className={jiraBreakerState === 'open' ? 'text-red-400 font-medium' : 'text-amber-400 font-medium'}>
              Jira CB: {jiraBreakerState}
            </span>
            <button
              type="button"
              onClick={() => resetHhBreaker.mutate('jira')}
              disabled={resetHhBreaker.isPending}
              className="px-1.5 py-0.5 rounded bg-bg-tertiary hover:bg-bg-primary text-text-secondary text-[10px]"
            >
              Reset
            </button>
          </div>
          <div className="flex justify-end">
            <button
              type="button"
              onClick={() => triggerHhPoll.mutate()}
              disabled={triggerHhPoll.isPending}
              className="px-1.5 py-0.5 rounded bg-bg-tertiary hover:bg-bg-primary text-text-secondary text-[10px]"
            >
              Poll Now
            </button>
          </div>
        </div>
      )}

      <div aria-live="polite">
        {jiraPartialError && jiraPartialError !== dismissedPartialError && (
          <div
            data-testid="jira-partial-error"
            className="mx-2 my-1 px-2 py-1 rounded border border-amber-500/30 bg-amber-500/10 text-[11px] text-amber-300 flex items-start justify-between gap-1.5"
          >
            <span className="break-words min-w-0">Jira partial error: {jiraPartialError}</span>
            <button
              type="button"
              onClick={() => setDismissedPartialError(jiraPartialError)}
              aria-label="Dismiss partial error"
              className="flex-shrink-0 p-0.5 rounded hover:bg-amber-500/20 text-amber-300"
            >
              <X size={12} />
            </button>
          </div>
        )}
      </div>

      {isError && <EmptyLabel>Failed to load Jira missions</EmptyLabel>}
      {!isError && missions.length === 0 && <EmptyLabel>No Jira missions</EmptyLabel>}

      {missions.map((m) => {
        const phaseStyle = Object.hasOwn(PHASE_STYLES, m.phase)
          ? PHASE_STYLES[m.phase]
          : { label: m.phase ? String(m.phase) : 'unknown', color: '#64748b', bg: '#64748b20' };
        const tip = isEventNavigable(m)
          ? `Open event ${m.event_id}`
          : m.analysis
            ? 'View analysis plan'
            : 'Open in Jira';
        return (
          <div
            key={m.key}
            role="button"
            tabIndex={0}
            aria-label={`${m.key}, ${phaseStyle.label}${m.wip_blocked ? ', WIP blocked' : ''} — ${tip}`}
            title={tip}
            onClick={() => handleRowClick(m)}
            onKeyDown={(e) => {
              if (e.repeat || e.target !== e.currentTarget) return;
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                handleRowClick(m);
              }
            }}
            onContextMenu={(e) => {
              e.preventDefault();
              onOpenContextMenu({
                x: e.clientX,
                y: e.clientY,
                items: jiraMissionMenuItems(m, openContentTile, menuActions, selectEvent),
              });
            }}
            className="rounded px-3 py-1.5 hover:bg-bg-tertiary cursor-pointer transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-accent/50 focus-visible:outline-offset-[-2px]"
          >
            <div className="flex items-center gap-1.5 min-w-0">
              <SourceIcon source="headhunter" subjectType="jira" size={14} />
              <span className="text-[13px] font-medium text-text-secondary flex-shrink-0">{m.key}</span>
              {m.wip_blocked && (
                <span className="text-[9px] font-semibold px-1 py-0 rounded bg-amber-500/20 text-amber-300 flex-shrink-0">
                  WIP
                </span>
              )}
              <span
                className="ml-auto text-[10px] font-medium px-1.5 py-0 rounded-full flex-shrink-0 truncate max-w-[140px]"
                style={{ color: phaseStyle.color, background: phaseStyle.bg }}
              >
                {phaseStyle.label}
              </span>
            </div>
            {m.summary && (
              <div className="pl-5 text-[11px] text-text-muted truncate min-w-0">
                {m.summary}
              </div>
            )}
          </div>
        );
      })}
    </TreeGroup>
  );
}
