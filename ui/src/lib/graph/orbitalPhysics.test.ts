// BlackBoard/ui/src/lib/graph/orbitalPhysics.test.ts
import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  createPhysicsWorld,
  stepPhysicsWorld,
  syncPhysicsWorld,
  type PhysicsEdgeSeed,
  type PhysicsNodeSeed,
} from './orbitalPhysics';
import { DUST_BELT_INNER_R, DUST_BELT_OUTER_R } from './fermatLayout';
import { generateNebulaParticles } from './communityHulls';

function angleDiff(fromAngle: number, toAngle: number): number {
  let d = toAngle - fromAngle;
  while (d <= -Math.PI) d += Math.PI * 2;
  while (d > Math.PI) d -= Math.PI * 2;
  return d;
}

describe('orbitalPhysics', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('is deterministic without Math.random', () => {
    const spy = vi.spyOn(Math, 'random');
    const nodes: PhysicsNodeSeed[] = [
      { id: 'a', x: 670, y: 0, community: 'C0', ring: 'knowledge' },
      { id: 'b', x: 690, y: 20, community: 'C0', ring: 'knowledge' },
      { id: 'g', x: 1050, y: 0, community: 'global', ring: 'knowledge' },
    ];
    const edges: PhysicsEdgeSeed[] = [{ source: 'a', target: 'b' }];

    const w1 = createPhysicsWorld();
    const w2 = createPhysicsWorld();
    syncPhysicsWorld(w1, nodes, edges, 'orbit');
    syncPhysicsWorld(w2, nodes, edges, 'orbit');

    let p1 = new Map();
    let p2 = new Map();
    for (let i = 0; i < 30; i++) {
      p1 = stepPhysicsWorld(w1, 1 / 60);
      p2 = stepPhysicsWorld(w2, 1 / 60);
    }

    expect(spy).not.toHaveBeenCalled();
    expect(p1).toEqual(p2);
  });

  it('applies Keplerian differential angular speed (r=670 > r=860 > global belt)', () => {
    const nodes: PhysicsNodeSeed[] = [
      { id: 'inner', x: 670, y: 0, community: 'C0', ring: 'knowledge' },
      { id: 'outer', x: 860, y: 0, community: 'C1', ring: 'knowledge' },
      { id: 'belt', x: 1050, y: 0, community: 'global', ring: 'knowledge' },
    ];
    const world = createPhysicsWorld();
    syncPhysicsWorld(world, nodes, [], 'orbit');

    let pos = new Map<string, { x: number; y: number }>();
    // Advance 6 seconds of sim time
    for (let i = 0; i < 360; i++) {
      pos = stepPhysicsWorld(world, 1 / 60);
    }

    const innerAngle = angleDiff(0, Math.atan2(pos.get('inner')!.y, pos.get('inner')!.x));
    const outerAngle = angleDiff(0, Math.atan2(pos.get('outer')!.y, pos.get('outer')!.x));
    const beltAngle = angleDiff(0, Math.atan2(pos.get('belt')!.y, pos.get('belt')!.x));

    expect(innerAngle).toBeGreaterThan(outerAngle);
    expect(outerAngle).toBeGreaterThan(beltAngle);
    expect(beltAngle).toBeGreaterThan(0);
  });

  it('drag-pinned node pulls connected spring neighbor and cluster peers, then settles after unpinning', () => {
    const nodes: PhysicsNodeSeed[] = [
      { id: 'drag', x: 670, y: 0, community: 'C0', ring: 'knowledge' },
      { id: 'springPeer', x: 670, y: 40, community: 'C0', ring: 'knowledge' },
      { id: 'clusterPeer', x: 670, y: 80, community: 'C0', ring: 'knowledge' },
      { id: 'distant', x: -670, y: 0, community: 'C1', ring: 'knowledge' },
    ];
    const edges: PhysicsEdgeSeed[] = [{ source: 'drag', target: 'springPeer' }];
    const world = createPhysicsWorld();
    syncPhysicsWorld(world, nodes, edges, 'orbit');

    // Pin and drag 'drag' +180px along X
    const pinnedIds = new Set(['drag']);
    const pinnedPositions = new Map([['drag', { x: 850, y: 0 }]]);
    let pos = new Map<string, { x: number; y: number }>();
    for (let i = 0; i < 60; i++) {
      pos = stepPhysicsWorld(world, 1 / 60, { pinnedIds, pinnedPositions });
    }

    expect(pos.get('drag')).toEqual({ x: 850, y: 0 });
    expect(pos.get('springPeer')!.x).toBeGreaterThan(675);
    expect(pos.get('clusterPeer')!.x).toBeGreaterThan(671);
    // Spring neighbor pulled further than cluster-only peer
    expect(pos.get('springPeer')!.x).toBeGreaterThan(pos.get('clusterPeer')!.x);

    // Unpin and let it settle back toward the orbital home radius (~670)
    for (let i = 0; i < 240; i++) {
      pos = stepPhysicsWorld(world, 1 / 60);
    }
    expect(Math.hypot(pos.get('drag')!.x, pos.get('drag')!.y)).toBeLessThan(700);
    expect(Math.hypot(pos.get('drag')!.x, pos.get('drag')!.y)).toBeGreaterThan(640);
  });

  it('intra-community repulsion separates overlapping nodes without NaN', () => {
    const nodes: PhysicsNodeSeed[] = [
      { id: 'n1', x: 670, y: 0, community: 'C0', ring: 'knowledge' },
      { id: 'n2', x: 670, y: 0, community: 'C0', ring: 'knowledge' },
      { id: 'n3', x: 670, y: 0.2, community: 'C0', ring: 'knowledge' },
    ];
    const world = createPhysicsWorld();
    syncPhysicsWorld(world, nodes, [], 'orbit');

    let pos = new Map<string, { x: number; y: number }>();
    for (let i = 0; i < 60; i++) {
      pos = stepPhysicsWorld(world, 1 / 60);
    }

    for (const p of pos.values()) {
      expect(Number.isFinite(p.x)).toBe(true);
      expect(Number.isFinite(p.y)).toBe(true);
    }
    const d12 = Math.hypot(pos.get('n1')!.x - pos.get('n2')!.x, pos.get('n1')!.y - pos.get('n2')!.y);
    const d13 = Math.hypot(pos.get('n1')!.x - pos.get('n3')!.x, pos.get('n1')!.y - pos.get('n3')!.y);
    expect(d12).toBeGreaterThan(1);
    expect(d13).toBeGreaterThan(1);
  });

  it('skips intra-community repulsion when bucket exceeds 80 nodes to bound O(n^2) work', () => {
    const makeStacked = (count: number): PhysicsNodeSeed[] =>
      Array.from({ length: count }, (_, i) => ({
        id: `n-${i}`,
        x: 670,
        y: 0,
        community: 'C0',
        ring: 'knowledge',
      }));

    const wSmall = createPhysicsWorld();
    syncPhysicsWorld(wSmall, makeStacked(80), [], 'orbit');
    const pSmall = stepPhysicsWorld(wSmall, 1 / 60);

    const wLarge = createPhysicsWorld();
    syncPhysicsWorld(wLarge, makeStacked(81), [], 'orbit');
    const pLarge = stepPhysicsWorld(wLarge, 1 / 60);

    const maxDisp = (pts: Map<string, { x: number; y: number }>) =>
      Math.max(...Array.from(pts.values(), (p) => Math.hypot(p.x - 670, p.y)));

    expect(maxDisp(pSmall)).toBeGreaterThan(1);
    expect(maxDisp(pLarge)).toBeLessThan(0.5);
  });

  it('pulse inward gravitational pull brings pulsed node closer to (0,0) than unpulsed peer', () => {
    const nodes: PhysicsNodeSeed[] = [
      { id: 'pulsed', x: 670, y: 0, community: 'C0', ring: 'knowledge' },
      { id: 'control', x: 670, y: 0, community: 'C1', ring: 'knowledge' },
    ];
    const world = createPhysicsWorld();
    syncPhysicsWorld(world, nodes, [], 'orbit');

    const nowMs = 10_000;
    const lastPulseMs = new Map([['pulsed', nowMs - 100]]);
    let pos = new Map<string, { x: number; y: number }>();
    for (let i = 0; i < 60; i++) {
      pos = stepPhysicsWorld(world, 1 / 60, { lastPulseMs, nowMs });
    }

    const rPulsed = Math.hypot(pos.get('pulsed')!.x, pos.get('pulsed')!.y);
    const rControl = Math.hypot(pos.get('control')!.x, pos.get('control')!.y);
    expect(rPulsed).toBeLessThan(rControl);
  });

  it('clamps dt=10 tab-resume steps for finite positions and bounded displacement', () => {
    const nodes: PhysicsNodeSeed[] = [
      { id: 'a', x: 670, y: 0, community: 'C0', ring: 'knowledge' },
      { id: 'b', x: 680, y: 0, community: 'C0', ring: 'knowledge' },
    ];
    const world = createPhysicsWorld();
    syncPhysicsWorld(world, nodes, [], 'orbit');

    const pos = stepPhysicsWorld(world, 10, {
      pinnedIds: new Set(['a']),
      pinnedPositions: new Map([['a', { x: 1600, y: 0 }]]),
    });

    expect(world.elapsed).toBeCloseTo(0.033, 6);
    const pb = pos.get('b')!;
    expect(Number.isFinite(pb.x)).toBe(true);
    expect(Number.isFinite(pb.y)).toBe(true);
    expect(Math.hypot(pb.x - 680, pb.y)).toBeLessThan(60);
  });

  it('same-mode syncPhysicsWorld preserves elapsed and places newly added node at rotated home', () => {
    const initial: PhysicsNodeSeed[] = [
      { id: 'a', x: 670, y: 0, community: 'C0', ring: 'knowledge' },
    ];
    const world = createPhysicsWorld();
    syncPhysicsWorld(world, initial, [], 'orbit');

    for (let i = 0; i < 180; i++) {
      stepPhysicsWorld(world, 1 / 60);
    }
    const elapsedBefore = world.elapsed;
    const aBefore = { ...world.nodes.get('a')! };

    // Add a new node in the same community C0
    const next: PhysicsNodeSeed[] = [
      { id: 'a', x: 670, y: 0, community: 'C0', ring: 'knowledge' },
      { id: 'b', x: 670, y: 0, community: 'C0', ring: 'knowledge' },
    ];
    syncPhysicsWorld(world, next, [], 'orbit');

    expect(world.elapsed).toBe(elapsedBefore);
    expect(world.nodes.get('a')!.x).toBe(aBefore.x);
    expect(world.nodes.get('a')!.y).toBe(aBefore.y);

    const expectedTheta = 0.036 * elapsedBefore;
    const bInit = world.nodes.get('b')!;
    expect(bInit.x).toBeCloseTo(670 * Math.cos(expectedTheta), 3);
    expect(bInit.y).toBeCloseTo(670 * Math.sin(expectedTheta), 3);
  });

  it('switching mode resets elapsed to 0 and snaps nodes to new seed coordinates', () => {
    const orbitNodes: PhysicsNodeSeed[] = [
      { id: 'a', x: 670, y: 0, community: 'C0', ring: 'knowledge' },
    ];
    const world = createPhysicsWorld();
    syncPhysicsWorld(world, orbitNodes, [], 'orbit');
    for (let i = 0; i < 60; i++) stepPhysicsWorld(world, 1 / 60);
    expect(world.elapsed).toBeGreaterThan(0);

    const nebulaNodes: PhysicsNodeSeed[] = [
      { id: 'a', x: 0, y: 0, community: 'C0', ring: 'knowledge' },
    ];
    syncPhysicsWorld(world, nebulaNodes, [], 'nebulae');
    expect(world.elapsed).toBe(0);
    expect(world.nodes.get('a')!.x).toBe(0);
    expect(world.nodes.get('a')!.y).toBe(0);
    expect(world.nodes.get('a')!.vx).toBe(0);
  });

  it('ignores executive, skill, and event ring nodes', () => {
    const nodes: PhysicsNodeSeed[] = [
      { id: 'k1', x: 670, y: 0, community: 'C0', ring: 'knowledge' },
      { id: 'k2', x: 690, y: 0, community: 'C0' },
      { id: 'exec', x: 0, y: 0, community: 'C0', ring: 'executive' },
      { id: 'sk', x: 460, y: 0, community: 'C0', ring: 'skill' },
      { id: 'ev', x: 960, y: 0, community: 'C0', ring: 'event' },
    ];
    const edges: PhysicsEdgeSeed[] = [
      { source: 'k1', target: 'exec' },
      { source: 'k1', target: 'k2' },
    ];
    const world = createPhysicsWorld();
    syncPhysicsWorld(world, nodes, edges, 'orbit');

    expect(Array.from(world.nodes.keys()).sort()).toEqual(['k1', 'k2']);
    expect(world.edges).toHaveLength(1);
    expect(world.edges[0].target).toBe('k2');
  });

  it('exports widened dust belt constants and memoizes nebula particles up to 64 entries', () => {
    expect(DUST_BELT_INNER_R).toBe(980);
    expect(DUST_BELT_OUTER_R).toBe(1220);

    const first = generateNebulaParticles('memo-test-0', 12);
    expect(generateNebulaParticles('memo-test-0', 12)).toBe(first);
    for (let i = 1; i <= 65; i++) {
      generateNebulaParticles(`memo-test-${i}`, 12);
    }
    // Oldest entry was evicted so a fresh array is returned
    const afterEvict = generateNebulaParticles('memo-test-0', 12);
    expect(afterEvict).not.toBe(first);
    expect(afterEvict).toEqual(first);
  });
});
