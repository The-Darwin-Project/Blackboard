// BlackBoard/ui/src/App.tsx
// @ai-rules:
// 1. [Pattern]: Route structure: Layout wraps Ops routes; /workspace/:eventId? renders isolated Agent Workspace.
// 2. [Pattern]: OpsControlProvider & ActiveStreamsProvider lifted inside AuthGate to serve both Layout and Workspace.
// 3. [Pattern]: /callback route handles OIDC redirect outside the main layout.
// 4. [Constraint]: WebSocketProvider must wrap Layout and Workspace routes (OpsStateContext uses useWSMessage).
// 5. [Pattern]: AuthGate shows LoginPage when auth enabled + not authenticated. Otherwise renders routes.
/**
 * Darwin Brain Dashboard - Main App component.
 * Sets up TanStack Query, Auth, WebSocket providers and routing.
 */
import { QueryClient, QueryClientProvider, useQueryClient } from '@tanstack/react-query';
import { BrowserRouter, Link, Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom';
import { AuthProvider, useAuth } from './contexts/AuthContext';
import { WebSocketProvider } from './contexts/WebSocketContext';
import { WorkspaceScopeProvider } from './contexts/WorkspaceScopeContext';
import { OpsControlProvider } from './contexts/OpsStateContext';
import { ActiveStreamsProvider } from './contexts/ActiveStreamsContext';
import { setOnOnboardingRequired, setTokenGetter } from './api/client';
import { useIamMe } from './hooks/useIam';
import OnboardingWizard from './components/onboarding/OnboardingWizard';
import Layout from './components/Layout';
import Dashboard from './components/Dashboard';
import GuidePage from './components/GuidePage';
import ReportsPage from './components/ReportsPage';
import EventHistory from './components/EventHistory';
import LoginPage from './components/LoginPage';
import IncidentsPage from './components/IncidentsPage';
import InsightsPage from './components/InsightsPage';
import TimeKeeperPage from './components/timekeeper/TimeKeeperPage';
import TopologyView from './components/ops/TopologyView';
import MemoryPage from './components/memory/MemoryPage';
import ShiftsPage from './components/ShiftsPage';
import JarvisMemoryPage from './components/JarvisMemoryPage';
import CortexPage from './components/cortex/CortexPage';
import { lazy, Suspense, Component, useEffect, useLayoutEffect, useRef, type ReactNode } from 'react';
import FlowHistoryPage from './components/FlowHistoryPage';
import TokenUtilizationPage from './components/TokenUtilizationPage';
import AdminPage from './components/admin/AdminPage';
import ErrorBoundary from './components/ErrorBoundary';

const CortexDevPage = lazy(() => import('./components/cortex/CortexDevPage'));
const WorkspaceLayout = lazy(() => import('./components/workspace/WorkspaceLayout'));

function WorkspaceLoading() {
  return (
    <div className="h-screen bg-bg-primary flex items-center justify-center text-text-muted text-sm">
      Loading Workspace...
    </div>
  );
}

class WipErrorBoundary extends Component<{children: ReactNode}, {hasError: boolean}> {
  state = { hasError: false };
  static getDerivedStateFromError() { return { hasError: true }; }
  render() {
    if (this.state.hasError) {
      return <div className="p-4 text-text-muted">WIP tab encountered an error. Try refreshing.</div>;
    }
    return this.props.children;
  }
}

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

// Reset boundary on navigation without unmounting the layout when healthy
function WorkspaceRoute() {
  const { pathname } = useLocation();
  return (
    <ErrorBoundary
      resetKey={pathname}
      fallback={
        <div className="h-screen bg-bg-primary flex flex-col items-center justify-center gap-3 text-sm">
          <span className="text-rose-400">Agent Workspace encountered an error. Try refreshing or returning to the Ops Center.</span>
          <Link to="/" className="text-accent hover:underline">Back to Ops Center</Link>
        </div>
      }
    >
      <Suspense fallback={<WorkspaceLoading />}>
        <WorkspaceLayout />
      </Suspense>
    </ErrorBoundary>
  );
}

function AuthGate() {
  const { isAuthenticated, isLoading, authConfig, trustedProxyEnabled, getAccessToken, login } = useAuth();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const location = useLocation();
  const landingHandledRef = useRef(false);

  useLayoutEffect(() => {
    setTokenGetter(getAccessToken);
  }, [getAccessToken]);

  useEffect(() => {
    setOnOnboardingRequired(() => {
      void qc.invalidateQueries({ queryKey: ['iam', 'me'] });
    });
    return () => setOnOnboardingRequired(null);
  }, [qc]);

  const shouldFetchIam = !isLoading && Boolean((authConfig?.enabled && isAuthenticated) || trustedProxyEnabled);
  const { data: iamMe, isLoading: isIamLoading, isError: isIamError } = useIamMe(shouldFetchIam);

  const showOnboardingWizard = Boolean(
    iamMe?.iam_enabled &&
    iamMe?.enforce_onboarding &&
    !iamMe?.iam_degraded &&
    iamMe?.email &&
    (!iamMe?.onboarding_completed_at || !iamMe?.ai_governance_ack_at),
  );
  const showProxyAuthGate = Boolean(
    trustedProxyEnabled && !authConfig?.enabled && (isIamError || (iamMe && !iamMe.email && !iamMe.iam_degraded)),
  );
  const showDexMissingEmail = Boolean(
    authConfig?.enabled && isAuthenticated && iamMe && !iamMe.iam_degraded && !iamMe.email,
  );

  useEffect(() => {
    if (landingHandledRef.current || !shouldFetchIam || isIamLoading || !iamMe || iamMe.iam_degraded || showProxyAuthGate || showDexMissingEmail || showOnboardingWizard) {
      return;
    }
    landingHandledRef.current = true;
    const canRedirect =
      location.pathname === '/' &&
      Boolean(
        iamMe.iam_enabled &&
        !iamMe.iam_degraded &&
        (iamMe.resolution === 'l1' || iamMe.resolution === 'db') &&
        (iamMe.onboarding_completed_at || iamMe.enforce_onboarding) &&
        iamMe.default_view === 'workspace',
      );
    if (canRedirect) {
      navigate('/workspace', { replace: true });
    }
  }, [shouldFetchIam, isIamLoading, iamMe, showProxyAuthGate, showDexMissingEmail, showOnboardingWizard, location.pathname, navigate]);

  if (isLoading || (shouldFetchIam && isIamLoading)) {
    return (
      <div style={{
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        height: '100vh', background: '#030712', color: '#64748b',
      }}>
        Loading...
      </div>
    );
  }

  if (authConfig?.enabled && !isAuthenticated) {
    return <LoginPage />;
  }

  if (showProxyAuthGate) {
    return (
      <div className="h-screen bg-bg-primary flex flex-col items-center justify-center gap-3 text-sm text-text-secondary p-6">
        <p>{isIamError ? 'Unable to verify session via proxy (service error). Please retry.' : 'Authentication required via proxy. Please verify your session and retry.'}</p>
        <button
          type="button"
          onClick={() => void qc.invalidateQueries({ queryKey: ['iam', 'me'] })}
          className="rounded border border-border bg-bg-secondary px-3 py-1.5 text-xs text-text-primary hover:border-accent"
        >
          Retry
        </button>
      </div>
    );
  }

  if (showDexMissingEmail) {
    return (
      <div className="h-screen bg-bg-primary flex flex-col items-center justify-center gap-3 text-sm text-text-secondary p-6">
        <p>Your OIDC session is missing an email claim. Please retry or sign in again.</p>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => void qc.invalidateQueries({ queryKey: ['iam', 'me'] })}
            className="rounded border border-border bg-bg-secondary px-3 py-1.5 text-xs text-text-primary hover:border-accent"
          >
            Retry
          </button>
          <button
            type="button"
            onClick={() => login()}
            className="rounded border border-border bg-bg-secondary px-3 py-1.5 text-xs text-text-primary hover:border-accent"
          >
            Sign in again
          </button>
        </div>
      </div>
    );
  }

  if (showOnboardingWizard && iamMe) {
    return <OnboardingWizard iamMe={iamMe} />;
  }

  return (
    <WebSocketProvider>
      <WorkspaceScopeProvider>
        <OpsControlProvider>
          <ActiveStreamsProvider>
            <Routes>
              <Route path="/workspace/:eventId?" element={<WorkspaceRoute />} />
              <Route path="/" element={<Layout />}>
                <Route index element={<Dashboard />} />
                <Route path="topology" element={<TopologyView />} />
                <Route path="reports" element={
                  import.meta.env.VITE_EVENT_HISTORY_ENABLED === 'true'
                    ? <EventHistory />
                    : <ReportsPage />
                } />
                <Route path="incidents" element={<IncidentsPage />} />
                <Route path="insights" element={<InsightsPage />} />
                <Route path="wip" element={
                  <WipErrorBoundary>
                    <FlowHistoryPage />
                  </WipErrorBoundary>
                } />
                <Route path="flow/tokens" element={
                  <WipErrorBoundary>
                    <TokenUtilizationPage />
                  </WipErrorBoundary>
                } />
                <Route path="guide" element={<GuidePage />} />
                <Route path="timekeeper" element={<TimeKeeperPage />} />
                <Route path="shifts" element={<ShiftsPage />} />
                <Route path="memory" element={<MemoryPage />} />
                <Route path="jarvis-memory" element={<JarvisMemoryPage />} />
                <Route path="cortex" element={<CortexPage />} />
                <Route path="admin" element={<AdminPage />} />
                <Route path="*" element={<Navigate to="/" replace />} />
              </Route>
            </Routes>
          </ActiveStreamsProvider>
        </OpsControlProvider>
      </WorkspaceScopeProvider>
    </WebSocketProvider>
  );
}

function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AuthProvider>
          <Routes>
            <Route path="/callback" element={<AuthCallbackHandler />} />
            <Route path="/cortex-dev" element={<Suspense fallback={<div>Loading...</div>}><CortexDevPage /></Suspense>} />
            <Route path="*" element={<AuthGate />} />
          </Routes>
        </AuthProvider>
      </BrowserRouter>
    </QueryClientProvider>
  );
}

function AuthCallbackHandler() {
  const { isLoading, postLoginRedirect } = useAuth();

  if (isLoading) {
    return (
      <div style={{
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        height: '100vh', background: '#030712', color: '#64748b',
      }}>
        Completing login...
      </div>
    );
  }

  return <Navigate to={postLoginRedirect} replace />;
}

export default App;
