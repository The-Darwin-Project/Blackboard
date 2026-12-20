// BlackBoard/ui/src/components/cortex/DragAndEdgeHandler.tsx
// @ai-rules:
// 1. [Constraint]: Clear selection ONLY on clickStage (NEVER downStage — avoids cancelling drag/clickEdge).
// 2. [Pattern]: Preserves node wasFixed state across drag gestures; wires Sigma v3 clickEdge events;
//    sets 'dragging' node attribute consumed by PhysicsController for pinning, cleans up via window mouseup fallback.
// 3. [Gotcha]: Mirrors onClickNeuron/onClickEdge into refs so event registration deps stay stable across polls.
import { useEffect, useRef, type FC } from 'react';
import { useRegisterEvents, useSigma } from '@react-sigma/core';

export interface DragAndEdgeHandlerProps {
  onClickNeuron?: (id: string | null, pos?: { x: number; y: number }) => void;
  onClickEdge?: (edgeId: string | null) => void;
}

export const DragAndEdgeHandler: FC<DragAndEdgeHandlerProps> = ({ onClickNeuron, onClickEdge }) => {
  const registerEvents = useRegisterEvents();
  const sigma = useSigma();
  const dragStateRef = useRef<{ node: string; dragged: boolean; wasFixed: boolean } | null>(null);
  const onClickNeuronRef = useRef(onClickNeuron);
  const onClickEdgeRef = useRef(onClickEdge);

  useEffect(() => {
    onClickNeuronRef.current = onClickNeuron;
    onClickEdgeRef.current = onClickEdge;
  }, [onClickNeuron, onClickEdge]);

  useEffect(() => {
    const finishDrag = () => {
      const state = dragStateRef.current;
      if (!state) return null;
      const { node, dragged, wasFixed } = state;
      const graph = sigma.getGraph();
      if (graph.hasNode(node)) {
        graph.setNodeAttribute(node, 'dragging', false);
        graph.setNodeAttribute(node, 'fixed', wasFixed);
      }
      dragStateRef.current = null;
      sigma.getCamera().enable();
      return { node, dragged };
    };

    const onWindowMouseUp = () => {
      if (dragStateRef.current) finishDrag();
    };

    registerEvents({
      downNode: (e) => {
        const graph = sigma.getGraph();
        const wasFixed = (graph.getNodeAttribute(e.node, 'fixed') as boolean) ?? false;
        dragStateRef.current = { node: e.node, dragged: false, wasFixed };
        graph.setNodeAttribute(e.node, 'dragging', true);
        graph.setNodeAttribute(e.node, 'fixed', true);
        sigma.getCamera().disable();
      },
      mousemove: (e) => {
        if (!dragStateRef.current) return;
        const graph = sigma.getGraph();
        if (!graph.hasNode(dragStateRef.current.node)) return;
        dragStateRef.current.dragged = true;
        const pos = sigma.viewportToGraph(e);
        graph.setNodeAttribute(dragStateRef.current.node, 'x', pos.x);
        graph.setNodeAttribute(dragStateRef.current.node, 'y', pos.y);
      },
      mouseup: (e) => {
        const ended = finishDrag();
        if (ended && !ended.dragged && onClickNeuronRef.current && e.original instanceof MouseEvent) {
          onClickNeuronRef.current(ended.node, { x: e.original.clientX, y: e.original.clientY });
        }
      },
      clickEdge: (e) => {
        onClickEdgeRef.current?.(e.edge);
      },
      clickStage: () => {
        onClickNeuronRef.current?.(null);
        onClickEdgeRef.current?.(null);
      },
    });

    window.addEventListener('mouseup', onWindowMouseUp);
    return () => {
      window.removeEventListener('mouseup', onWindowMouseUp);
      finishDrag();
    };
  }, [registerEvents, sigma]);

  return null;
};
