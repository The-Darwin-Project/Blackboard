// BlackBoard/ui/src/contexts/WorkspaceScopeContext.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; safe provider-less default fallback keeps standalone Vitest suites working unchanged.
// 2. [Pattern]: Syncs X-Darwin-Scope/X-Darwin-Team headers via setScopeHeaderGetter and WS set_scope on connect/reconnect/switch.
import { createContext, useCallback, useContext, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { setScopeHeaderGetter } from '../api/client';
import type { WorkspaceScope } from '../api/types';
import { useIamMe } from '../hooks/useIam';
import {
  buildScopeSelection, formatScopeHeaders, getAvailableTeamSlugs, isGlobalReadOnly,
  parseStoredScope, resolveEffectiveScope, SCOPE_STORAGE_KEY, type ScopeSelection,
} from '../utils/workspaceScope';
import { useAuth } from './AuthContext';
import { useWSConnection, useWSReconnect } from './WebSocketContext';

export interface WorkspaceScopeContextValue {
  iamEnabled: boolean;
  isPlatformAdmin: boolean;
  scope: WorkspaceScope;
  teamSlug: string | null;
  scopeKey: string;
  queryScopeKey: string | undefined;
  isReadOnlyGlobal: boolean;
  availableTeams: string[];
  setScopeSelection: (scope: WorkspaceScope, teamSlug?: string | null) => void;
}

const DEFAULT_SCOPE_CONTEXT: WorkspaceScopeContextValue = {
  iamEnabled: false,
  isPlatformAdmin: false,
  scope: 'private',
  teamSlug: null,
  scopeKey: 'private',
  queryScopeKey: undefined,
  isReadOnlyGlobal: false,
  availableTeams: [],
  setScopeSelection: () => {},
};

const WorkspaceScopeContext = createContext<WorkspaceScopeContextValue>(DEFAULT_SCOPE_CONTEXT);

export function WorkspaceScopeProvider({ children }: { children: ReactNode }) {
  const auth = useAuth();
  const shouldFetchIam = !auth.isLoading && Boolean((auth.authConfig?.enabled && auth.isAuthenticated) || auth.trustedProxyEnabled || auth.iamEnabled);
  const { data: iamMe } = useIamMe(shouldFetchIam);
  const iamEnabled = Boolean(iamMe?.iam_enabled);
  const isPlatformAdmin = Boolean(iamMe?.is_platform_admin);

  const [storedSelection, setStoredSelection] = useState<ScopeSelection | null>(() => {
    try { return parseStoredScope(localStorage.getItem(SCOPE_STORAGE_KEY)); } catch { return null; }
  });

  const effective = useMemo(() => resolveEffectiveScope(storedSelection, iamMe), [storedSelection, iamMe]);
  const availableTeams = useMemo(() => getAvailableTeamSlugs(iamMe), [iamMe]);
  const readOnlyGlobal = iamEnabled && isGlobalReadOnly(iamMe, effective.scope);
  const queryScopeKey = iamEnabled ? effective.scopeKey : undefined;
  const { connected, send } = useWSConnection();

  useEffect(() => {
    if (!iamEnabled || !storedSelection || effective.scopeKey === storedSelection.scopeKey) return;
    try { localStorage.setItem(SCOPE_STORAGE_KEY, effective.scopeKey); } catch { /* quota */ }
  }, [iamEnabled, storedSelection, effective.scopeKey]);

  useLayoutEffect(() => {
    setScopeHeaderGetter(() => (iamEnabled ? formatScopeHeaders(effective) : {}));
    return () => setScopeHeaderGetter(null);
  }, [iamEnabled, effective]);

  const lastSentKeyRef = useRef<string | null>(null);
  const syncWsScope = useCallback((force = false) => {
    if (!connected || !iamEnabled) return;
    if (!force && lastSentKeyRef.current === effective.scopeKey) return;
    lastSentKeyRef.current = effective.scopeKey;
    send({ type: 'set_scope', scope: effective.scope, team_id: effective.teamSlug });
  }, [connected, iamEnabled, effective.scope, effective.teamSlug, effective.scopeKey, send]);

  useEffect(() => {
    if (!connected) { lastSentKeyRef.current = null; return; }
    syncWsScope(false);
  }, [connected, syncWsScope]);
  useWSReconnect(useCallback(() => syncWsScope(true), [syncWsScope]));

  const setScopeSelection = useCallback((scope: WorkspaceScope, teamSlug: string | null = null) => {
    const next = buildScopeSelection(scope, teamSlug);
    setStoredSelection(next);
    try { localStorage.setItem(SCOPE_STORAGE_KEY, next.scopeKey); } catch { /* quota */ }
  }, []);

  const value = useMemo<WorkspaceScopeContextValue>(() => ({
    iamEnabled, isPlatformAdmin, scope: effective.scope, teamSlug: effective.teamSlug,
    scopeKey: effective.scopeKey, queryScopeKey, isReadOnlyGlobal: readOnlyGlobal, availableTeams, setScopeSelection,
  }), [iamEnabled, isPlatformAdmin, effective, queryScopeKey, readOnlyGlobal, availableTeams, setScopeSelection]);

  return <WorkspaceScopeContext.Provider value={value}>{children}</WorkspaceScopeContext.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components
export function useWorkspaceScope(): WorkspaceScopeContextValue {
  return useContext(WorkspaceScopeContext);
}
