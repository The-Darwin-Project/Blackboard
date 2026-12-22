// BlackBoard/ui/src/hooks/useChat.test.ts
// @ai-rules:
// 1. [Constraint]: Covers the evt-dc56392b regression (code-review HIGH finding: "missing UI
//    regression test") -- the REST-fallback mutation must thread eventId through to
//    createChatEvent so replies to an active event don't spawn a new one when the WS is down.
import { renderHook, act, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import type { ReactNode } from 'react';
import type { TurnAttachment } from '../api/types';
import { useChat } from './useChat';

vi.mock('../api/client', () => ({
  createChatEvent: vi.fn(),
}));

import { createChatEvent } from '../api/client';

const mockCreateChatEvent = vi.mocked(createChatEvent);

function wrapper({ children }: { children: ReactNode }) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe('useChat REST fallback (no wsSend)', () => {
  it('threads eventId through to createChatEvent when replying to an active event', async () => {
    mockCreateChatEvent.mockResolvedValue({ event_id: 'evt-active01', status: 'appended' });
    const { result } = renderHook(() => useChat(undefined), { wrapper });

    act(() => {
      result.current.sendMessage('reply here', 'general', undefined, 'evt-active01');
    });

    await waitFor(() => expect(mockCreateChatEvent).toHaveBeenCalledTimes(1));
    expect(mockCreateChatEvent).toHaveBeenCalledWith('reply here', 'general', 'evt-active01');
  });

  it('omits eventId when none is selected (creates a new event, unchanged behavior)', async () => {
    mockCreateChatEvent.mockResolvedValue({ event_id: 'evt-new0001', status: 'created' });
    const { result } = renderHook(() => useChat(undefined), { wrapper });

    act(() => {
      result.current.sendMessage('ask the brain', 'general', undefined, undefined);
    });

    await waitFor(() => expect(mockCreateChatEvent).toHaveBeenCalledTimes(1));
    expect(mockCreateChatEvent).toHaveBeenCalledWith('ask the brain', 'general', undefined);
  });

  it('does not call createChatEvent when a WS sender is available (uses WS instead)', () => {
    const wsSend = vi.fn();
    const { result } = renderHook(() => useChat(wsSend), { wrapper });

    act(() => {
      result.current.sendMessage('hello', 'general');
    });

    expect(wsSend).toHaveBeenCalledTimes(1);
    expect(mockCreateChatEvent).not.toHaveBeenCalled();
  });
});

describe('useChat attachment & image parity (T-3)', () => {
  const logAttachment: TurnAttachment = {
    name: 'pod.log',
    mime_type: 'text/plain',
    kind: 'text',
    size_bytes: 18,
    text_content: 'CrashLoopBackOff\n',
  };

  it('Given a WS sender, When sendMessage is called with attachments and image, Then wsSend receives attachments and image', () => {
    const wsSend = vi.fn();
    const { result } = renderHook(() => useChat(wsSend), { wrapper });

    act(() => {
      result.current.sendMessage(
        'check logs',
        'general',
        'data:image/png;base64,iVBORw0KGgo=',
        undefined,
        [logAttachment],
      );
    });

    expect(wsSend).toHaveBeenCalledTimes(1);
    expect(wsSend).toHaveBeenCalledWith({
      type: 'chat',
      message: 'check logs',
      service: 'general',
      image: 'data:image/png;base64,iVBORw0KGgo=',
      attachments: [logAttachment],
    });
    expect(mockCreateChatEvent).not.toHaveBeenCalled();
  });

  it('Given no WS sender (HTTP fallback), When sendMessage is called with attachments and image, Then createChatEvent receives attachments and image', async () => {
    mockCreateChatEvent.mockResolvedValue({ event_id: 'evt-att01', status: 'appended' });
    const { result } = renderHook(() => useChat(undefined), { wrapper });

    act(() => {
      result.current.sendMessage(
        'check logs',
        'general',
        'data:image/png;base64,iVBORw0KGgo=',
        'evt-active01',
        [logAttachment],
      );
    });

    await waitFor(() => expect(mockCreateChatEvent).toHaveBeenCalledTimes(1));
    expect(mockCreateChatEvent).toHaveBeenCalledWith(
      'check logs',
      'general',
      'evt-active01',
      {
        image: 'data:image/png;base64,iVBORw0KGgo=',
        attachments: [logAttachment],
      },
    );
  });
});

// VMER-2983 step-5 (T-5): replying to a CLOSED event over REST returns `followup_created` with
// `followup_from`; useChat must surface the new event id via its onEventCreated callback so the
// caller can navigate() to the linked follow-up.
describe('useChat REST follow-up navigation (T-5)', () => {
  it('invokes onEventCreated with the new follow-up id when the server spawns a follow-up', async () => {
    mockCreateChatEvent.mockResolvedValue({
      event_id: 'evt-new',
      status: 'followup_created',
      followup_from: 'evt-old',
    } as unknown as Awaited<ReturnType<typeof createChatEvent>>);
    const onEventCreated = vi.fn();
    const useChatWithNav = useChat as unknown as (
      wsSend?: (data: object) => void,
      onEventCreated?: (eventId: string) => void,
    ) => ReturnType<typeof useChat>;
    const { result } = renderHook(() => useChatWithNav(undefined, onEventCreated), { wrapper });

    act(() => {
      result.current.sendMessage('is it back?', 'general', undefined, 'evt-old');
    });

    await waitFor(() => expect(onEventCreated).toHaveBeenCalledWith('evt-new'));
  });

  it('does not navigate on a plain append to an active event (guard)', async () => {
    mockCreateChatEvent.mockResolvedValue({ event_id: 'evt-active01', status: 'appended' });
    const onEventCreated = vi.fn();
    const useChatWithNav = useChat as unknown as (
      wsSend?: (data: object) => void,
      onEventCreated?: (eventId: string) => void,
    ) => ReturnType<typeof useChat>;
    const { result } = renderHook(() => useChatWithNav(undefined, onEventCreated), { wrapper });

    act(() => {
      result.current.sendMessage('reply', 'general', undefined, 'evt-active01');
    });

    await waitFor(() => expect(mockCreateChatEvent).toHaveBeenCalledTimes(1));
    expect(onEventCreated).not.toHaveBeenCalled();
  });
});
