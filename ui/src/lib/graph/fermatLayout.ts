// BlackBoard/ui/src/lib/graph/fermatLayout.ts
/**
 * @ai-rules
 * - Deterministic, no Math.random()
 * - Orbit mode places each community as a compact orbiting Fermat spiral disc centered around
 *   R_orbit so no community hull ever cuts across (0, 0) or overlaps Skills (r=460) / Events (r=960).
 */
import type { GraphKernelNode, FermatLayoutOptions, Point2D } from './types';

const GOLDEN_ANGLE = Math.PI * (3 - Math.sqrt(5));
const DEFAULT_ORBIT_INNER_R = 560;
const DEFAULT_ORBIT_OUTER_R = 800;
const MAX_ORBIT_DISC_R = 115;

export function computeFermatLayout(nodes: GraphKernelNode[], options: FermatLayoutOptions): Map<string, Point2D> {
  const layout = new Map<string, Point2D>();
  if (!nodes.length) return layout;

  const byComm = new Map<string, GraphKernelNode[]>();
  for (const n of nodes) {
    if (!byComm.has(n.community)) byComm.set(n.community, []);
    byComm.get(n.community)!.push(n);
  }

  const cidMeta = Array.from(byComm.keys()).map((id) => ({ id, num: parseInt(id.replace(/\D/g, ''), 10) || 0 }));
  const commIds = cidMeta
    .sort((a, b) => {
      if (a.id === 'global') return 1;
      if (b.id === 'global') return -1;
      return a.num - b.num || a.id.localeCompare(b.id);
    })
    .map((m) => m.id);

  for (const cid of commIds) {
    byComm.get(cid)!.sort((a, b) => (b.degree - a.degree) || ((b.heat ?? 0) - (a.heat ?? 0)) || a.id.localeCompare(b.id));
  }

  if (options.mode === 'orbit') {
    layoutOrbit(layout, commIds, byComm, options);
  } else if (options.mode === 'nebulae') {
    layoutNebulae(layout, commIds, byComm);
  }

  return layout;
}

function layoutOrbit(
  layout: Map<string, Point2D>,
  commIds: string[],
  byComm: Map<string, GraphKernelNode[]>,
  opts: FermatLayoutOptions,
) {
  const innerR = opts.innerRadius ?? DEFAULT_ORBIT_INNER_R;
  const outerR = opts.outerRadius ?? DEFAULT_ORBIT_OUTER_R;
  const bandHalf = Math.max(20, (outerR - innerR) / 2);
  const orbitR = innerR + bandHalf;
  const count = commIds.length;
  const chordCap = count > 1 ? orbitR * Math.sin(Math.PI / count) * 0.85 : MAX_ORBIT_DISC_R;
  const baseMaxDisc = Math.min(MAX_ORBIT_DISC_R, bandHalf, chordCap);

  for (let idx = 0; idx < count; idx++) {
    const cid = commIds[idx];
    const cNodes = byComm.get(cid)!;
    const isGlobal = cid === 'global';
    const centerAngle = (idx / Math.max(count, 1)) * 2 * Math.PI - Math.PI / 2;
    const centerR = isGlobal ? Math.min(outerR - 45, orbitR + bandHalf * 0.35) : orbitR;
    const maxDiscR = isGlobal ? Math.min(baseMaxDisc, outerR - centerR, 75) : baseMaxDisc;
    const discR = Math.min(maxDiscR, Math.sqrt(cNodes.length) * 18);
    const cx = centerR * Math.cos(centerAngle);
    const cy = centerR * Math.sin(centerAngle);

    for (let i = 0; i < cNodes.length; i++) {
      if (i === 0 && cNodes.length === 1) {
        layout.set(cNodes[i].id, { x: cx, y: cy });
      } else {
        const localR = discR * Math.sqrt((i + 0.5) / cNodes.length);
        const a = i * GOLDEN_ANGLE;
        layout.set(cNodes[i].id, { x: cx + localR * Math.cos(a), y: cy + localR * Math.sin(a) });
      }
    }
  }
}

function layoutNebulae(layout: Map<string, Point2D>, commIds: string[], byComm: Map<string, GraphKernelNode[]>) {
  let ngIdx = 0;
  for (const cid of commIds) {
    const cNodes = byComm.get(cid)!;
    let cx = 0;
    let cy = 0;
    if (cid === 'global') {
      const gR = Math.max(680, Math.sqrt(ngIdx + 2) * 200);
      const gA = (ngIdx + 0.5) * GOLDEN_ANGLE;
      cx = gR * Math.cos(gA);
      cy = gR * Math.sin(gA);
    } else if (cid !== 'C0') {
      ngIdx++;
      const cR = Math.sqrt(ngIdx) * 200;
      const cA = ngIdx * GOLDEN_ANGLE;
      cx = cR * Math.cos(cA);
      cy = cR * Math.sin(cA);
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
