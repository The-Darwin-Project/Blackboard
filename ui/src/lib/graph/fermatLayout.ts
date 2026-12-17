// BlackBoard/ui/src/lib/graph/fermatLayout.ts
/**
 * @ai-rules
 * - Deterministic, no Math.random()
 */
import type { GraphKernelNode, FermatLayoutOptions, Point2D } from './types';

const GOLDEN_ANGLE = Math.PI * (3 - Math.sqrt(5));

export function computeFermatLayout(nodes: GraphKernelNode[], options: FermatLayoutOptions): Map<string, Point2D> {
  const layout = new Map<string, Point2D>();
  if (!nodes.length) return layout;

  const byComm = new Map<string, GraphKernelNode[]>();
  for (const n of nodes) {
    if (!byComm.has(n.community)) byComm.set(n.community, []);
    byComm.get(n.community)!.push(n);
  }

  const cidMeta = Array.from(byComm.keys()).map(id => ({ id, num: parseInt(id.replace(/\D/g, ''), 10) || 0 }));
  const commIds = cidMeta.sort((a, b) => {
    if (a.id === 'global') return 1;
    if (b.id === 'global') return -1;
    return a.num - b.num || a.id.localeCompare(b.id);
  }).map(m => m.id);

  for (const cid of commIds) {
    byComm.get(cid)!.sort((a, b) => (b.degree - a.degree) || ((b.heat ?? 0) - (a.heat ?? 0)) || a.id.localeCompare(b.id));
  }

  if (options.mode === 'orbit') {
    layoutOrbit(layout, commIds, byComm, nodes.length, options);
  } else if (options.mode === 'nebulae') {
    layoutNebulae(layout, commIds, byComm);
  }

  return layout;
}

function layoutOrbit(layout: Map<string, Point2D>, commIds: string[], byComm: Map<string, GraphKernelNode[]>, totalNodes: number, opts: FermatLayoutOptions) {
  const innerR = opts.innerRadius ?? 560;
  const outerR = opts.outerRadius ?? 720;
  let curAngle = 0;
  for (const cid of commIds) {
    const cNodes = byComm.get(cid)!;
    const wedgeSpan = Math.min((cNodes.length / totalNodes) * 2 * Math.PI, Math.PI * 0.85);
    const effectiveSpan = wedgeSpan * 0.88;
    for (let i = 0; i < cNodes.length; i++) {
      const r = innerR + Math.sqrt((i + 0.5) / cNodes.length) * (outerR - innerR);
      const localAngle = (i * GOLDEN_ANGLE) % (effectiveSpan || 1);
      const a = curAngle + (localAngle < 0 ? localAngle + effectiveSpan : localAngle);
      layout.set(cNodes[i].id, { x: r * Math.cos(a), y: r * Math.sin(a) });
    }
    curAngle += wedgeSpan;
  }
}

function layoutNebulae(layout: Map<string, Point2D>, commIds: string[], byComm: Map<string, GraphKernelNode[]>) {
  let ngIdx = 0;
  for (const cid of commIds) {
    const cNodes = byComm.get(cid)!;
    let cx = 0, cy = 0;
    if (cid === 'global') {
      const gR = Math.max(680, Math.sqrt(ngIdx + 2) * 200);
      const gA = (ngIdx + 0.5) * GOLDEN_ANGLE;
      cx = gR * Math.cos(gA); cy = gR * Math.sin(gA);
    } else if (cid !== 'C0') {
      ngIdx++;
      const cR = Math.sqrt(ngIdx) * 200;
      const cA = ngIdx * GOLDEN_ANGLE;
      cx = cR * Math.cos(cA); cy = cR * Math.sin(cA);
    }
    for (let i = 0; i < cNodes.length; i++) {
      if (i === 0 && cid !== 'global') {
        layout.set(cNodes[i].id, { x: cx, y: cy });
      } else {
        const a = i * GOLDEN_ANGLE;
        layout.set(cNodes[i].id, { x: cx + Math.sqrt(i) * 25 * Math.cos(a), y: cy + Math.sqrt(i) * 25 * Math.sin(a) });
      }
    }
  }
}
