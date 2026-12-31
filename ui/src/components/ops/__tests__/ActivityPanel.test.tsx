// ui/src/components/ops/__tests__/ActivityPanel.test.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; verifies dead placeholder removal, WS+topology status pill, ConfirmDialog hygiene, and safe feedbackFormUrl.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup, within } from '@testing-library/react';
import ActivityPanel from '../ActivityPanel';

const mockSend = vi.fn();
const mockLogout = vi.fn();
let mockConnected = true;
let mockTopoError = false;
let mockFeedbackUrl = 'https://example.com/feedback';

vi.mock('../../../hooks/useConfig', () => ({
  useConfig: () => ({ data: { appVersion: '1.0.0', feedbackFormUrl: mockFeedbackUrl, auth: { enabled: true } } }),
}));
vi.mock('../../../hooks/useIam', () => ({
  useIamMe: () => ({ data: { display_name: 'Ada', is_platform_admin: true }, isError: false }),
}));
vi.mock('../../../hooks', () => ({
  useTopology: () => ({ isError: mockTopoError, isFetching: false }),
}));
vi.mock('../../../contexts/OpsStateContext', () => ({
  useOpsControl: () => ({ connected: mockConnected, send: mockSend, autoHotspot: false, toggleAutoHotspot: vi.fn() }),
}));
vi.mock('../../../contexts/AuthContext', () => ({
  useAuth: () => ({ user: { profile: { email: 'ada@example.com' } }, isAuthenticated: true, authConfig: { enabled: true }, logout: mockLogout }),
}));
vi.mock('../../../hooks/useResizablePanel', () => ({
  useResizablePanel: () => ({ size: 180, isResizing: false, startResize: vi.fn(), panelRef: { current: null } }),
}));
vi.mock('../../ActivityStream', () => ({ default: () => <div data-testid="activity-stream" /> }));
vi.mock('../FlowHealthWidget', () => ({ default: () => <div data-testid="flow-health" /> }));
vi.mock('../../WaitingBell', () => ({ default: () => <div data-testid="waiting-bell" /> }));

beforeEach(() => {
  vi.clearAllMocks();
  localStorage.clear();
  mockConnected = true;
  mockTopoError = false;
  mockFeedbackUrl = 'https://example.com/feedback';
});

afterEach(() => {
  cleanup();
  localStorage.clear();
});

describe('ActivityPanel PR3 slice 2', () => {
  it('removes placeholder box and reports Online / API Error / Reconnecting / Offline', () => {
    const { rerender } = render(<ActivityPanel />);
    expect(screen.queryByText(/System logs and quick actions/i)).toBeNull();
    expect(screen.getByText('Online')).toBeInTheDocument();

    mockTopoError = true;
    rerender(<ActivityPanel />);
    expect(screen.getByText('API Error')).toBeInTheDocument();

    mockConnected = false;
    mockTopoError = false;
    rerender(<ActivityPanel />);
    expect(screen.getByText('Reconnecting')).toBeInTheDocument();

    mockTopoError = true;
    rerender(<ActivityPanel />);
    expect(screen.getByText('Offline')).toBeInTheDocument();
  });

  it('uses ConfirmDialog for STOP and Logout and honors Cancel', () => {
    const confirmSpy = vi.spyOn(window, 'confirm');
    render(<ActivityPanel />);

    fireEvent.click(screen.getByRole('button', { name: /STOP/i }));
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(mockSend).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole('button', { name: /STOP/i }));
    expect(screen.getByRole('dialog', { name: 'Emergency Stop' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Stop All Tasks' }));
    expect(mockSend).toHaveBeenCalledWith({ type: 'emergency_stop' });

    fireEvent.click(screen.getByRole('button', { name: 'Logout' }));
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(mockLogout).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole('button', { name: 'Logout' }));
    const logoutDialog = screen.getByRole('dialog', { name: 'Confirm Logout' });
    fireEvent.click(within(logoutDialog).getByRole('button', { name: 'Logout' }));
    expect(mockLogout).toHaveBeenCalledTimes(1);
    expect(confirmSpy).not.toHaveBeenCalled();
  });

  it('disables STOP when disconnected and blocks confirm with inline error if disconnect occurs while open', () => {
    const { rerender } = render(<ActivityPanel />);
    fireEvent.click(screen.getByRole('button', { name: /STOP/i }));

    mockConnected = false;
    rerender(<ActivityPanel />);
    expect((screen.getByRole('button', { name: 'STOP' }) as HTMLButtonElement).disabled).toBe(true);
    const dlg = screen.getByRole('dialog', { name: 'Emergency Stop' });
    expect(within(dlg).getByRole('alert').textContent).toMatch(/disconnected/i);
    fireEvent.click(within(dlg).getByRole('button', { name: 'Stop All Tasks' }));
    expect(mockSend).not.toHaveBeenCalled();
  });

  it('guards feedbackFormUrl with parseHttpUrl', () => {
    mockFeedbackUrl = 'javascript:alert(1)';
    const { rerender } = render(<ActivityPanel />);
    expect(screen.queryByRole('link', { name: 'Feedback' })).toBeNull();

    mockFeedbackUrl = 'https://example.com/feedback';
    rerender(<ActivityPanel />);
    expect(screen.getByRole('link', { name: 'Feedback' }).getAttribute('href')).toBe('https://example.com/feedback');
  });
});
