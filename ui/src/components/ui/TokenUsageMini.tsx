// BlackBoard/ui/src/components/ui/TokenUsageMini.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; shared 5-segment token breakdown bar & legend matching TokenUsageDict.
import type { TokenUsageDict } from '../../api/types';
import { formatTokenCount } from '../../utils/formatTokens';

type SegmentKey = 'input_tokens' | 'output_tokens' | 'thinking_tokens' | 'cached_tokens' | 'tool_use_tokens';

const TOKEN_SEGMENTS: ReadonlyArray<{ key: SegmentKey; label: string; color: string }> = [
  { key: 'input_tokens', label: 'In', color: '#60a5fa' },
  { key: 'output_tokens', label: 'Out', color: '#f472b6' },
  { key: 'thinking_tokens', label: 'Think', color: '#a78bfa' },
  { key: 'cached_tokens', label: 'Cache', color: '#fbbf24' },
  { key: 'tool_use_tokens', label: 'Tools', color: '#2dd4bf' },
];

export interface TokenUsageMiniProps {
  usage: Partial<TokenUsageDict>;
  isLive?: boolean;
  className?: string;
}

export default function TokenUsageMini({ usage, isLive = false, className = '' }: TokenUsageMiniProps) {
  const segmentSum = TOKEN_SEGMENTS.reduce((sum, { key }) => sum + (usage[key] ?? 0), 0);
  const total = usage.total_tokens ?? segmentSum;
  const calls = usage.calls ?? 0;

  return (
    <div className={`pt-1.5 mt-1 border-t border-border/50 ${className}`}>
      <div className="flex justify-between items-center mb-1">
        <span className="text-xs text-text-muted">
          Tokens{isLive && <span className="text-emerald-400 ml-1 text-xs">live</span>}
        </span>
        <span className="text-sm font-mono text-blue-400">{formatTokenCount(total)}</span>
      </div>
      {total > 0 && (
        <>
          <div className="flex h-1.5 rounded-full overflow-hidden bg-bg-tertiary mb-1" role="img" aria-label={`Token breakdown total ${formatTokenCount(total)}`}>
            {TOKEN_SEGMENTS.map(({ key, label, color }) => {
              const val = usage[key] ?? 0;
              const pct = (val / total) * 100;
              return pct > 0 ? <div key={key} data-testid={`token-seg-${key}`} title={`${label}: ${formatTokenCount(val)}`} style={{ width: `${pct}%`, background: color }} /> : null;
            })}
          </div>
          <div className="flex flex-wrap gap-x-3 gap-y-0.5">
            {TOKEN_SEGMENTS.map(({ key, label, color }) => {
              const val = usage[key] ?? 0;
              if (!val) return null;
              return (
                <span key={key} className="text-xs flex items-center gap-1">
                  <span className="w-1.5 h-1.5 rounded-full inline-block" style={{ background: color }} />
                  <span className="text-text-muted">{label}</span>
                  <span className="font-mono" style={{ color }}>{formatTokenCount(val)}</span>
                </span>
              );
            })}
            {calls > 0 && <span className="text-xs text-text-muted">{calls} calls</span>}
          </div>
        </>
      )}
    </div>
  );
}
