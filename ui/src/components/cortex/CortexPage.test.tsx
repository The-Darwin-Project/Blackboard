// BlackBoard/ui/src/components/cortex/CortexPage.test.tsx
// @ai-rules:
// 1. [Pattern]: Regression coverage for the materialize->click dead-click bug (PR #216) PLUS
//    VMER-2725 PR 4 ATDD acceptance scenarios T-13a, T-13b, T-13d.
// 2. [Constraint]: NeuronInfoPanel and CortexInspectorRail are left unmocked so passing tests prove
//    resolved payloads, edge evidence, neighbor chips, and Memory Tab curation links actually render.
import { act, render, screen, cleanup, waitFor, fireEvent } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import CortexPage from './CortexPage';
import type { Neuron, PulseBatch, CognitiveGraphResponse } from './types';
import type { ActiveEvent, CognitiveTopologyResponse } from '../../api/types';

interface CapturedGraphProps {
  neurons: Neuron[];
  executiveHeat?: Record<string, number>;
  topology?: CognitiveTopologyResponse | null;
  glowingIds: Set<string>;
  activeEvents: ActiveEvent[];
  liveBatches: PulseBatch[];
  view?: 'orbit' | 'nebulae' | 'dag';
  includeEvents?: boolean;
  physicsEnabled?: boolean;
  focusNodeId?: string | null;
  selectedEdgeId?: string | null;
  onClickNeuron?: (id: string | null, pos?: { x: number; y: number }) => void;
  onClickEdge?: (edgeId: string | null) => void;
}

const capturedGraphProps: { current: CapturedGraphProps | null } = { current: null };

vi.mock('./CortexGraph', () => ({
  default: (props: CapturedGraphProps) => {
    capturedGraphProps.current = props;
    return <div data-testid="mock-cortex-graph" data-view={props.view} data-focus={props.focusNodeId ?? ''} />;
  },
}));

vi.mock('./CortexLiveFeed', () => ({ default: () => <div data-testid="mock-live-feed" /> }));
vi.mock('./EventDrillDown', () => ({
  default: ({ eventId, onTraceCausalDag }: { eventId: string; onTraceCausalDag?: (id: string) => void }) => (
    <div data-testid="mock-event-drilldown">
      {onTraceCausalDag && (
        <button type="button" onClick={() => onTraceCausalDag(eventId)}>
          Trace Causal Lineage in DAG
        </button>
      )}
    </div>
  ),
}));
vi.mock('../MarkdownViewer', () => ({ default: () => null }));

const mockState = {
  graphData: { neurons: [] as Neuron[], total: 0, executive_heat: {} as Record<string, number> } as CognitiveGraphResponse,
  topologyData: {
    nodes: [],
    edges: [],
    communities: [],
    stats: { node_count: 0, edge_count: 0, community_count: 0, kg_degraded: false, cache_hit: false },
    kg_degraded: false,
    days: 30,
    generated_at: 1700000000,
  } as CognitiveTopologyResponse,
  activeEvents: [] as ActiveEvent[],
  liveBatches: [] as PulseBatch[],
  glowingSet: new Set<string>(),
};

vi.mock('../../hooks/useQueue', () => ({
  useActiveEvents: () => ({ data: mockState.activeEvents }),
}));

const useCognitiveTopologySpy = vi.fn();

vi.mock('../../hooks/useCortexData', () => ({
  useCortexGraph: () => ({ data: mockState.graphData, isLoading: false, error: null }),
  useCognitiveTopology: (opts: unknown) => {
    useCognitiveTopologySpy(opts);
    return { data: mockState.topologyData, isLoading: false, error: null };
  },
  usePulseStream: () => mockState.liveBatches,
  usePulseGlow: () => ({
    isGlowing: (id: string) => mockState.glowingSet.has(id),
    glowTick: 1,
  }),
  useCortexThinking: () => [],
  useCortexShadow: () => [],
  useCortexWhispers: () => [],
  useCortexStatus: () => null,
  useHeartbeat: () => ({ heartbeatType: null, tick: 0 }),
}));

const getKnowledgeById = vi.fn();
const getLessonById = vi.fn();
const getMemory = vi.fn();
vi.mock('../../api/client', () => ({
  getEventReport: vi.fn(),
  getKnowledgeById: (id: string) => getKnowledgeById(id),
  getLessonById: (id: string) => getLessonById(id),
  getMemory: (id: string) => getMemory(id),
}));

function LocationProbe() {
  const loc = useLocation();
  return <div data-testid="location-probe">{loc.pathname}{loc.search}</div>;
}

function renderCortexRoute(route = '/cortex') {
  return render(
    <MemoryRouter initialEntries={[route]}>
      <CortexPage />
      <LocationProbe />
    </MemoryRouter>,
  );
}

beforeEach(() => {
  localStorage.clear();
  mockState.graphData = { neurons: [], total: 0, executive_heat: {} };
  mockState.topologyData = {
    nodes: [],
    edges: [],
    communities: [],
    stats: { node_count: 0, edge_count: 0, community_count: 0, kg_degraded: false, cache_hit: false },
    kg_degraded: false,
    days: 30,
    generated_at: 1700000000,
  };
  mockState.activeEvents = [];
  mockState.liveBatches = [];
  mockState.glowingSet = new Set();
});

afterEach(() => {
  cleanup();
  localStorage.clear();
  capturedGraphProps.current = null;
  vi.clearAllMocks();
});

describe('CortexPage handleClickNeuron (materialize->click regression)', () => {
  it('resolves and displays a live pulse-materialized node not present in mergedNeurons', async () => {
    getKnowledgeById.mockResolvedValue({
      id: 'fact-pulsed-1',
      payload: {
        topic: 'Pulsed Fact',
        fact: 'Materialized outside the cold-start sample',
        scope: 'global',
        source: 's',
        confidence: 0.9,
        valid_until: null,
        created_at: 0,
        updated_at: 0,
      },
    });

    renderCortexRoute('/cortex');
    await waitFor(() => expect(capturedGraphProps.current?.onClickNeuron).toBeTypeOf('function'));

    capturedGraphProps.current!.onClickNeuron!('knowledge:fact-pulsed-1', { x: 10, y: 10 });

    expect(getKnowledgeById).toHaveBeenCalledWith('fact-pulsed-1');
    await waitFor(() => expect(screen.getAllByText('Pulsed Fact').length).toBeGreaterThan(0));
    expect(screen.getByText('Materialized outside the cold-start sample')).toBeTruthy();
  });

  it('does not resolve for ids outside the knowledge/lesson/memory/event ring types', async () => {
    renderCortexRoute('/cortex');
    await waitFor(() => expect(capturedGraphProps.current?.onClickNeuron).toBeTypeOf('function'));

    capturedGraphProps.current!.onClickNeuron!('custom:unknown-id', { x: 10, y: 10 });

    expect(getKnowledgeById).not.toHaveBeenCalled();
    expect(getLessonById).not.toHaveBeenCalled();
    expect(getMemory).not.toHaveBeenCalled();
    expect(screen.queryByText(/unknown-id/)).toBeNull();
  });

  it('toggle-closes a resolved off-ring node on a second click without re-fetching and clears ?focus=', async () => {
    getKnowledgeById.mockResolvedValue({
      id: 'fact-pulsed-2',
      payload: {
        topic: 'Toggle Fact',
        fact: 'Closes without refetch',
        scope: 'global',
        source: 's',
        confidence: 0.9,
        valid_until: null,
        created_at: 0,
        updated_at: 0,
      },
    });

    renderCortexRoute('/cortex');
    await waitFor(() => expect(capturedGraphProps.current?.onClickNeuron).toBeTypeOf('function'));

    capturedGraphProps.current!.onClickNeuron!('knowledge:fact-pulsed-2', { x: 10, y: 10 });
    await waitFor(() => expect(screen.getAllByText('Toggle Fact').length).toBeGreaterThan(0));
    expect(getKnowledgeById).toHaveBeenCalledTimes(1);

    capturedGraphProps.current!.onClickNeuron!('knowledge:fact-pulsed-2', { x: 10, y: 10 });
    await waitFor(() => expect(screen.queryByText('Toggle Fact')).toBeNull());
    expect(getKnowledgeById).toHaveBeenCalledTimes(1);
    expect(screen.getByTestId('location-probe').textContent).not.toContain('focus=');
  });
});

describe('CortexPage Unified 3-Lens Cutover (T-13a / T-13b / T-13d)', () => {
  it('T-13a: syncs ?view=nebulae&focus=service:kargo, opens Inspector without click coords, switches lenses, and computes full glowingIds', async () => {
    mockState.graphData = {
      neurons: [
        { id: 'lesson:les-1', type: 'lesson', heat: 2, payload: { title: 'Lesson 1', pattern: 'Always check' } },
      ],
      total: 1,
      executive_heat: { 'tool:select_agent': 12 },
    };
    mockState.topologyData = {
      nodes: [
        { id: 'service:kargo', type: 'Service', label: 'kargo', properties: { tier: 'core' }, heat: 4, degree: 2, community: 'C0', community_id: '0', store_origin: 'pg' },
        { id: 'event:evt-42', type: 'Event', label: 'evt-42', properties: {}, heat: 2, degree: 1, community: 'C0', community_id: '0', qdrant_alias: 'memory:uuid-42', store_origin: 'pg' },
      ],
      edges: [
        { id: 'e-1', source: 'service:kargo', target: 'event:evt-42', rel_type: 'AFFECTS', weight: 1, evidence: 'Kargo sync failed', source_event_id: 'evt-42', store_origin: 'pg' },
      ],
      communities: [{ id: 'C0', label: 'C0', node_count: 2, services: ['service:kargo'], is_global: false }],
      stats: { node_count: 2, edge_count: 1, community_count: 1, kg_degraded: false, cache_hit: false },
      kg_degraded: false,
      days: 30,
      generated_at: 1700000000,
    };
    mockState.activeEvents = [{ id: 'evt-active-1', status: 'active', service: 'kargo' } as unknown as ActiveEvent];
    mockState.liveBatches = [
      {
        event_id: 'evt-active-1',
        turn: 1,
        event_elapsed_s: 5,
        timestamp: 1700000001,
        pulses: [
          { neuron_id: 'knowledge:live-mat-1', neuron_type: 'knowledge', score: 0.9, injected: true },
          { neuron_id: 'memory:uuid-42', neuron_type: 'memory', score: 0.85, injected: true },
        ],
      },
    ];
    mockState.glowingSet = new Set([
      'tool:select_agent',
      'service:kargo',
      'memory:uuid-42',
      'evt-active-1',
      'knowledge:live-mat-1',
    ]);

    renderCortexRoute('/cortex?view=nebulae&focus=service:kargo');

    await waitFor(() => expect(capturedGraphProps.current?.view).toBe('nebulae'));
    expect(capturedGraphProps.current?.focusNodeId).toBe('service:kargo');

    // Inspector opens on service:kargo without requiring click coordinates
    await waitFor(() => expect(screen.getAllByText(/kargo/i).length).toBeGreaterThan(0));
    expect(screen.getByText(/(?:->|→)\s*AFFECTS/)).toBeInTheDocument();

    // glowingIds includes executive (mergedNeurons), topology service, qdrant_alias -> canonical event, activeEvent, and liveBatch materialized node
    const glowing = capturedGraphProps.current!.glowingIds;
    expect(glowing.has('tool:select_agent')).toBe(true);
    expect(glowing.has('service:kargo')).toBe(true);
    expect(glowing.has('event:evt-42')).toBe(true);
    expect(glowing.has('evt-active-1')).toBe(true);
    expect(glowing.has('knowledge:live-mat-1')).toBe(true);

    // Switch lens to Causal DAG and verify URL sync
    fireEvent.click(screen.getByRole('button', { name: /Causal DAG/i }));
    await waitFor(() => expect(capturedGraphProps.current?.view).toBe('dag'));
    expect(screen.getByTestId('location-probe').textContent).toContain('view=dag');

    // Switch lens to Live Orbit + Nebulae
    fireEvent.click(screen.getByRole('button', { name: /Live Orbit/i }));
    await waitFor(() => expect(capturedGraphProps.current?.view).toBe('orbit'));
    expect(screen.getByTestId('location-probe').textContent).toContain('view=orbit');
  });

  it('T-13b: clicking an edge opens Edge Inspector with evidence quote, neighbor chips, and Memory Tab curation link', async () => {
    mockState.graphData = {
      neurons: [
        { id: 'lesson:les-9', type: 'lesson', heat: 1, payload: { title: 'Sync Ordering', pattern: 'Check ArgoCD' } },
      ],
      total: 1,
      executive_heat: {},
    };
    mockState.topologyData = {
      nodes: [
        { id: 'service:kargo', type: 'Service', label: 'kargo', properties: {}, heat: 1, degree: 1, community: 'C0', community_id: '0', store_origin: 'pg' },
        { id: 'service:argocd', type: 'Service', label: 'argocd', properties: {}, heat: 1, degree: 1, community: 'C0', community_id: '0', store_origin: 'pg' },
      ],
      edges: [
        {
          id: 'e-dep-1',
          source: 'service:kargo',
          target: 'service:argocd',
          rel_type: 'DEPENDS_ON',
          weight: 3,
          evidence: 'Kargo promotion stage triggers ArgoCD sync',
          source_event_id: 'evt-99',
          store_origin: 'pg',
        },
      ],
      communities: [{ id: 'C0', label: 'C0 · kargo, argocd', node_count: 2, services: ['service:kargo', 'service:argocd'], is_global: false }],
      stats: { node_count: 2, edge_count: 1, community_count: 1, kg_degraded: false, cache_hit: false },
      kg_degraded: false,
      days: 30,
      generated_at: 1700000000,
    };

    renderCortexRoute('/cortex?view=nebulae');
    await waitFor(() => expect(capturedGraphProps.current?.onClickEdge).toBeTypeOf('function'));

    // Click edge -> Edge Inspector shows grounded evidence quote & store origin
    capturedGraphProps.current!.onClickEdge!('e-dep-1');
    await waitFor(() =>
      expect(screen.getByText(/Kargo promotion stage triggers ArgoCD sync/)).toBeInTheDocument(),
    );
    expect(screen.getByText(/DEPENDS_ON/)).toBeInTheDocument();
    expect(screen.getByText(/store:\s*pg/i)).toBeInTheDocument();

    // Click endpoint chip (kargo) -> refocuses onto service:kargo and shows -> DEPENDS_ON neighbor chip
    // Also proves cluster pill renders c.id only (not c.label 'C0 · kargo, argocd'), keeping role query unique
    fireEvent.click(screen.getByRole('button', { name: /kargo/i }));
    await waitFor(() => expect(capturedGraphProps.current?.focusNodeId).toBe('service:kargo'));
    await waitFor(() => expect(screen.getByText(/(?:->|→)\s*DEPENDS_ON/)).toBeInTheDocument());

    // Selecting a lesson node shows Edit / Curate in Memory Tab link targeting /memory?tab=lessons
    capturedGraphProps.current!.onClickNeuron!('lesson:les-9');
    await waitFor(() => expect(screen.getByText('Sync Ordering')).toBeInTheDocument());
    const curateLink = screen.getByRole('link', { name: /Edit \/ Curate in Memory Tab/i });
    expect(curateLink.getAttribute('href')).toBe('/memory?tab=lessons');
  });

  it('T-13d.1: falls back invalid ?view= parameter to orbit', async () => {
    renderCortexRoute('/cortex?view=bogus');
    await waitFor(() => expect(capturedGraphProps.current?.view).toBe('orbit'));
  });

  it('T-13d.2: resolves ?focus=memory:{uuid5} alias to canonical event:{id}', async () => {
    mockState.topologyData = {
      nodes: [
        { id: 'event:evt-42', type: 'Event', label: 'evt-42', properties: {}, heat: 1, degree: 0, community: 'C0', community_id: '0', qdrant_alias: 'memory:uuid-42', store_origin: 'pg' },
      ],
      edges: [],
      communities: [],
      stats: { node_count: 1, edge_count: 0, community_count: 0, kg_degraded: false, cache_hit: false },
      kg_degraded: false,
      days: 30,
      generated_at: 1700000000,
    };
    renderCortexRoute('/cortex?view=nebulae&focus=memory:uuid-42');
    await waitFor(() => expect(capturedGraphProps.current?.focusNodeId).toBe('event:evt-42'));
  });

  it('T-13d.3: resolves scrolled-past ?focus=event:evt-old via getMemory and keeps canonical event:evt-old focus', async () => {
    getMemory.mockResolvedValue({
      id: 'uuid-old-99',
      payload: {
        event_id: 'evt-old',
        service: 'kargo',
        symptom: 'Archived stale manifest symptom',
        root_cause: 'Cache drift',
        fix_action: 'Invalidate cache',
        domain: 'complicated',
        outcome: 'resolved',
      },
    });
    renderCortexRoute('/cortex?view=nebulae&focus=event:evt-old');

    await waitFor(() => expect(getMemory).toHaveBeenCalledWith('evt-old'));
    await waitFor(() => expect(screen.getByText('Archived stale manifest symptom')).toBeInTheDocument());
    expect(capturedGraphProps.current?.focusNodeId).toBe('event:evt-old');
  });

  it('T-13d.4: rejects dot-segment ?focus=knowledge:.. without firing off-ring fetch', async () => {
    renderCortexRoute('/cortex?view=nebulae&focus=knowledge:..');
    await waitFor(() => expect(capturedGraphProps.current?.view).toBe('nebulae'));
    expect(getKnowledgeById).not.toHaveBeenCalled();
    expect(getLessonById).not.toHaveBeenCalled();
    expect(getMemory).not.toHaveBeenCalled();
    expect(capturedGraphProps.current?.focusNodeId).toBeNull();
  });

  it('defaults includeEvents to false on cold start, keeps Past Events toggleable, hides duplicate floating lookup, and shows lens pills', async () => {
    renderCortexRoute('/cortex');
    await waitFor(() => expect(capturedGraphProps.current?.includeEvents).toBe(false));
    expect(useCognitiveTopologySpy).toHaveBeenCalledWith({ days: 30, includeEvents: false });

    const pastEventsBtn = screen.getByRole('button', { name: /Past Events/i });
    expect(pastEventsBtn.getAttribute('aria-pressed')).toBe('false');

    // Duplicate floating lookup box is gone by default; expandable ID Lookup lives in toolbar
    expect(screen.queryByPlaceholderText('Lookup off-ring by ID...')).toBeNull();
    expect(screen.getByRole('group', { name: /Cortex lenses/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Live Orbit/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Knowledge Nebulae/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Causal DAG/i })).toBeInTheDocument();

    // Expanding ID Lookup exposes off-ring lookup controls inside the toolbar and executes lookups
    getKnowledgeById.mockResolvedValue({
      id: 'fact-toolbar-1',
      payload: { topic: 'Toolbar Fact', fact: 'Resolved via toolbar lookup', scope: 'global', source: 's', confidence: 0.9, valid_until: null, created_at: 0, updated_at: 0 },
    });
    fireEvent.click(screen.getByRole('button', { name: /ID Lookup/i }));
    const lookupInput = screen.getByPlaceholderText('Lookup off-ring by ID...');
    fireEvent.change(lookupInput, { target: { value: 'fact-toolbar-1' } });
    fireEvent.click(screen.getByRole('button', { name: /Look up off-ring neuron/i }));
    await waitFor(() => expect(getKnowledgeById).toHaveBeenCalledWith('fact-toolbar-1'));
    await waitFor(() => expect(screen.getAllByText('Toolbar Fact').length).toBeGreaterThan(0));

    // Past Events stays 1-click toggleable
    fireEvent.click(pastEventsBtn);
    await waitFor(() => expect(capturedGraphProps.current?.includeEvents).toBe(true));
    expect(pastEventsBtn.getAttribute('aria-pressed')).toBe('true');
    expect(useCognitiveTopologySpy).toHaveBeenLastCalledWith({ days: 30, includeEvents: true });
  });

  it('defaults includeEvents to true when initial ?focus= starts with event:', async () => {
    getMemory.mockResolvedValue({
      id: 'uuid-evt-1',
      payload: { event_id: 'evt-1', service: 'kargo', symptom: 'Deep link event' },
    });
    renderCortexRoute('/cortex?focus=event:evt-1');
    await waitFor(() => expect(capturedGraphProps.current?.includeEvents).toBe(true));
    expect(useCognitiveTopologySpy).toHaveBeenCalledWith({ days: 30, includeEvents: true });
  });

  it('defaults includeEvents to true when initial ?focus= starts with memory:', async () => {
    getMemory.mockResolvedValue({
      id: 'uuid-mem-1',
      payload: { event_id: 'evt-mem', service: 'kargo', symptom: 'Deep link memory' },
    });
    renderCortexRoute('/cortex?focus=memory:uuid-mem-1');
    await waitFor(() => expect(capturedGraphProps.current?.includeEvents).toBe(true));
    expect(useCognitiveTopologySpy).toHaveBeenCalledWith({ days: 30, includeEvents: true });
  });

  it('defaults includeEvents to true when initial ?focus= starts with fix:', async () => {
    renderCortexRoute('/cortex?focus=fix:evt-1:restart');
    await waitFor(() => expect(capturedGraphProps.current?.includeEvents).toBe(true));
    expect(useCognitiveTopologySpy).toHaveBeenCalledWith({ days: 30, includeEvents: true });
  });

  it('enables includeEvents when Trace Causal Lineage in DAG is clicked from EventDrillDown', async () => {
    mockState.activeEvents = [{ id: 'evt-trace-99', status: 'active', service: 'kargo' } as ActiveEvent];
    renderCortexRoute('/cortex');
    await waitFor(() => expect(capturedGraphProps.current?.includeEvents).toBe(false));

    fireEvent.click(screen.getByRole('button', { name: /evt-trac/i }));
    const traceBtn = await screen.findByRole('button', { name: /Trace Causal Lineage in DAG/i });
    fireEvent.click(traceBtn);

    await waitFor(() => expect(capturedGraphProps.current?.view).toBe('dag'));
    await waitFor(() => expect(capturedGraphProps.current?.includeEvents).toBe(true));
    expect(screen.getByTestId('location-probe').textContent).toContain('focus=event%3Aevt-trace-99');
  });

  it('enables includeEvents on off-ring event lookup and lets ID Lookup collapse while lookupError is displayed', async () => {
    getKnowledgeById.mockRejectedValueOnce(new Error('not found'));
    getMemory.mockResolvedValue({
      id: 'uuid-evt-lookup',
      payload: { event_id: 'evt-lookup-1', service: 'kargo', symptom: 'Looked up event' },
    });
    renderCortexRoute('/cortex');
    await waitFor(() => expect(capturedGraphProps.current?.includeEvents).toBe(false));

    const toggleBtn = screen.getByRole('button', { name: /ID Lookup/i });
    fireEvent.click(toggleBtn);
    const input = screen.getByPlaceholderText('Lookup off-ring by ID...');
    fireEvent.change(input, { target: { value: 'missing-fact' } });
    fireEvent.click(screen.getByRole('button', { name: /Look up off-ring neuron/i }));
    await waitFor(() => expect(screen.getByText(/No knowledge found for "missing-fact"/)).toBeInTheDocument());

    // Collapsing works even while lookupError is set
    fireEvent.click(toggleBtn);
    expect(screen.queryByPlaceholderText('Lookup off-ring by ID...')).toBeNull();
    expect(toggleBtn.getAttribute('aria-expanded')).toBe('false');

    // Re-open, look up an event ID, and confirm includeEvents flips true
    fireEvent.click(toggleBtn);
    fireEvent.change(screen.getByLabelText('Off-ring collection'), { target: { value: 'event' } });
    fireEvent.change(screen.getByPlaceholderText('Lookup off-ring by ID...'), { target: { value: 'evt-lookup-1' } });
    fireEvent.click(screen.getByRole('button', { name: /Look up off-ring neuron/i }));
    await waitFor(() => expect(getMemory).toHaveBeenCalledWith('evt-lookup-1'));
    await waitFor(() => expect(capturedGraphProps.current?.includeEvents).toBe(true));
  });

  it('toggles physicsEnabled via the Motion button and disables Motion in Causal DAG lens', async () => {
    renderCortexRoute('/cortex?view=orbit');
    const motionBtn = screen.getByRole('button', { name: /Motion/i });
    expect(motionBtn).not.toBeDisabled();
    expect(motionBtn.getAttribute('aria-pressed')).toBe('true');
    await waitFor(() => expect(capturedGraphProps.current?.physicsEnabled).toBe(true));

    fireEvent.click(motionBtn);
    expect(motionBtn.getAttribute('aria-pressed')).toBe('false');
    await waitFor(() => expect(capturedGraphProps.current?.physicsEnabled).toBe(false));

    fireEvent.click(motionBtn);
    expect(motionBtn.getAttribute('aria-pressed')).toBe('true');
    await waitFor(() => expect(capturedGraphProps.current?.physicsEnabled).toBe(true));

    fireEvent.click(screen.getByRole('button', { name: /Causal DAG/i }));
    await waitFor(() => expect(capturedGraphProps.current?.view).toBe('dag'));
    const dagMotionBtn = screen.getByRole('button', { name: /Motion/i });
    expect(dagMotionBtn).toBeDisabled();
    expect(dagMotionBtn.getAttribute('aria-pressed')).toBe('false');
  });

  it('defaults physicsEnabled to false when prefers-reduced-motion: reduce matches', async () => {
    const origMatchMedia = window.matchMedia;
    Object.defineProperty(window, 'matchMedia', {
      configurable: true,
      writable: true,
      value: vi.fn((query: string) => ({
        matches: query === '(prefers-reduced-motion: reduce)',
        media: query,
        onchange: null,
        addListener: vi.fn(),
        removeListener: vi.fn(),
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
        dispatchEvent: vi.fn(),
      })),
    });
    try {
      renderCortexRoute('/cortex?view=orbit');
      const motionBtn = screen.getByRole('button', { name: /Motion/i });
      expect(motionBtn.getAttribute('aria-pressed')).toBe('false');
      await waitFor(() => expect(capturedGraphProps.current?.physicsEnabled).toBe(false));
    } finally {
      Object.defineProperty(window, 'matchMedia', {
        configurable: true,
        writable: true,
        value: origMatchMedia,
      });
    }
  });

  it('reacts to live prefers-reduced-motion media query change events and cleans up listener on unmount', async () => {
    const origMatchMedia = window.matchMedia;
    let changeHandler: ((event: MediaQueryListEvent) => void) | null = null;
    const addEventListener = vi.fn((type: string, cb: EventListenerOrEventListenerObject) => {
      if (type === 'change' && typeof cb === 'function') {
        changeHandler = cb as (event: MediaQueryListEvent) => void;
      }
    });
    const removeEventListener = vi.fn();

    Object.defineProperty(window, 'matchMedia', {
      configurable: true,
      writable: true,
      value: vi.fn((query: string) => ({
        matches: false,
        media: query,
        onchange: null,
        addListener: vi.fn(),
        removeListener: vi.fn(),
        addEventListener,
        removeEventListener,
        dispatchEvent: vi.fn(),
      })),
    });

    try {
      const { unmount } = renderCortexRoute('/cortex?view=orbit');
      await waitFor(() => expect(capturedGraphProps.current?.physicsEnabled).toBe(true));
      expect(addEventListener).toHaveBeenCalledWith('change', expect.any(Function));
      expect(changeHandler).toBeTypeOf('function');

      // Flip prefers-reduced-motion -> true
      act(() => {
        changeHandler!({ matches: true } as MediaQueryListEvent);
      });
      await waitFor(() => expect(capturedGraphProps.current?.physicsEnabled).toBe(false));

      // Flip prefers-reduced-motion -> false
      act(() => {
        changeHandler!({ matches: false } as MediaQueryListEvent);
      });
      await waitFor(() => expect(capturedGraphProps.current?.physicsEnabled).toBe(true));

      unmount();
      expect(removeEventListener).toHaveBeenCalledWith('change', changeHandler);
    } finally {
      Object.defineProperty(window, 'matchMedia', {
        configurable: true,
        writable: true,
        value: origMatchMedia,
      });
    }
  });

  it('initializes railOpen to false on narrow viewports (< 900px) so overlay does not steal focus on load', async () => {
    const origInnerWidth = window.innerWidth;
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 800 });
    try {
      renderCortexRoute('/cortex');
      await waitFor(() => expect(capturedGraphProps.current).not.toBeNull());
      expect(screen.queryByRole('dialog', { name: /Cortex Inspector Rail/i })).toBeNull();
      expect(screen.getByRole('button', { name: /Expand Cortex rail/i }).getAttribute('aria-expanded')).toBe('false');
    } finally {
      Object.defineProperty(window, 'innerWidth', { configurable: true, value: origInnerWidth });
    }
  });
});
