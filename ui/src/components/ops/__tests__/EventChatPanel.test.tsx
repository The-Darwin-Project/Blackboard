// BlackBoard/ui/src/components/ops/__tests__/EventChatPanel.test.tsx
// @ai-rules:
// 1. [Pattern]: Guards the resize-handle gutter: panel root must carry pr-1.5 and the handle w-1.5 (token-exact classList, never substring toContain).
// 2. [Constraint]: ConversationFeed and heavy children are stubbed; only the loaded-panel root and its resize handle are under test.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, fireEvent, act } from '@testing-library/react';
import EventChatPanel from '../EventChatPanel';
import { useOpsControl } from '../../../contexts/OpsStateContext';
import { useEventDocument, useActiveEvents, useQueueInvalidation } from '../../../hooks/useQueue';
import { usePlanState } from '../../../hooks/usePlanState';

vi.mock('../../../contexts/OpsStateContext', () => ({ useOpsControl: vi.fn() }));
vi.mock('../../../hooks/useQueue', () => ({
  useEventDocument: vi.fn(),
  useActiveEvents: vi.fn(),
  useQueueInvalidation: vi.fn(),
}));
vi.mock('../../../hooks/usePlanState', () => ({ usePlanState: vi.fn() }));
vi.mock('../../ConversationFeed', () => ({ ConversationFeed: () => <div data-testid="feed" /> }));
vi.mock('../../PlanProgress', () => ({ PlanProgress: () => null }));
vi.mock('../../ChatInput', () => ({ default: () => null }));
vi.mock('../../DeferCountdownBar', () => ({ default: () => null }));
vi.mock('../../CiContextCard', () => ({ default: () => null }));

const EVENT_ID = 'evt-chat-1';

describe('EventChatPanel resize handle gutter', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    window.history.pushState({}, '', '/');
    vi.mocked(useOpsControl).mockReturnValue({ connected: true, send: vi.fn(), openContentTile: vi.fn() } as never);
    vi.mocked(useActiveEvents).mockReturnValue({ data: [{ id: EVENT_ID, status: 'active', source: 'chat', service: 'svc', created: new Date().toISOString() }] } as never);
    vi.mocked(useQueueInvalidation).mockReturnValue({ invalidateActive: vi.fn() } as never);
    vi.mocked(usePlanState).mockReturnValue({ hasPlan: false, steps: [] } as never);
    vi.mocked(useEventDocument).mockReturnValue({
      data: {
        id: EVENT_ID,
        status: 'active',
        source: 'chat',
        service: 'svc',
        event: { reason: 'test', evidence: 'x', timeDate: '2026-01-01T00:00:00Z' },
        conversation: [],
      },
      isLoading: false,
      isError: false,
    } as never);
  });

  afterEach(() => {
    localStorage.clear();
    window.history.pushState({}, '', '/');
  });

  it('reserves a pr-1.5 gutter on the panel root so the w-1.5 resize handle never overlaps the inner scrollbar', () => {
    const { container } = render(<EventChatPanel eventId={EVENT_ID} onClose={vi.fn()} />);

    const root = container.firstElementChild as HTMLElement;
    const handle = root.querySelector('.cursor-col-resize') as HTMLElement | null;

    expect(root.classList.contains('pr-1.5')).toBe(true);
    expect(handle).not.toBeNull();
    expect(handle!.classList.contains('w-1.5')).toBe(true);
    expect(handle!.classList.contains('right-0')).toBe(true);
    expect(root.style.width).toBe('400px');
  });

  it('clamps stale wide localStorage widths against viewport width', () => {
    const origWidth = window.innerWidth;
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1024 });
    localStorage.setItem('darwin:chatPanelWidth', '900');
    try {
      const { container } = render(<EventChatPanel eventId={EVENT_ID} onClose={vi.fn()} />);
      const root = container.firstElementChild as HTMLElement;
      expect(parseInt(root.style.width, 10)).toBeLessThanOrEqual(460);
    } finally {
      Object.defineProperty(window, 'innerWidth', { configurable: true, value: origWidth });
    }
  });

  it('renders shared TokenUsageMini with tool_use_tokens segment inside Details', () => {
    vi.mocked(useEventDocument).mockReturnValue({
      data: {
        id: EVENT_ID,
        status: 'active',
        source: 'chat',
        service: 'svc',
        event: { reason: 'test', evidence: 'x', timeDate: '2026-01-01T00:00:00Z' },
        conversation: [],
        token_usage: { input_tokens: 100, output_tokens: 50, tool_use_tokens: 25, total_tokens: 175, calls: 2 },
      },
      isLoading: false,
      isError: false,
    } as never);
    const { getByText, getByTestId } = render(<EventChatPanel eventId={EVENT_ID} onClose={vi.fn()} />);
    fireEvent.click(getByText('Details'));
    expect(getByTestId('token-seg-tool_use_tokens')).toBeInTheDocument();
  });

  it('re-clamps width on post-mount window resize', () => {
    const origWidth = window.innerWidth;
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1440 });
    localStorage.setItem('darwin:chatPanelWidth', '600');
    try {
      const { container } = render(<EventChatPanel eventId={EVENT_ID} onClose={vi.fn()} />);
      const root = container.firstElementChild as HTMLElement;
      expect(parseInt(root.style.width, 10)).toBe(600);

      act(() => {
        Object.defineProperty(window, 'innerWidth', { configurable: true, value: 900 });
        window.dispatchEvent(new Event('resize'));
      });
      expect(parseInt(root.style.width, 10)).toBeLessThanOrEqual(405);
    } finally {
      Object.defineProperty(window, 'innerWidth', { configurable: true, value: origWidth });
    }
  });

  it('gates demo event view behind explicit ?demo=1 when activeEvents is empty', () => {
    vi.mocked(useActiveEvents).mockReturnValue({ data: [] } as never);
    vi.mocked(useEventDocument).mockReturnValue({ data: undefined, isLoading: false, isError: true } as never);

    const off = render(<EventChatPanel eventId="evt-demo0001" onClose={vi.fn()} />);
    expect(off.queryByText('DEMO')).toBeNull();
    off.unmount();

    window.history.pushState({}, '', '/?demo=1');
    const on = render(<EventChatPanel eventId="evt-demo0001" onClose={vi.fn()} />);
    expect(on.getByText('DEMO')).toBeInTheDocument();
  });
});
