// BlackBoard/ui/src/components/workspace/WorkspaceTaskItem.tsx
// @ai-rules:
// 1. [Pattern]: Presentational compact borderless row; selection is reported through onSelect(id) and parent owns navigation.
// 2. [Constraint]: Uses div role="button" with keyboard accessibility (Enter/Space, repeat ignored); ignores events from interactive children.
// 3. [Pattern]: CopyButton stays hidden until hover/focus-within (group-hover / group-focus-within) so it remains keyboard-reachable.
// 4. [Gotcha]: Domain/actor/status colour maps are indexed via Object.hasOwn so prototype keys fall back safely.
/**
 * Compact Antigravity-style task session row with operational visibility parity.
 */
import type { KeyboardEvent, MouseEvent } from 'react';
import type { ActiveEvent } from '../../api/types';
import { ACTOR_COLORS, STATUS_COLORS, DOMAIN_COLORS } from '../../constants/colors';
import SourceIcon from '../SourceIcon';
import DeferCountdownBar from '../DeferCountdownBar';
import { relativeAge } from '../ops/TreePrimitives';
import CopyButton from './CopyButton';

interface WorkspaceTaskItemProps {
  evt: ActiveEvent;
  isSelected: boolean;
  onSelect: (id: string) => void;
  onContextMenu?: (e: MouseEvent<HTMLDivElement>, evt: ActiveEvent) => void;
}

export default function WorkspaceTaskItem({
  evt,
  isSelected,
  onSelect,
  onContextMenu,
}: WorkspaceTaskItemProps) {
  const domain: string = evt.evidence?.brain_domain || evt.evidence?.domain || 'casual';
  const domainKey = domain.toLowerCase();
  const dc = Object.hasOwn(DOMAIN_COLORS, domainKey)
    ? DOMAIN_COLORS[domainKey as keyof typeof DOMAIN_COLORS]
    : DOMAIN_COLORS.casual;
  const statusBorder = (Object.hasOwn(STATUS_COLORS, evt.status) ? STATUS_COLORS[evt.status] : STATUS_COLORS.active).border;
  const agent = evt.current_agent;
  const agentColor = agent && Object.hasOwn(ACTOR_COLORS, agent) ? ACTOR_COLORS[agent] : '#64748b';
  const isWaiting = evt.status === 'waiting_approval';
  const isDeferred = evt.status === 'deferred';
  const age = relativeAge(evt.created);
  const summary = evt.evidence?.display_text?.trim() || evt.reason?.trim() || 'Interactive session';

  const handleKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.target !== e.currentTarget) return;
    if (e.repeat) return;
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      onSelect(evt.id);
    }
  };

  return (
    <div
      role="button"
      tabIndex={0}
      onClick={() => onSelect(evt.id)}
      onContextMenu={(e) => {
        e.preventDefault();
        onContextMenu?.(e, evt);
      }}
      onKeyDown={handleKeyDown}
      title={evt.id}
      className={`group w-full text-left px-2.5 py-1.5 rounded-md transition-colors flex flex-col gap-1 cursor-pointer select-none ${
        isSelected
          ? 'bg-bg-tertiary/70 text-text-primary'
          : 'hover:bg-bg-tertiary/40 text-text-secondary'
      }`}
    >
      {/* Row 1: Status dot + SourceIcon + Title + CopyButton + Domain/Agent pills */}
      <div className="flex items-center gap-1.5 w-full min-w-0">
        <span
          className={`w-2 h-2 rounded-full flex-shrink-0 ${isWaiting ? 'animate-pulse' : ''}`}
          style={{ background: statusBorder, boxShadow: isWaiting ? `0 0 6px ${statusBorder}80` : 'none' }}
        />
        <SourceIcon
          source={evt.source}
          subjectType={evt.subject_type}
          evidence={evt.evidence as unknown as Record<string, unknown> | undefined}
          size={14}
        />
        <span className="text-xs font-mono font-medium truncate min-w-0 flex-1 text-text-primary">
          {evt.title || evt.evidence?.jira_context?.issue_key || evt.service || evt.id.slice(4, 12)}
        </span>
        <CopyButton
          text={evt.id}
          label={`Copy Event ID (${evt.id})`}
          iconSize={11}
          className="opacity-0 pointer-events-none group-hover:opacity-100 group-hover:pointer-events-auto group-focus-within:opacity-100 group-focus-within:pointer-events-auto transition-opacity flex-shrink-0"
        />
        <span
          className="text-[10px] px-1 py-0.5 rounded border font-mono uppercase flex-shrink-0 font-medium leading-[12px]"
          style={{ background: dc.bg, color: dc.text, borderColor: `${dc.border}40` }}
        >
          {domain}
        </span>
        {agent && (
          <span
            className="text-[10px] px-1 py-0.5 rounded flex-shrink-0 font-mono leading-[12px]"
            style={{ color: agentColor, background: `${agentColor}18` }}
          >
            {agent}
          </span>
        )}
      </div>

      {/* Row 2: Summary text + Relative age */}
      <div className="flex items-center justify-between gap-2 w-full min-w-0 pl-3.5">
        <span className="text-[11px] text-text-muted truncate flex-1 min-w-0">
          {summary}
        </span>
        {age && <span className="text-[10px] text-text-muted/60 flex-shrink-0 tabular-nums">{age}</span>}
      </div>

      {/* Row 3: Deferred countdown bar if task is deferred */}
      {isDeferred && (
        <div className="w-full pt-0.5 pl-3.5" onClick={(e: MouseEvent) => e.stopPropagation()}>
          <DeferCountdownBar
            deferUntil={evt.defer_until}
            deferStartedAt={evt.defer_started_at}
            compact
          />
        </div>
      )}
    </div>
  );
}
