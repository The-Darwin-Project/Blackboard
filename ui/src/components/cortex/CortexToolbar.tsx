// BlackBoard/ui/src/components/cortex/CortexToolbar.tsx
// @ai-rules:
// 1. [Constraint]: Use explicit px text sizing (text-[10px]/text-[11px]) to stay crisp under html { font-size: 124% }.
// 2. [Pattern]: Lens button labels match /Live Orbit/i, /Knowledge Nebulae/i, /Causal DAG/i for URL-synced lens ATDD contracts.
// 3. [Gotcha]: Keep cluster pill labels concise (C0..C11) without embedding service names so button queries do not collide with Inspector endpoints.
import { memo, type FC } from 'react';
import { AlertTriangle, RotateCcw, Search } from 'lucide-react';
import type { TopologyCommunity } from '../../api/types';

export type CortexViewLens = 'orbit' | 'nebulae' | 'dag';
export type DagDirection = 'LR' | 'UD';
export type DagScope = 'focused' | 'all';

export interface CortexToolbarProps {
  view: CortexViewLens;
  onViewChange: (view: CortexViewLens) => void;
  nodeCount: number;
  edgeCount: number;
  communityCount: number;
  activeEventCount: number;
  kgDegraded?: boolean;
  dagDirection: DagDirection;
  onDagDirectionChange: (dir: DagDirection) => void;
  dagScope: DagScope;
  onDagScopeChange: (scope: DagScope) => void;
  includeEvents: boolean;
  onIncludeEventsChange: (include: boolean) => void;
  searchQuery: string;
  onSearchChange: (query: string) => void;
  typeFilter: string;
  onTypeFilterChange: (type: string) => void;
  communities: TopologyCommunity[];
  selectedCommunity: string | null;
  onCommunityChange: (communityId: string | null) => void;
  hasSpotlight: boolean;
  onClearSpotlight: () => void;
}

const LENS_OPTIONS: ReadonlyArray<{ id: CortexViewLens; label: string }> = [
  { id: 'orbit', label: 'Live Orbit + Nebulae' },
  { id: 'nebulae', label: 'Knowledge Nebulae' },
  { id: 'dag', label: 'Causal DAG' },
];

const TYPE_OPTIONS: ReadonlyArray<{ value: string; label: string }> = [
  { value: 'all', label: 'All Types' },
  { value: 'service', label: 'Service' },
  { value: 'event', label: 'Event' },
  { value: 'fix', label: 'Fix' },
  { value: 'lesson', label: 'Lesson' },
  { value: 'knowledge', label: 'Knowledge' },
  { value: 'memory', label: 'Memory' },
  { value: 'skill', label: 'Skill' },
  { value: 'executive', label: 'Executive' },
];

const pillCls = (active: boolean) =>
  `px-2 py-1 rounded text-[10px] font-medium transition-colors border whitespace-nowrap ${
    active
      ? 'bg-sky-500/20 text-sky-300 border-sky-400/50'
      : 'bg-slate-900/80 text-slate-400 border-slate-800 hover:text-slate-200 hover:border-slate-700'
  }`;

const CortexToolbar: FC<CortexToolbarProps> = ({
  view,
  onViewChange,
  nodeCount,
  edgeCount,
  communityCount,
  activeEventCount,
  kgDegraded = false,
  dagDirection,
  onDagDirectionChange,
  dagScope,
  onDagScopeChange,
  includeEvents,
  onIncludeEventsChange,
  searchQuery,
  onSearchChange,
  typeFilter,
  onTypeFilterChange,
  communities,
  selectedCommunity,
  onCommunityChange,
  hasSpotlight,
  onClearSpotlight,
}) => {
  const clusterPills = communities.filter(c => !c.is_global).slice(0, 12);
  const hasGlobalEntry = communities.some(c => c.is_global || c.id === 'global');

  return (
    <div className="flex-shrink-0 bg-[#080d17] border-b border-slate-800/90 px-3 py-1.5 space-y-1.5 select-none">
      {/* Row 1: KPI ribbon + 3 Lens pills + DAG controls + Past Events */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5">
          <div className="flex items-center gap-2 px-2 py-1 rounded bg-slate-900/90 border border-slate-800 text-[10px] font-mono text-slate-300">
            <span><strong className="text-slate-100">{nodeCount}</strong> nodes</span>
            <span className="text-slate-700">|</span>
            <span><strong className="text-slate-100">{edgeCount}</strong> edges</span>
            <span className="text-slate-700">|</span>
            <span><strong className="text-slate-100">{communityCount}</strong> clusters</span>
            <span className="text-slate-700">|</span>
            <span><strong className="text-emerald-400">{activeEventCount}</strong> active</span>
          </div>
          {kgDegraded && (
            <span
              className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-medium bg-amber-500/15 text-amber-300 border border-amber-500/30"
              title="Knowledge Graph store degraded; showing fallback topology"
            >
              <AlertTriangle size={10} />
              KG degraded
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <div className="flex items-center gap-1" role="group" aria-label="Cortex lenses">
            {LENS_OPTIONS.map(lens => (
              <button
                key={lens.id}
                type="button"
                aria-pressed={view === lens.id}
                onClick={() => onViewChange(lens.id)}
                className={pillCls(view === lens.id)}
              >
                {lens.label}
              </button>
            ))}
          </div>

          {view === 'dag' && (
            <div className="flex items-center gap-1 pl-1.5 border-l border-slate-800">
              <div className="flex items-center rounded overflow-hidden border border-slate-800">
                {(['LR', 'UD'] as const).map(dir => (
                  <button
                    key={dir}
                    type="button"
                    aria-pressed={dagDirection === dir}
                    onClick={() => onDagDirectionChange(dir)}
                    className={`px-1.5 py-1 text-[10px] font-mono transition-colors ${
                      dagDirection === dir
                        ? 'bg-indigo-500/25 text-indigo-300'
                        : 'bg-slate-900 text-slate-400 hover:text-slate-200'
                    }`}
                  >
                    {dir}
                  </button>
                ))}
              </div>
              <div className="flex items-center rounded overflow-hidden border border-slate-800">
                <button
                  type="button"
                  aria-pressed={dagScope === 'focused'}
                  onClick={() => onDagScopeChange('focused')}
                  className={`px-2 py-1 text-[10px] transition-colors ${
                    dagScope === 'focused'
                      ? 'bg-indigo-500/25 text-indigo-300'
                      : 'bg-slate-900 text-slate-400 hover:text-slate-200'
                  }`}
                >
                  C0 Focused
                </button>
                <button
                  type="button"
                  aria-pressed={dagScope === 'all'}
                  onClick={() => onDagScopeChange('all')}
                  className={`px-2 py-1 text-[10px] transition-colors ${
                    dagScope === 'all'
                      ? 'bg-indigo-500/25 text-indigo-300'
                      : 'bg-slate-900 text-slate-400 hover:text-slate-200'
                  }`}
                >
                  All Chains
                </button>
              </div>
            </div>
          )}

          <button
            type="button"
            aria-pressed={includeEvents}
            onClick={() => onIncludeEventsChange(!includeEvents)}
            className={pillCls(includeEvents)}
          >
            Past Events
          </button>
        </div>
      </div>

      {/* Row 2: Search + Type Filter + Clear Spotlight + Community Pills & Dropdown */}
      <div className="flex flex-wrap items-center gap-1.5">
        <div className="relative flex items-center">
          <Search size={11} className="absolute left-2 text-slate-500 pointer-events-none" />
          <input
            type="search"
            value={searchQuery}
            onChange={e => onSearchChange(e.target.value)}
            placeholder="Search nodes..."
            aria-label="Search cortex nodes"
            className="w-40 pl-6 pr-2 py-1 rounded bg-slate-950 border border-slate-800 text-[11px] text-slate-200 placeholder:text-slate-500 focus:outline-none focus:border-sky-500/60"
          />
        </div>

        <select
          value={typeFilter}
          onChange={e => onTypeFilterChange(e.target.value)}
          aria-label="Filter by node type"
          className="px-2 py-1 rounded bg-slate-950 border border-slate-800 text-[10px] text-slate-300 focus:outline-none focus:border-sky-500/60"
        >
          {TYPE_OPTIONS.map(opt => (
            <option key={opt.value} value={opt.value}>{opt.label}</option>
          ))}
        </select>

        {hasSpotlight && (
          <button
            type="button"
            onClick={onClearSpotlight}
            className="inline-flex items-center gap-1 px-2 py-1 rounded text-[10px] font-medium bg-rose-500/15 text-rose-300 border border-rose-500/30 hover:bg-rose-500/25 transition-colors"
          >
            <RotateCcw size={10} />
            Clear Spotlight
          </button>
        )}

        <div className="flex items-center gap-1 ml-auto overflow-x-auto max-w-full">
          {clusterPills.map(c => (
            <button
              key={c.id}
              type="button"
              aria-pressed={selectedCommunity === c.id}
              onClick={() => onCommunityChange(selectedCommunity === c.id ? null : c.id)}
              title={`${c.label} (${c.node_count} nodes)`}
              className={pillCls(selectedCommunity === c.id)}
            >
              {c.id}
            </button>
          ))}

          <select
            value={selectedCommunity ?? ''}
            onChange={e => onCommunityChange(e.target.value || null)}
            aria-label="Filter by community"
            className="px-2 py-1 rounded bg-slate-950 border border-slate-800 text-[10px] text-slate-300 focus:outline-none focus:border-sky-500/60"
          >
            <option value="">All Communities</option>
            {communities.map(c => (
              <option key={c.id} value={c.id}>
                {c.is_global || c.id === 'global' ? 'Global / Cross-Service' : `${c.label} (${c.node_count})`}
              </option>
            ))}
            {!hasGlobalEntry && <option value="global">Global / Cross-Service</option>}
          </select>
        </div>
      </div>
    </div>
  );
};

export default memo(CortexToolbar);
