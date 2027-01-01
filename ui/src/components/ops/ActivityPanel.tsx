// BlackBoard/ui/src/components/ops/ActivityPanel.tsx
// @ai-rules:
// 1. [Pattern]: Split bottom bar -- left: Activity feed (50%), right: status indicators + operation controls.
// 2. [Pattern]: Collapsed state shows compact status strip (bell count, WS status, version, user).
// 3. [Pattern]: Expanded state shows ActivityStream on left, controls on right.
// 4. [Pattern]: Receives bell, status, user props from Layout via OpsStateContext.
import { useState, useEffect } from 'react';
import { ChevronDown, ChevronUp, Wifi, WifiOff, Activity, CheckCircle2, AlertCircle, User, LogOut, Square } from 'lucide-react';
import { useResizablePanel } from '../../hooks/useResizablePanel';
import ActivityStream from '../ActivityStream';
import FlowHealthWidget from './FlowHealthWidget';
import WaitingBell from '../WaitingBell';
import { useConfig } from '../../hooks/useConfig';
import { useIamMe } from '../../hooks/useIam';
import { useTopology } from '../../hooks';
import { useOpsControl } from '../../contexts/OpsStateContext';
import { useAuth } from '../../contexts/AuthContext';
import { parseHttpUrl } from '../../utils/safeOpen';
import { ConfirmDialog } from '../ui';

const MIN_HEIGHT = 32;
const DEFAULT_HEIGHT = 180;
const MAX_HEIGHT = 350;

export default function ActivityPanel() {
  const { data: config } = useConfig();
  const { isError, isFetching } = useTopology();
  const { connected, send, autoHotspot, toggleAutoHotspot } = useOpsControl();
  const { user, isAuthenticated, authConfig, logout } = useAuth();
  const authActive = Boolean(config?.auth?.enabled || config?.trustedProxyEnabled || authConfig?.enabled);
  const { data: iamMe, isError: iamMeError } = useIamMe(authActive);
  const showStop = !authActive || Boolean(iamMe?.is_platform_admin || iamMe?.break_glass_eligible || iamMe?.iam_degraded || iamMeError);
  const userName = user?.profile?.preferred_username || user?.profile?.name || user?.profile?.email || '';
  const displayLabel = iamMe?.display_name || userName || iamMe?.email || '';
  const showUserPill = (isAuthenticated || Boolean(config?.trustedProxyEnabled && iamMe?.email)) && Boolean(displayLabel);

  const [confirmAction, setConfirmAction] = useState<'stop' | 'logout' | null>(null);
  const [expanded, setExpanded] = useState(() => {
    try {
      return localStorage.getItem('darwin:activityExpanded') !== 'false';
    } catch {
      return true;
    }
  });

  useEffect(() => {
    const handler = () => setExpanded(e => !e);
    window.addEventListener('darwin:toggleActivity', handler);
    return () => window.removeEventListener('darwin:toggleActivity', handler);
  }, []);
  const { size: height, isResizing, startResize, panelRef } = useResizablePanel({
    direction: 'vertical', min: 80, max: MAX_HEIGHT, defaultSize: DEFAULT_HEIGHT,
    storageKey: 'darwin:activityHeight', enabled: expanded,
  });

  const isOnline = connected && !isError;
  const isApiError = connected && isError;
  const isReconnecting = !connected && !isError;
  const statusLabel = isOnline ? 'Online' : isApiError ? 'API Error' : isReconnecting ? 'Reconnecting' : 'Offline';
  const statusColor = isOnline ? 'text-status-healthy' : isReconnecting ? 'text-status-pending' : 'text-status-critical';
  const statusPillBorder = isOnline
    ? 'border-status-healthy/30 bg-status-healthy/10'
    : isReconnecting
      ? 'border-status-pending/30 bg-status-pending/10'
      : 'border-status-critical/30 bg-status-critical/10';
  const StatusIcon = isOnline ? (isFetching ? Activity : CheckCircle2) : isReconnecting ? Activity : AlertCircle;
  const ConnectionIcon = connected ? Wifi : WifiOff;
  const safeFeedbackUrl = parseHttpUrl(config?.feedbackFormUrl)?.href ?? null;

  useEffect(() => {
    try {
      localStorage.setItem('darwin:activityExpanded', String(expanded));
    } catch {
      // Storage unavailable (private browsing / quota).
    }
  }, [expanded]);


  const ToggleIcon = expanded ? ChevronDown : ChevronUp;

  return (
    <div ref={panelRef} className="flex-shrink-0 bg-bg-secondary border-t border-border flex flex-col"
      style={{ height: expanded ? height : MIN_HEIGHT, transition: isResizing ? 'none' : 'height 0.15s ease' }}>

      {/* Resize handle (only when expanded) */}
      {expanded && (
        <div className={`h-1 flex-shrink-0 cursor-row-resize group ${isResizing ? 'bg-accent/20' : ''}`}
          onMouseDown={startResize}>
          <div className={`h-px w-full transition-colors ${isResizing ? 'bg-accent' : 'bg-transparent group-hover:bg-accent/40'}`} />
        </div>
      )}

      {/* Status bar (always visible -- collapsed shows this only) */}
      <div className="flex items-center px-3 flex-shrink-0 gap-3" style={{ height: MIN_HEIGHT }}>
        {/* Left: Activity toggle */}
        <button onClick={() => setExpanded(!expanded)}
          aria-expanded={expanded}
          className="flex items-center gap-1.5 text-xs font-semibold text-text-secondary hover:text-text-primary transition-colors cursor-pointer bg-transparent border-none p-0">
          <ToggleIcon size={14} />
          <span>Activity</span>
        </button>

        <div className="w-px h-4 bg-border" />

        {/* Center: Bell + Auto-Hotspot + Emergency */}
        <WaitingBell onEventClick={(eventId) => {
          window.dispatchEvent(new CustomEvent('darwin:selectEvent', { detail: eventId }));
        }} />

        <button type="button" onClick={toggleAutoHotspot}
          aria-pressed={autoHotspot}
          title={autoHotspot ? 'Auto-focus active agent (ON)' : 'Auto-focus active agent (OFF)'}
          className={`flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium transition-colors border ${
            autoHotspot
              ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-400'
              : 'border-border bg-bg-tertiary text-text-muted hover:text-text-secondary'
          }`}>
          <span className={`w-1.5 h-1.5 rounded-full ${autoHotspot ? 'bg-emerald-400' : 'bg-slate-600'}`} />
          Auto
        </button>

        {showStop && (
          <button type="button"
            onClick={() => setConfirmAction('stop')}
            disabled={!connected}
            title={!connected ? 'Not connected' : 'Cancel all active tasks'}
            className={`flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-semibold transition-colors ${
              connected
                ? 'bg-red-600 text-white hover:bg-red-700 cursor-pointer'
                : 'bg-red-600/50 text-white/70 opacity-50 cursor-not-allowed'
            }`}>
            <Square className="w-3 h-3 fill-current" />
            STOP
          </button>
        )}

        {/* Spacer */}
        <div className="flex-1" />

        {/* Right: WS status + User + Version */}
        <div className={`flex items-center gap-1 px-2 py-0.5 rounded-full border text-[11px] ${statusPillBorder}`}>
          <ConnectionIcon className={`w-3.5 h-3.5 ${statusColor}`} />
          <StatusIcon className={`w-3.5 h-3.5 ${statusColor} ${(isFetching || isReconnecting) ? 'animate-pulse' : ''}`} />
          <span className={`font-medium ${statusColor}`}>{statusLabel}</span>
        </div>

        {showUserPill && (
          <div className="flex items-center gap-1.5 px-2 py-0.5 rounded-full border border-indigo-500/30 bg-indigo-500/10">
            <User className="w-3 h-3 text-indigo-400" />
            <span className="text-[11px] font-medium text-indigo-300">{displayLabel}</span>
            {isAuthenticated && (
              <button type="button"
                onClick={() => setConfirmAction('logout')}
                aria-label="Logout"
                title="Logout"
                className="p-0.5 rounded hover:bg-indigo-500/20 transition-colors cursor-pointer">
                <LogOut className="w-3 h-3 text-indigo-400" />
              </button>
            )}
          </div>
        )}

        <span className="text-[10px] text-text-muted">
          {config?.appVersion && <>v{config.appVersion}</>}
          {safeFeedbackUrl && (
            <> · <a href={safeFeedbackUrl} target="_blank" rel="noopener noreferrer"
              className="underline hover:text-text-secondary">Feedback</a></>
          )}
        </span>
      </div>

      {/* Expanded content */}
      {expanded && (
        <div className="flex-1 overflow-hidden min-h-0 flex">
          {/* Left: Activity stream */}
          <div className="flex-1 overflow-auto border-r border-border">
            <ActivityStream />
          </div>
          {/* Right: Flow health */}
          <div className="flex-1 overflow-auto flex flex-col">
            <FlowHealthWidget />
          </div>
        </div>
      )}

      <ConfirmDialog
        open={confirmAction !== null}
        title={confirmAction === 'stop' ? 'Emergency Stop' : 'Confirm Logout'}
        description={
          confirmAction === 'stop'
            ? 'Emergency stop will cancel all active tasks. Continue?'
            : 'Sign out of your current session?'
        }
        confirmLabel={confirmAction === 'stop' ? 'Stop All Tasks' : 'Logout'}
        tone={confirmAction === 'stop' ? 'danger' : 'warning'}
        error={confirmAction === 'stop' && !connected ? 'Disconnected — reconnect before stopping all tasks.' : null}
        onConfirm={() => {
          const action = confirmAction;
          if (action === 'stop' && !connected) return;
          setConfirmAction(null);
          if (action === 'stop') send({ type: 'emergency_stop' });
          else if (action === 'logout') logout();
        }}
        onCancel={() => setConfirmAction(null)}
      />
    </div>
  );
}
