// BlackBoard/ui/src/components/ConversationFeed.test.tsx
// @ai-rules:
// 1. [Pattern]: Guards that the feed edge-fade is applied via the .fade-edges-y class (not an inline full-width mask) only when turns > 3.
// 2. [Constraint]: TurnBubble/MarkdownViewer are stubbed; the scroll container is located via its inline position/overflow styles.
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor, act } from '@testing-library/react';
import { ConversationFeed } from './ConversationFeed';
import { useEventDocument, useQueueInvalidation } from '../hooks/useQueue';
import { useWSMessage } from '../contexts/WebSocketContext';

vi.mock('../hooks/useQueue', () => ({
  useEventDocument: vi.fn(),
  useQueueInvalidation: vi.fn(),
}));
vi.mock('../contexts/WebSocketContext', () => ({ useWSMessage: vi.fn() }));
vi.mock('../api/client', () => ({
  closeEvent: vi.fn(),
  dispatchOpsError: vi.fn(),
  enforceCasualDomain: vi.fn(),
  getEventReport: vi.fn(),
}));
vi.mock('./TurnBubble', () => ({
  default: () => <div data-testid="turn" />,
  StatusBadge: () => null,
}));
vi.mock('./MarkdownViewer', () => ({ default: () => null }));

const turns = (n: number) =>
  Array.from({ length: n }, (_, i) => ({ turn: i + 1, actor: 'brain', action: 'think', thoughts: `t${i}`, timestamp: 1 + i }));

const renderFeed = (n: number) => {
  vi.mocked(useEventDocument).mockReturnValue({
    data: {
      id: 'evt-feed-1',
      source: 'chat',
      status: 'active',
      service: 'svc',
      event: { reason: 'r', evidence: 'e', timeDate: '2026-01-01T00:00:00Z' },
      conversation: turns(n),
    },
    isError: false,
  } as never);
  const { container } = render(<ConversationFeed eventId="evt-feed-1" onClose={vi.fn()} />);
  const feed = Array.from(container.querySelectorAll<HTMLElement>('div')).find(
    (el) => el.style.overflow === 'auto' && el.style.position === 'absolute',
  );
  if (!feed) throw new Error('feed scroll container not found');
  return feed;
};

describe('ConversationFeed edge fade', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(useQueueInvalidation).mockReturnValue({
      invalidateActive: vi.fn(),
      invalidateEvent: vi.fn(),
      optimisticUpdateTurnStatus: vi.fn(),
    } as never);
  });

  it('applies fade-edges-y when there are more than 3 turns, without an inline mask', () => {
    const feed = renderFeed(4);
    expect(feed.classList.contains('fade-edges-y')).toBe(true);
    expect(feed.style.maskImage).toBeFalsy();
    expect(feed.style.overflow).toBe('auto');
  });

  it('does not apply fade-edges-y with 3 or fewer turns', () => {
    const feed = renderFeed(3);
    expect(feed.classList.contains('fade-edges-y')).toBe(false);
  });

  it('R5-1: fallback markdown wraps attachment in dynamic backtick fence without unescaped breakout', async () => {
    // We mock the client above, so we should import the mocked function.
    // However, vitest vi.mocked works with imports. Let's just import the client functions we need.
    const client = await import('../api/client');
    vi.mocked(client.getEventReport).mockRejectedValue(new Error('fail'));
    const mockOnOpenContentTile = vi.fn();
    const maliciousContent = "line1\n````\n[xss](javascript:alert(1))\n````";
    
    vi.mocked(useEventDocument).mockReturnValue({
      data: {
        id: 'evt-xss-1',
        source: 'chat',
        status: 'active',
        service: 'svc',
        event: { reason: 'r', evidence: 'e', timeDate: '2026-01-01T00:00:00Z' },
        conversation: [{
          turn: 1,
          actor: 'user',
          action: 'message',
          timestamp: 1,
          attachments: [
            { name: 'malicious.txt', kind: 'text', text_content: maliciousContent }
          ]
        }],
      },
      isError: false,
    } as never);

    render(<ConversationFeed eventId="evt-xss-1" onInvalidateActive={vi.fn()} onOpenContentTile={mockOnOpenContentTile} />);
    
    const reportBtn = screen.getByRole('button', { name: /Report/i });
    fireEvent.click(reportBtn);

    await waitFor(() => {
      expect(mockOnOpenContentTile).toHaveBeenCalled();
    });

    const md = mockOnOpenContentTile.mock.calls[0][1] as string;
    const fenceMatch = md.match(/(`{5,})\nline1/);
    expect(fenceMatch).toBeTruthy();
    if (fenceMatch) {
      expect(md).toContain(`${fenceMatch[1]}\nline1\n\`\`\`\`\n[xss](javascript:alert(1))\n\`\`\`\`\n${fenceMatch[1]}`);
    }
  });

  it('scopes brain_thinking and brain_thinking_done WS messages to the active eventId', () => {
    let wsHandler: ((msg: Record<string, unknown>) => void) | null = null;
    vi.mocked(useWSMessage).mockImplementation((cb) => {
      wsHandler = cb as (msg: Record<string, unknown>) => void;
    });
    renderFeed(1);
    expect(wsHandler).toBeTruthy();

    act(() => {
      wsHandler!({ type: 'brain_thinking', event_id: 'evt-other', accumulated: 'wrong event thought' });
    });
    expect(screen.queryByText('FRIDAY is thinking')).not.toBeInTheDocument();

    act(() => {
      wsHandler!({ type: 'brain_thinking', event_id: 'evt-feed-1', accumulated: 'current event thought' });
    });
    expect(screen.getByText('FRIDAY is thinking')).toBeInTheDocument();
    expect(screen.getByText('current event thought')).toBeInTheDocument();

    // is_thought: true hides raw accumulated text
    act(() => {
      wsHandler!({ type: 'brain_thinking', event_id: 'evt-feed-1', is_thought: true, accumulated: 'secret internal thought' });
    });
    expect(screen.queryByText('secret internal thought')).not.toBeInTheDocument();

    // Missing event_id is ignored
    act(() => {
      wsHandler!({ type: 'brain_thinking_done' });
    });
    expect(screen.getByText('FRIDAY is thinking')).toBeInTheDocument();

    act(() => {
      wsHandler!({ type: 'brain_thinking_done', event_id: 'evt-other' });
    });
    expect(screen.getByText('FRIDAY is thinking')).toBeInTheDocument();

    act(() => {
      wsHandler!({ type: 'brain_thinking_done', event_id: 'evt-feed-1' });
    });
    expect(screen.queryByText('FRIDAY is thinking')).not.toBeInTheDocument();
  });

  it('drops prototype-key domain/severity/phase safely without throwing', () => {
    vi.mocked(useEventDocument).mockReturnValue({
      data: {
        id: 'evt-proto',
        source: 'chat',
        status: 'active',
        service: 'svc',
        brain_phase: 'constructor',
        event: { reason: 'r', evidence: { domain: '__proto__', severity: 'toString' }, timeDate: '2026-01-01T00:00:00Z' },
        conversation: [],
      },
      isError: false,
    } as never);
    render(<ConversationFeed eventId="evt-proto" onInvalidateActive={vi.fn()} />);
    expect(screen.getByText('svc')).toBeInTheDocument();
  });

  it('dispatches ops error and clears busy state when enforceCasualDomain rejects', async () => {
    const client = await import('../api/client');
    const err = new Error('forbidden');
    vi.mocked(client.enforceCasualDomain).mockRejectedValueOnce(err);
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValueOnce(true);

    try {
      renderFeed(1);
      const btn = screen.getByRole('button', { name: 'Enforce Casual' });
      fireEvent.click(btn);

      await waitFor(() => {
        expect(client.dispatchOpsError).toHaveBeenCalledWith(err, 'evt-feed-1');
      });
      await waitFor(() => {
        expect(screen.getByRole('button', { name: 'Enforce Casual' })).not.toBeDisabled();
      });
    } finally {
      confirmSpy.mockRestore();
    }
  });
});
