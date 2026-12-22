// BlackBoard/ui/src/components/cortex/CortexToolbar.tsx
// @ai-rules:
// 1. [Constraint]: Use explicit px text sizing (text-[10px]/text-[11px]) to stay crisp under html { font-size: 124% }.
// 2. [Pattern]: Lens button labels match /Live Orbit/i, /Knowledge Nebulae/i, /Causal DAG/i for URL-synced lens ATDD contracts;
//    Motion Play/Pause toggle is disabled with aria-pressed="false" in 'dag' lens.
// 3. [Gotcha]: Cluster pills render c.id as button text so getByRole('button', { name }) stays unambiguous; c.label is used only in title and <option> — prefer getByRole over broad getByText in tests.
import { memo, useState, type FC } from 'react';
import { AlertTriangle, Hash, Pause, Play, RotateCcw, Search } from 'lucide-react';
import type { TopologyCommunity } from '../../api/types';

export type CortexViewLens = 'orbit' | 'nebulae' | 'dag';
export type DagDirection = 'LR' | 'UD';
export type DagScope = 'focused' | 'all';
export type OffRingCollection = 'knowledge' | 'lesson' | 'memory' | 'event';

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
  physicsEnabled?: boolean;
  onPhysicsToggle?: () => void;
  searchQuery: string;
  onSearchChange: (query: string) => void;
  typeFilter: string;
  onTypeFilterChange: (type: string) => void;
  communities: TopologyCommunity[];
  selectedCommunity: string | null;
  onCommunityChange: (communityId: string | null) => void;
  hasSpotlight: boolean;
  onClearSpotlight: () => void;
  lookupCollection?: OffRingCollection;
  onLookupCollectionChange?: (collection: OffRingCollection) => void;
  lookupId?: string;
  onLookupIdChange?: (id: string) => void;
  onLookupSubmit?: () => void;
  lookupError?: string | null;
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
  physicsEnabled,
  onPhysicsToggle,
  searchQuery,
  onSearchChange,
  typeFilter,
  onTypeFilterChange,
  communities,
  selectedCommunity,
  onCommunityChange,
  hasSpotlight,
  onClearSpotlight,
  lookupCollection = 'knowledge',
  onLookupCollectionChange,
  lookupId = '',
  onLookupIdChange,
  onLookupSubmit,
  lookupError = null,
}) => {
  const [lookupOpen, setLookupOpen] = useState(false);
  const [hiddenError, setHiddenError] = useState<string | null>(null);
  const showLookup = lookupOpen || (Boolean(lookupError) && lookupError !== hiddenError);
  const toggleLookup = () => {
    if (showLookup) {
      setLookupOpen(false);
      if (lookupError) setHiddenError(lookupError);
    } else {
      setLookupOpen(true);
    }
  };
  const clusterPills = communities.filter(c => !c.is_global).slice(0, 12);
  const hasGlobalEntry = communities.some(c => c.is_global || c.id === 'global');
  const motionActive = Boolean(physicsEnabled) && view !== 'dag';

  return (
    <div className="flex-shrink-0 bg-[#080d17] border-b border-slate-800/90 px-3 py-1.5 space-y-1.5 select-none">
      {/* Row 1: KPI ribbon + 3 Lens pills (left) | DAG controls + Past Events (right) */}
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
          <div className="flex flex-wrap items-center gap-1" role="group" aria-label="Cortex lenses">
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

          {onPhysicsToggle && (
            <button
              type="button"
              aria-pressed={motionActive}
              disabled={view === 'dag'}
              title={view === 'dag' ? 'Motion disabled in Causal DAG lens' : motionActive ? 'Pause orbital motion' : 'Resume orbital motion'}
              onClick={onPhysicsToggle}
              className={`inline-flex items-center gap-1 ${pillCls(motionActive)} ${view === 'dag' ? 'opacity-50 cursor-not-allowed' : ''}`}
            >
              {motionActive ? <Pause size={10} /> : <Play size={10} />}
              Motion
            </button>
          )}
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

        {onLookupSubmit && (
          <div className="flex flex-wrap items-center gap-1">
            <button
              type="button"
              aria-expanded={showLookup}
              onClick={toggleLookup}
              className={`inline-flex items-center gap-1 ${pillCls(showLookup)}`}
              title="Look up an off-ring node by ID"
            >
              <Hash size={10} />
              ID Lookup
            </button>
            {showLookup && (
              <div className="flex items-center gap-1 pl-1 border-l border-slate-800">
                <select
                  value={lookupCollection}
                  onChange={e => onLookupCollectionChange?.(e.target.value as OffRingCollection)}
                  aria-label="Off-ring collection"
                  className="bg-slate-950 border border-slate-800 rounded px-1.5 py-1 text-[10px] text-slate-300 focus:outline-none focus:border-sky-500/60"
                >
                  <option value="knowledge">Fact ID</option>
                  <option value="lesson">Lesson ID</option>
                  <option value="memory">Memory ID</option>
                  <option value="event">Event ID</option>
                </select>
                <input
                  value={lookupId}
                  onChange={e => onLookupIdChange?.(e.target.value)}
                  onKeyDown={e => {
                    if (e.key === 'Enter') onLookupSubmit();
                    if (e.key === 'Escape') {
                      setLookupOpen(false);
                      if (lookupError) setHiddenError(lookupError);
                    }
                  }}
                  placeholder="Lookup off-ring by ID..."
                  aria-label="Lookup off-ring neuron ID"
                  className="w-36 bg-slate-950 border border-slate-800 rounded px-2 py-1 text-[10px] text-slate-200 placeholder:text-slate-500 focus:outline-none focus:border-sky-500/60"
                />
                <button
                  type="button"
                  onClick={onLookupSubmit}
                  aria-label="Look up off-ring neuron"
                  className="p-1 rounded text-slate-400 hover:text-sky-300 hover:bg-slate-800/80 transition-colors"
                  title="Look up"
                >
                  <Search size={11} />
                </button>
                {lookupError && (
                  <span className="text-[10px] text-red-400 whitespace-nowrap">{lookupError}</span>
                )}
              </div>
            )}
          </div>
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
