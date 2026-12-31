// BlackBoard/ui/src/components/Layout.tsx
// @ai-rules:
// 1. [Pattern]: Operations Center shell -- 5-pillar header + account/utility controls, persistent sidebar, Outlet, bottom bar, Cmd/Ctrl+K palette.
// 2. [Pattern]: Conditional EventChatPanel between sidebar and Outlet when selectedEventId is set.
// 3. [Pattern]: Auto-collapse sidebar coordination via darwin:collapseSidebar/expandSidebar custom events.
// 4. [Pattern]: Escape deselect yields when any active LIFO overlay handles the event (hasActiveOverlayFor(e)). Navigation uses 5-pillar Header + Cmd/Ctrl+K CommandPalette (Alt+[, Alt+], Alt+` remain active).
// 5. [Pattern]: min-width: 400px guard on main content prevents crush when sidebar + chat panel open.
// 6. [Gotcha]: darwin:selectEvent custom event listener bridges WaitingBell -> OpsStateContext.selectEvent.
// 7. [Pattern]: EventChatPanel wrapped in ErrorBoundary -- it renders evidence-driven cards (e.g. CiContextCard) whose shape isn't runtime-validated, so a render throw must not take down the whole shell.
// 8. [Gotcha]: ErrorBoundary is keyed on selectedEventId. React error boundaries never clear `hasError` on their own -- without the key, one bad event's crash would permanently brick the panel for every event selected afterward.
/**
 * Darwin Operations Center layout.
 * Header: 5-pillar Ops navigation, Guide, ScopeSwitcher, account controls, and Workspace switcher.
 * Bottom bar: activity feed + bell + status + controls (XProtect-style status strip).
 */
import { useEffect, useMemo } from 'react';
import { Outlet, useLocation, useNavigate } from 'react-router-dom';
import { useOpsControl } from '../contexts/OpsStateContext';
import { useWSConnection } from '../contexts/WebSocketContext';
import { useConfig } from '../hooks/useConfig';
import EventSidebar from './ops/EventSidebar';
import EventChatPanel from './ops/EventChatPanel';
import ActivityPanel from './ops/ActivityPanel';
import Header from './Header';
import ErrorBoundary from './ErrorBoundary';
import CommandPalette from './ui/CommandPalette';
import ConnectionDegradedBanner from './ui/ConnectionDegradedBanner';
import { OPS_BASE_TABS } from '../constants/navigation';
import { hasActiveOverlayFor } from '../utils/overlayStack';

export default function Layout() {
  const location = useLocation();
  const navigate = useNavigate();
  const { selectEvent, selectedEventId, deselectEvent } = useOpsControl();
  const { data: config } = useConfig();
  const { connectionDegraded, reconnect: wsReconnect } = useWSConnection();

  const TABS = useMemo(() => {
    const tabs = [...OPS_BASE_TABS];
    if (config?.nightwatcher?.enabled) {
      const incIdx = tabs.findIndex(t => t.id === '/incidents');
      tabs.splice(incIdx + 1, 0, { id: '/shifts', label: 'Shifts' });
    }
    return tabs;
  }, [config]);

  const activeTab = location.pathname.startsWith('/admin')
    ? '/admin'
    : location.pathname.startsWith('/reports')
      ? '/reports'
      : location.pathname.startsWith('/guide')
        ? '/guide'
        : TABS.find(t => t.id === location.pathname)?.id || '/';

  useEffect(() => {
    const handler = (e: Event) => {
      const eventId = (e as CustomEvent).detail;
      if (eventId) selectEvent(eventId);
    };
    window.addEventListener('darwin:selectEvent', handler);
    return () => window.removeEventListener('darwin:selectEvent', handler);
  }, [selectEvent]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const active = document.activeElement;
      const inTextControl = active && (
        active.tagName === 'INPUT'
        || active.tagName === 'TEXTAREA'
        || (active as HTMLElement)?.isContentEditable
      );

      if (e.key === 'Escape' && !e.altKey && !inTextControl && selectedEventId) {
        if (hasActiveOverlayFor(e)) return;
        e.preventDefault();
        deselectEvent();
        return;
      }

      if (inTextControl) return;
      if (!e.altKey) return;

      if (e.key === '[') { e.preventDefault(); window.dispatchEvent(new CustomEvent('darwin:toggleSidebar')); }
      if (e.key === ']') { e.preventDefault(); if (selectedEventId) deselectEvent(); }
      if (e.key === '`') { e.preventDefault(); window.dispatchEvent(new CustomEvent('darwin:toggleActivity')); }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [selectedEventId, deselectEvent]);

  useEffect(() => {
    if (selectedEventId) {
      window.dispatchEvent(new CustomEvent('darwin:collapseSidebar'));
    } else {
      window.dispatchEvent(new CustomEvent('darwin:expandSidebar'));
    }
  }, [selectedEventId]);

  return (
    <div className="h-screen bg-bg-primary flex flex-col overflow-hidden">
      {/* 5-pillar Ops header + utility/account controls */}
      <Header tabs={TABS} activeTab={activeTab} onSelectTab={navigate} />

      {/* Degraded connection banner (non-blocking) */}
      {connectionDegraded && <ConnectionDegradedBanner onRetry={wsReconnect} />}

      {/* Body: Sidebar + Chat Panel + Main Content */}
      <div className="flex flex-1 overflow-hidden min-h-0">
        <EventSidebar />
        {selectedEventId && (
          <ErrorBoundary key={selectedEventId} fallback={
            <div className="p-4 text-text-muted text-sm" style={{ width: 500 }}>
              Event panel encountered an error. Try refreshing.
            </div>
          }>
            <EventChatPanel eventId={selectedEventId} onClose={deselectEvent} />
          </ErrorBoundary>
        )}
        <main className="flex-1 overflow-hidden min-w-0 relative" style={{ minWidth: 400 }}>
          <div className="absolute inset-0 overflow-hidden">
            <Outlet />
          </div>
        </main>
      </div>

      {/* Bottom bar: Activity feed + Status strip + Controls */}
      <ActivityPanel />
      <CommandPalette />
    </div>
  );
}
