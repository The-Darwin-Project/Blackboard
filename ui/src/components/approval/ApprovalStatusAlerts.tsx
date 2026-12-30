// ui/src/components/approval/ApprovalStatusAlerts.tsx
// @ai-rules:
// 1. [Constraint]: Strictly <= 100 lines. Drift, blocked, and error alert banners for ApprovalDecisionCard.
// 2. [Accessibility]: WCAG AA >= 4.5:1 contrast on all alert text and action buttons.

export interface ApprovalCardErrState {
  type: 'drift' | 'blocked' | 'other';
  detail: string;
  liveSha?: string;
  reqSha?: string;
}

interface Props {
  err: ApprovalCardErrState | null;
  onConfirmDrift: (liveSha?: string) => void;
  onDismiss: () => void;
}

export function ApprovalStatusAlerts({ err, onConfirmDrift, onDismiss }: Props) {
  if (!err) return null;

  if (err.type === 'drift') {
    const reqShort = err.reqSha?.slice(0, 8);
    const liveShort = err.liveSha?.slice(0, 8);
    const shaInfo = reqShort && liveShort ? ` (${reqShort} \u2192 ${liveShort})` : (liveShort ? ` (${liveShort})` : (reqShort ? ` (${reqShort})` : ''));
    return (
      <div style={{ display: 'flex', gap: 8, alignItems: 'center', backgroundColor: '#78350f', padding: '6px 12px', borderRadius: 4 }}>
        <span style={{ color: '#fde68a', fontSize: 13 }}>
          HEAD SHA drifted{shaInfo}: {err.detail}
        </span>
        {err.liveSha ? (
          <button
            type="button"
            onClick={() => onConfirmDrift(err.liveSha)}
            style={{ padding: '4px 10px', backgroundColor: '#f59e0b', color: '#451a03', border: 'none', borderRadius: 4, cursor: 'pointer', fontSize: 12, fontWeight: 600 }}
          >
            Confirm New SHA
          </button>
        ) : (
          <button
            aria-label="Dismiss approval error"
            type="button"
            onClick={onDismiss}
            style={{ background: 'transparent', border: 'none', color: '#fde68a', cursor: 'pointer' }}
          >
            ×
          </button>
        )}
      </div>
    );
  }

  return (
    <div role="alert" style={{ display: 'flex', gap: 8, alignItems: 'center', backgroundColor: '#7f1d1d', padding: '6px 12px', borderRadius: 4 }}>
      <span style={{ color: '#fca5a5', fontSize: 13 }}>
        {err.type === 'blocked' ? `Approval blocked: ${err.detail}` : err.detail}
      </span>
      <button
        aria-label="Dismiss approval error"
        type="button"
        onClick={onDismiss}
        style={{ background: 'transparent', border: 'none', color: '#fca5a5', cursor: 'pointer' }}
      >
        ×
      </button>
    </div>
  );
}
