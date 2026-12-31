// BlackBoard/ui/src/components/workspace/WorkspaceLayout.tsx
// @ai-rules:
// 1. [Pattern]: <= 100L; route param :eventId is the source of truth; handleSelectEvent/handleDeselectEvent own navigation.
// 2. [Constraint]: handleDeselectEvent uses { replace: true } so eviction/close never leaves a Back-button loop.
// 3. [Gotcha]: Never call onSelectEvent('') to deselect; it navigates to the malformed '/workspace/'.
import { useState, useEffect, useCallback } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { useOpsControl } from '../../contexts/OpsStateContext';
import { useWSConnection } from '../../contexts/WebSocketContext';
import CommandPalette from '../ui/CommandPalette';
import ConnectionDegradedBanner from '../ui/ConnectionDegradedBanner';
import WorkspaceHeader from './WorkspaceHeader';
import WorkspaceSessionsHub from './WorkspaceSessionsHub';
import WorkspaceCenterStage from './WorkspaceCenterStage';
import WorkspaceInspector from './WorkspaceInspector';
import { useWorkspaceShortcuts } from './useWorkspaceShortcuts';

export default function WorkspaceLayout() {
  const { eventId: routeEventId } = useParams<{ eventId?: string }>();
  const navigate = useNavigate();
  const { selectedEventId, selectEvent, deselectEvent } = useOpsControl();
  const { connectionDegraded, reconnect: wsReconnect } = useWSConnection();

  const [isSessionsOpen, setIsSessionsOpen] = useState(() => window.innerWidth >= 1024);
  const [isInspectorOpen, setIsInspectorOpen] = useState(() => window.innerWidth >= 1024);

  useEffect(() => {
    if (routeEventId && routeEventId !== selectedEventId) selectEvent(routeEventId);
    else if (!routeEventId && selectedEventId) deselectEvent();
  }, [routeEventId, selectedEventId, selectEvent, deselectEvent]);

  const handleSelectEvent = useCallback((id: string) => {
    selectEvent(id);
    navigate(`/workspace/${encodeURIComponent(id)}`);
  }, [selectEvent, navigate]);

  const handleDeselectEvent = useCallback(() => {
    deselectEvent();
    navigate('/workspace', { replace: true });
  }, [deselectEvent, navigate]);

  useEffect(() => {
    const handleResize = () => {
      if (window.innerWidth < 1024) {
        setIsSessionsOpen(false);
        setIsInspectorOpen(false);
      }
    };
    window.addEventListener('resize', handleResize);
    return () => window.removeEventListener('resize', handleResize);
  }, []);

  const toggleSessions = useCallback(() => setIsSessionsOpen((prev) => !prev), []);
  const toggleInspector = useCallback(() => setIsInspectorOpen((prev) => !prev), []);

  useWorkspaceShortcuts({
    selectedEventId,
    onToggleSessions: toggleSessions,
    onToggleInspector: toggleInspector,
    onDeselectEvent: handleDeselectEvent,
  });

  return (
    <div data-testid="workspace-layout" className="h-screen bg-bg-primary flex flex-col overflow-hidden">
      <WorkspaceHeader
        selectedEventId={selectedEventId}
        isSessionsOpen={isSessionsOpen}
        onToggleSessions={toggleSessions}
        isInspectorOpen={isInspectorOpen}
        onToggleInspector={toggleInspector}
        onDeselectEvent={handleDeselectEvent}
      />

      {connectionDegraded && <ConnectionDegradedBanner onRetry={wsReconnect} />}

      <div className="flex flex-1 overflow-hidden min-h-0">
        <WorkspaceSessionsHub
          isOpen={isSessionsOpen}
          selectedEventId={selectedEventId}
          onSelectEvent={handleSelectEvent}
          onNewTask={handleDeselectEvent}
        />
        <WorkspaceCenterStage selectedEventId={selectedEventId} onSelectEvent={handleSelectEvent} />
        <WorkspaceInspector isOpen={isInspectorOpen} onClose={() => setIsInspectorOpen(false)} selectedEventId={selectedEventId} />
      </div>
      <CommandPalette />
    </div>
  );
}
