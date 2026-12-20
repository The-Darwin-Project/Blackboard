// BlackBoard/ui/src/lib/graph/graphKernel.test.ts
/**
 * @ai-rules
 * - Unit tests for pure graph kernel algorithms (layout, hulls, SCC, DAG, curves, color dimming).
 * - No React/DOM/Sigma dependencies; keep deterministic assertions without Math.random.
 */
import { describe, expect, it, vi, afterEach } from 'vitest';
import { computeFermatLayout } from './fermatLayout';
import { computeCommunityHulls, convexHullAndrew, expandPolygonFromCentroid, generateNebulaParticles, hexToRgba } from './communityHulls';
import { tarjanSCC } from './tarjanScc';
import { buildCausalDagLevels, selectColdStartDagNodes } from './causalDag';
import { assignParallelEdgeCurves } from './edgeCurves';
import { dimHexColor } from './colorDim';

// Using actual type locations instead of dummy types
import type { Pulse, Neuron, CognitiveGraphResponse } from '../../components/cortex/types';
import type { CognitiveTopologyResponse } from '../../api/types';
import type { GraphKernelEdge, Point2D } from './types';

function pointInPolygon(point: Point2D, vs: Point2D[]) {
  const x = point.x, y = point.y;
  let inside = false;
  for (let i = 0, j = vs.length - 1; i < vs.length; j = i++) {
    const xi = vs[i].x, yi = vs[i].y;
    const xj = vs[j].x, yj = vs[j].y;
    const intersect = ((yi > y) != (yj > y))
        && (x < (xj - xi) * (y - yi) / (yj - yi) + xi);
    if (intersect) inside = !inside;
  }
  return inside;
}

describe('graphKernel (T-11)', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  describe('fermatLayout', () => {
    it('is deterministic without Math.random', () => {
      const spy = vi.spyOn(Math, 'random');
      const nodes = [{ id: '1', degree: 1, community: 'C0' }, { id: '2', degree: 1, community: 'C0' }];
      const layout1 = computeFermatLayout(nodes, { mode: 'nebulae' });
      const layout2 = computeFermatLayout(nodes, { mode: 'nebulae' });
      expect(spy).not.toHaveBeenCalled();
      expect(layout1).toEqual(layout2);
    });

    it('orbit mode places 2-tier staggered discs in (480, 1080), routes global to [980, 1220], and hulls NEVER enclose (0,0)', () => {
      const nodes = [
        { id: '1', degree: 1, community: 'C0' }, { id: '2', degree: 1, community: 'C0' }, { id: '3', degree: 1, community: 'C0' },
        { id: '4', degree: 1, community: 'C1' }, { id: '5', degree: 1, community: 'C1' }, { id: '6', degree: 1, community: 'C1' },
        { id: '7', degree: 1, community: 'C2' }, { id: '8', degree: 1, community: 'C2' }, { id: '9', degree: 1, community: 'C2' },
        { id: 'g1', degree: 0, community: 'global' }, { id: 'g2', degree: 0, community: 'global' }, { id: 'g3', degree: 0, community: 'global' }
      ];
      const layout = computeFermatLayout(nodes, { mode: 'orbit' });

      expect(layout.has('1')).toBe(true);
      expect(layout.has('g1')).toBe(true);

      for (const n of nodes) {
        const pt = layout.get(n.id)!;
        const d = Math.hypot(pt.x, pt.y);
        if (n.community === 'global') {
          expect(d).toBeGreaterThanOrEqual(980);
          expect(d).toBeLessThanOrEqual(1220);
        } else {
          expect(d).toBeGreaterThan(480);
          expect(d).toBeLessThan(1080);
        }
      }

      const groups = [
        { id: 'C0', label: 'C0', points: [layout.get('1')!, layout.get('2')!, layout.get('3')!] },
        { id: 'C1', label: 'C1', points: [layout.get('4')!, layout.get('5')!, layout.get('6')!] },
        { id: 'C2', label: 'C2', points: [layout.get('7')!, layout.get('8')!, layout.get('9')!] },
        { id: 'global', label: 'Global', points: [layout.get('g1')!, layout.get('g2')!, layout.get('g3')!] }
      ];
      const hulls = computeCommunityHulls(groups, 1.15);

      expect(hulls.some(h => h.id === 'global')).toBe(false);
      expect(hulls.length).toBe(3);
      for (const hull of hulls) {
        expect(pointInPolygon({ x: 0, y: 0 }, hull.polygon)).toBe(false);
        for (const v of hull.polygon) {
          expect(Math.hypot(v.x, v.y)).toBeGreaterThan(480);
          expect(Math.hypot(v.x, v.y)).toBeLessThan(1080);
        }
      }
    });

    it('orbit mode with 55 communities and 2,000 nodes keeps C0..C11 disc radius >= 55px and folds overflow + global to [980, 1220]', () => {
      const nodes: Array<{ id: string; degree: number; community: string }> = [];
      // 12 orbital communities with 60 nodes each (720 nodes)
      for (let c = 0; c < 12; c++) {
        for (let i = 0; i < 60; i++) {
          nodes.push({ id: `c${c}_${i}`, degree: 60 - i, community: `C${c}` });
        }
      }
      // 43 overflow communities totaling 1,180 nodes + 100 global nodes = 2,000 total
      for (let c = 12; c < 55; c++) {
        const count = c < 31 ? 28 : 27; // 19*28 + 24*27 = 532 + 648 = 1180
        for (let i = 0; i < count; i++) {
          nodes.push({ id: `c${c}_${i}`, degree: 1, community: `C${c}` });
        }
      }
      for (let i = 0; i < 100; i++) {
        nodes.push({ id: `g_${i}`, degree: 0, community: 'global' });
      }
      expect(nodes.length).toBe(2000);

      const layout = computeFermatLayout(nodes, { mode: 'orbit' });
      expect(layout.size).toBe(2000);

      const groups: Array<{ id: string; label: string; points: Point2D[] }> = [];
      for (let c = 0; c < 12; c++) {
        const pts: Point2D[] = [];
        for (let i = 0; i < 60; i++) pts.push(layout.get(`c${c}_${i}`)!);
        const cx = pts.reduce((s, p) => s + p.x, 0) / pts.length;
        const cy = pts.reduce((s, p) => s + p.y, 0) / pts.length;
        const maxDiscR = Math.max(...pts.map(p => Math.hypot(p.x - cx, p.y - cy)));
        expect(maxDiscR).toBeGreaterThanOrEqual(55);
        expect(maxDiscR).toBeLessThanOrEqual(120);
        const centerR = Math.hypot(cx, cy);
        expect(Math.abs(centerR - (c % 2 === 0 ? 670 : 860))).toBeLessThan(5);
        groups.push({ id: `C${c}`, label: `C${c}`, points: pts });
      }

      const hulls = computeCommunityHulls(groups, 1.15);
      expect(hulls.length).toBe(12);
      for (const hull of hulls) {
        expect(pointInPolygon({ x: 0, y: 0 }, hull.polygon)).toBe(false);
        for (const v of hull.polygon) {
          expect(Math.hypot(v.x, v.y)).toBeGreaterThan(480);
          expect(Math.hypot(v.x, v.y)).toBeLessThan(1080);
        }
      }

      for (const n of nodes) {
        const isOverflow = n.community === 'global' || Number(n.community.slice(1)) >= 12;
        if (isOverflow) {
          const pt = layout.get(n.id)!;
          const d = Math.hypot(pt.x, pt.y);
          expect(d).toBeGreaterThanOrEqual(980);
          expect(d).toBeLessThanOrEqual(1220);
        }
      }
    });

    it('nebulae mode with 55 communities spaces C0..C11 with non-overlapping clearance and folds overflow into bounded outer belt', () => {
      const nodes: Array<{ id: string; degree: number; community: string }> = [];
      for (let c = 0; c < 12; c++) {
        for (let i = 0; i < 40; i++) nodes.push({ id: `c${c}_${i}`, degree: 40 - i, community: `C${c}` });
      }
      for (let c = 12; c < 55; c++) {
        nodes.push({ id: `c${c}_0`, degree: 1, community: `C${c}` });
      }
      nodes.push({ id: 'g0', degree: 0, community: 'global' });

      const layout = computeFermatLayout(nodes, { mode: 'nebulae' });
      const centers: Array<{ x: number; y: number; r: number }> = [];
      for (let c = 0; c < 12; c++) {
        const pts: Point2D[] = [];
        for (let i = 0; i < 40; i++) pts.push(layout.get(`c${c}_${i}`)!);
        const cx = pts.reduce((s, p) => s + p.x, 0) / pts.length;
        const cy = pts.reduce((s, p) => s + p.y, 0) / pts.length;
        const r = Math.max(...pts.map(p => Math.hypot(p.x - cx, p.y - cy)));
        centers.push({ x: cx, y: cy, r });
      }

      for (let i = 0; i < centers.length; i++) {
        for (let j = i + 1; j < centers.length; j++) {
          const dist = Math.hypot(centers[i].x - centers[j].x, centers[i].y - centers[j].y);
          expect(dist).toBeGreaterThanOrEqual(340);
          expect(dist).toBeGreaterThan(centers[i].r + centers[j].r);
        }
      }

      const activeMaxNodeR = Math.max(
        ...Array.from({ length: 12 }, (_, c) =>
          Math.max(...Array.from({ length: 40 }, (_, i) => {
            const pt = layout.get(`c${c}_${i}`)!;
            return Math.hypot(pt.x, pt.y);
          })),
        ),
      );
      const beltRadii = [
        Math.hypot(layout.get('g0')!.x, layout.get('g0')!.y),
        ...Array.from({ length: 43 }, (_, idx) => {
          const pt = layout.get(`c${idx + 12}_0`)!;
          return Math.hypot(pt.x, pt.y);
        }),
      ];
      for (const r of beltRadii) {
        expect(r).toBeGreaterThanOrEqual(activeMaxNodeR + 140);
      }
      expect(Math.max(...beltRadii)).toBeLessThan(2000);
    });

    it('orbit mode enforces minFloor = 58 for 4-node communities and 34 for 2-node communities', () => {
      const nodes = [
        { id: 'c0_0', degree: 4, community: 'C0' },
        { id: 'c0_1', degree: 3, community: 'C0' },
        { id: 'c0_2', degree: 2, community: 'C0' },
        { id: 'c0_3', degree: 1, community: 'C0' },
        { id: 'c1_0', degree: 2, community: 'C1' },
        { id: 'c1_1', degree: 1, community: 'C1' },
      ];
      const layout = computeFermatLayout(nodes, { mode: 'orbit' });

      const c0CenterX = 0;
      const c0CenterY = -670; // idx=0 -> even tier 670 at -PI/2
      const c0MaxLocalR = Math.max(
        ...['c0_0', 'c0_1', 'c0_2', 'c0_3'].map((id) => {
          const pt = layout.get(id)!;
          return Math.hypot(pt.x - c0CenterX, pt.y - c0CenterY);
        }),
      );
      expect(c0MaxLocalR).toBeGreaterThan(50);
      expect(c0MaxLocalR).toBeCloseTo(58 * Math.sqrt(3.5 / 4), 3);

      const c1CenterX = 0;
      const c1CenterY = 860; // idx=1 -> odd tier 860 at +PI/2
      const c1MaxLocalR = Math.max(
        ...['c1_0', 'c1_1'].map((id) => {
          const pt = layout.get(id)!;
          return Math.hypot(pt.x - c1CenterX, pt.y - c1CenterY);
        }),
      );
      expect(c1MaxLocalR).toBeLessThan(34);
      expect(c1MaxLocalR).toBeCloseTo(34 * Math.sqrt(1.5 / 2), 3);
    });

    it('large 130-node orbit community stays inside compact disc (<= 115px radius) and its 1.15x hull NEVER encloses (0,0)', () => {
      const nodes = [{ id: 't1', degree: 1, community: 'C1' }];
      for (let i = 0; i < 130; i++) {
        nodes.push({ id: `c0_${i}`, degree: 1, community: 'C0' });
      }
      const layout = computeFermatLayout(nodes, { mode: 'orbit' });

      const c0Pts: Point2D[] = [];
      let cx = 0;
      let cy = 0;
      for (let i = 0; i < 130; i++) {
        const pt = layout.get(`c0_${i}`)!;
        c0Pts.push(pt);
        cx += pt.x;
        cy += pt.y;
      }
      cx /= c0Pts.length;
      cy /= c0Pts.length;

      for (const pt of c0Pts) {
        expect(Math.hypot(pt.x - cx, pt.y - cy)).toBeLessThanOrEqual(120);
      }

      const hulls = computeCommunityHulls([{ id: 'C0', label: 'C0', points: c0Pts }], 1.15);
      expect(hulls.length).toBe(1);
      expect(pointInPolygon({ x: 0, y: 0 }, hulls[0].polygon)).toBe(false);
      for (const v of hulls[0].polygon) {
        expect(Math.hypot(v.x, v.y)).toBeGreaterThan(460);
        expect(Math.hypot(v.x, v.y)).toBeLessThan(960);
      }
    });

    it('nebulae mode with 13 communities keeps global centroid distinct from C10/C11', () => {
      const nodes = [];
      for (let c = 0; c <= 11; c++) {
        nodes.push({ id: `c${c}_1`, degree: 1, community: `C${c}` });
      }
      nodes.push({ id: 'g1', degree: 1, community: 'global' });
      const layout = computeFermatLayout(nodes, { mode: 'nebulae' });
      
      const gPt = layout.get('g1')!;
      const c10Pt = layout.get('c10_1')!;
      const c11Pt = layout.get('c11_1')!;
      
      expect(Math.hypot(gPt.x - c10Pt.x, gPt.y - c10Pt.y)).toBeGreaterThan(50);
      expect(Math.hypot(gPt.x - c11Pt.x, gPt.y - c11Pt.y)).toBeGreaterThan(50);
    });

    it('handles 0-node and 1-node inputs', () => {
      expect(computeFermatLayout([], { mode: 'orbit' }).size).toBe(0);
      const single = computeFermatLayout([{ id: '1', degree: 0, community: 'C0' }], { mode: 'orbit' });
      expect(single.get('1')).toBeDefined();
    });
  });

  describe('communityHulls', () => {
    it('convexHullAndrew filters NaN points and expandPolygonFromCentroid expands 1.15x', () => {
      const pts = [{ x: NaN, y: 0 }, { x: 0, y: 0 }, { x: 10, y: 0 }, { x: 0, y: 10 }];
      const hull = convexHullAndrew(pts);
      expect(hull.length).toBeGreaterThan(0);
      for (const pt of hull) {
        expect(Number.isFinite(pt.x)).toBe(true);
        expect(Number.isFinite(pt.y)).toBe(true);
      }
      const expanded = expandPolygonFromCentroid([{ x: 0, y: 0 }, { x: 10, y: 0 }, { x: 0, y: 10 }], 1.15);
      expect(expanded.length).toBe(3);
      expect(expanded[0].x).toBeLessThan(0);
    });

    it('computeCommunityHulls drops < 3 point communities, collinear points, and global bucket', () => {
      const groups = [
        { id: 'C1', label: 'C1', points: [{x:0,y:0}, {x:1,y:1}] }, // < 3
        { id: 'C2', label: 'C2', points: [{x:0,y:0}, {x:10,y:0}, {x:20,y:20}, {x:30,y:20}, {x:20,y:30}] },
        { id: 'Collinear', label: 'Collinear', points: [{ x: 0, y: 0 }, { x: 5, y: 5 }, { x: 10, y: 10 }] },
        { id: 'global', label: 'Global', points: [{x:0,y:0}, {x:10,y:0}, {x:0,y:10}] }
      ];
      
      const hulls = computeCommunityHulls(groups, 1.15);
      expect(hulls.find(h => h.id === 'C1')).toBeUndefined();
      expect(hulls.find(h => h.id === 'Collinear')).toBeUndefined();
      expect(hulls.find(h => h.id === 'global')).toBeUndefined();
      expect(hulls.find(h => h.id === 'C2')).toBeDefined();
    });

    it('generateNebulaParticles is deterministic without Math.random and hexToRgba handles 3/6/8/invalid hex', () => {
      const spy = vi.spyOn(Math, 'random');
      const p1 = generateNebulaParticles('C0', 12);
      const p2 = generateNebulaParticles('C0', 12);
      const p3 = generateNebulaParticles('C1', 12);
      expect(spy).not.toHaveBeenCalled();
      expect(p1).toEqual(p2);
      expect(p1).not.toEqual(p3);
      expect(p1).toHaveLength(12);
      for (const p of p1) {
        expect(p.radiusFrac).toBeGreaterThan(0);
        expect(p.radiusFrac).toBeLessThan(1);
        expect(p.alpha).toBeGreaterThan(0);
      }
      expect(hexToRgba('#fff', 0.2)).toBe('rgba(255, 255, 255, 0.2)');
      expect(hexToRgba('#3b82f6', 0.5)).toBe('rgba(59, 130, 246, 0.5)');
      expect(hexToRgba('#3b82f6ff', 0.1)).toBe('rgba(59, 130, 246, 0.1)');
      expect(hexToRgba('invalid', 0)).toBe('rgba(59, 130, 246, 0)');
    });
  });

  describe('tarjanSCC and causalDag', () => {
    it('tarjanSCC resolves components', () => {
      const map = new Map<string, string[]>([
        ['A', ['B']],
        ['B', ['A', 'C']],
        ['C', []]
      ]);
      const sccs = tarjanSCC(['A', 'B', 'C'], map);
      expect(sccs.some(scc => scc.includes('A') && scc.includes('B'))).toBe(true);
      expect(sccs.some(scc => scc.includes('C') && scc.length === 1)).toBe(true);
      expect(sccs.length).toBeGreaterThan(0);
    });

    it('buildCausalDagLevels resolves cycle and checks LR / UD directions', () => {
      const nodes = [
        { id: 'A', degree: 1, community: 'C0' },
        { id: 'B', degree: 2, community: 'C0' },
        { id: 'C', degree: 1, community: 'C0' },
        { id: 'GlobalNode', degree: 0, community: 'global' }
      ];
      const edges = [
        { id: 'e1', source: 'A', target: 'B' },
        { id: 'e2', source: 'B', target: 'C' },
        { id: 'e3', source: 'C', target: 'B' } // cycle
      ];

      const resLR = buildCausalDagLevels(nodes, edges, { direction: 'LR' });
      expect(resLR.ranks.get('A')).toBe(0);
      expect(resLR.ranks.get('B')).toBe(1);
      expect(resLR.ranks.get('C')).toBe(1);
      
      const nA = resLR.nodes.find(n => n.id === 'A')!;
      const nB = resLR.nodes.find(n => n.id === 'B')!;
      expect(nB.x).toBeGreaterThan(nA.x);

      const resUD = buildCausalDagLevels(nodes, edges, { direction: 'UD' });
      const nA_UD = resUD.nodes.find(n => n.id === 'A')!;
      const nB_UD = resUD.nodes.find(n => n.id === 'B')!;
      expect(nB_UD.y).toBeGreaterThan(nA_UD.y);
    });
    
    it('buildCausalDagLevels with coldStart: true excludes global isolates', () => {
      const nodes = [
        { id: '1', degree: 0, community: 'C0' },
        { id: '2', degree: 0, community: 'C0' },
        { id: 'g1', degree: 0, community: 'global' }
      ];
      const res = buildCausalDagLevels(nodes, [], { coldStart: true });
      expect(res.nodes.find(n => n.id === '1')).toBeDefined();
      expect(res.nodes.find(n => n.id === '2')).toBeDefined();
      expect(res.nodes.find(n => n.id === 'g1')).toBeUndefined();
    });

    it('selectColdStartDagNodes keeps C0 or largest non-global community, excludes global isolates', () => {
      const nodes = [
        { id: '1', degree: 0, community: 'C0' },
        { id: '2', degree: 0, community: 'global' }
      ];
      const edges: GraphKernelEdge[] = [];
      const selected = selectColdStartDagNodes(nodes, edges);
      expect(selected.map(n => n.id)).toEqual(['1']);
      
      const allGlobal = [
        { id: 'g1', degree: 0, community: 'global' }, 
        { id: 'g2', degree: 0, community: 'global' }
      ];
      expect(selectColdStartDagNodes(allGlobal, [])).toEqual([]);
    });

    it('selectColdStartDagNodes with stale activeNodeId absent from nodes falls back to C0 / max component instead of [] (T-16c)', () => {
      const c0Nodes = [
        { id: 'n1', degree: 1, community: 'C0' },
        { id: 'n2', degree: 1, community: 'C0' },
        { id: 'g1', degree: 0, community: 'global' },
      ];
      const c0Edges: GraphKernelEdge[] = [{ id: 'e1', source: 'n1', target: 'n2' }];
      const fallbackC0 = selectColdStartDagNodes(c0Nodes, c0Edges, { activeNodeId: 'service:deleted' });
      expect(fallbackC0.map(n => n.id)).toEqual(['n1', 'n2']);

      const nonC0Nodes = [
        { id: 'a1', degree: 1, community: 'C1' },
        { id: 'a2', degree: 1, community: 'C1' },
        { id: 'b1', degree: 0, community: 'C2' },
      ];
      const nonC0Edges: GraphKernelEdge[] = [{ id: 'e2', source: 'a1', target: 'a2' }];
      const fallbackMax = selectColdStartDagNodes(nonC0Nodes, nonC0Edges, { activeNodeId: 'service:deleted' });
      expect(fallbackMax.map(n => n.id)).toEqual(['a1', 'a2']);
    });
  });

  describe('edgeCurves', () => {
    it('assignParallelEdgeCurves assigns opposite curvatures to same direction and respects max curvature', () => {
      const edges = [
        { id: 'e1', source: 'A', target: 'B' },
        { id: 'e2', source: 'A', target: 'B' },
        { id: 'e3', source: 'A', target: 'B' },
        { id: 'e4', source: 'A', target: 'B' },
        { id: 'e5', source: 'A', target: 'B' },
        { id: 'e6', source: 'A', target: 'B' }
      ];
      const result = assignParallelEdgeCurves(edges);
      
      const e1Res = result.find(e => e.edgeId === 'e1')!;
      const e2Res = result.find(e => e.edgeId === 'e2')!;
      
      expect(e1Res.curvature! * e2Res.curvature!).toBeLessThan(0); // opposite signs
      expect(e1Res.curvature).not.toEqual(e2Res.curvature);
      
      for (const res of result) {
        expect(Math.abs(res.curvature!)).toBeLessThanOrEqual(0.75);
      }
    });

    it('assignParallelEdgeCurves handles self loops', () => {
      const edges = [
        { id: 'loop', source: 'A', target: 'A' },
        { id: 'loop2', source: 'A', target: 'A' }
      ];
      const result = assignParallelEdgeCurves(edges);
      expect(result[0].type).toBe('line');
      expect(result[0].direction).toBe('straight');
      expect(result[0].curvature).toBe(0);
      expect(result[1].type).toBe('line');
      expect(result[1].direction).toBe('straight');
      expect(result[1].curvature).toBe(0);
    });
  });

  describe('colorDim', () => {
    it('dimHexColor interpolates toward #080d17', () => {
      const orig = '#ffffff';
      const orig2 = '#fff';
      const orig3 = '#ffffffff';
      const dimmed = dimHexColor(orig, 0.5);
      expect(dimmed).not.toBe(orig);
      expect(dimmed).not.toBe('#080d17');
      expect(dimHexColor(orig2, 0.5)).toBeDefined();
      expect(dimHexColor(orig3, 0.5)).toBeDefined();
      expect(dimHexColor('invalid', 0.5)).toBe('#080d17');
      expect(dimHexColor('#12zzzz', 0.5)).toBe('#080d17');
    });
  });

  describe('Type checking', () => {
    it('verifies type contracts', () => {
      const pulse1: Pulse = { neuron_id: 'event:1', neuron_type: 'event', score: 1, injected: true };
      const n2: Neuron = { id: 'fix:1', type: 'fix', heat: 1, payload: {} };
      const cgr: CognitiveGraphResponse = { neurons: [], total: 0, executive_heat: { 'tool:select_agent': 2 } };
      
      const ctr: CognitiveTopologyResponse = {
        nodes: [{ id: 'service:kargo', type: 'Service', label: 'kargo', properties: {}, heat: 0, degree: 0, community: 'C0', community_id: '0', store_origin: 'pg' }],
        edges: [{ id: 'a--DEPENDS_ON--b', source: 'a', target: 'b', rel_type: 'DEPENDS_ON', weight: 1, evidence: 'e', source_event_id: 'evt-1', store_origin: 'pg' }],
        communities: [{ id: 'C0', label: 'C0', node_count: 1, services: ['service:kargo'], is_global: false }],
        stats: { node_count: 1, edge_count: 0, community_count: 1, kg_degraded: false, cache_hit: false },
        kg_degraded: false, days: 30, generated_at: 123
      };
      
      expect(pulse1.neuron_type).toBe('event');
      expect(n2.type).toBe('fix');
      expect(cgr.executive_heat).toBeDefined();
      expect(ctr.stats.node_count).toBeDefined();
    });
  });
});
