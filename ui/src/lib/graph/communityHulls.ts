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
