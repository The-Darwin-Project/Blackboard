// ui/src/components/approval/ApprovalResolvedSummary.tsx
// @ai-rules:
// 1. [Constraint]: Component must be <= 100 lines.
// 2. [Pattern]: Read-only frozen card showing chosen option or write-in summary.

import type { ApprovalResolution } from '../../api/types';
import { safeHttpUrl } from '../../utils/safeOpen';

interface Props {
  resolution: ApprovalResolution;
}

const EFFECT_STYLES: Record<string, { bg: string; color: string; label: string }> = {
  approve: { bg: '#14532d', color: '#bbf7d0', label: 'APPROVED' },
  reject: { bg: '#7f1d1d', color: '#fecaca', label: 'REJECTED' },
  steer: { bg: '#1e3a8a', color: '#bfdbfe', label: 'STEERED' },
};

export function ApprovalResolvedSummary({ resolution }: Props) {
  const href = safeHttpUrl(resolution.target_url);
  const sigil = resolution.target_url?.includes('/-/merge_requests/') ? '!' : '#';
  const targetLabel = resolution.target_repo && resolution.approved_mr_id
    ? `${resolution.target_repo}${sigil}${resolution.approved_mr_id}`
    : (resolution.target_repo || (resolution.approved_mr_id ? `${sigil}${resolution.approved_mr_id}` : resolution.target_url));
  const shortSha = resolution.approved_mr_sha?.slice(0, 8);
  const effectStyle = resolution.effect ? (EFFECT_STYLES[resolution.effect] ?? { bg: '#334155', color: '#e2e8f0' }) : null;
  const formattedTime = typeof resolution.resolved_at === 'number' && resolution.resolved_at > 0
    ? new Date(resolution.resolved_at * 1000).toLocaleTimeString()
    : null;

  return (
    <div style={{ marginTop: 12, padding: '10px 14px', borderRadius: 6, background: '#1e293b', border: '1px solid #334155' }}>
      <div style={{ fontSize: 12, color: '#94a3b8', marginBottom: 4, display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          <span>Resolved Decision</span>
          {resolution.effect && effectStyle && (
            <span data-effect={resolution.effect} title={resolution.effect} style={{ padding: '1px 6px', borderRadius: 4, fontSize: 11, fontWeight: 600, backgroundColor: effectStyle.bg, color: effectStyle.color }}>
              {effectStyle.label}
            </span>
          )}
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          {resolution.resolved_by && <span>by {resolution.resolved_by}</span>}
          {formattedTime && <span>· {formattedTime}</span>}
        </div>
      </div>
      <div style={{ fontSize: 14, color: '#f8fafc', fontWeight: 500 }}>
        {resolution.outcome === 'option' ? (
          <span>{resolution.option_label || resolution.option_id}</span>
        ) : resolution.outcome === 'write_in' ? (
          <span style={{ fontStyle: 'italic' }}>
            Write-in: {resolution.write_in_text ? `"${resolution.write_in_text}"` : 'Image instruction'}
          </span>
        ) : (
          <span style={{ color: '#94a3b8' }}>
            {resolution.outcome === 'closed' ? 'Closed' : resolution.outcome === 'superseded' ? 'Superseded' : resolution.outcome}
          </span>
        )}
      </div>
      {(href || targetLabel || shortSha) && (
        <div style={{ marginTop: 6, display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', fontSize: 12 }}>
          {href ? (
            <a href={href} target="_blank" rel="noopener noreferrer" style={{ color: '#93c5fd', textDecoration: 'underline' }}>
              {targetLabel || href}
            </a>
          ) : targetLabel ? (
            <span style={{ color: '#cbd5e1' }}>{targetLabel}</span>
          ) : null}
          {shortSha && (
            <span style={{ padding: '1px 6px', borderRadius: 4, backgroundColor: '#0f172a', border: '1px solid #475569', color: '#e2e8f0', fontFamily: 'monospace', fontSize: 11 }}>
              {shortSha}
            </span>
          )}
        </div>
      )}
    </div>
  );
}
