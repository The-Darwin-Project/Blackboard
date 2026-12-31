// BlackBoard/ui/src/components/workspace/WorkspaceCenterStage.tsx
// @ai-rules:
// 1. [Pattern]: Zero stacked sub-header bars; session identity, copy-ID, and close live in WorkspaceHeader.
// 2. [Pattern]: ConversationFeed/ErrorBoundary are keyed by selectedEventId so a session switch resets feed state.
// 3. [Pattern]: Renders embedded ConversationFeed (max-w-3xl) above floating ChatInput variant.
/**
 * Center stage for Agent Workspace.
 * Switches between cold-boot WorkspaceEmptyState and embedded ConversationFeed + floating ChatInput.
 */
import { useOpsControlSafe } from '../../contexts/OpsStateContext';
import { useQueueInvalidation } from '../../hooks/useQueue';
import ConversationFeed from '../ConversationFeed';
import ChatInput from '../ChatInput';
import ErrorBoundary from '../ErrorBoundary';
import WorkspaceEmptyState from './WorkspaceEmptyState';

interface WorkspaceCenterStageProps {
  selectedEventId: string | null;
  onSelectEvent?: (id: string) => void;
}

export default function WorkspaceCenterStage({
  selectedEventId,
  onSelectEvent,
}: WorkspaceCenterStageProps) {
  const opsControl = useOpsControlSafe();
  const { invalidateActive } = useQueueInvalidation();

  const hasEvent = Boolean(selectedEventId && selectedEventId.trim());

  if (!hasEvent || !selectedEventId) {
    return <WorkspaceEmptyState onSelectEvent={onSelectEvent} />;
  }

  return (
    <div className="flex-1 flex flex-col h-full overflow-hidden bg-bg-primary relative min-w-0">
      <div className="flex-1 min-h-0 flex flex-col overflow-hidden">
        <ErrorBoundary
          key={selectedEventId}
          fallback={
            <div className="p-6 text-center text-text-muted text-sm">
              Conversation feed encountered an error. Try switching sessions.
            </div>
          }
        >
          <ConversationFeed
            key={selectedEventId}
            eventId={selectedEventId}
            embedded
            onInvalidateActive={invalidateActive}
          />
        </ErrorBoundary>
      </div>

      <div className="flex-shrink-0">
        <ChatInput
          eventId={selectedEventId}
          variant="floating"
          hideReplyBadge
          onEventCreated={onSelectEvent}
          wsSend={opsControl?.connected ? (opsControl.send as (msg: object) => void) : undefined}
        />
      </div>
    </div>
  );
}
