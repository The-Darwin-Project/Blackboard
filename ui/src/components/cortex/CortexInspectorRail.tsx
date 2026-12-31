// BlackBoard/ui/src/components/cortex/CortexInspectorRail.tsx
// @ai-rules:
// 1. [Pattern]: Resizable collapsible 3-tab right rail (Entity/Edge Inspector, Cortex Feed, Event Drill-Down) backed by useResizablePanel.
// 2. [Constraint]: Reserves pl-1.5 gutter for left-edge resize handle so it never overlaps inner scrollbars; overlays when container or viewport < 900px.
// 3. [Pattern]: Uses shared <Tabs>/<TabPanel> (WAI-ARIA roving tabIndex + arrow-key nav), overlay Escape stack, and @theme tokens.
import { memo, useContext, useEffect, useRef, useState, useSyncExternalStore, type FC, type KeyboardEvent, type RefObject } from 'react';
import { Activity, ChevronLeft, ChevronRight, Layers, Search } from 'lucide-react';
import { useResizablePanel } from '../../hooks/useResizablePanel';
import { OverlayDepthContext, getFocusableElements, isTopOverlay, pushOverlayEscape } from '../../utils/overlayStack';
import Tabs, { TabPanel, type TabItem } from '../ui/Tabs';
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

const RAIL_TABS: ReadonlyArray<TabItem<InspectorRailTab>> = [
  { id: 'inspector', label: <span className="inline-flex items-center gap-1"><Search size={11} className="flex-shrink-0" /><span>Inspector</span></span> },
  { id: 'feed', label: <span className="inline-flex items-center gap-1"><Activity size={11} className="flex-shrink-0" /><span>Cortex Feed</span></span> },
  { id: 'drilldown', label: <span className="inline-flex items-center gap-1"><Layers size={11} className="flex-shrink-0" /><span>Event Drill-Down</span></span> },
];

const MIN_RAIL_WIDTH = 300;
const MAX_RAIL_WIDTH = 560;
const KBD_RESIZE_STEP = 24;
const RAIL_STORAGE_KEY = 'darwin:cortexInspectorWidth';
const OVERLAY_QUERY = '(max-width: 899px)';

function subscribeNarrowViewport(onStoreChange: () => void): () => void {
  if (typeof window === 'undefined') return () => {};
  if (typeof window.matchMedia === 'function') {
    const mql = window.matchMedia(OVERLAY_QUERY);
    if (typeof mql.addEventListener === 'function') {
      mql.addEventListener('change', onStoreChange);
      return () => { if (typeof mql.removeEventListener === 'function') mql.removeEventListener('change', onStoreChange); };
    }
  }
  window.addEventListener('resize', onStoreChange);
  return () => window.removeEventListener('resize', onStoreChange);
}

function getNarrowViewportSnapshot(): boolean {
  if (typeof window === 'undefined') return false;
  if (typeof window.matchMedia === 'function') return window.matchMedia(OVERLAY_QUERY).matches;
  return window.innerWidth < 900;
}

function useIsNarrowContainer(panelRef: RefObject<HTMLElement | null>): boolean {
  const viewportNarrow = useSyncExternalStore(subscribeNarrowViewport, getNarrowViewportSnapshot, () => false);
  const [containerNarrow, setContainerNarrow] = useState<boolean | null>(null);

  useEffect(() => {
    const parent = panelRef.current?.parentElement;
    if (!parent || typeof ResizeObserver === 'undefined') return;
    const ro = new ResizeObserver((entries) => {
      const width = entries[0]?.contentRect.width ?? 0;
      if (width > 0) setContainerNarrow(width < 900);
    });
    ro.observe(parent);
    return () => ro.disconnect();
  }, [panelRef]);

  return containerNarrow ?? viewportNarrow;
}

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
}) => {
  const depth = useContext(OverlayDepthContext);
  const { size: width, maxSize, setSize, isResizing, startResize, panelRef } = useResizablePanel<HTMLElement>({
    direction: 'horizontal',
    anchor: 'right',
    defaultSize: 384,
    min: MIN_RAIL_WIDTH,
    max: MAX_RAIL_WIDTH,
    maxViewportRatio: 0.45,
    storageKey: RAIL_STORAGE_KEY,
    enabled: open,
  });
  const isOverlay = useIsNarrowContainer(panelRef);

  const triggerRef = useRef<HTMLButtonElement>(null);
  const wasOverlayOpenRef = useRef(false);
  const previousFocusRef = useRef<HTMLElement | null>(null);
  const onToggleOpenRef = useRef(onToggleOpen);
  useEffect(() => { onToggleOpenRef.current = onToggleOpen; }, [onToggleOpen]);

  useEffect(() => {
    const active = open && isOverlay;
    if (active && !wasOverlayOpenRef.current) {
      const current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
      previousFocusRef.current = current && !panelRef.current?.contains(current) ? current : null;
    } else if (!active && wasOverlayOpenRef.current) {
      const prev = previousFocusRef.current;
      previousFocusRef.current = null;
      if (prev && prev.isConnected) prev.focus();
      else triggerRef.current?.focus();
    }
    wasOverlayOpenRef.current = active;
  }, [open, isOverlay, panelRef]);

  useEffect(() => {
    if (!open || !isOverlay) return;
    const panel = panelRef.current;
    const popEscape = pushOverlayEscape(() => onToggleOpenRef.current(), depth + 0.5);
    if (panel && isTopOverlay(popEscape.token) && !panel.contains(document.activeElement)) {
      (triggerRef.current ?? getFocusableElements(panel)[0] ?? panel).focus();
    }
    const onTab = (e: globalThis.KeyboardEvent) => {
      if (e.key !== 'Tab' || !panelRef.current || !isTopOverlay(popEscape.token)) return;
      const nodes = getFocusableElements(panelRef.current);
      if (nodes.length === 0) { e.preventDefault(); panelRef.current.focus(); return; }
      const [first, last, active] = [nodes[0], nodes[nodes.length - 1], document.activeElement];
      if (e.shiftKey && (active === first || !panelRef.current.contains(active))) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && (active === last || !panelRef.current.contains(active))) { e.preventDefault(); first.focus(); }
    };
    window.addEventListener('keydown', onTab, true);
    return () => {
      popEscape();
      window.removeEventListener('keydown', onTab, true);
    };
  }, [open, isOverlay, depth, panelRef]);

  const handleSeparatorKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
    e.preventDefault();
    const delta = e.key === 'ArrowLeft' ? KBD_RESIZE_STEP : -KBD_RESIZE_STEP;
    setSize(Math.round(width + delta));
  };

  const asideClass = open
    ? (isOverlay
      ? 'absolute right-0 top-0 bottom-0 z-30 flex flex-col bg-bg-secondary border-l border-border shadow-2xl max-w-[calc(100vw-2rem)]'
      : 'relative flex-shrink-0 flex flex-col bg-bg-secondary border-l border-border pl-1.5')
    : 'relative flex-shrink-0 flex flex-col bg-bg-secondary border-l border-border w-10';

  return (
    <>
      {open && isOverlay && (
        <button
          type="button"
          aria-label="Close Cortex rail overlay"
          onClick={onToggleOpen}
          className="absolute inset-0 z-20 bg-black/40 cursor-default"
        />
      )}
      <aside
        ref={panelRef}
        role={open && isOverlay ? 'dialog' : undefined}
        aria-modal={open && isOverlay ? true : undefined}
        aria-label={open && isOverlay ? 'Cortex Inspector Rail' : undefined}
        className={asideClass}
        style={open ? { width: isOverlay ? 'min(384px, calc(100vw - 2rem))' : width } : undefined}
      >
        {open && !isOverlay && (
          <div
            role="separator"
            tabIndex={0}
            aria-orientation="vertical"
            aria-label="Resize Cortex inspector rail"
            aria-valuemin={MIN_RAIL_WIDTH}
            aria-valuemax={maxSize}
            aria-valuenow={Math.round(width)}
            onMouseDown={startResize}
            onKeyDown={handleSeparatorKeyDown}
            className={`absolute left-0 top-0 bottom-0 w-1.5 cursor-col-resize z-10 transition-colors focus:outline-none focus-visible:bg-accent/60 ${
              isResizing ? 'bg-accent/60' : 'hover:bg-accent/30'
            }`}
          />
        )}

        <button
          ref={triggerRef}
          type="button"
          onClick={onToggleOpen}
          aria-label={open ? 'Collapse Cortex rail' : 'Expand Cortex rail'}
          aria-expanded={open}
          className="flex-shrink-0 flex items-center gap-1.5 px-2.5 py-2 bg-bg-primary/60 text-text-secondary hover:text-text-primary transition-colors border-b border-border"
          title={open ? 'Collapse Cortex rail' : 'Expand Cortex rail'}
        >
          {open ? <ChevronRight size={14} /> : <ChevronLeft size={14} />}
          {open && <span className="text-[10px] font-semibold uppercase tracking-wider">Cortex Rail</span>}
        </button>

        {open && (
          <Tabs
            tabs={RAIL_TABS}
            activeId={activeTab}
            onChange={onTabChange}
            ariaLabel="Cortex inspector tabs"
            idPrefix="cortex"
            variant="underline"
            className="flex-1 min-h-0 flex flex-col overflow-hidden bg-bg-primary/30"
          >
            <TabPanel id={activeTab} idPrefix="cortex" className="flex-1 min-h-0 overflow-hidden">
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
                  <div className="h-full flex items-center justify-center p-4 text-center text-xs text-text-muted">
                    Select an active event from the bottom bar to open its pulse timeline, friction indicators, and JARVIS stream.
                  </div>
                )
              )}
            </TabPanel>
          </Tabs>
        )}
      </aside>
    </>
  );
};

export default memo(CortexInspectorRail);
