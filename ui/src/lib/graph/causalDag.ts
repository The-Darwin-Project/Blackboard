// BlackBoard/ui/src/lib/graph/causalDag.ts
/**
 * @ai-rules
 * - pure function DAG level assignment
 */
import type { GraphKernelNode, GraphKernelEdge, DagLayoutOptions, DagLayoutResult, Point2D } from './types';
import { tarjanSCC } from './tarjanScc';

export { selectColdStartDagNodes } from './coldStartDag';
import { selectColdStartDagNodes } from './coldStartDag';

export function buildCausalDagLevels(
  nodes: GraphKernelNode[], 
  edges: GraphKernelEdge[], 
  options?: DagLayoutOptions
): DagLayoutResult {
  let targetNodes = nodes;
  if (options?.coldStart) {
    targetNodes = selectColdStartDagNodes(nodes, edges);
  }

  const nodeMap = new Map<string, GraphKernelNode>();
  const adj = new Map<string, string[]>();
  for (const n of targetNodes) {
    nodeMap.set(n.id, n);
    adj.set(n.id, []);
  }
  for (const e of edges) {
    if (nodeMap.has(e.source) && nodeMap.has(e.target)) {
      adj.get(e.source)!.push(e.target);
    }
  }

  const sccs = tarjanSCC(targetNodes.map(n => n.id), adj);
  const sccOf = new Map<string, number>();
  const sccAdj = new Map<number, Set<number>>();
  const inDegree = new Map<number, number>();
  
  sccs.forEach((scc, i) => {
    scc.forEach(id => sccOf.set(id, i));
    sccAdj.set(i, new Set());
    inDegree.set(i, 0);
  });

  for (const e of edges) {
    if (nodeMap.has(e.source) && nodeMap.has(e.target)) {
      const u = sccOf.get(e.source)!;
      const v = sccOf.get(e.target)!;
      if (u !== v && !sccAdj.get(u)!.has(v)) {
        sccAdj.get(u)!.add(v);
        inDegree.set(v, inDegree.get(v)! + 1);
      }
    }
  }

  const kahnQ: number[] = [];
  const sccRank = new Map<number, number>();
  for (let i = 0; i < sccs.length; i++) {
    if (inDegree.get(i) === 0) {
      kahnQ.push(i);
      sccRank.set(i, 0);
    }
  }

  let idx = 0;
  while (idx < kahnQ.length) {
    const u = kahnQ[idx++];
    const r = sccRank.get(u)!;
    for (const v of sccAdj.get(u)!) {
      sccRank.set(v, Math.max(sccRank.get(v) || 0, r + 1));
      const inD = inDegree.get(v)! - 1;
      inDegree.set(v, inD);
      if (inD === 0) kahnQ.push(v);
    }
  }

  const ranks = new Map<string, number>();
  const nodesByRank = new Map<number, GraphKernelNode[]>();
  for (const n of targetNodes) {
    const r = sccRank.get(sccOf.get(n.id)!) || 0;
    ranks.set(n.id, r);
    if (!nodesByRank.has(r)) nodesByRank.set(r, []);
    nodesByRank.get(r)!.push(n);
  }

  const placedNodes: (GraphKernelNode & Point2D)[] = [];
  const isUD = options?.direction === 'UD';
  
  for (const [r, nList] of nodesByRank.entries()) {
    nList.sort((a, b) => {
      if (a.community !== b.community) return a.community.localeCompare(b.community);
      if (b.degree !== a.degree) return b.degree - a.degree;
      return a.id.localeCompare(b.id);
    });
    
    const spacing = options?.nodeSpacing ?? 150, rankSpacing = options?.rankSpacing ?? 200;
    for (let i = 0; i < nList.length; i++) {
      const offset = (i - (nList.length - 1) / 2) * spacing, rankPos = r * rankSpacing;
      placedNodes.push({ ...nList[i], x: isUD ? offset : rankPos, y: isUD ? rankPos : offset });
    }
  }

  return {
    nodes: placedNodes,
    ranks,
    sccs
  };
}
