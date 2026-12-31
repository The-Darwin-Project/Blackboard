// BlackBoard/ui/src/components/ui/SparkCard.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; shared Recharts LineChart sparkline card supporting latest-value and rms/total modes.
// 2. [Pattern]: Guards non-finite numeric values and renders placeholder when data is empty.
import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { formatTime } from '../../utils/formatTokens';

export interface SparkCardProps<T extends object> {
  title: string;
  data: T[];
  dataKey: keyof T & string;
  color: string;
  unit?: string;
  subtitle?: string;
  mode?: 'latest' | 'rms';
  xKey?: keyof T & string;
  formatValue?: (val: number) => string;
  className?: string;
}

const toFinite = (raw: unknown): number => (typeof raw === 'number' && Number.isFinite(raw) ? raw : 0);

export default function SparkCard<T extends object>({
  title, data, dataKey, color, unit = '', subtitle, mode = 'latest', xKey, formatValue, className = '',
}: SparkCardProps<T>) {
  const numericValues = data.map((row) => toFinite(row[dataKey]));
  const count = numericValues.length;
  const latest = count > 0 ? numericValues[count - 1] : 0;
  const total = numericValues.reduce((sum, v) => sum + v, 0);
  const rms = count > 0 ? Math.round(Math.sqrt(numericValues.reduce((sum, v) => sum + v * v, 0) / count)) : 0;
  const defaultDecimals = dataKey.includes('sec') || dataKey.includes('ms') ? 1 : 0;
  const fmt = formatValue ?? ((v: number) => `${mode === 'rms' ? Math.round(v) : v.toFixed(defaultDecimals)}${unit}`);

  return (
    <div className={`bg-bg-secondary border border-border rounded-lg p-4 ${className}`}>
      <div className="flex items-center justify-between gap-2 mb-2">
        <div className="min-w-0">
          <h3 className="text-sm font-medium text-text-primary truncate">{title}</h3>
          {subtitle && <div className="text-xs text-text-muted font-mono truncate">{subtitle}</div>}
        </div>
        <div className="text-right flex-shrink-0">
          <span className="text-lg font-mono" style={{ color }}>
            {count === 0 ? '—' : fmt(mode === 'rms' ? rms : latest)}
          </span>
          {mode === 'rms' && count > 0 && (
            <>
              <span className="text-xs text-text-muted ml-1">rms</span>
              <div className="text-xs text-text-muted font-mono">{fmt(total)} total</div>
            </>
          )}
        </div>
      </div>
      <div className="h-16">
        {count === 0 ? (
          <div className="h-full flex items-center justify-center rounded border border-dashed border-border/60 text-xs text-text-muted">
            No data
          </div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={data}>
              <YAxis hide domain={['auto', 'auto']} />
              <XAxis hide dataKey={xKey ?? 'timestamp'} />
              <Tooltip
                labelFormatter={(v) => (typeof v === 'number' ? formatTime(v) : String(v ?? ''))}
                formatter={(v) => [fmt(toFinite(Array.isArray(v) ? v[0] : v)), title]}
                contentStyle={{
                  background: 'var(--color-bg-secondary)',
                  border: '1px solid var(--color-border)',
                  borderRadius: 8,
                  fontSize: 12,
                  color: 'var(--color-text-primary)',
                }}
              />
              <Line type="monotone" dataKey={dataKey} stroke={color} strokeWidth={1.5} dot={false} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        )}
      </div>
    </div>
  );
}
