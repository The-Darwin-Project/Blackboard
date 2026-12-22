// BlackBoard/ui/src/lib/graph/communityHulls.ts
/**
 * @ai-rules
 * - Pure geometric functions
 */
import type { Point2D, CommunityHull } from './types';

export function convexHullAndrew(points: Point2D[]): Point2D[] {
  if (points.length < 3) return [];
  
  // Deduplicate points to avoid collinear issues at same coordinate
  const uniquePtsMap = new Map<string, Point2D>();
  for (let i = 0; i < points.length; i++) {
    const p = points[i];
    if (Number.isFinite(p.x) && Number.isFinite(p.y)) {
      uniquePtsMap.set(`${p.x},${p.y}`, p);
    }
  }
  const uniquePts = Array.from(uniquePtsMap.values());
  if (uniquePts.length < 3) return [];

  const sorted = [...uniquePts].sort((a, b) => a.x === b.x ? a.y - b.y : a.x - b.x);
  
  const cross = (o: Point2D, a: Point2D, b: Point2D) => {
    return (a.x - o.x) * (b.y - o.y) - (a.y - o.y) * (b.x - o.x);
  };
  
  const lower: Point2D[] = [];
  for (const p of sorted) {
    while (lower.length >= 2 && cross(lower[lower.length - 2], lower[lower.length - 1], p) <= 0) {
      lower.pop();
    }
    lower.push(p);
  }
  
  const upper: Point2D[] = [];
  for (let i = sorted.length - 1; i >= 0; i--) {
    const p = sorted[i];
    while (upper.length >= 2 && cross(upper[upper.length - 2], upper[upper.length - 1], p) <= 0) {
      upper.pop();
    }
    upper.push(p);
  }
  
  upper.pop();
  lower.pop();
  const hull = lower.concat(upper);
  
  // Check if points are collinear
  if (hull.length < 3) return [];
  
  let area = 0;
  for (let i = 0; i < hull.length; i++) {
    const j = (i + 1) % hull.length;
    area += hull[i].x * hull[j].y - hull[j].x * hull[i].y;
  }
  if (Math.abs(area) < 1e-9) return [];

  return hull;
}

export function expandPolygonFromCentroid(polygon: Point2D[], factor = 1.15): Point2D[] {
  if (polygon.length === 0) return [];
  let cx = 0;
  let cy = 0;
  for (const p of polygon) {
    cx += p.x;
    cy += p.y;
  }
  cx /= polygon.length;
  cy /= polygon.length;
  
  return polygon.map(p => ({
    x: cx + (p.x - cx) * factor,
    y: cy + (p.y - cy) * factor
  }));
}

export function computeCommunityHulls(
  groups: Array<{ id: string; label: string; points: Point2D[]; color?: string }>,
  expansionFactor = 1.15
): CommunityHull[] {
  const hulls: CommunityHull[] = [];
  
  for (const g of groups) {
    if (g.id === 'global') continue;
    const hullPts = convexHullAndrew(g.points);
    if (hullPts.length < 3) continue;
    
    let cx = 0; let cy = 0;
    for (const p of hullPts) {
      cx += p.x; cy += p.y;
    }
    cx /= hullPts.length;
    cy /= hullPts.length;
    
    const expanded = expandPolygonFromCentroid(hullPts, expansionFactor);
    hulls.push({
      id: g.id,
      label: g.label,
      polygon: expanded,
      centroid: { x: cx, y: cy },
      color: g.color
    });
  }
  
  return hulls;
}

export type NebulaParticle = { angle: number; radiusFrac: number; size: number; alpha: number };

export function hexToRgba(hex: string, alpha: number): string {
  const raw = hex.trim().replace(/^#/, '');
  let r = 59; let g = 130; let b = 246;
  if (/^[0-9a-fA-F]{3}$/.test(raw)) {
    r = parseInt(raw[0] + raw[0], 16);
    g = parseInt(raw[1] + raw[1], 16);
    b = parseInt(raw[2] + raw[2], 16);
  } else if (/^[0-9a-fA-F]{6,8}$/.test(raw)) {
    r = parseInt(raw.slice(0, 2), 16);
    g = parseInt(raw.slice(2, 4), 16);
    b = parseInt(raw.slice(4, 6), 16);
  }
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

const MAX_PARTICLE_CACHE_SIZE = 64;
const nebulaParticleCache = new Map<string, NebulaParticle[]>();

export function generateNebulaParticles(seedKey: string, count = 16): NebulaParticle[] {
  const cacheKey = `${seedKey}:${count}`;
  const cached = nebulaParticleCache.get(cacheKey);
  if (cached) return cached;

  let state = 2166136261;
  for (let i = 0; i < seedKey.length; i++) {
    state ^= seedKey.charCodeAt(i);
    state = Math.imul(state, 16777619);
  }
  const next = () => {
    state = (state + 0x6d2b79f5) | 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  const particles: NebulaParticle[] = [];
  for (let i = 0; i < count; i++) {
    particles.push({
      angle: next() * Math.PI * 2,
      radiusFrac: 0.12 + next() * 0.82,
      size: 0.8 + next() * 1.4,
      alpha: 0.18 + next() * 0.37,
    });
  }
  nebulaParticleCache.set(cacheKey, particles);
  if (nebulaParticleCache.size > MAX_PARTICLE_CACHE_SIZE) {
    const oldestKey = nebulaParticleCache.keys().next().value;
    if (oldestKey !== undefined) nebulaParticleCache.delete(oldestKey);
  }
  return particles;
}
