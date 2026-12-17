// BlackBoard/ui/src/lib/graph/tarjanScc.ts
/**
 * @ai-rules
 * - Explicit stack, no recursion
 */

export function tarjanSCC(nodeIds: string[], adjacency: Map<string, string[]>): string[][] {
  let index = 0;
  const indices = new Map<string, number>();
  const lowlinks = new Map<string, number>();
  const onStack = new Set<string>();
  const stack: string[] = [];
  const sccs: string[][] = [];

  const callStack = [...nodeIds].map(id => ({ v: id, edgeIdx: 0, state: 'START' }));

  while (callStack.length > 0) {
    const frame = callStack[callStack.length - 1];
    const { v } = frame;

    if (frame.state === 'START') {
      if (indices.has(v)) {
        callStack.pop();
        continue;
      }
      indices.set(v, index);
      lowlinks.set(v, index);
      index++;
      stack.push(v);
      onStack.add(v);
      frame.state = 'EDGES';
    } else if (frame.state === 'EDGES') {
      const edges = adjacency.get(v) || [];
      if (frame.edgeIdx < edges.length) {
        const w = edges[frame.edgeIdx];
        frame.edgeIdx++;
        
        if (!indices.has(w)) {
          callStack.push({ v: w, edgeIdx: 0, state: 'START' });
          frame.state = 'AFTER_CALL';
        } else if (onStack.has(w)) {
          lowlinks.set(v, Math.min(lowlinks.get(v)!, indices.get(w)!));
        }
      } else {
        frame.state = 'FINISH';
      }
    } else if (frame.state === 'AFTER_CALL') {
      const edges = adjacency.get(v) || [];
      const w = edges[frame.edgeIdx - 1];
      lowlinks.set(v, Math.min(lowlinks.get(v)!, lowlinks.get(w)!));
      frame.state = 'EDGES';
    } else if (frame.state === 'FINISH') {
      callStack.pop();
      if (lowlinks.get(v) === indices.get(v)) {
        const scc: string[] = [];
        let w: string;
        do {
          w = stack.pop()!;
          onStack.delete(w);
          scc.push(w);
        } while (w !== v);
        sccs.push(scc);
      }
    }
  }

  return sccs;
}
