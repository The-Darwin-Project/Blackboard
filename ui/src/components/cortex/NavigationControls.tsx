// BlackBoard/ui/src/components/cortex/NavigationControls.tsx
// @ai-rules:
// 1. [Pattern]: StrictMode-safe one-shot auto-fit (marks fitted inside callback, skipped when focusNodeId is set)
//    + smooth camera pan on focusNodeId/focusTarget change.
// 2. [Constraint]: Cleans up pending auto-fit timeout on unmount; icon buttons carry explicit aria-labels.
import { useEffect, useRef, type CSSProperties, type FC, type RefObject } from 'react';
import { useSigma } from '@react-sigma/core';
import { DEFAULT_LENS_DURATION_MS } from './lensAnimator';

export interface NavigationControlsProps {
  focusNodeId?: string | null;
  focusTarget?: { x: number; y: number } | null;
  lensTransitionUntilRef?: RefObject<number>;
}

const navBtnStyle: CSSProperties = {
  width: 28,
  height: 28,
  borderRadius: 4,
  background: '#1e293b',
  border: '1px solid #334155',
  color: '#94a3b8',
  fontSize: 16,
  lineHeight: '26px',
  textAlign: 'center',
  cursor: 'pointer',
  padding: 0,
};

export const NavigationControls: FC<NavigationControlsProps> = ({ focusNodeId, focusTarget, lensTransitionUntilRef }) => {
  const sigma = useSigma();
  const fitted = useRef(false);

  useEffect(() => {
    if (fitted.current || focusNodeId || !(sigma.getGraph()?.order > 0)) return;
    const t = window.setTimeout(() => {
      fitted.current = true;
      sigma.getCamera().animatedReset({ duration: 300 });
    }, 100);
    return () => window.clearTimeout(t);
  }, [sigma, focusNodeId]);

  useEffect(() => {
    if (!focusNodeId) return;
    const graph = sigma.getGraph();
    if (!graph || !graph.hasNode(focusNodeId)) return;
    const pan = () => {
      if (!graph.hasNode(focusNodeId)) return;
      const pos = sigma.getNodeDisplayData?.(focusNodeId);
      if (pos && Number.isFinite(pos.x) && Number.isFinite(pos.y)) {
        fitted.current = true;
        sigma.getCamera().animate({ x: pos.x, y: pos.y, ratio: 0.45 }, { duration: 350 });
      }
    };
    const curX = graph.getNodeAttribute(focusNodeId, 'x') as number | undefined;
    const curY = graph.getNodeAttribute(focusNodeId, 'y') as number | undefined;
    const fallbackNeedsSettle = Boolean(
      focusTarget && curX !== undefined && curY !== undefined
      && (Math.abs(curX - focusTarget.x) > 1 || Math.abs(curY - focusTarget.y) > 1),
    );
    const needsSettle = lensTransitionUntilRef
      ? performance.now() < (lensTransitionUntilRef.current ?? 0)
      : fallbackNeedsSettle;
    if (!needsSettle) {
      pan();
      return;
    }
    const t = window.setTimeout(pan, DEFAULT_LENS_DURATION_MS + 30);
    return () => window.clearTimeout(t);
  }, [sigma, focusNodeId, focusTarget, lensTransitionUntilRef]);

  const zoomIn = () => sigma.getCamera().animatedZoom({ duration: 200, factor: 1.5 });
  const zoomOut = () => sigma.getCamera().animatedUnzoom({ duration: 200, factor: 1.5 });
  const fitToView = () => sigma.getCamera().animatedReset({ duration: 300 });

  return (
    <div style={{ position: 'absolute', bottom: 12, right: 12, zIndex: 10, display: 'flex', flexDirection: 'column', gap: 4 }}>
      <button type="button" onClick={zoomIn} style={navBtnStyle} title="Zoom in" aria-label="Zoom in">+</button>
      <button type="button" onClick={zoomOut} style={navBtnStyle} title="Zoom out" aria-label="Zoom out">−</button>
      <button type="button" onClick={fitToView} style={navBtnStyle} title="Fit to view" aria-label="Fit to view">⊙</button>
    </div>
  );
};
