// ui/src/components/approval/ApprovalBindingBanner.tsx
// @ai-rules:
// 1. [Constraint]: Strictly <= 100 lines. Renders VCS target link, copyable SHA badge, or unbound/unreachable warnings.
// 2. [Security]: Only render http(s) links; never render javascript:/data: hrefs.
import { useState, useRef, useEffect } from 'react';
import type { ApprovalBinding } from '../../api/types';
import { safeHttpUrl } from '../../utils/safeOpen';

export function ApprovalBindingBanner({ binding }: { binding?: ApprovalBinding | null }) {
  const [copied, setCopied] = useState(false);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const mountedRef = useRef(true);
  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      if (timerRef.current) {
        clearTimeout(timerRef.current);
        timerRef.current = null;
      }
    };
  }, []);
  if (!binding || binding.binding_status === 'not_applicable') return null;

  if (binding.binding_status === 'unbound_merge_risk') {
    return (
      <div role="status" style={{ marginBottom: 10, padding: '8px 10px', borderRadius: 4, backgroundColor: '#451a03', border: '1px solid #f59e0b', color: '#fde68a', fontSize: 12 }}>
        Unbound merge approval: no verified target PR/MR commit SHA. Approve options are disabled; use Write-in or Reject.
      </div>
    );
  }

  if (binding.binding_status === 'target_unreachable') {
    return (
      <div role="status" style={{ marginBottom: 10, padding: '8px 10px', borderRadius: 4, backgroundColor: '#7f1d1d', border: '1px solid #fca5a5', color: '#fca5a5', fontSize: 12 }}>
        Target unreachable: could not verify live PR/MR commit SHA.
      </div>
    );
  }

  const vcs = binding.vcs;
  const href = safeHttpUrl(vcs?.target_url);
  const label = vcs?.repo && vcs?.mr_id
    ? `${vcs.repo}${vcs.platform === 'gitlab' ? '!' : '#'}${vcs.mr_id}`
    : (vcs?.mr_id ? `${vcs.platform === 'github' ? 'PR' : 'MR'} #${vcs.mr_id}` : vcs?.target_url || 'Target PR/MR');
  const shortSha = vcs?.sha?.slice(0, 8);

  const copySha = () => {
    if (!vcs?.sha || !navigator.clipboard?.writeText) return;
    navigator.clipboard.writeText(vcs.sha).then(() => {
      if (!mountedRef.current) return;
      if (timerRef.current) clearTimeout(timerRef.current);
      setCopied(true);
      timerRef.current = setTimeout(() => {
        if (mountedRef.current) setCopied(false);
        timerRef.current = null;
      }, 1500);
    }).catch(() => {});
  };

  return (
    <div style={{ marginBottom: 10, padding: '6px 10px', borderRadius: 4, backgroundColor: '#0f172a', border: '1px solid #334155', display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap', fontSize: 12 }}>
      {href ? (
        <a href={href} target="_blank" rel="noopener noreferrer" style={{ color: '#93c5fd', fontWeight: 600, textDecoration: 'underline' }}>
          {label}
        </a>
      ) : (
        <span style={{ color: '#e2e8f0', fontWeight: 600 }}>{label}</span>
      )}
      {shortSha && (
        <button
          type="button"
          onClick={copySha}
          aria-label={`Copy commit SHA ${shortSha}`}
          title={vcs?.sha ?? shortSha}
          style={{ padding: '2px 8px', borderRadius: 4, border: '1px solid #475569', backgroundColor: '#1e293b', color: '#e2e8f0', fontFamily: 'monospace', fontSize: 11, cursor: 'pointer' }}
        >
          {copied ? 'Copied' : shortSha}
        </button>
      )}
    </div>
  );
}
