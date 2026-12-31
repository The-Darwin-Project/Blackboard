// BlackBoard/ui/src/components/ui/TimeRangePicker.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; accessible segmented time-range selector using role="group" and aria-pressed.
export interface TimeRangeOption {
  label: string;
  seconds?: number;
}

export interface TimeRangePickerProps {
  ranges: ReadonlyArray<TimeRangeOption>;
  activeIndex: number;
  onChange: (index: number) => void;
  ariaLabel?: string;
  className?: string;
}

export default function TimeRangePicker({
  ranges, activeIndex, onChange, ariaLabel = 'Time range', className = '',
}: TimeRangePickerProps) {
  return (
    <div role="group" aria-label={ariaLabel} className={`inline-flex flex-wrap items-center gap-1 ${className}`}>
      {ranges.map((r, i) => {
        const isActive = i === activeIndex;
        return (
          <button
            key={r.label} type="button" aria-pressed={isActive} onClick={() => onChange(i)}
            className={`px-3 py-1 text-xs rounded-full transition-colors whitespace-nowrap focus:outline-none focus-visible:ring-1 focus-visible:ring-accent ${
              isActive
                ? 'bg-accent text-white font-medium'
                : 'bg-bg-secondary text-text-muted hover:text-text-primary border border-border/50'
            }`}
          >
            {r.label}
          </button>
        );
      })}
    </div>
  );
}
