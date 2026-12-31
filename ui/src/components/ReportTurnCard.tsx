// BlackBoard/ui/src/components/ReportTurnCard.tsx
// @ai-rules:
// 1. [Pattern]: Agent-colored left border using ACTOR_COLORS. Matches TurnBubble visual language.
// 2. [Pattern]: SafeMarkdownPreview for body content -- supports tables, code blocks, mermaid.
// 3. [Constraint]: Read-only display. No approve/reject/feedback buttons (reports are closed events).
import SafeMarkdownPreview from './ui/SafeMarkdownPreview';
import { getCodeString } from 'rehype-rewrite';
import MermaidBlock from './MermaidBlock';
import { ACTOR_COLORS, ACTOR_LABELS } from '../constants/colors';
import type { ParsedTurn } from '../utils/parseReport';

export default function ReportTurnCard({ turn }: { turn: ParsedTurn }) {
  const color = ACTOR_COLORS[turn.actor] || '#6b7280';
  const label = ACTOR_LABELS[turn.actor] ?? turn.actor;

  return (
    <div data-testid="report-turn-card" style={{
      background: 'rgba(15, 23, 42, 0.55)',
      border: '1px solid rgba(51, 65, 85, 0.4)',
      borderLeft: `3px solid ${color}`,
      borderRadius: 8,
      padding: '10px 14px',
      marginBottom: 16,
      boxShadow: '0 1px 3px rgba(0, 0, 0, 0.2)',
    }}>
      {/* Turn header row */}
      <div data-testid="report-turn-header" style={{
        display: 'flex',
        flexWrap: 'wrap',
        alignItems: 'center',
        gap: 8,
        marginBottom: 6,
      }}>
        <span style={{
          background: color,
          color: '#fff',
          padding: '2px 10px',
          borderRadius: 12,
          fontSize: 12,
          fontWeight: 600,
        }}>
          {label}
        </span>
        <span style={{ fontSize: 12, color: '#94a3b8' }}>
          {turn.action}
        </span>
        <span style={{ fontSize: 11, color: '#64748b', fontFamily: 'monospace' }}>
          {turn.time}
        </span>
        <span style={{ fontSize: 11, color: '#475569' }}>
          {turn.delta}
        </span>
        {turn.actor !== 'user' && (
          <span style={{
            fontSize: 10,
            color: '#94a3b8',
            background: '#334155',
            padding: '1px 6px',
            borderRadius: 8,
            fontWeight: 500,
          }}>
            AI-generated
          </span>
        )}
      </div>

      {/* Turn body -- rendered as markdown */}
      {turn.body && (
        <SafeMarkdownPreview
          source={turn.body}
          style={{
            background: 'transparent',
            fontSize: 13,
            lineHeight: 1.65,
            color: '#e2e8f0',
            overflowX: 'auto',
          }}
          wrapperElement={{ 'data-color-mode': 'dark' }}
          components={{
            code: ({ children, className, ...props }) => {
              const code = props.node?.children
                ? getCodeString(props.node.children)
                : String(children ?? '');
              if (typeof code === 'string' && typeof className === 'string'
                  && /^language-mermaid/.test(className.toLowerCase())) {
                return <MermaidBlock code={code} />;
              }
              return <code className={String(className ?? '')}>{children}</code>;
            },
          }}
        />
      )}
    </div>
  );
}
