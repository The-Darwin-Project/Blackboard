// BlackBoard/ui/src/components/cortex/CortexInspectorRail.tsx
// @ai-rules:
// 1. [Pattern]: Docked collapsible 3-tab right rail (Entity/Edge Inspector, Cortex Feed, Event Drill-Down).
// 2. [Constraint]: Uses explicit px text sizing (text-[10px]/text-[11px]) and #080d17 dark palette.
// 3. [Pattern]: Controlled open/activeTab state so CortexPage auto-switches to Inspector on node/edge select and Drill-Down on event select.
import { memo, type FC } from 'react';
import { Activity, ChevronLeft, ChevronRight, Layers, Search } from 'lucide-react';
import CortexLiveFeed from './CortexLiveFeed';
import EventDrillDown from './EventDrillDown';
import NeuronInfoPanel from './NeuronInfoPanel';
import type { TopologyEdge, TopologyNode } from '../../api/types';
import type {
  CortexShadowMessage,
  CortexStatusMessage,
  CortexThinkingMessage,
  Neuron,
  PulseBatch,
  WhisperMessage,
} from './types';

export type InspectorRailTab = 'inspector' | 'feed' | 'drilldown';

export interface CortexInspectorRailProps {
  open: boolean;
  onToggleOpen: () => void;
  activeTab: InspectorRailTab;
  onTabChange: (tab: InspectorRailTab) => void;
  selectedNeuron: Neuron | null;
  selectedTopologyNode?: TopologyNode | null;
  selectedEdge?: TopologyEdge | null;
  topologyNodes?: TopologyNode[];
  topologyEdges?: TopologyEdge[];
  onSelectNode: (nodeId: string) => void;
  onCloseInspector: () => void;
  selectedEventId: string | null;
  onCloseEventDrillDown: () => void;
  onTraceCausalDag?: (eventId: string) => void;
  allNeurons: Neuron[];
  liveBatches: PulseBatch[];
  thinkingEntries: CortexThinkingMessage[];
  shadowEntries: CortexShadowMessage[];
  whisperEntries: WhisperMessage[];
  cortexStatus?: CortexStatusMessage | null;
  heartbeatType?: 'spike' | 'wave' | null;
  heartbeatTick?: number;
  glowingIds: Set<string>;
}

const TABS: ReadonlyArray<{ id: InspectorRailTab; label: string; title: string; icon: typeof Search }> = [
  { id: 'inspector', label: 'Inspector', title: 'Entity / Edge Inspector', icon: Search },
  { id: 'feed', label: 'Cortex Feed', title: 'Cortex Feed (JARVIS)', icon: Activity },
  { id: 'drilldown', label: 'Event Drill-Down', title: 'Event Drill-Down', icon: Layers },
];

const CortexInspectorRail: FC<CortexInspectorRailProps> = ({
  open,
  onToggleOpen,
  activeTab,
  onTabChange,
  selectedNeuron,
  selectedTopologyNode,
  selectedEdge,
  topologyNodes = [],
  topologyEdges = [],
  onSelectNode,
  onCloseInspector,
  selectedEventId,
  onCloseEventDrillDown,
  onTraceCausalDag,
  allNeurons,
  liveBatches,
  thinkingEntries,
  shadowEntries,
  whisperEntries,
  cortexStatus,
  heartbeatType,
  heartbeatTick,
  glowingIds,
}) => (
  <aside
    className={`flex-shrink-0 flex flex-col bg-[#080d17] border-l border-slate-800/90 transition-all duration-200 ${
      open ? 'w-96' : 'w-10'
    }`}
  >
    <button
      type="button"
      onClick={onToggleOpen}
      aria-label={open ? 'Collapse Cortex rail' : 'Expand Cortex rail'}
      aria-expanded={open}
      className="flex-shrink-0 flex items-center gap-1.5 px-2.5 py-2 bg-slate-950/90 text-slate-400 hover:text-slate-100 transition-colors border-b border-slate-800"
      title={open ? 'Collapse Cortex rail' : 'Expand Cortex rail'}
    >
      {open ? <ChevronRight size={14} /> : <ChevronLeft size={14} />}
      {open && <span className="text-[10px] font-semibold uppercase tracking-wider">Cortex Rail</span>}
    </button>

    {open && (
      <>
        <div role="tablist" aria-label="Cortex inspector tabs" className="flex-shrink-0 grid grid-cols-3 border-b border-slate-800 bg-slate-950/60">
          {TABS.map(tab => {
            const Icon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                id={`cortex-tab-${tab.id}`}
                type="button"
                role="tab"
                aria-selected={active}
                aria-controls={`cortex-tabpanel-${tab.id}`}
                title={tab.title}
                onClick={() => onTabChange(tab.id)}
                className={`flex items-center justify-center gap-1 px-1.5 py-2 text-[10px] font-medium border-b-2 transition-colors ${
                  active
                    ? 'border-sky-400 text-sky-300 bg-sky-500/10'
                    : 'border-transparent text-slate-400 hover:text-slate-200 hover:bg-slate-900/60'
                }`}
              >
                <Icon size={11} className="flex-shrink-0" />
                <span className="truncate">{tab.label}</span>
              </button>
            );
          })}
        </div>

        <div
          id={`cortex-tabpanel-${activeTab}`}
          role="tabpanel"
          aria-labelledby={`cortex-tab-${activeTab}`}
          className="flex-1 min-h-0 overflow-hidden"
        >
          {activeTab === 'inspector' && (
            <NeuronInfoPanel
              neuron={selectedNeuron}
              topologyNode={selectedTopologyNode}
              selectedEdge={selectedEdge}
              topologyNodes={topologyNodes}
              topologyEdges={topologyEdges}
              onSelectNode={onSelectNode}
              onClose={onCloseInspector}
            />
          )}

          {activeTab === 'feed' && (
            <CortexLiveFeed
              entries={thinkingEntries}
              whispers={whisperEntries}
              cortexStatus={cortexStatus}
              heartbeatType={heartbeatType}
              heartbeatTick={heartbeatTick}
              className="h-full"
            />
          )}

          {activeTab === 'drilldown' && (
            selectedEventId ? (
              <EventDrillDown
                eventId={selectedEventId}
                allNeurons={allNeurons}
                liveBatches={liveBatches}
                thinkingEntries={thinkingEntries}
                shadowEntries={shadowEntries}
                whisperEntries={whisperEntries}
                cortexStatus={cortexStatus}
                heartbeatType={heartbeatType}
                heartbeatTick={heartbeatTick}
                glowingIds={glowingIds}
                onClose={onCloseEventDrillDown}
                onTraceCausalDag={onTraceCausalDag}
              />
            ) : (
              <div className="h-full flex items-center justify-center p-4 text-center text-[11px] text-slate-400">
                Select an active event from the bottom bar to open its pulse timeline, friction indicators, and JARVIS stream.
              </div>
            )
          )}
        </div>
      </>
    )}
  </aside>
);

export default memo(CortexInspectorRail);
