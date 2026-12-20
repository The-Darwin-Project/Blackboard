// BlackBoard/ui/src/lib/graph/coldStartDag.ts
import type { GraphKernelNode, GraphKernelEdge } from './types';

function bfsCollect(seeds: string[], adj: Map<string, string[]>, skipGlobal: boolean, nodeMap: Map<string, GraphKernelNode>): Set<string> {
  const comp = new Set<string>();
  const q = [...seeds];
  for (const s of seeds) comp.add(s);
  
  let i = 0;
  while (i < q.length) {
    const cur = q[i++];
    for (const nxt of (adj.get(cur) || [])) {
      if (skipGlobal && nodeMap.get(nxt)?.community === 'global') continue;
      if (!comp.has(nxt)) {
        comp.add(nxt);
        q.push(nxt);
      }
    }
  }
  return comp;
}

export function selectColdStartDagNodes(
  nodes: GraphKernelNode[], 
  edges: GraphKernelEdge[], 
  options?: { activeNodeId?: string | null; searchQuery?: string; communityId?: string | null }
): GraphKernelNode[] {
  const nodeMap = new Map<string, GraphKernelNode>();
  for (const n of nodes) nodeMap.set(n.id, n);

  let hasActive = false;
  let keepSet = new Set<string>();

  if (options?.activeNodeId && nodeMap.has(options.activeNodeId)) {
    keepSet.add(options.activeNodeId);
    hasActive = true;
  }
  if (options?.communityId) {
    nodes.forEach(n => {
      if (n.communityId === options.communityId || n.community === options.communityId) {
        keepSet.add(n.id);
        hasActive = true;
      }
    });
  }
  if (options?.searchQuery) {
    const q = options.searchQuery.toLowerCase();
    nodes.forEach(n => {
      if (n.id.toLowerCase().includes(q)) {
        keepSet.add(n.id);
        hasActive = true;
      }
    });
  }

  const adj = new Map<string, string[]>();
  for (const n of nodes) adj.set(n.id, []);
  for (const e of edges) {
    if (adj.has(e.source) && adj.has(e.target)) {
      adj.get(e.source)!.push(e.target);
      adj.get(e.target)!.push(e.source);
    }
  }

  if (hasActive) {
    keepSet = bfsCollect(Array.from(keepSet), adj, false, nodeMap);
  } else {
    const c0Nodes = nodes.filter(n => n.community === 'C0');
    if (c0Nodes.length > 0) {
      keepSet = bfsCollect(c0Nodes.map(n => n.id), adj, true, nodeMap);
    } else {
      let maxComp = new Set<string>();
      const visited = new Set<string>();
      for (const n of nodes) {
        if (n.community !== 'global' && !visited.has(n.id)) {
          const comp = bfsCollect([n.id], adj, true, nodeMap);
          for (const c of comp) visited.add(c);
          if (comp.size > maxComp.size) maxComp = comp;
        }
      }
      keepSet = maxComp;
    }
  }

  if (keepSet.size === 0) return [];
  return nodes.filter(n => keepSet.has(n.id));
}
