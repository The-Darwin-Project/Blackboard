// BlackBoard/ui/src/components/cortex/HullLayerController.tsx
/**
 * @ai-rules
 * - export ONLY type HullLayerControllerProps and HullLayerController
 * - renders soft nebula clouds (radial halo, quadratic rounded hull, deterministic dust, pill label)
 * - guards optional Canvas2D methods so minimal JSDOM/mock 2D contexts never throw
 */
import { useEffect, useRef } from 'react';
import { useSigma } from '@react-sigma/core';
import type Sigma from 'sigma';
import { generateNebulaParticles, hexToRgba } from '../../lib/graph/communityHulls';
import type { CommunityHull, Point2D } from '../../lib/graph/types';

export type HullLayerControllerProps = {
  hulls?: CommunityHull[];
  computeLiveHulls?: (graph: ReturnType<Sigma['getGraph']>) => CommunityHull[];
  visible?: boolean;
};

function traceHullPath(ctx: CanvasRenderingContext2D, pts: Point2D[], useQuadratic: boolean) {
  ctx.beginPath();
  if (useQuadratic && pts.length >= 3) {
    const last = pts[pts.length - 1];
    ctx.moveTo((last.x + pts[0].x) / 2, (last.y + pts[0].y) / 2);
    for (let j = 0; j < pts.length; j++) {
      const curr = pts[j];
      const next = pts[(j + 1) % pts.length];
      ctx.quadraticCurveTo(curr.x, curr.y, (curr.x + next.x) / 2, (curr.y + next.y) / 2);
    }
  } else {
    for (let j = 0; j < pts.length; j++) {
      if (j === 0) ctx.moveTo(pts[j].x, pts[j].y);
      else ctx.lineTo(pts[j].x, pts[j].y);
    }
  }
  ctx.closePath();
}

function drawNebulaHull(ctx: CanvasRenderingContext2D, sigma: Sigma, hull: CommunityHull) {
  const pts = hull.polygon.map((p) => sigma.graphToViewport(p));
  const cPt = hull.centroid
    ? sigma.graphToViewport(hull.centroid)
    : pts.reduce((acc, p) => ({ x: acc.x + p.x / pts.length, y: acc.y + p.y / pts.length }), { x: 0, y: 0 });
  const baseColor = hull.color ?? '#3b82f6';
  const maxR = Math.max(24, ...pts.map((p) => Math.hypot(p.x - cPt.x, p.y - cPt.y)));
  const hasRadial = typeof ctx.createRadialGradient === 'function';
  const hasQuadratic = typeof ctx.quadraticCurveTo === 'function';
  const hasArc = typeof ctx.arc === 'function';
  const hasRoundRect = typeof ctx.roundRect === 'function';

  if (hasRadial && hasArc) {
    const haloR = maxR * 1.3;
    const grad = ctx.createRadialGradient(cPt.x, cPt.y, 0, cPt.x, cPt.y, haloR);
    grad.addColorStop(0, hexToRgba(baseColor, 0.22));
    grad.addColorStop(0.55, hexToRgba(baseColor, 0.08));
    grad.addColorStop(1, hexToRgba(baseColor, 0));
    ctx.globalAlpha = 1.0;
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.arc(cPt.x, cPt.y, haloR, 0, Math.PI * 2);
    ctx.fill();
  }

  traceHullPath(ctx, pts, hasQuadratic);
  ctx.globalAlpha = 0.14;
  ctx.fillStyle = baseColor;
  ctx.fill();
  ctx.globalAlpha = 0.52;
  ctx.strokeStyle = baseColor;
  ctx.lineWidth = 1.25;
  ctx.stroke();

  if (hasArc) {
    const particles = generateNebulaParticles(hull.id, 16);
    ctx.fillStyle = baseColor;
    for (const p of particles) {
      ctx.globalAlpha = p.alpha;
      ctx.beginPath();
      ctx.arc(cPt.x + Math.cos(p.angle) * p.radiusFrac * maxR, cPt.y + Math.sin(p.angle) * p.radiusFrac * maxR, p.size, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  if (hull.label && hull.centroid) {
    ctx.globalAlpha = 1.0;
    ctx.font = '600 11px Inter, system-ui, sans-serif';
    const textW = typeof ctx.measureText === 'function' ? ctx.measureText(hull.label).width : hull.label.length * 6.5;
    const pillW = textW + 16;
    const pillH = 18;
    const px = cPt.x - pillW / 2;
    const py = cPt.y - pillH / 2;
    ctx.fillStyle = 'rgba(8, 13, 23, 0.84)';
    ctx.strokeStyle = hexToRgba(baseColor, 0.55);
    ctx.lineWidth = 1;
    if (hasRoundRect) {
      ctx.beginPath();
      ctx.roundRect(px, py, pillW, pillH, 9);
      ctx.fill();
      ctx.stroke();
    } else if (typeof ctx.fillRect === 'function') {
      ctx.fillRect(px, py, pillW, pillH);
    }
    ctx.fillStyle = '#e2e8f0';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(hull.label, cPt.x, cPt.y);
  }
}

export function HullLayerController({ hulls, computeLiveHulls, visible }: HullLayerControllerProps) {
  const sigma = useSigma();
  const hullsRef = useRef<CommunityHull[]>(hulls ?? []);
  const computeLiveHullsRef = useRef(computeLiveHulls);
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
      const liveCompute = computeLiveHullsRef.current;
      const graph = liveCompute ? sigma.getGraph?.() : undefined;
      const currentHulls = liveCompute && graph ? liveCompute(graph) : hullsRef.current;
      ctx.save();
      try {
        for (const hull of currentHulls) {
          if (hull.polygon.length >= 3) drawNebulaHull(ctx, sigma, hull);
        }
      } finally {
        ctx.restore();
      }
    };

    sigma.on('afterRender', drawHulls);
    return () => {
      sigma.off('afterRender', drawHulls);
      if (createdLayer && sigma.getCanvases().hulls) sigma.killLayer('hulls');
    };
  }, [sigma]);

  useEffect(() => {
    hullsRef.current = hulls ?? [];
    computeLiveHullsRef.current = computeLiveHulls;
    visibleRef.current = visible ?? true;
    sigma.scheduleRender?.();
  }, [sigma, hulls, computeLiveHulls, visible]);

  return null;
}
