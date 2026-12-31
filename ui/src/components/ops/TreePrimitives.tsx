// BlackBoard/ui/src/components/ops/TreePrimitives.tsx
// @ai-rules:
// 1. [Pattern]: Reusable tree UI primitives for the EventSidebar. Stateless where possible.
// 2. [Constraint]: Pure presentational. No data fetching, no context access.
// 3. [Pattern]: TreeGroup is the only stateful primitive (open/close toggle).
// 4. [Pattern]: EventNode is 2-row: service+domain+agent (row 1), display_text+age+icons (row 2).
// 5. [Gotcha]: display_text may be long — truncate to single line with CSS.
// 6. [Gotcha]: New Cynefin domains require a matching entry in DOMAIN_COLORS (../../constants/colors).
import { useState, type ReactNode } from 'react';
import { ChevronRight, Bot, Radio, Radar, Bell, StickyNote } from 'lucide-react';
import { ACTOR_COLORS, STATUS_COLORS, DOMAIN_COLORS } from '../../constants/colors';
import SourceIcon from '../SourceIcon';
import DeferCountdownBar from '../DeferCountdownBar';

// eslint-disable-next-line react-refresh/only-export-components
export function relativeAge(isoDate: string | undefined): string {
  if (!isoDate) return '';
  const ms = Date.now() - new Date(isoDate).getTime();
  if (isNaN(ms) || ms < 0) return '';
  if (ms < 60_000) return '<1m';
  if (ms < 3_600_000) return `${Math.floor(ms / 60_000)}m`;
  if (ms < 86_400_000) return `${Math.floor(ms / 3_600_000)}h`;
  return `${Math.floor(ms / 86_400_000)}d`;
}

export function TreeGroup({ icon, label, count, countColor, children, nested, forceCollapsed }: {
  icon: ReactNode; label: string; count: number; countColor?: string; children: ReactNode; nested?: boolean; forceCollapsed?: boolean;
}) {
  const [userOpen, setUserOpen] = useState(true);
  const [userOverride, setUserOverride] = useState(false);
  const open = (forceCollapsed && !userOverride) ? false : userOpen;
  return (
    <div className={nested ? 'ml-2 mt-0.5' : 'mb-1'}>
      <button onClick={() => { setUserOpen(!open); if (forceCollapsed) setUserOverride(!userOverride); }}
        aria-expanded={open}
        className="w-full flex items-center gap-1.5 px-2 py-1 rounded text-left hover:bg-bg-tertiary transition-colors">
        <ChevronRight size={13} className={`text-text-muted transition-transform flex-shrink-0 ${open ? 'rotate-90' : ''}`} />
        <span className="flex-shrink-0 text-text-muted">{icon}</span>
        <span className="text-[14px] font-semibold text-text-secondary">{label}</span>
        <span className="ml-auto text-[12px] font-medium px-1.5 rounded-full"
          style={{ background: `${countColor || '#64748b'}18`, color: countColor || '#64748b' }}>
          {count}
        </span>
      </button>
      {open && <div className="ml-1 mt-0.5">{children}</div>}
    </div>
  );
}

function openContextMenuFromKey(e: React.KeyboardEvent<HTMLElement>) {
  e.preventDefault();
  const rect = e.currentTarget.getBoundingClientRect();
  e.currentTarget.dispatchEvent(new MouseEvent('contextmenu', {
    bubbles: true,
    cancelable: true,
    clientX: rect.left + Math.min(24, rect.width / 2),
    clientY: rect.bottom,
  }));
}

export function TreeNode({ icon, label, labelColor, sublabel, sublabelColor, description, tooltip, badge, statusDot, onClick, onContextMenu, style }: {
  icon: ReactNode; label: string; labelColor?: string; sublabel?: string; sublabelColor?: string;
  description?: string; tooltip?: string;
  badge?: ReactNode; statusDot?: { color: string; title: string };
  onClick?: () => void; onContextMenu?: (e: React.MouseEvent) => void; style?: React.CSSProperties;
}) {
  const isInteractive = Boolean(onClick || onContextMenu);
  return (
    <div className={`flex flex-col px-3 py-1 rounded text-[14px] hover:bg-bg-tertiary transition-colors group focus-visible:outline focus-visible:outline-2 focus-visible:outline-accent/50 focus-visible:outline-offset-[-2px]${isInteractive ? ' cursor-pointer' : ''}`}
      role={isInteractive ? 'button' : undefined} tabIndex={isInteractive ? 0 : undefined}
      title={tooltip}
      onClick={onClick} onContextMenu={onContextMenu} style={style}
      onKeyDown={isInteractive ? (e) => {
        if (onClick && (e.key === 'Enter' || e.key === ' ')) {
          e.preventDefault();
          onClick();
        } else if (onContextMenu && (e.key === 'ContextMenu' || (e.shiftKey && e.key === 'F10'))) {
          openContextMenuFromKey(e);
        }
      } : undefined}>
      <div className="flex items-center gap-2 min-w-0">
        <span className="flex-shrink-0">{icon}</span>
        {statusDot && (
          <span
            className="w-2 h-2 rounded-full flex-shrink-0"
            style={{ background: statusDot.color }}
            title={statusDot.title}
          />
        )}
        <span className="truncate font-medium text-text-secondary" style={labelColor ? { color: labelColor } : undefined}>{label}</span>
        {badge != null && badge !== '' && (
          <span className="text-[10px] font-semibold px-1.5 py-0 rounded-full bg-bg-tertiary text-text-muted flex-shrink-0">
            {badge}
          </span>
        )}
        {sublabel && (
          <span className="ml-auto text-[12px] truncate flex-shrink-0" style={{ color: sublabelColor || '#475569' }}>{sublabel}</span>
        )}
      </div>
      {description && (
        <span className="pl-6 text-[11px] text-text-muted truncate min-w-0">{description}</span>
      )}
    </div>
  );
}

import { formatTokenCount } from '../../utils/formatTokens';

export function EventNode({ evt, isSelected, onClick, onContextMenu }: {
  evt: {
    id: string; title?: string | null; status: string; source: string; service: string; subject_type?: string;
    current_agent?: string | null; unread_notes?: number;
    defer_until?: number; defer_started_at?: number;
    subscription_active?: boolean;
    token_total?: number;
    reason?: string;
    evidence?: {
      display_text?: string; domain?: string; brain_domain?: string; severity?: string;
      jira_context?: { issue_key?: string | null } | null;
    };
    created?: string;
  };
  isSelected: boolean; onClick: () => void; onContextMenu: (e: React.MouseEvent) => void;
}) {
  const sc = STATUS_COLORS[evt.status];
  const isWaiting = evt.status === 'waiting_approval';
  const isDeferred = evt.status === 'deferred';
  const domain = evt.evidence?.brain_domain || evt.evidence?.domain;
  const dc = domain ? DOMAIN_COLORS[domain as keyof typeof DOMAIN_COLORS] : undefined;
  const summary = evt.evidence?.display_text || evt.reason || '';
  const age = relativeAge(evt.created);

  return (
    <div
      className={`rounded cursor-pointer transition-colors ${
        isSelected ? 'bg-accent/15 border border-accent/30'
          : isWaiting ? 'border border-amber-500/25 hover:border-amber-500/40'
          : isDeferred ? 'border border-violet-500/20 hover:border-violet-500/35'
          : 'hover:bg-bg-tertiary border border-transparent'
      }`}
      role="button" tabIndex={0}
      title={evt.id}
      style={
        isWaiting && !isSelected ? { background: '#f59e0b08' }
          : isDeferred && !isSelected ? { background: `${sc?.border || '#8b5cf6'}08` }
          : undefined
      }
      onClick={onClick} onContextMenu={onContextMenu}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          onClick();
        } else if (e.key === 'ContextMenu' || (e.shiftKey && e.key === 'F10')) {
          openContextMenuFromKey(e);
        }
      }}>
      {/* Row 1: status + source + service name + domain pill + agent badge */}
      <div className="flex items-center gap-1.5 px-3 pt-1.5 pb-0.5 min-w-0">
        <span className={`w-2 h-2 rounded-full flex-shrink-0 ${isWaiting ? 'animate-pulse' : ''}`}
          style={{ background: sc?.border || '#64748b', boxShadow: isWaiting ? `0 0 6px ${sc?.border}80` : 'none' }} />
        <SourceIcon source={evt.source} subjectType={evt.subject_type} evidence={evt.evidence as Record<string, unknown> | undefined} size={15} />
        <span className={`text-[13px] font-medium truncate min-w-0 flex-1 ${isWaiting ? 'text-amber-300' : isDeferred ? 'text-violet-200' : 'text-text-secondary'}`}>
          {evt.title || evt.evidence?.jira_context?.issue_key || evt.service || evt.id.slice(4, 12)}
        </span>
        {dc && (
          <span className="text-[10px] px-1.5 py-0 rounded-full flex-shrink-0 font-medium leading-[18px]"
            style={{ background: dc.bg, color: dc.text, border: `1px solid ${dc.border}30` }}>
            {domain}
          </span>
        )}
        {evt.current_agent && (
          <span className="text-[11px] px-1 rounded flex-shrink-0"
            style={{ color: ACTOR_COLORS[evt.current_agent] || '#64748b', background: `${ACTOR_COLORS[evt.current_agent] || '#64748b'}15` }}>
            {evt.current_agent}
          </span>
        )}
      </div>
      {/* Row 2: summary text + age + indicator icons */}
      <div className="flex items-center gap-1.5 px-3 pb-1.5 min-w-0">
        <span className="w-2 flex-shrink-0" />
        {summary ? (
          <span className="text-[11px] text-text-muted truncate flex-1 min-w-0">{summary}</span>
        ) : (
          <span className="text-[11px] text-text-muted/50 truncate flex-1 min-w-0 italic">{evt.id.slice(4, 12)}</span>
        )}
        {age && <span className="text-[10px] text-text-muted/60 flex-shrink-0">{age}</span>}
        {evt.token_total != null && evt.token_total > 0 && (
          <span className="text-[10px] text-text-muted/60 flex-shrink-0">{formatTokenCount(evt.token_total)}</span>
        )}
        {isWaiting && <Bell size={12} className="text-amber-400 flex-shrink-0 animate-pulse" />}
        {!isWaiting && (evt.unread_notes ?? 0) > 0 && <StickyNote size={12} className="text-yellow-400 flex-shrink-0" />}
        {evt.subscription_active && (
          <span className="flex-shrink-0" title="Background state subscription active">
            <Radar size={12} className="text-cyan-400 animate-pulse" />
          </span>
        )}
      </div>
      {isDeferred && (
        <div className="px-3 pb-1.5 pt-0" onClick={(e) => e.stopPropagation()}>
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

export function EmptyLabel({ children }: { children: ReactNode }) {
  return <div className="pl-4 py-1 text-[12px] text-text-muted italic">{children}</div>;
}

export function AgentDot({ count, active }: { count: number; active: number }) {
  const hasActive = active > 0;
  return (
    <div className="flex flex-col items-center gap-0.5"
      title={`${count} connected, ${active} active`}>
      <div className="relative">
        <Bot size={18} className={count > 0 ? 'text-green-400/70' : 'text-text-muted'} />
        {hasActive && (
          <span className="absolute -top-0.5 -right-0.5 w-2 h-2 rounded-full bg-green-400"
            style={{ boxShadow: '0 0 4px #4ade80' }} />
        )}
      </div>
      <span className="text-[10px]" style={{ color: hasActive ? '#4ade80' : count > 0 ? '#4ade8070' : '#64748b' }}>
        {hasActive ? `${active} busy` : `${count}`}
      </span>
    </div>
  );
}

export function EventDot({ count }: { count: number }) {
  return (
    <div className="flex flex-col items-center gap-0.5" title={`${count} events`}>
      <Radio size={18} className={count > 0 ? 'text-blue-400' : 'text-text-muted'} />
      <span className="text-[11px] text-text-muted">{count}</span>
    </div>
  );
}
