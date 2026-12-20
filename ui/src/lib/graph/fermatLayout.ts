// BlackBoard/ui/src/lib/graph/fermatLayout.ts
/**
 * @ai-rules
 * - Deterministic, no Math.random()
 * - Orbit mode caps active nebula discs to MAX_ORBIT_DISCS (12) on a 2-tier staggered ring
 *   (r=670 even, r=860 odd) and routes global + overflow communities into the r=980..1220 dust belt.
 */
import type { GraphKernelNode, FermatLayoutOptions, Point2D } from './types';

const GOLDEN_ANGLE = Math.PI * (3 - Math.sqrt(5));
export const MAX_ORBIT_DISCS = 12;
export const ORBIT_EVEN_TIER_R = 670;
export const ORBIT_ODD_TIER_R = 860;
const MAX_ORBIT_DISC_R = 115;
export const DUST_BELT_INNER_R = 980;
export const DUST_BELT_OUTER_R = 1220;
const NEBULA_MIN_DISC_R = 45;
const NEBULA_MAX_DISC_R = 210;
const NEBULA_MIN_CLEARANCE = 340;
const NEBULA_PAD = 100;

export function compareCommunityIds(a: string, b: string): number {
  if (a === b) return 0;
  if (a === 'global') return 1;
  if (b === 'global') return -1;
  const na = parseInt(a.replace(/\D/g, ''), 10) || 0;
  const nb = parseInt(b.replace(/\D/g, ''), 10) || 0;
  return na - nb || a.localeCompare(b);
}

export function computeFermatLayout(nodes: GraphKernelNode[], options: FermatLayoutOptions): Map<string, Point2D> {
  const layout = new Map<string, Point2D>();
  if (!nodes.length) return layout;

  const byComm = new Map<string, GraphKernelNode[]>();
  for (const n of nodes) {
    if (!byComm.has(n.community)) byComm.set(n.community, []);
    byComm.get(n.community)!.push(n);
  }

  const commIds = Array.from(byComm.keys()).sort(compareCommunityIds);

  for (const cid of commIds) {
    byComm.get(cid)!.sort((a, b) => (b.degree - a.degree) || ((b.heat ?? 0) - (a.heat ?? 0)) || a.id.localeCompare(b.id));
  }

  if (options.mode === 'orbit') {
    layoutOrbit(layout, commIds, byComm);
  } else if (options.mode === 'nebulae') {
    layoutNebulae(layout, commIds, byComm);
  }

  return layout;
}

function placeFermatDisc(layout: Map<string, Point2D>, cNodes: GraphKernelNode[], cx: number, cy: number, discR: number) {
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

function hashUnitSigned(key: string): number {
  let h = 2166136261;
  for (let i = 0; i < key.length; i++) {
    h ^= key.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return ((h >>> 0) / 4294967295) * 2 - 1;
}

function placeDustBelt(
  layout: Map<string, Point2D>,
  overflowIds: string[],
  byComm: Map<string, GraphKernelNode[]>,
  innerR: number,
  outerR: number,
) {
  const beltNodes: GraphKernelNode[] = [];
  for (const cid of overflowIds) beltNodes.push(...byComm.get(cid)!);
  if (byComm.has('global')) beltNodes.push(...byComm.get('global')!);
  for (let i = 0; i < beltNodes.length; i++) {
    const node = beltNodes[i];
    const frac = beltNodes.length === 1 ? 0.5 : (i + 0.5) / beltNodes.length;
    const rawR = Math.sqrt(innerR * innerR + frac * (outerR * outerR - innerR * innerR));
    const jitter = hashUnitSigned(node.id) * 14;
    const eps = outerR > innerR ? Math.min(1e-6, (outerR - innerR) * 0.01) : 0;
    const r = Math.min(outerR - eps, Math.max(innerR + eps, rawR + jitter));
    const a = i * GOLDEN_ANGLE;
    layout.set(node.id, { x: r * Math.cos(a), y: r * Math.sin(a) });
  }
}

function layoutOrbit(
  layout: Map<string, Point2D>,
  commIds: string[],
  byComm: Map<string, GraphKernelNode[]>,
) {
  const nonGlobal = commIds.filter((id) => id !== 'global');
  const orbitalIds = nonGlobal.slice(0, MAX_ORBIT_DISCS);
  const overflowIds = nonGlobal.slice(MAX_ORBIT_DISCS);
  const count = orbitalIds.length;
  const chordCap = count > 1 ? ORBIT_EVEN_TIER_R * Math.sin(Math.PI / count) * 0.85 : MAX_ORBIT_DISC_R;
  const maxDiscR = Math.min(MAX_ORBIT_DISC_R, chordCap);

  for (let idx = 0; idx < count; idx++) {
    const cNodes = byComm.get(orbitalIds[idx])!;
    const centerR = idx % 2 === 0 ? ORBIT_EVEN_TIER_R : ORBIT_ODD_TIER_R;
    const centerAngle = (idx / Math.max(count, 1)) * 2 * Math.PI - Math.PI / 2;
    const minFloor = cNodes.length >= 4 ? 58 : 34;
    const discR = Math.min(maxDiscR, Math.max(minFloor, Math.sqrt(cNodes.length) * 18));
    placeFermatDisc(layout, cNodes, centerR * Math.cos(centerAngle), centerR * Math.sin(centerAngle), discR);
  }

  placeDustBelt(layout, overflowIds, byComm, DUST_BELT_INNER_R, DUST_BELT_OUTER_R);
}

function layoutNebulae(layout: Map<string, Point2D>, commIds: string[], byComm: Map<string, GraphKernelNode[]>) {
  const nonGlobal = commIds.filter((id) => id !== 'global');
  const activeIds = nonGlobal.slice(0, MAX_ORBIT_DISCS);
  const overflowIds = nonGlobal.slice(MAX_ORBIT_DISCS);
  const placed: Array<{ x: number; y: number; r: number }> = [];
  let maxOuterR = 0;

  for (let idx = 0; idx < activeIds.length; idx++) {
    const cNodes = byComm.get(activeIds[idx])!;
    const discR = Math.min(NEBULA_MAX_DISC_R, Math.max(NEBULA_MIN_DISC_R, Math.sqrt(cNodes.length) * 14));
    let cx = 0;
    let cy = 0;
    if (idx > 0) {
      let cR = Math.max(420, Math.sqrt(idx) * NEBULA_MIN_CLEARANCE);
      const cA = idx * GOLDEN_ANGLE;
      for (let attempt = 0; attempt < 40; attempt++) {
        cx = cR * Math.cos(cA);
        cy = cR * Math.sin(cA);
        const overlaps = placed.some((p) => Math.hypot(cx - p.x, cy - p.y) < Math.max(NEBULA_MIN_CLEARANCE, discR + p.r + NEBULA_PAD));
        if (!overlaps) break;
        cR += 60;
      }
    }
    placed.push({ x: cx, y: cy, r: discR });
    maxOuterR = Math.max(maxOuterR, Math.hypot(cx, cy) + discR);
    placeFermatDisc(layout, cNodes, cx, cy, discR);
  }

  const beltInnerR = Math.max(900, maxOuterR + 160);
  placeDustBelt(layout, overflowIds, byComm, beltInnerR, beltInnerR + 120);
}
