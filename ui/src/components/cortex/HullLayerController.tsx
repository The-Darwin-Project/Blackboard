// BlackBoard/ui/src/components/cortex/HullLayerController.tsx
/**
 * @ai-rules
 * - export ONLY type HullLayerControllerProps and HullLayerController
 */
import { useEffect, useRef } from 'react';
import { useSigma } from '@react-sigma/core';
import type Sigma from 'sigma';
import type { CommunityHull } from '../../lib/graph/types';

export type HullLayerControllerProps = {
  hulls: CommunityHull[];
  visible?: boolean;
};

export function HullLayerController({ hulls, visible }: HullLayerControllerProps) {
  const sigma = useSigma();
  const hullsRef = useRef<CommunityHull[]>(hulls);
  const visibleRef = useRef(visible ?? true);

  useEffect(() => {
    let createdLayer = false;
    if (!sigma.getCanvases().hulls) {
      sigma.createCanvasContext('hulls', { beforeLayer: 'edges' } as Parameters<Sigma['createCanvas']>[1]);
      createdLayer = true;
    }
    const container = sigma.getContainer?.();
    if (container && container.offsetWidth > 0 && container.offsetHeight > 0 && typeof sigma.resize === 'function') {
      sigma.resize(true);
    }

    const drawHulls = () => {
      const canvas = sigma.getCanvases().hulls;
      const ctx = canvas?.getContext('2d');
      if (!ctx || !canvas) return;

      ctx.save();
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.restore();

      if (!visibleRef.current) return;

      const currentHulls = hullsRef.current;
      for (let i = 0; i < currentHulls.length; i++) {
        const hull = currentHulls[i];
        if (hull.polygon.length >= 3) {
          ctx.fillStyle = hull.color ?? '#3b82f6';
          ctx.globalAlpha = 0.2;
          ctx.beginPath();
          for (let j = 0; j < hull.polygon.length; j++) {
            const pt = sigma.graphToViewport(hull.polygon[j]);
            if (j === 0) ctx.moveTo(pt.x, pt.y);
            else ctx.lineTo(pt.x, pt.y);
          }
          ctx.closePath();
          ctx.fill();
          ctx.globalAlpha = 1.0;
          ctx.strokeStyle = hull.color ?? '#3b82f6';
          ctx.stroke();

          if (hull.label && hull.centroid) {
            const cPt = sigma.graphToViewport(hull.centroid);
            ctx.fillStyle = hull.color ?? '#cbd5e1';
            ctx.font = '600 11px Inter, system-ui, sans-serif';
            ctx.textAlign = 'center';
            ctx.textBaseline = 'middle';
            ctx.fillText(hull.label, cPt.x, cPt.y);
          }
        }
      }
    };

    sigma.on('afterRender', drawHulls);

    return () => {
      sigma.off('afterRender', drawHulls);
      if (createdLayer && sigma.getCanvases().hulls) {
        sigma.killLayer('hulls');
      }
    };
  }, [sigma]);

  useEffect(() => {
    hullsRef.current = hulls;
    visibleRef.current = visible ?? true;
    sigma.scheduleRender?.();
  }, [sigma, hulls, visible]);

  return null;
}
