// BlackBoard/ui/src/components/ConversationEventHeader.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; non-embedded Ops 2-row sticky header extracted from ConversationFeed.
// 2. [Security]: Object.hasOwn guards on color maps; gates mutating buttons on !isReadOnlyGlobal.
import type { EventDocument, EventEvidence } from '../api/types';
import { DOMAIN_COLORS, PHASE_COLORS, SEVERITY_COLORS } from '../constants/colors';
import { nonEmptyStr } from '../utils/eventFormat';
import { safeHttpUrl, safeOpen } from '../utils/safeOpen';
import SourceIcon from './SourceIcon';
import { StatusBadge } from './TurnBubble';

export interface ConversationEventHeaderProps {
  event: EventDocument; isReadOnlyGlobal: boolean; enforcingCasual: boolean; reportLoading: boolean;
  onClose?: () => void; onReport: () => void; onScrollToPending: () => void;
  onRequestClose: () => void; onRequestEnforceCasual: () => void;
}

const pick = <T,>(map: Record<string, T>, key: string, fallback: T): T =>
  Object.hasOwn(map, key) ? map[key] : fallback;

export default function ConversationEventHeader({
  event, isReadOnlyGlobal, enforcingCasual, reportLoading,
  onClose, onReport, onScrollToPending, onRequestClose, onRequestEnforceCasual,
}: ConversationEventHeaderProps) {
  const ev = event.event?.evidence;
  const evObj = ev && typeof ev !== 'string' ? (ev as EventEvidence) : undefined;
  const jiraKey = nonEmptyStr(evObj?.jira_context?.issue_key);
  const safeJiraUrl = safeHttpUrl(evObj?.jira_context?.issue_url);
  const heading = event.title || jiraKey || event.service;
  const showJiraLink = event.subject_type === 'jira' && Boolean(jiraKey) && Boolean(safeJiraUrl);
  const domain = evObj ? (evObj.brain_domain || evObj.domain || 'disorder') : null;
  const severity = evObj ? (evObj.brain_severity || evObj.severity || 'info') : null;
  const phase = evObj ? (event.brain_phase || null) : null;
  const dc = domain ? pick(DOMAIN_COLORS as Record<string, { bg: string; text: string; border: string }>, domain, DOMAIN_COLORS.disorder) : null;
  const sc = severity ? pick(SEVERITY_COLORS, severity, SEVERITY_COLORS.info) : null;
  const pc = phase ? pick(PHASE_COLORS, phase, PHASE_COLORS.triage) : null;
  const canEnforceCasual = !isReadOnlyGlobal && ['active', 'waiting_approval'].includes(event.status) && Boolean(event.source && ['chat', 'slack'].includes(event.source));

  return (
    <div className="px-3 py-2 border-b border-border bg-bg-secondary flex-shrink-0">
      <div className="flex justify-between items-center mb-1.5 gap-2">
        <div className="flex gap-2 items-center min-w-0">
          {onClose && (
            <button type="button" onClick={onClose} aria-label="Back to Activity" title="Back to Activity" className="bg-transparent border-0 text-text-secondary hover:text-text-primary cursor-pointer px-1 py-0.5 text-base leading-none flex items-center">←</button>
          )}
          {showJiraLink && heading === jiraKey ? (
            <button type="button" onClick={() => safeOpen(safeJiraUrl)} title="Open in Jira" className="bg-transparent border-0 p-0 cursor-pointer text-[13px] text-accent-text hover:underline font-semibold font-mono truncate">{heading}</button>
          ) : (
            <>
              <span className="text-[13px] text-text-primary font-semibold truncate">{heading}</span>
              {showJiraLink && <button type="button" onClick={() => safeOpen(safeJiraUrl)} title="Open in Jira" className="bg-transparent border-0 p-0 cursor-pointer text-[11px] text-accent-text hover:underline font-mono flex-shrink-0">{jiraKey}</button>}
            </>
          )}
          <StatusBadge status={event.status} />
          <span className="text-[11px] text-text-muted font-mono truncate">{event.id}</span>
          {evObj?.triggered_by && <span className="text-[11px] text-accent-text font-medium truncate">{evObj.triggered_by}</span>}
        </div>
        <div className="flex gap-1.5 items-center flex-shrink-0">
          <SourceIcon source={event.source} subjectType={event.subject_type} evidence={ev as unknown as Record<string, unknown> | undefined} size={14} />
          <span className="text-[11px] text-text-muted">{event.source} | {event.conversation.length} turns</span>
        </div>
      </div>

      <div className="flex gap-1.5 items-center flex-wrap">
        <button type="button" disabled={reportLoading} onClick={onReport} title="View event report" className="bg-bg-tertiary border border-border hover:border-accent/40 rounded text-accent-text text-xs px-2.5 py-0.5 cursor-pointer font-semibold transition-colors disabled:opacity-60 disabled:cursor-default">
          {reportLoading ? 'Loading…' : 'Report'}
        </button>
        {event.status === 'waiting_approval' && (
          <button type="button" onClick={onScrollToPending} title="Scroll to pending decision" className="bg-amber-950/60 border border-amber-500/40 hover:bg-amber-900/60 rounded text-amber-200 text-xs px-2.5 py-0.5 cursor-pointer font-semibold transition-colors">
            Pending Decision ↑
          </button>
        )}
        {!isReadOnlyGlobal && event.status !== 'closed' && (
          <button type="button" onClick={onRequestClose} title="Force close" className="bg-rose-950/60 border border-rose-600/40 hover:bg-rose-900/70 rounded text-rose-200 text-xs px-2.5 py-0.5 cursor-pointer font-semibold transition-colors">
            Force Close
          </button>
        )}
        {canEnforceCasual && (
          <button type="button" disabled={enforcingCasual} onClick={() => { if (!enforcingCasual) onRequestEnforceCasual(); }} title="Force domain to CASUAL — restricts FRIDAY to conversational tools only" className="bg-bg-tertiary border border-border hover:border-accent/40 rounded text-accent-text text-xs px-2.5 py-0.5 font-semibold transition-colors cursor-pointer disabled:opacity-60 disabled:cursor-default">
            {enforcingCasual ? 'Enforcing…' : 'Enforce Casual'}
          </button>
        )}
        <div className="flex-1" />
        {dc && domain && <span className="text-[11px] px-2 py-0.5 rounded-lg font-semibold border" style={{ background: dc.bg, color: dc.text, borderColor: `${dc.border}30` }}>{domain}</span>}
        {sc && severity && <span className="text-[11px] px-2 py-0.5 rounded-lg font-semibold" style={{ background: sc.bg, color: sc.text }}>{severity}</span>}
        {pc && <span className="text-[11px] px-2 py-0.5 rounded-lg font-semibold border" style={{ background: pc.bg, color: pc.text, borderColor: `${pc.border}30` }}>{pc.label}</span>}
      </div>
    </div>
  );
}
