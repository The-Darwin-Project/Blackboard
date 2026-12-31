// BlackBoard/ui/src/components/workspace/WorkspaceHubFilterPopover.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; uses useDismissOnOutsideOrEscape for Escape-stack & outside-click dismissal.
// 2. [Pattern]: Accessible dialog popover exposing Group By (status|project), Sort By (newest|most_active|oldest), and Closed Only switch.
import { useRef, useState } from 'react';
import { SlidersHorizontal } from 'lucide-react';
import { useDismissOnOutsideOrEscape } from '../../hooks/useDismissOnOutsideOrEscape';

export type HubGroupBy = 'status' | 'project';
export type HubSortBy = 'newest' | 'most_active' | 'oldest';

export interface WorkspaceHubFilterPopoverProps {
  groupBy: HubGroupBy;
  onChangeGroupBy: (next: HubGroupBy) => void;
  sortBy: HubSortBy;
  onChangeSortBy: (next: HubSortBy) => void;
  closedOnly: boolean;
  onChangeClosedOnly: (next: boolean) => void;
}

export default function WorkspaceHubFilterPopover({
  groupBy, onChangeGroupBy, sortBy, onChangeSortBy, closedOnly, onChangeClosedOnly,
}: WorkspaceHubFilterPopoverProps) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  useDismissOnOutsideOrEscape(open, rootRef, () => setOpen(false));

  const isFiltered = groupBy !== 'status' || sortBy !== 'newest' || closedOnly;
  const segBtn = (active: boolean) => `flex-1 py-1 px-1.5 rounded text-xs font-medium transition-colors whitespace-nowrap ${
    active ? 'bg-bg-primary text-text-primary shadow-xs' : 'text-text-muted hover:text-text-secondary'
  }`;

  return (
    <div ref={rootRef} className="relative">
      <button
        type="button"
        aria-label="Filter and sort conversations"
        aria-haspopup="dialog"
        aria-expanded={open}
        title="Filter & sort"
        onClick={() => setOpen((v) => !v)}
        className={`p-1 rounded transition-colors ${
          open || isFiltered ? 'text-accent-text bg-accent/15' : 'text-text-muted hover:text-text-secondary hover:bg-bg-tertiary'
        }`}
      >
        <SlidersHorizontal size={13} />
      </button>

      {open && (
        <div
          role="dialog"
          aria-label="Filter and sort conversations"
          className="absolute right-0 top-full mt-1 w-64 rounded-lg border border-border bg-bg-secondary shadow-xl p-2.5 space-y-2.5 z-50"
        >
          <div className="space-y-1">
            <div className="text-[11px] font-medium text-text-muted uppercase tracking-wide">Group By</div>
            <div className="grid grid-cols-2 p-0.5 rounded-md bg-bg-tertiary/70 border border-border/50">
              <button type="button" aria-pressed={groupBy === 'status'} onClick={() => onChangeGroupBy('status')} className={segBtn(groupBy === 'status')}>Status</button>
              <button type="button" aria-pressed={groupBy === 'project'} onClick={() => onChangeGroupBy('project')} className={segBtn(groupBy === 'project')}>Project</button>
            </div>
          </div>

          <div className="space-y-1">
            <div className="text-[11px] font-medium text-text-muted uppercase tracking-wide">Sort By</div>
            <div className="grid grid-cols-3 p-0.5 rounded-md bg-bg-tertiary/70 border border-border/50">
              <button type="button" aria-pressed={sortBy === 'newest'} onClick={() => onChangeSortBy('newest')} className={segBtn(sortBy === 'newest')}>Newest</button>
              <button type="button" aria-pressed={sortBy === 'most_active'} onClick={() => onChangeSortBy('most_active')} className={segBtn(sortBy === 'most_active')}>Most Active</button>
              <button type="button" aria-pressed={sortBy === 'oldest'} onClick={() => onChangeSortBy('oldest')} className={segBtn(sortBy === 'oldest')}>Oldest</button>
            </div>
          </div>

          <div className="flex items-center justify-between pt-1 border-t border-border/50">
            <span className="text-xs text-text-secondary">Closed Only</span>
            <button
              type="button"
              role="switch"
              aria-checked={closedOnly}
              aria-label="Closed Only"
              onClick={() => onChangeClosedOnly(!closedOnly)}
              className={`w-8 h-4.5 rounded-full transition-colors p-0.5 ${closedOnly ? 'bg-accent' : 'bg-bg-tertiary border border-border'}`}
            >
              <span className={`block w-3.5 h-3.5 rounded-full bg-text-primary transition-transform ${closedOnly ? 'translate-x-3.5' : 'translate-x-0'}`} />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
