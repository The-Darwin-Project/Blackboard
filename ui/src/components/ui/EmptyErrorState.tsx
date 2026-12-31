// BlackBoard/ui/src/components/ui/EmptyErrorState.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; shared loading skeleton, empty (corpus vs filtered), and role="alert" error states.
// 2. [Pattern]: Theme tokens only (bg-bg-secondary, border-border, text-text-*).
import type { ReactNode } from 'react';

export interface LoadingSkeletonProps {
  rows?: number;
  heightClass?: string;
  label?: string;
  className?: string;
}

export function LoadingSkeleton({ rows = 4, heightClass = 'h-16', label = 'Loading…', className = '' }: LoadingSkeletonProps) {
  return (
    <div role="status" aria-label={label} className={`space-y-3 ${className}`}>
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className={`${heightClass} rounded-lg bg-bg-secondary border border-border/40 animate-pulse`} />
      ))}
      <span className="sr-only">{label}</span>
    </div>
  );
}

export interface EmptyStateProps {
  title?: string;
  message: string;
  isFiltered?: boolean;
  filterHint?: string;
  onClearFilter?: () => void;
  action?: ReactNode;
  className?: string;
}

export function EmptyState({
  title, message, isFiltered = false, filterHint = 'No items match your active filters.', onClearFilter, action, className = '',
}: EmptyStateProps) {
  return (
    <div className={`rounded-lg border border-dashed border-border bg-bg-secondary/40 px-4 py-6 text-center space-y-2 ${className}`}>
      {title && <h3 className="text-xs font-semibold text-text-primary">{title}</h3>}
      <p className="text-xs text-text-muted">{isFiltered ? filterHint : message}</p>
      <div className="flex items-center justify-center gap-2 pt-1">
        {isFiltered && onClearFilter && (
          <button
            type="button" onClick={onClearFilter}
            className="rounded border border-border bg-bg-tertiary px-2.5 py-1 text-xs font-medium text-text-secondary hover:text-text-primary hover:border-accent/40 transition-colors"
          >
            Clear filters
          </button>
        )}
        {action}
      </div>
    </div>
  );
}

export interface ErrorStateProps {
  message: string;
  detail?: string;
  onRetry?: () => void;
  retryLabel?: string;
  className?: string;
}

export function ErrorState({ message, detail, onRetry, retryLabel = 'Retry', className = '' }: ErrorStateProps) {
  return (
    <div role="alert" className={`rounded-lg border border-rose-500/40 bg-rose-950/40 px-4 py-3 text-xs text-rose-200 flex flex-wrap items-center justify-between gap-3 ${className}`}>
      <div className="space-y-0.5 min-w-0">
        <div className="font-medium">{message}</div>
        {detail && <div className="text-xs text-rose-300/80 break-words">{detail}</div>}
      </div>
      {onRetry && (
        <button
          type="button" onClick={onRetry}
          className="flex-shrink-0 rounded border border-rose-500/50 bg-rose-900/50 px-2.5 py-1 text-xs font-medium text-rose-100 hover:bg-rose-800/60 transition-colors"
        >
          {retryLabel}
        </button>
      )}
    </div>
  );
}
