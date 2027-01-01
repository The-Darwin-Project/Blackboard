// BlackBoard/ui/src/components/ui/RefreshErrorBanner.tsx
// @ai-rules:
// 1. [Constraint]: <= 35L; shared compact role="alert" non-blocking refresh-error banner.
// 2. [Pattern]: Preserves cached content while exposing an explicit Retry action.

export interface RefreshErrorBannerProps {
  message: string;
  onRetry: () => void;
  retryLabel?: string;
  className?: string;
}

export default function RefreshErrorBanner({
  message,
  onRetry,
  retryLabel = 'Retry',
  className = '',
}: RefreshErrorBannerProps) {
  return (
    <div
      role="alert"
      className={`flex items-center justify-between gap-2 rounded-lg border border-red-500/40 bg-red-950/30 px-3 py-2 text-xs text-red-200 ${className}`.trim()}
    >
      <span>{message}</span>
      <button
        type="button"
        onClick={onRetry}
        className="text-red-100 underline hover:text-white cursor-pointer"
      >
        {retryLabel}
      </button>
    </div>
  );
}
