// BlackBoard/ui/src/lib/graph/edgeCurves.ts
/**
 * @ai-rules
 * - Deterministic edge curve assignment
 */
import type { GraphKernelEdge, CurvedEdgeAssignment, CurvedEdgeDirection } from './types';

export const MAX_EDGE_CURVATURE = 0.75;
export const DEFAULT_BASE_CURVATURE = 0.25;

export function assignParallelEdgeCurves(edges: GraphKernelEdge[], baseCurvature = DEFAULT_BASE_CURVATURE): CurvedEdgeAssignment[] {
  const safeBase = Math.max(0, Math.min(MAX_EDGE_CURVATURE, baseCurvature));
  const groups = new Map<string, GraphKernelEdge[]>();
  
  for (const e of edges) {
    const pair = e.source < e.target ? `${e.source}::${e.target}` : `${e.target}::${e.source}`;
    if (!groups.has(pair)) groups.set(pair, []);
    groups.get(pair)!.push(e);
  }
  
  const results: CurvedEdgeAssignment[] = [];
  
  for (const [, group] of groups.entries()) {
    if (group.length === 1) {
      const e = group[0];
      if (e.source === e.target) {
        results.push({
          edgeId: e.id,
          source: e.source,
          target: e.target,
          type: 'line',
          direction: 'straight',
          curvature: 0
        });
      } else {
        results.push({
          edgeId: e.id,
          source: e.source,
          target: e.target,
          type: 'line',
          direction: 'straight',
          curvature: 0
        });
      }
    } else {
      for (let i = 0; i < group.length; i++) {
        const e = group[i];
        
        if (e.source === e.target) {
          results.push({
            edgeId: e.id,
            source: e.source,
            target: e.target,
            type: 'line',
            direction: 'straight',
            curvature: 0
          });
          continue;
        }

        let c = safeBase + Math.floor(i / 2) * 0.15;
        if (c > MAX_EDGE_CURVATURE) c = MAX_EDGE_CURVATURE;
        
        const isForward = e.source < e.target;
        
        let curveDir: CurvedEdgeDirection;
        if (i % 2 === 0) {
          curveDir = isForward ? 'curvedCW' : 'curvedCCW';
        } else {
          curveDir = isForward ? 'curvedCCW' : 'curvedCW';
        }
        
        results.push({
          edgeId: e.id,
          source: e.source,
          target: e.target,
          type: 'curved',
          direction: curveDir,
          curvature: curveDir === 'curvedCCW' ? -c : c
        });
      }
    }
  }
  
  return results;
}
