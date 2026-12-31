// BlackBoard/ui/src/components/ui/ConnectionDegradedBanner.tsx
// @ai-rules:
// 1. [Constraint]: <= 35L; shared non-blocking degraded WebSocket status banner with Retry Now action.
export default function ConnectionDegradedBanner({ onRetry }: { onRetry: () => void }) {
  return (
    <div
      role="status"
      className="flex-shrink-0 bg-yellow-900/40 border-b border-yellow-700/50 px-4 py-1.5 flex items-center gap-3 text-xs text-yellow-200"
    >
      <span className="w-2 h-2 rounded-full bg-yellow-400 animate-pulse flex-shrink-0" />
      <span>Connection lost. Reconnecting…</span>
      <button
        type="button"
        onClick={onRetry}
        className="ml-auto px-2 py-0.5 rounded bg-yellow-700/60 hover:bg-yellow-600/60 text-yellow-100 font-medium transition-colors"
      >
        Retry Now
      </button>
    </div>
  );
}
