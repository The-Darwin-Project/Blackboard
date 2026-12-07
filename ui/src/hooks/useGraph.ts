// BlackBoard/ui/src/hooks/useGraph.ts
// @ai-rules:
// 1. [Constraint]: Scope queryKey via scopedKey(..., queryScopeKey) so IAM workspace scopes never collide in TanStack Query cache.
/**
 * TanStack Query hook for graph data (Cytoscape.js visualization).
 */
import { useQuery } from '@tanstack/react-query';
import { getGraphData } from '../api/client';
import type { GraphResponse } from '../api/types';
import { useWorkspaceScope } from '../contexts/WorkspaceScopeContext';
import { scopedKey } from '../utils/workspaceScope';

// Polling interval: 15 seconds (reduced from 5s to save memory)
const GRAPH_POLL_INTERVAL = 15000;

/**
 * Hook for fetching graph data for Cytoscape visualization.
 * 
 * Returns nodes, edges, and ghost nodes (pending plans).
 */
export function useGraph() {
  const { queryScopeKey } = useWorkspaceScope();
  return useQuery<GraphResponse>({
    queryKey: scopedKey(['topology', 'graph'], queryScopeKey),
    queryFn: getGraphData,
    refetchInterval: GRAPH_POLL_INTERVAL,
    staleTime: GRAPH_POLL_INTERVAL,
  });
}
