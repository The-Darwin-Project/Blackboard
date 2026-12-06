// BlackBoard/ui/src/hooks/index.ts
// @ai-rules:
// 1. [Constraint]: Exports hook modules.
/**
 * Re-export all hooks for convenience.
 */
export { useChat } from './useChat';
export { useConfig } from './useConfig';
export { useEvents } from './useEvents';
export { useGraph } from './useGraph';
export { useKargoStages, useKargoStagesInvalidation } from './useKargo';
export { useObservations } from './useObservations';
export { useActiveEvents, useClosedEvents, useEventDocument, useQueueInvalidation, useWaitingApprovalEvents } from './useQueue';
export { useResizablePanel } from './useResizablePanel';
export { useService, useTopology } from './useTopology';
export { useWebSocket } from './useWebSocket';
export {
  useIamMe, useInboxCount, useIamInbox, useIamTeams, useTeamMembers,
  useIamBindings, useIamUsers, useIamHealth, useIamAudit, useIamInvalidation,
} from './useIam';
export { useMyPendingRequests, useSubmitOnboarding, usePatchPreferences } from './useOnboarding';
