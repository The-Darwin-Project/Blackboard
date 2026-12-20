// BlackBoard/ui/src/components/cortex/DragAndEdgeHandler.test.tsx
// @ai-rules:
// 1. [Pattern]: Unit tests for DragAndEdgeHandler verifying callback ref stability across mid-drag rerenders.
import { render, cleanup } from '@testing-library/react';
import { describe, it, expect, vi, afterEach } from 'vitest';
import { MultiGraph } from 'graphology';
import { DragAndEdgeHandler } from './DragAndEdgeHandler';

type EventHandler = (event: Record<string, unknown>) => void;
type EventMap = Record<string, EventHandler>;

let latestHandlers: EventMap = {};
const registerEventsMock = vi.fn((handlers: EventMap) => {
  latestHandlers = handlers;
});
const useRegisterEventsMock = vi.fn(() => registerEventsMock);
const useSigmaMock = vi.fn();

vi.mock('@react-sigma/core', () => ({
  useRegisterEvents: () => useRegisterEventsMock(),
  useSigma: () => useSigmaMock(),
}));

function makeSigmaHarness() {
  const graph = new MultiGraph();
  graph.addNode('n1', { x: 10, y: 20, fixed: false });
  const camera = { disable: vi.fn(), enable: vi.fn() };
  const sigma = {
    getGraph: () => graph,
    getCamera: () => camera,
    viewportToGraph: vi.fn((e: { x: number; y: number }) => ({ x: e.x, y: e.y })),
  };
  useSigmaMock.mockReturnValue(sigma);
  return { graph, camera, sigma };
}

afterEach(() => {
  cleanup();
  latestHandlers = {};
  vi.clearAllMocks();
});

describe('DragAndEdgeHandler', () => {
  it('keeps drag active and camera disabled when callback identities change mid-drag, and invokes the latest callbacks', () => {
    const { graph, camera } = makeSigmaHarness();
    const initialNeuronCb = vi.fn();
    const initialEdgeCb = vi.fn();
    const latestNeuronCb = vi.fn();
    const latestEdgeCb = vi.fn();

    const { rerender } = render(
      <DragAndEdgeHandler onClickNeuron={initialNeuronCb} onClickEdge={initialEdgeCb} />,
    );

    expect(registerEventsMock).toHaveBeenCalledTimes(1);

    // Start node press/drag
    latestHandlers.downNode({ node: 'n1' });
    expect(graph.getNodeAttribute('n1', 'dragging')).toBe(true);
    expect(graph.getNodeAttribute('n1', 'fixed')).toBe(true);
    expect(camera.disable).toHaveBeenCalledTimes(1);
    expect(camera.enable).not.toHaveBeenCalled();

    // Simulate 30s poll / selection rerender passing new callback identities mid-drag
    rerender(<DragAndEdgeHandler onClickNeuron={latestNeuronCb} onClickEdge={latestEdgeCb} />);

    expect(registerEventsMock).toHaveBeenCalledTimes(1);
    expect(graph.getNodeAttribute('n1', 'dragging')).toBe(true);
    expect(graph.getNodeAttribute('n1', 'fixed')).toBe(true);
    expect(camera.enable).not.toHaveBeenCalled();

    // Complete click (no mousemove) -> latest onClickNeuron fires
    const mouseEvent = new MouseEvent('mouseup', { clientX: 123, clientY: 456 });
    latestHandlers.mouseup({ original: mouseEvent });

    expect(graph.getNodeAttribute('n1', 'dragging')).toBe(false);
    expect(graph.getNodeAttribute('n1', 'fixed')).toBe(false);
    expect(camera.enable).toHaveBeenCalledTimes(1);
    expect(initialNeuronCb).not.toHaveBeenCalled();
    expect(latestNeuronCb).toHaveBeenCalledTimes(1);
    expect(latestNeuronCb).toHaveBeenCalledWith('n1', { x: 123, y: 456 });

    // Edge and stage clicks also invoke latest callbacks
    latestHandlers.clickEdge({ edge: 'e1' });
    expect(initialEdgeCb).not.toHaveBeenCalled();
    expect(latestEdgeCb).toHaveBeenCalledWith('e1');

    latestHandlers.clickStage({});
    expect(latestNeuronCb).toHaveBeenCalledWith(null);
    expect(latestEdgeCb).toHaveBeenCalledWith(null);
  });

  it('clears dragging, restores wasFixed, re-enables camera, and skips onClickNeuron on window mouseup outside canvas', () => {
    const { graph, camera } = makeSigmaHarness();
    graph.setNodeAttribute('n1', 'fixed', true);
    const onClickNeuron = vi.fn();

    render(<DragAndEdgeHandler onClickNeuron={onClickNeuron} />);

    latestHandlers.downNode({ node: 'n1' });
    expect(graph.getNodeAttribute('n1', 'dragging')).toBe(true);
    expect(graph.getNodeAttribute('n1', 'fixed')).toBe(true);
    expect(camera.disable).toHaveBeenCalledTimes(1);

    window.dispatchEvent(new MouseEvent('mouseup'));

    expect(graph.getNodeAttribute('n1', 'dragging')).toBe(false);
    expect(graph.getNodeAttribute('n1', 'fixed')).toBe(true);
    expect(camera.enable).toHaveBeenCalledTimes(1);
    expect(onClickNeuron).not.toHaveBeenCalled();
  });

  it('cleans up active drag state, restores wasFixed, re-enables camera, and removes window mouseup listener on unmount', () => {
    const { graph, camera } = makeSigmaHarness();
    const removeSpy = vi.spyOn(window, 'removeEventListener');
    const onClickNeuron = vi.fn();

    const { unmount } = render(<DragAndEdgeHandler onClickNeuron={onClickNeuron} />);

    latestHandlers.downNode({ node: 'n1' });
    expect(graph.getNodeAttribute('n1', 'dragging')).toBe(true);
    expect(graph.getNodeAttribute('n1', 'fixed')).toBe(true);

    unmount();

    expect(graph.getNodeAttribute('n1', 'dragging')).toBe(false);
    expect(graph.getNodeAttribute('n1', 'fixed')).toBe(false);
    expect(camera.enable).toHaveBeenCalledTimes(1);
    expect(onClickNeuron).not.toHaveBeenCalled();
    expect(removeSpy.mock.calls.some(([type]) => type === 'mouseup')).toBe(true);
    removeSpy.mockRestore();
  });
});
