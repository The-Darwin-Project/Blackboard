// BlackBoard/ui/src/lib/graph/orbitalPhysics.ts
/**
 * @ai-rules
 * - Pure TypeScript physics kernel: zero React, DOM, or Sigma imports.
 * - Deterministic only: zero Math.random(); phases derived via FNV-1a.
 * - Simulates knowledge-ring nodes only (ring === 'knowledge' or undefined).
 */
import { MAX_ORBIT_DISCS, compareCommunityIds } from './fermatLayout';
import type { Point2D } from './types';

export type PhysicsMode = 'orbit' | 'nebulae';

export type PhysicsNodeSeed = {
  id: string;
  x: number;
  y: number;
  community: string;
  ring?: string;
};

export type PhysicsEdgeSeed = {
  source: string;
  target: string;
  structural?: boolean;
};

export type StepPhysicsOptions = {
  pinnedIds?: ReadonlySet<string>;
  pinnedPositions?: ReadonlyMap<string, Point2D>;
  lastPulseMs?: ReadonlyMap<string, number>;
  nowMs?: number;
};

type PhysicsNodeState = {
  id: string;
  x: number;
  y: number;
  vx: number;
  vy: number;
  fx: number;
  fy: number;
  community: string;
  homeDx: number;
  homeDy: number;
  r0: number;
  a0: number;
  phi: number;
};

type CommunitySeed = {
  id: string;
  cx0: number;
  cy0: number;
  rc: number;
};

type StructuralEdge = {
  source: string;
  target: string;
  restLen: number;
};

export type PhysicsWorld = {
  mode: PhysicsMode | null;
  elapsed: number;
  nodes: Map<string, PhysicsNodeState>;
  communities: Map<string, CommunitySeed>;
  edges: StructuralEdge[];
};

const MAX_STRUCTURAL_EDGES = 800;
const MAX_REPULSION_BUCKET = 80;
const K_HOME = 0.055;
const K_CLUSTER = 0.035;
const MIN_SEP = 26;
const REPULSE_K = 0.09;
const K_SPRING = 0.028;
const PULSE_WINDOW_MS = 3500;
const PULSE_PULL_K = 0.045;
const DAMPING_BASE = 0.84;
const MAX_SPEED = 28;
const MIN_DT = 0.001;
const MAX_DT = 0.033;

function hashPhase(key: string): number {
  let h = 2166136261;
  for (let i = 0; i < key.length; i++) {
    h ^= key.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return ((h >>> 0) / 4294967296) * Math.PI * 2;
}

function isSimulatedNode(node: PhysicsNodeSeed): boolean {
  return node.ring === undefined || node.ring === 'knowledge';
}

function finiteOr(v: number, fallback = 0): number {
  return Number.isFinite(v) ? v : fallback;
}

function computeCommunityMotion(comm: CommunitySeed, mode: PhysicsMode, t: number): { rotCx: number; rotCy: number; thetaC: number } {
  if (mode === 'orbit') {
    const omegaC = 0.036 * Math.sqrt(670 / Math.max(comm.rc, 300));
    const thetaC = omegaC * t;
    const cosT = Math.cos(thetaC);
    const sinT = Math.sin(thetaC);
    return {
      rotCx: comm.cx0 * cosT - comm.cy0 * sinT,
      rotCy: comm.cx0 * sinT + comm.cy0 * cosT,
      thetaC,
    };
  }
  if (comm.rc < 80) {
    return {
      rotCx: comm.cx0 + 14 * Math.sin(0.45 * t),
      rotCy: comm.cy0 + 10 * Math.sin(0.9 * t),
      thetaC: 0,
    };
  }
  const omegaC = 0.016 * Math.sqrt(420 / Math.max(comm.rc, 420));
  const thetaC = omegaC * t;
  const cosT = Math.cos(thetaC);
  const sinT = Math.sin(thetaC);
  return {
    rotCx: comm.cx0 * cosT - comm.cy0 * sinT,
    rotCy: comm.cx0 * sinT + comm.cy0 * cosT,
    thetaC,
  };
}

function computeNodeHome(
  node: Pick<PhysicsNodeState, 'community' | 'homeDx' | 'homeDy' | 'r0' | 'a0'>,
  motion: { rotCx: number; rotCy: number; thetaC: number } | undefined,
  mode: PhysicsMode,
  t: number,
): Point2D {
  if (node.community === 'global' || !motion) {
    const omega = mode === 'orbit' ? 0.014 * Math.sqrt(980 / Math.max(node.r0, 980)) : 0.010;
    const angle = node.a0 + omega * t;
    return { x: node.r0 * Math.cos(angle), y: node.r0 * Math.sin(angle) };
  }
  const cosT = Math.cos(motion.thetaC);
  const sinT = Math.sin(motion.thetaC);
  return {
    x: motion.rotCx + node.homeDx * cosT - node.homeDy * sinT,
    y: motion.rotCy + node.homeDx * sinT + node.homeDy * cosT,
  };
}

export function isBeltCommunity(world: PhysicsWorld, community: string): boolean {
  return community === 'global' || !world.communities.has(community);
}

export function getWorldRestPositions(world: PhysicsWorld): Record<string, Point2D> {
  const out: Record<string, Point2D> = {};
  if (!world.mode) return out;

  const motions = new Map<string, { rotCx: number; rotCy: number; thetaC: number }>();
  for (const [cid, comm] of world.communities) {
    if (cid !== 'global') {
      motions.set(cid, computeCommunityMotion(comm, world.mode, world.elapsed));
    }
  }

  for (const n of world.nodes.values()) {
    const motion = isBeltCommunity(world, n.community) ? undefined : motions.get(n.community);
    out[n.id] = computeNodeHome(n, motion, world.mode, world.elapsed);
  }
  return out;
}

export function createPhysicsWorld(): PhysicsWorld {
  return {
    mode: null,
    elapsed: 0,
    nodes: new Map(),
    communities: new Map(),
    edges: [],
  };
}

export function syncPhysicsWorld(
  world: PhysicsWorld,
  nodes: PhysicsNodeSeed[],
  edges: PhysicsEdgeSeed[],
  mode: PhysicsMode,
): void {
  const modeChanged = world.mode !== mode;
  if (modeChanged) {
    world.mode = mode;
    world.elapsed = 0;
  }

  const simulated = nodes.filter(isSimulatedNode);
  const seedById = new Map<string, { x: number; y: number; community: string }>();
  const sums = new Map<string, { sx: number; sy: number; count: number }>();

  for (const n of simulated) {
    const sx = finiteOr(n.x);
    const sy = finiteOr(n.y);
    seedById.set(n.id, { x: sx, y: sy, community: n.community });
    const acc = sums.get(n.community);
    if (acc) {
      acc.sx += sx;
      acc.sy += sy;
      acc.count += 1;
    } else {
      sums.set(n.community, { sx, sy, count: 1 });
    }
  }

  const activeCommIds = new Set(
    [...sums.keys()].filter((id) => id !== 'global').sort(compareCommunityIds).slice(0, MAX_ORBIT_DISCS),
  );

  const nextCommunities = new Map<string, CommunitySeed>();
  for (const cid of activeCommIds) {
    const acc = sums.get(cid)!;
    const cx0 = acc.sx / acc.count;
    const cy0 = acc.sy / acc.count;
    nextCommunities.set(cid, { id: cid, cx0, cy0, rc: Math.hypot(cx0, cy0) });
  }

  const nextNodes = new Map<string, PhysicsNodeState>();
  const motionCache = new Map<string, { rotCx: number; rotCy: number; thetaC: number }>();
  const getMotion = (cid: string) => {
    if (!activeCommIds.has(cid)) return undefined;
    let m = motionCache.get(cid);
    if (!m) {
      const comm = nextCommunities.get(cid);
      if (comm) {
        m = computeCommunityMotion(comm, mode, world.elapsed);
        motionCache.set(cid, m);
      }
    }
    return m;
  };

  for (const n of simulated) {
    const seed = seedById.get(n.id)!;
    const comm = activeCommIds.has(seed.community) ? nextCommunities.get(seed.community) : undefined;
    const homeDx = comm ? seed.x - comm.cx0 : 0;
    const homeDy = comm ? seed.y - comm.cy0 : 0;
    const r0 = Math.hypot(seed.x, seed.y);
    const a0 = Math.atan2(seed.y, seed.x);
    const prev = !modeChanged ? world.nodes.get(n.id) : undefined;

    if (prev) {
      nextNodes.set(n.id, {
        ...prev,
        fx: 0,
        fy: 0,
        community: seed.community,
        homeDx,
        homeDy,
        r0,
        a0,
      });
    } else {
      const phi = hashPhase(n.id);
      const initPos = modeChanged
        ? { x: seed.x, y: seed.y }
        : computeNodeHome({ community: seed.community, homeDx, homeDy, r0, a0 }, getMotion(seed.community), mode, world.elapsed);
      nextNodes.set(n.id, {
        id: n.id,
        x: initPos.x,
        y: initPos.y,
        vx: 0,
        vy: 0,
        fx: 0,
        fy: 0,
        community: seed.community,
        homeDx,
        homeDy,
        r0,
        a0,
        phi,
      });
    }
  }

  const nextEdges: StructuralEdge[] = [];
  for (const e of edges) {
    if (nextEdges.length >= MAX_STRUCTURAL_EDGES) break;
    if (e.structural === false || e.source === e.target) continue;
    const a = seedById.get(e.source);
    const b = seedById.get(e.target);
    if (!a || !b) continue;
    nextEdges.push({
      source: e.source,
      target: e.target,
      restLen: Math.hypot(b.x - a.x, b.y - a.y),
    });
  }

  world.communities = nextCommunities;
  world.nodes = nextNodes;
  world.edges = nextEdges;
}

export function stepPhysicsWorld(
  world: PhysicsWorld,
  dtSeconds: number,
  opts?: StepPhysicsOptions,
): Map<string, Point2D> {
  const out = new Map<string, Point2D>();
  if (!world.mode || world.nodes.size === 0) return out;

  const dt = Math.min(MAX_DT, Math.max(MIN_DT, Number.isFinite(dtSeconds) ? dtSeconds : 0.016));
  const scale = dt * 60;
  world.elapsed += dt;
  const t = world.elapsed;

  const pinnedIds = opts?.pinnedIds;
  const pinnedPositions = opts?.pinnedPositions;
  const lastPulseMs = opts?.lastPulseMs;
  const nowMs = opts?.nowMs ?? Date.now();

  const motions = new Map<string, { rotCx: number; rotCy: number; thetaC: number }>();
  for (const [cid, comm] of world.communities) {
    if (cid !== 'global') {
      motions.set(cid, computeCommunityMotion(comm, world.mode, t));
    }
  }

  const commBuckets = new Map<string, PhysicsNodeState[]>();
  const liveCentroids = new Map<string, { sx: number; sy: number; count: number }>();

  for (const n of world.nodes.values()) {
    n.fx = 0;
    n.fy = 0;
    if (pinnedIds?.has(n.id)) {
      const pinned = pinnedPositions?.get(n.id);
      if (pinned && Number.isFinite(pinned.x) && Number.isFinite(pinned.y)) {
        n.x = pinned.x;
        n.y = pinned.y;
      }
      n.vx = 0;
      n.vy = 0;
    }
    if (!isBeltCommunity(world, n.community)) {
      let bucket = commBuckets.get(n.community);
      if (!bucket) {
        bucket = [];
        commBuckets.set(n.community, bucket);
      }
      bucket.push(n);
      const acc = liveCentroids.get(n.community);
      if (acc) {
        acc.sx += n.x;
        acc.sy += n.y;
        acc.count += 1;
      } else {
        liveCentroids.set(n.community, { sx: n.x, sy: n.y, count: 1 });
      }
    }
  }

  // 1. Tether + cluster-centroid gravity
  for (const n of world.nodes.values()) {
    if (pinnedIds?.has(n.id)) continue;
    const isBelt = isBeltCommunity(world, n.community);
    const motion = isBelt ? undefined : motions.get(n.community);
    const home = computeNodeHome(n, motion, world.mode, t);
    const targetX = home.x + 2.5 * Math.cos(1.3 * t + n.phi);
    const targetY = home.y + 2.5 * Math.sin(1.7 * t + n.phi);
    n.fx += K_HOME * (targetX - n.x);
    n.fy += K_HOME * (targetY - n.y);
    if (!isBelt && motion) {
      const acc = liveCentroids.get(n.community);
      if (acc) {
        const liveCx = acc.sx / acc.count;
        const liveCy = acc.sy / acc.count;
        n.fx += K_CLUSTER * ((liveCx - n.x) - (motion.rotCx - home.x));
        n.fy += K_CLUSTER * ((liveCy - n.y) - (motion.rotCy - home.y));
      }
    }
  }

  // 2. Intra-community soft-core repulsion (non-global only, capped to avoid O(n^2) spikes)
  const minSepSq = MIN_SEP * MIN_SEP;
  for (const bucket of commBuckets.values()) {
    if (bucket.length > MAX_REPULSION_BUCKET) continue;
    for (let i = 0; i < bucket.length; i++) {
      const a = bucket[i];
      const aPinned = Boolean(pinnedIds?.has(a.id));
      for (let j = i + 1; j < bucket.length; j++) {
        const b = bucket[j];
        const bPinned = Boolean(pinnedIds?.has(b.id));
        if (aPinned && bPinned) continue;
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const distSq = dx * dx + dy * dy;
        if (distSq >= minSepSq) continue;
        const dist = Math.sqrt(distSq);
        let nx: number;
        let ny: number;
        let force: number;
        if (dist >= 0.5) {
          nx = dx / dist;
          ny = dy / dist;
          force = REPULSE_K * (MIN_SEP - dist);
        } else {
          const sepAngle = hashPhase(`${a.id}:${b.id}`);
          nx = Math.cos(sepAngle);
          ny = Math.sin(sepAngle);
          force = REPULSE_K * MIN_SEP;
        }
        const px = nx * force;
        const py = ny * force;
        if (!aPinned) {
          a.fx -= px;
          a.fy -= py;
        }
        if (!bPinned) {
          b.fx += px;
          b.fy += py;
        }
      }
    }
  }

  // 3. Hookean structural edge springs
  for (const edge of world.edges) {
    const a = world.nodes.get(edge.source);
    const b = world.nodes.get(edge.target);
    if (!a || !b) continue;
    const dx = b.x - a.x;
    const dy = b.y - a.y;
    const dist = Math.hypot(dx, dy);
    const k = (K_SPRING * (dist - edge.restLen)) / Math.max(dist, 1);
    const sfX = k * dx;
    const sfY = k * dy;
    if (!pinnedIds?.has(a.id)) {
      a.fx += sfX;
      a.fy += sfY;
    }
    if (!pinnedIds?.has(b.id)) {
      b.fx -= sfX;
      b.fy -= sfY;
    }
  }

  // 4. Live pulse inward gravitational pull
  if (lastPulseMs && lastPulseMs.size > 0) {
    for (const n of world.nodes.values()) {
      if (pinnedIds?.has(n.id)) continue;
      const pulseTs = lastPulseMs.get(n.id);
      if (pulseTs === undefined) continue;
      const ageMs = nowMs - pulseTs;
      if (ageMs < 0 || ageMs >= PULSE_WINDOW_MS) continue;
      const r = Math.hypot(n.x, n.y);
      if (r < 0.5) continue;
      const pull = PULSE_PULL_K * (1 - ageMs / PULSE_WINDOW_MS) * Math.min(r, 40);
      n.fx -= (n.x / r) * pull;
      n.fy -= (n.y / r) * pull;
    }
  }

  // Symplectic Euler integration
  const damping = Math.pow(DAMPING_BASE, scale);
  for (const n of world.nodes.values()) {
    if (pinnedIds?.has(n.id)) {
      out.set(n.id, { x: n.x, y: n.y });
      continue;
    }
    let vx = (n.vx + n.fx * scale) * damping;
    let vy = (n.vy + n.fy * scale) * damping;
    const speed = Math.hypot(vx, vy);
    if (speed > MAX_SPEED) {
      const clamp = MAX_SPEED / speed;
      vx *= clamp;
      vy *= clamp;
    }
    const nx = n.x + vx * scale;
    const ny = n.y + vy * scale;
    if (Number.isFinite(nx) && Number.isFinite(ny) && Number.isFinite(vx) && Number.isFinite(vy)) {
      n.vx = vx;
      n.vy = vy;
      n.x = nx;
      n.y = ny;
    } else {
      n.vx = 0;
      n.vy = 0;
    }
    out.set(n.id, { x: n.x, y: n.y });
  }

  return out;
}
