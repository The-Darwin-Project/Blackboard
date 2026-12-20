// BlackBoard/ui/src/components/cortex/DragAndEdgeHandler.tsx
// @ai-rules:
// 1. [Constraint]: Clear selection ONLY on clickStage (NEVER downStage — avoids cancelling drag/clickEdge).
// 2. [Pattern]: Preserves node wasFixed state across drag gestures; wires Sigma v3 clickEdge events.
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

  useEffect(() => {
    registerEvents({
      downNode: (e) => {
        const graph = sigma.getGraph();
        const wasFixed = (graph.getNodeAttribute(e.node, 'fixed') as boolean) ?? false;
        dragStateRef.current = { node: e.node, dragged: false, wasFixed };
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
        if (!dragStateRef.current) return;
        const { node, dragged, wasFixed } = dragStateRef.current;
        const graph = sigma.getGraph();
        if (graph.hasNode(node)) graph.setNodeAttribute(node, 'fixed', wasFixed);
        dragStateRef.current = null;
        sigma.getCamera().enable();
        if (!dragged && onClickNeuron && e.original instanceof MouseEvent) {
          onClickNeuron(node, { x: e.original.clientX, y: e.original.clientY });
        }
      },
      clickEdge: (e) => {
        onClickEdge?.(e.edge);
      },
      clickStage: () => {
        onClickNeuron?.(null);
        onClickEdge?.(null);
      },
    });
  }, [registerEvents, sigma, onClickNeuron, onClickEdge]);

  return null;
};
