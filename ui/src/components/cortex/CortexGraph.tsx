// BlackBoard/ui/src/components/cortex/CortexGraph.tsx
// @ai-rules:
// 1. [Pattern]: Thin Sigma v3 shell owning lifted workingSetRefs (cleared ONLY on CortexGraph unmount),
//    pre-mount WebGL probe, WebGLErrorBoundary, and bounded remount recovery (MAX_REMOUNTS = 3).
// 2. [Constraint]: Ring layout (Orbit lens): executive (r=280), skills (r=460), knowledge (2-tier r=670/860 Fermat discs, global dust belt r=980-1220),
//    events (r=1340). Zero FA2 WebWorker. @react-sigma/core/lib/style.css is imported in main.tsx before index.css.
// 3. [Gotcha]: SIGMA_SETTINGS is a stable module constant so SigmaContainer never recreates WebGL contexts on re-render.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { SigmaContainer } from '@react-sigma/core';
import { MultiGraph } from 'graphology';
import { NodeCircleProgram } from 'sigma/rendering';
import { NodeSquareProgram } from '@sigma/node-square';
import { NodeBorderProgram } from '@sigma/node-border';
import EdgeCurveProgram from '@sigma/edge-curve';
import type { ActiveEvent, CognitiveTopologyResponse } from '../../api/types';
import { createPhysicsWorld, type PhysicsWorld } from '../../lib/graph/orbitalPhysics';
import type { DagDirection } from '../../lib/graph/types';
import { DragAndEdgeHandler } from './DragAndEdgeHandler';
import { GraphLoader } from './GraphLoader';
import { NavigationControls } from './NavigationControls';
import { NodeDiamondProgram } from './NodeDiamondProgram';
import { PhysicsController } from './PhysicsController';
import { PulseEffectsOverlay } from './PulseEffectsOverlay';
import { WebGLContextGuard, WebGLErrorBoundary, WebGLFallbackCard } from './WebGLContextGuard';
import { buildMergedGraphData, type CortexView } from './graphMerge';
import { probeWebGLAvailability, type WorkingSetRefs } from './graphSync';
import type { Neuron, PulseBatch } from './types';

const MAX_REMOUNTS = 3;
const SIGMA_STYLE = { width: '100%', height: '100%', background: 'transparent', position: 'relative' as const };
const SIGMA_SETTINGS = {
  allowInvalidContainer: true,
  defaultNodeColor: '#475569',
  defaultEdgeColor: '#1e293b',
  labelColor: { color: '#94a3b8' },
  labelFont: 'Inter, system-ui, sans-serif',
  labelSize: 10,
  labelRenderedSizeThreshold: 6,
  renderLabels: true,
  enableEdgeEvents: true,
  zIndex: true,
  stagePadding: 30,
  nodeProgramClasses: { circle: NodeCircleProgram, square: NodeSquareProgram, diamond: NodeDiamondProgram, border: NodeBorderProgram },
  edgeProgramClasses: { curved: EdgeCurveProgram },
};

export interface CortexGraphProps {
  neurons: Neuron[];
  glowingIds: Set<string>;
  activeEvents?: ActiveEvent[];
  liveBatches?: PulseBatch[];
  topology?: CognitiveTopologyResponse | null;
  executiveHeat?: Record<string, number>;
  view?: CortexView;
  includeEvents?: boolean;
  physicsEnabled?: boolean;
  dagDirection?: DagDirection;
  dagScope?: 'focused' | 'all';
  focusNodeId?: string | null;
  selectedEdgeId?: string | null;
  searchQuery?: string;
  communityId?: string | null;
  dimmedIds?: Set<string>;
  onClickNeuron?: (id: string | null, pos?: { x: number; y: number }) => void;
  onClickEdge?: (edgeId: string | null) => void;
  cooldownMs?: number;
  className?: string;
}

export default function CortexGraph({
  neurons, glowingIds, activeEvents = [], liveBatches = [], topology, executiveHeat,
  view = 'orbit', includeEvents = true, physicsEnabled = true, dagDirection = 'LR', dagScope = 'focused',
  focusNodeId, selectedEdgeId, searchQuery, communityId, dimmedIds,
  onClickNeuron, onClickEdge, cooldownMs = 500, className,
}: CortexGraphProps) {
  const workingSetRef = useRef<WorkingSetRefs>({ materializedNodes: new Map(), typeCounts: new Map(), lastPulse: new Map() });
  const physicsWorldRef = useRef<PhysicsWorld>(createPhysicsWorld());
  const lensTransitionUntilRef = useRef(0);
  const [webglOk, setWebglOk] = useState<boolean>(() => probeWebGLAvailability());
  const [remountCount, setRemountCount] = useState(0);
  const [remountKey, setRemountKey] = useState(0);

  useEffect(() => {
    const ws = workingSetRef.current;
    return () => { ws.materializedNodes.clear(); ws.typeCounts.clear(); ws.lastPulse.clear(); };
  }, []);

  const isDagFocused = view === 'dag' && dagScope === 'focused';
  const dagActiveNodeId = isDagFocused ? focusNodeId : undefined;
  const dagSearchQuery = isDagFocused ? searchQuery : undefined;
  const dagCommunityId = isDagFocused ? communityId : undefined;

  const merged = useMemo(
    () => buildMergedGraphData({ neurons, executiveHeat, topology, activeEvents, view, includeEvents, dagDirection, dagScope, activeNodeId: dagActiveNodeId, searchQuery: dagSearchQuery, communityId: dagCommunityId }),
    [neurons, executiveHeat, topology, activeEvents, view, includeEvents, dagDirection, dagScope, dagActiveNodeId, dagSearchQuery, dagCommunityId],
  );
  const focusTarget = focusNodeId ? merged.targetPositions[focusNodeId] ?? null : null;
  const handleContextLost = useCallback(() => { setRemountCount((c) => c + 1); setRemountKey((k) => k + 1); }, []);
  const handleRetry = useCallback(() => { setRemountCount(0); setWebglOk(probeWebGLAvailability()); setRemountKey((k) => k + 1); }, []);

  return (
    <div className={`relative bg-[#080d17] ${className ?? ''}`} style={{ background: '#080d17', width: '100%', height: '100%' }}>
      {!webglOk || remountCount > MAX_REMOUNTS ? <WebGLFallbackCard onRetry={handleRetry} /> : (
        <WebGLErrorBoundary onRetry={handleRetry}>
          <SigmaContainer key={remountKey} graph={MultiGraph} style={SIGMA_STYLE} settings={SIGMA_SETTINGS}>
            <WebGLContextGuard onContextLost={handleContextLost} cooldownMs={cooldownMs} />
            <GraphLoader merged={merged} workingSetRef={workingSetRef} view={view} neurons={neurons} glowingIds={glowingIds} dimmedIds={dimmedIds} selectedNodeId={focusNodeId} selectedEdgeId={selectedEdgeId} lensTransitionUntilRef={lensTransitionUntilRef} physicsEnabled={physicsEnabled} physicsWorldRef={physicsWorldRef} />
            <PhysicsController merged={merged} view={view} enabled={physicsEnabled} workingSetRef={workingSetRef} lensTransitionUntilRef={lensTransitionUntilRef} physicsWorldRef={physicsWorldRef} />
            <PulseEffectsOverlay liveBatches={liveBatches} activeEvents={activeEvents} workingSetRef={workingSetRef} aliasToCanonicalMap={merged.aliasToCanonicalMap} includeEvents={includeEvents} view={view} />
            <DragAndEdgeHandler onClickNeuron={onClickNeuron} onClickEdge={onClickEdge} />
            <NavigationControls focusNodeId={focusNodeId} focusTarget={focusTarget} lensTransitionUntilRef={lensTransitionUntilRef} />
          </SigmaContainer>
        </WebGLErrorBoundary>
      )}
    </div>
  );
}
