// BlackBoard/ui/src/components/workspace/__tests__/workspace-center-stage.test.tsx
// @ai-rules:
// 1. [Pattern]: Verifies WorkspaceCenterStage empty state, embedded ConversationFeed, and floating composer with zero stacked sub-header.
// 2. [Constraint]: Do not assert jest-dom-only matchers not registered in testSetup.ts (use getAttribute checks).
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import WorkspaceCenterStage from '../WorkspaceCenterStage';
import * as client from '../../../api/client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

const navigateMock = vi.hoisted(() => vi.fn());
vi.mock('react-router-dom', async (importOriginal) => ({
  ...(await importOriginal<typeof import('react-router-dom')>()),
  useNavigate: () => navigateMock,
}));

// Mock dependencies
vi.mock('../../../api/client', () => ({
  createChatEvent: vi.fn(),
  enforceCasualDomain: vi.fn(),
  closeEvent: vi.fn(),
  getEventReport: vi.fn(),
}));

vi.mock('../../ConversationFeed', () => ({
  ConversationFeed: ({ eventId, embedded }: { eventId: string; embedded?: boolean }) => (
    <div data-testid="conversation-feed" data-event-id={eventId} data-embedded={String(Boolean(embedded))}>
      Feed for {eventId}
    </div>
  ),
  default: ({ eventId, embedded }: { eventId: string; embedded?: boolean }) => (
    <div data-testid="conversation-feed" data-event-id={eventId} data-embedded={String(Boolean(embedded))}>
      Feed for {eventId}
    </div>
  ),
}));

describe('WorkspaceCenterStage (T-5, T-6)', () => {
  let queryClient: QueryClient;

  beforeEach(() => {
    vi.clearAllMocks();
    queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
  });

  const renderComponent = (props: {
    selectedEventId: string | null;
    onSelectEvent?: (id: string) => void;
  }) => {
    return render(
      <QueryClientProvider client={queryClient}>
        <WorkspaceCenterStage
          selectedEventId={props.selectedEventId}
          onSelectEvent={props.onSelectEvent || vi.fn()}
        />
      </QueryClientProvider>
    );
  };

  it('T-5: renders Empty State with prompt chips when selectedEventId is null or empty', () => {
    const { rerender } = renderComponent({ selectedEventId: null });

    // Should display Empty State (greeting or chips)
    expect(screen.queryByTestId('conversation-feed')).not.toBeInTheDocument();
    expect(screen.getAllByText(/Ask Darwin|Review PR|Debug Pipeline|Investigate Incident|What would you like/i).length).toBeGreaterThan(0);

    // Rerender with empty string
    rerender(
      <QueryClientProvider client={queryClient}>
        <WorkspaceCenterStage
          selectedEventId=""
          onSelectEvent={vi.fn()}
        />
      </QueryClientProvider>
    );

    expect(screen.queryByTestId('conversation-feed')).not.toBeInTheDocument();
    // Must not show infinite loading spinner
    expect(screen.queryByText(/Loading event\.\.\./i)).not.toBeInTheDocument();
  });

  it('T-6: renders embedded ConversationFeed and floating composer with zero stacked sub-header bar', () => {
    renderComponent({ selectedEventId: 'evt-123' });

    const feed = screen.getByTestId('conversation-feed');
    expect(feed).toBeInTheDocument();
    expect(feed.getAttribute('data-event-id')).toBe('evt-123');
    expect(feed.getAttribute('data-embedded')).toBe('true');
    expect(screen.getByText(/Feed for evt-123/i)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Copy Event ID' })).not.toBeInTheDocument();
    expect(screen.queryByTitle('Close Session')).not.toBeInTheDocument();
    expect(screen.getByText('FRIDAY • Active')).toBeInTheDocument();
  });

  it('T-5 cold-boot submission: triggers createChatEvent REST endpoint and calls onSelectEvent', async () => {
    const onSelectEvent = vi.fn();
    vi.mocked(client.createChatEvent).mockResolvedValueOnce({
      event_id: 'evt-new-456',
      status: 'created',
    } as never);

    renderComponent({ selectedEventId: null, onSelectEvent });

    // Look for chat input inside empty state
    const input = screen.getByPlaceholderText(/message|ask|prompt|instruct/i);
    expect(input).toBeInTheDocument();

    fireEvent.change(input, { target: { value: 'Fix pipeline failure' } });
    fireEvent.keyDown(input, { key: 'Enter', code: 'Enter' });

    await waitFor(() => {
      expect(client.createChatEvent).toHaveBeenCalledWith(
        expect.stringMatching(/Fix pipeline failure/),
        expect.anything()
      );
      expect(onSelectEvent).toHaveBeenCalledWith('evt-new-456');
    });
  });

  it('D-1 / T-3: suppresses ChatInput redundant "Replying to" badge and omits duplicated session bar', () => {
    renderComponent({ selectedEventId: 'evt-selected-1' });

    expect(screen.queryByText('Replying to')).toBeNull();
    expect(screen.queryByRole('button', { name: 'Copy Event ID' })).toBeNull();
    expect(screen.queryByTitle('Close Session')).toBeNull();
    expect(screen.getByTestId('conversation-feed').getAttribute('data-embedded')).toBe('true');
  });
});
