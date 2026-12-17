// BlackBoard/ui/src/lib/graph/types.ts
/**
 * @ai-rules
 * - pure functions, zero dependencies
 */

export type Point2D = { x: number; y: number };

export type GraphKernelNode = {
  id: string;
  degree: number;
  heat?: number;
  community: string;
  communityId?: string;
};

export type GraphKernelEdge = {
  id: string;
  source: string;
  target: string;
};

export type FermatLayoutMode = 'orbit' | 'nebulae';

export type FermatLayoutOptions = {
  mode: FermatLayoutMode;
  innerRadius?: number;
  outerRadius?: number;
};

export type CommunityHull = {
  id: string;
  label: string;
  polygon: Point2D[];
  centroid: Point2D;
  color?: string;
};

export type DagDirection = 'LR' | 'UD';

export type DagLayoutOptions = {
  direction?: DagDirection;
  coldStart?: boolean;
  nodeSpacing?: number;
  rankSpacing?: number;
};

export type DagLayoutResult = {
  nodes: (GraphKernelNode & Point2D)[];
  ranks: Map<string, number>;
  sccs: string[][];
};

export type CurvedEdgeDirection = 'curvedCW' | 'curvedCCW' | 'straight';

export type CurvedEdgeAssignment = {
  edgeId: string;
  source: string;
  target: string;
  type: 'line' | 'curved';
  direction: CurvedEdgeDirection;
  curvature: number;
};
