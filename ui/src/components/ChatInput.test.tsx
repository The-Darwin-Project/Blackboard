// BlackBoard/ui/src/components/ChatInput.test.tsx
// @ai-rules:
// 1. [Constraint]: Covers the evt-dc56392b regression (code-review HIGH finding: "missing UI
//    regression test") -- ChatInput must thread eventId to useChat's REST fallback whenever
//    wsSend is unavailable (WS disconnected), and must use the WS path directly when eventId
//    and wsSend are both present. A future refactor dropping eventId in either branch should
//    fail this test.
import type { ComponentProps } from 'react';
import { render, screen, cleanup, fireEvent, waitFor, act } from '@testing-library/react';
import { describe, it, expect, vi, afterEach } from 'vitest';
import ChatInput from './ChatInput';
import { ApprovalWriteInBox } from './approval/ApprovalWriteInBox';
import { resizeImage } from '../utils/imageResize';

vi.mock('../utils/imageResize', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../utils/imageResize')>();
  return {
    ...actual,
    resizeImage: vi.fn(actual.resizeImage),
  };
});

const mockSendMessage = vi.fn();

const { useEventDocumentMock } = vi.hoisted(() => ({ useEventDocumentMock: vi.fn(() => ({ data: undefined })) }));

vi.mock('../hooks', async (importOriginal) => {
  const mod = await importOriginal<typeof import('../hooks')>();
  return {
    ...mod,
    useChat: () => ({ sendMessage: mockSendMessage, isPending: false }),
    useEventDocument: useEventDocumentMock,
  };
});

// Capture the latest handler ChatInput registers via useWSMessage so tests can
// simulate an inbound WS error envelope without a real WebSocketProvider.
let latestWsHandler: ((msg: { type: string; kind?: string; event_id?: string; message?: unknown }) => void) | null = null;
vi.mock('../contexts/WebSocketContext', () => ({
  useWSMessage: (handler: (msg: { type: string; kind?: string; event_id?: string; message?: unknown }) => void) => {
    latestWsHandler = handler;
  },
}));

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  useEventDocumentMock.mockReturnValue({ data: undefined });
  latestWsHandler = null;
});

function typeAndSubmit(text: string) {
  const textarea = screen.getByPlaceholderText(/reply to event|ask the brain/i);
  fireEvent.change(textarea, { target: { value: text } });
  fireEvent.submit(textarea.closest('form')!);
}

describe('ChatInput REST-fallback branch (wsSend unavailable)', () => {
  it('threads eventId through to useChat.sendMessage when WS is disconnected', () => {
    render(<ChatInput eventId="evt-active01" wsSend={undefined} />);
    typeAndSubmit('reply here');

    expect(mockSendMessage).toHaveBeenCalledTimes(1);
    expect(mockSendMessage).toHaveBeenCalledWith('reply here', undefined, undefined, 'evt-active01');
  });

  it('passes undefined eventId when no event is selected', () => {
    render(<ChatInput eventId={undefined} wsSend={undefined} />);
    typeAndSubmit('ask the brain');

    expect(mockSendMessage).toHaveBeenCalledTimes(1);
    expect(mockSendMessage).toHaveBeenCalledWith('ask the brain', undefined, undefined, undefined);
  });
});

describe('ChatInput WS branch (wsSend connected + eventId set)', () => {
  it('sends directly over wsSend instead of the REST fallback', () => {
    const wsSend = vi.fn();
    render(<ChatInput eventId="evt-active02" wsSend={wsSend} />);
    typeAndSubmit('reply over ws');

    expect(wsSend).toHaveBeenCalledTimes(1);
    expect(wsSend).toHaveBeenCalledWith(
      expect.objectContaining({ type: 'user_message', event_id: 'evt-active02', message: 'reply over ws' })
    );
    expect(mockSendMessage).not.toHaveBeenCalled();
  });
});

describe('ChatInput draft restore', () => {
  it('restores draft when switching eventId away and back', async () => {
    const { rerender } = render(<ChatInput eventId="evt-1" wsSend={vi.fn()} />);
    const textarea = screen.getByPlaceholderText(/reply to event|ask the brain/i);
    
    // Type draft for evt-1
    fireEvent.change(textarea, { target: { value: 'draft for evt-1' } });
    await waitFor(() => expect((textarea as HTMLTextAreaElement).value).toBe('draft for evt-1'));
    
    // Switch to evt-2
    rerender(<ChatInput eventId="evt-2" wsSend={vi.fn()} />);
    await waitFor(() => expect((textarea as HTMLTextAreaElement).value).toBe(''));
    
    // Type draft for evt-2
    fireEvent.change(textarea, { target: { value: 'draft for evt-2' } });
    await waitFor(() => expect((textarea as HTMLTextAreaElement).value).toBe('draft for evt-2'));
    
    // Switch back to evt-1
    rerender(<ChatInput eventId="evt-1" wsSend={vi.fn()} />);
    await waitFor(() => expect((textarea as HTMLTextAreaElement).value).toBe('draft for evt-1'));
  });

  it('does not clobber new text typed immediately after switch with stale draft', async () => {
    const { rerender } = render(<ChatInput eventId="evt-3" wsSend={vi.fn()} />);
    const textarea = screen.getByPlaceholderText(/reply to event|ask the brain/i);
    
    // Type draft for evt-3
    fireEvent.change(textarea, { target: { value: 'draft for evt-3' } });
    await waitFor(() => expect((textarea as HTMLTextAreaElement).value).toBe('draft for evt-3'));
    
    // Switch to evt-4
    rerender(<ChatInput eventId="evt-4" wsSend={vi.fn()} />);
    await waitFor(() => expect((textarea as HTMLTextAreaElement).value).toBe(''));
    
    // Type new text immediately before any async restore could fire
    fireEvent.change(textarea, { target: { value: 'new text for evt-4' } });
    
    // Simulate the restore firing late (e.g. by re-rendering with same eventId)
    // The functional updater should protect 'new text for evt-4'
    rerender(<ChatInput eventId="evt-4" wsSend={vi.fn()} />);
    await waitFor(() => expect((textarea as HTMLTextAreaElement).value).toBe('new text for evt-4'));
  });

  it('switching to eventId with no saved draft yields empty input', async () => {
    const { rerender } = render(<ChatInput eventId="evt-5" wsSend={vi.fn()} />);
    const textarea = screen.getByPlaceholderText(/reply to event|ask the brain/i);
    
    // Type draft for evt-5
    fireEvent.change(textarea, { target: { value: 'draft for evt-5' } });
    await waitFor(() => expect((textarea as HTMLTextAreaElement).value).toBe('draft for evt-5'));
    
    // Switch to evt-6 (no draft)
    rerender(<ChatInput eventId="evt-6" wsSend={vi.fn()} />);
    await waitFor(() => expect((textarea as HTMLTextAreaElement).value).toBe(''));
  });
});


  it('T-19a: disables input and renders jump button when waiting_approval, which calls scrollIntoView', async () => {
    useEventDocumentMock.mockReturnValue({ data: { status: 'waiting_approval' } });
    render(<ChatInput eventId="evt-1" wsSend={vi.fn()} />);
    
    const textarea = screen.queryByRole('textbox');
    expect(textarea).toBeDisabled();
    
    const jumpBtn = screen.getByText(/Pending decision above/i);
    expect(jumpBtn).toBeInTheDocument();
    
    const scrollMock = vi.fn();
    const fakeEl = document.createElement('div');
    fakeEl.scrollIntoView = scrollMock;
    fakeEl.setAttribute('data-pending-approval', 'true');
    document.body.appendChild(fakeEl);
    
    fireEvent.click(jumpBtn);
    expect(scrollMock).toHaveBeenCalledWith({ behavior: 'smooth', block: 'center' });
    document.body.removeChild(fakeEl);
    useEventDocumentMock.mockReturnValue({ data: undefined });
  });

describe('ChatInput Step 9 resilience (WS error envelope handling)', () => {
  function getTextarea() {
    return screen.getByPlaceholderText(/reply to event|ask the brain/i) as HTMLTextAreaElement;
  }

  it('renders no error banner before any WS error envelope arrives', () => {
    render(<ChatInput eventId="evt-1" wsSend={vi.fn()} />);
    expect(screen.queryByLabelText('Dismiss error')).toBeNull();
  });

  it('shows a dismissible banner with the server-provided message on a WS error envelope', () => {
    render(<ChatInput eventId="evt-1" wsSend={vi.fn()} />);
    expect(latestWsHandler).toBeTruthy();

    act(() => {
      latestWsHandler!({ type: 'error', event_id: 'evt-1', message: 'Message rejected: rate limited' });
    });

    expect(screen.getByText('Message rejected: rate limited')).toBeTruthy();
    expect(screen.getByLabelText('Dismiss error')).toBeTruthy();
  });

  it('falls back to a generic message when the server error envelope omits one', () => {
    render(<ChatInput eventId="evt-1" wsSend={vi.fn()} />);
    act(() => {
      latestWsHandler!({ type: 'error', event_id: 'evt-1' });
    });
    expect(screen.getByText('Message rejected by server')).toBeTruthy();
  });

  it('dismisses the banner when the dismiss button is clicked', () => {
    render(<ChatInput eventId="evt-1" wsSend={vi.fn()} />);
    act(() => {
      latestWsHandler!({ type: 'error', event_id: 'evt-1', message: 'boom' });
    });
    expect(screen.getByText('boom')).toBeTruthy();

    fireEvent.click(screen.getByLabelText('Dismiss error'));

    expect(screen.queryByText('boom')).toBeNull();
  });

  it('ignores non-error message types', () => {
    render(<ChatInput eventId="evt-1" wsSend={vi.fn()} />);
    act(() => {
      latestWsHandler!({ type: 'agent_update', event_id: 'evt-1', message: 'should not show' });
    });
    expect(screen.queryByText('should not show')).toBeNull();
    expect(screen.queryByLabelText('Dismiss error')).toBeNull();
  });

  it('ignores error envelopes addressed to a different event_id', () => {
    render(<ChatInput eventId="evt-1" wsSend={vi.fn()} />);
    act(() => {
      latestWsHandler!({ type: 'error', event_id: 'evt-other', message: 'not for you' });
    });
    expect(screen.queryByText('not for you')).toBeNull();
  });

  it('clears a previous error banner on the next submit attempt', () => {
    const wsSend = vi.fn();
    render(<ChatInput eventId="evt-1" wsSend={wsSend} />);
    const textarea = getTextarea();

    fireEvent.change(textarea, { target: { value: 'first' } });
    fireEvent.submit(textarea.closest('form')!);
    act(() => {
      latestWsHandler!({ type: 'error', event_id: 'evt-1', message: 'failed once' });
    });
    expect(screen.getByText('failed once')).toBeTruthy();

    fireEvent.change(textarea, { target: { value: 'second try' } });
    fireEvent.submit(textarea.closest('form')!);

    expect(screen.queryByText('failed once')).toBeNull();
  });

  it('restores the submitted text into the (now empty) input on a WS error (non-clobbering restore)', async () => {
    const wsSend = vi.fn();
    render(<ChatInput eventId="evt-1" wsSend={wsSend} />);
    const textarea = getTextarea();

    fireEvent.change(textarea, { target: { value: 'hello world' } });
    fireEvent.submit(textarea.closest('form')!);

    // Submission clears the input synchronously (optimistic clear).
    await waitFor(() => expect(textarea.value).toBe(''));
    expect(wsSend).toHaveBeenCalledWith(expect.objectContaining({ message: 'hello world' }));

    act(() => {
      latestWsHandler!({ type: 'error', event_id: 'evt-1', message: 'send failed' });
    });

    expect(textarea.value).toBe('hello world');
  });

  it('does not clobber text the user already typed after the failed submission', () => {
    const wsSend = vi.fn();
    render(<ChatInput eventId="evt-1" wsSend={wsSend} />);
    const textarea = getTextarea();

    fireEvent.change(textarea, { target: { value: 'first message' } });
    fireEvent.submit(textarea.closest('form')!);

    // User starts typing something new before the error envelope arrives.
    fireEvent.change(textarea, { target: { value: 'new unrelated draft' } });

    act(() => {
      latestWsHandler!({ type: 'error', event_id: 'evt-1', message: 'send failed' });
    });

    expect(textarea.value).toBe('new unrelated draft');
  });

  it('does not restore a stale submission after switching events before the error arrives', () => {
    const wsSend = vi.fn();
    const { rerender } = render(<ChatInput eventId="evt-1" wsSend={wsSend} />);
    const textarea = getTextarea();

    fireEvent.change(textarea, { target: { value: 'reply on evt-1' } });
    fireEvent.submit(textarea.closest('form')!);

    // User switches to a different event before the (event_id-less) error envelope arrives.
    rerender(<ChatInput eventId="evt-2" wsSend={wsSend} />);

    act(() => {
      latestWsHandler!({ type: 'error', message: 'stale error' });
    });

    expect(textarea.value).toBe('');
  });

  it('surfaces sha_drift approval error without restoring last submission draft', () => {
    const wsSend = vi.fn();
    render(<ChatInput eventId="evt-1" wsSend={wsSend} />);
    const textarea = getTextarea();
    fireEvent.change(textarea, { target: { value: 'chat msg' } });
    fireEvent.submit(textarea.closest('form')!);

    act(() => {
      latestWsHandler!({ type: 'error', kind: 'sha_drift', event_id: 'evt-1', message: 'HEAD SHA changed' });
    });

    expect(screen.getByText('HEAD SHA changed')).toBeTruthy();
    expect(textarea.value).toBe('');
  });
});

describe('ChatInput multi-line, IME, attachments & smart paste (D-1, T-2, T-3, T-8)', () => {
  type ExtendedChatInputProps = ComponentProps<typeof ChatInput> & {
    hideReplyBadge?: boolean;
  };

  function getComposerTextarea() {
    return screen.getByPlaceholderText(/reply to event|ask the brain/i) as HTMLTextAreaElement;
  }

  it('D-1: renders "Replying to" badge by default when eventId is set and hides it when hideReplyBadge is true', () => {
    const { rerender } = render(<ChatInput eventId="evt-badge-1" wsSend={vi.fn()} />);
    expect(screen.getByText('Replying to')).toBeInTheDocument();

    const hiddenProps: ExtendedChatInputProps = {
      eventId: 'evt-badge-1',
      wsSend: vi.fn(),
      hideReplyBadge: true,
    };
    rerender(<ChatInput {...hiddenProps} />);
    expect(screen.queryByText('Replying to')).toBeNull();
  });

  it('T-2: Enter with isComposing: true does not submit', () => {
    const wsSend = vi.fn();
    render(<ChatInput eventId="evt-ime-1" wsSend={wsSend} />);
    const textarea = getComposerTextarea();
    fireEvent.change(textarea, { target: { value: 'かな' } });

    const imeEnter = new KeyboardEvent('keydown', {
      key: 'Enter',
      code: 'Enter',
      isComposing: true,
      bubbles: true,
      cancelable: true,
    });
    fireEvent(textarea, imeEnter);

    expect(wsSend).not.toHaveBeenCalled();
    expect(mockSendMessage).not.toHaveBeenCalled();
  });

  it('T-3 (WS): attaches a log file via paperclip picker and submits attachment-only reply over WS', async () => {
    const wsSend = vi.fn();
    const { container } = render(<ChatInput eventId="evt-ws-att" wsSend={wsSend} />);

    expect(screen.getByRole('button', { name: 'Attach files' })).toBeInTheDocument();
    const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement | null;
    expect(fileInput).not.toBeNull();

    const logFile = new File(['crash line 1\n'], 'app.log', { type: 'text/plain' });
    fireEvent.change(fileInput!, { target: { files: [logFile] } });

    await waitFor(() => expect(screen.getByText('app.log')).toBeInTheDocument());

    const submitBtn = container.querySelector('button[type="submit"]') as HTMLButtonElement;
    expect(submitBtn).not.toBeDisabled();
    fireEvent.click(submitBtn);

    expect(wsSend).toHaveBeenCalledTimes(1);
    expect(wsSend).toHaveBeenCalledWith(
      expect.objectContaining({
        type: 'user_message',
        event_id: 'evt-ws-att',
        message: '',
        attachments: [
          expect.objectContaining({
            name: 'app.log',
            kind: 'text',
            text_content: 'crash line 1\n',
          }),
        ],
      })
    );
  });

  it('T-3 (REST fallback): attaches a log file and passes attachments as 5th argument to sendMessage', async () => {
    const { container } = render(<ChatInput eventId="evt-active01" wsSend={undefined} />);

    const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement | null;
    expect(fileInput).not.toBeNull();

    const logFile = new File(['rest fallback log'], 'app.log', { type: 'text/plain' });
    fireEvent.change(fileInput!, { target: { files: [logFile] } });

    await waitFor(() => expect(screen.getByText('app.log')).toBeInTheDocument());
    fireEvent.submit(getComposerTextarea().closest('form')!);

    expect(mockSendMessage).toHaveBeenCalledTimes(1);
    expect(mockSendMessage).toHaveBeenCalledWith(
      '',
      undefined,
      undefined,
      'evt-active01',
      [
        expect.objectContaining({
          name: 'app.log',
          kind: 'text',
          text_content: 'rest fallback log',
        }),
      ]
    );
  });

  it('T-3 (draft isolation): isolates and restores attachments draft when switching eventId away and back', async () => {
    const wsSend = vi.fn();
    const { container, rerender } = render(<ChatInput eventId="evt-draft-1" wsSend={wsSend} />);
    const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement | null;
    expect(fileInput).not.toBeNull();

    const logFile = new File(['draft content'], 'app.log', { type: 'text/plain' });
    fireEvent.change(fileInput!, { target: { files: [logFile] } });
    await waitFor(() => expect(screen.getByText('app.log')).toBeInTheDocument());

    rerender(<ChatInput eventId="evt-draft-2" wsSend={wsSend} />);
    await waitFor(() => expect(screen.queryByText('app.log')).toBeNull());

    rerender(<ChatInput eventId="evt-draft-1" wsSend={wsSend} />);
    await waitFor(() => expect(screen.getByText('app.log')).toBeInTheDocument());
  });

  it('T-3 (WS error rollback): restores submitted attachments on WS error without clobbering', async () => {
    const wsSend = vi.fn();
    const { container } = render(<ChatInput eventId="evt-err-1" wsSend={wsSend} />);
    const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement | null;
    expect(fileInput).not.toBeNull();

    const logFile = new File(['error rollback content'], 'app.log', { type: 'text/plain' });
    fireEvent.change(fileInput!, { target: { files: [logFile] } });
    await waitFor(() => expect(screen.getByText('app.log')).toBeInTheDocument());

    fireEvent.submit(getComposerTextarea().closest('form')!);
    await waitFor(() => expect(screen.queryByText('app.log')).toBeNull());

    act(() => {
      latestWsHandler!({
        type: 'error',
        kind: 'invalid_payload',
        event_id: 'evt-err-1',
        message: 'Attachment rejected',
      });
    });

    expect(screen.getByText('Attachment rejected')).toBeInTheDocument();
    expect(screen.getByText('app.log')).toBeInTheDocument();
  });

  it('T-3 / T-4: rejects unsafe .env file with inline error banner and never calls window.alert', async () => {
    const alertSpy = vi.spyOn(window, 'alert').mockImplementation(() => {});
    const { container } = render(<ChatInput eventId="evt-safe-1" wsSend={vi.fn()} />);

    const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement | null;
    expect(fileInput).not.toBeNull();

    const envFile = new File(['SECRET=1234'], '.env', { type: 'text/plain' });
    fireEvent.change(fileInput!, { target: { files: [envFile] } });

    await waitFor(() => {
      expect(screen.getByText(/credential files cannot be attached/i)).toBeInTheDocument();
    });
    expect(screen.queryByText('.env')).toBeNull();
    expect(alertSpy).not.toHaveBeenCalled();
    alertSpy.mockRestore();
  });

  it('T-8: pasting > 150 lines / > 8 KB plain text creates pasted-snippet-1.txt chip', async () => {
    render(<ChatInput eventId="evt-paste-1" wsSend={vi.fn()} />);
    const textarea = getComposerTextarea();

    const largeText = 'X'.repeat(9000);
    const pasteEvent = new Event('paste', { bubbles: true, cancelable: true }) as unknown as ClipboardEvent;
    Object.defineProperty(pasteEvent, 'clipboardData', {
      value: {
        getData: (mime: string) => (mime === 'text/plain' ? largeText : ''),
        items: [],
        files: [],
      },
    });
    fireEvent(textarea, pasteEvent);

    await waitFor(() => {
      expect(screen.getByText('pasted-snippet-1.txt')).toBeInTheDocument();
      expect(screen.getByLabelText('Remove pasted-snippet-1.txt')).toBeInTheDocument();
    });
  });
});

describe('ApprovalWriteInBox oversize paste guard (T-4)', () => {
  it('T-4: when resizeImage resolves to null, does not fall back to FileReader and renders inline oversize warning', async () => {
    vi.mocked(resizeImage).mockResolvedValueOnce(null);
    const setImage = vi.fn();
    const setText = vi.fn();
    const readAsDataURLSpy = vi.spyOn(FileReader.prototype, 'readAsDataURL');

    render(
      <ApprovalWriteInBox
        text=""
        setText={setText}
        image={null}
        setImage={setImage}
        disabled={false}
      />
    );

    const textarea = screen.getByPlaceholderText(/Provide instructions/i);
    const bigPng = new File(['raw-oversize-bytes'], 'huge.png', { type: 'image/png' });

    fireEvent.paste(textarea, {
      clipboardData: {
        items: [{ kind: 'file', type: 'image/png', getAsFile: () => bigPng }],
        files: [bigPng],
      },
    });

    await waitFor(() => {
      expect(screen.getByText(/too large|exceeds|1\.4\s*mb|could not resize/i)).toBeInTheDocument();
    });
    expect(setImage).not.toHaveBeenCalled();
    expect(readAsDataURLSpy).not.toHaveBeenCalled();
    readAsDataURLSpy.mockRestore();
  });
});

// VMER-2983 step-5 (T-5): a WS `event_created{followup_from}` frame for the event this ChatInput is
// bound to must hand the new follow-up id to onEventCreated (-> navigate()); frames for other events
// must not hijack navigation.
describe('ChatInput closed-session follow-up navigation (T-5)', () => {
  type WsMsg = Parameters<NonNullable<typeof latestWsHandler>>[0];
  const ChatInputWithNav = ChatInput as unknown as (
    props: ComponentProps<typeof ChatInput> & { onEventCreated?: (eventId: string) => void },
  ) => ReturnType<typeof ChatInput>;

  it('calls onEventCreated with the follow-up id when the WS announces a follow-up of this event', () => {
    const onEventCreated = vi.fn();
    render(<ChatInputWithNav eventId="evt-old" wsSend={vi.fn()} onEventCreated={onEventCreated} />);
    expect(latestWsHandler).toBeTruthy();

    act(() => {
      latestWsHandler!({ type: 'event_created', event_id: 'evt-new', followup_from: 'evt-old' } as WsMsg);
    });

    expect(onEventCreated).toHaveBeenCalledTimes(1);
    expect(onEventCreated).toHaveBeenCalledWith('evt-new');
  });

  it('ignores follow-up announcements for a different parent event (guard)', () => {
    const onEventCreated = vi.fn();
    render(<ChatInputWithNav eventId="evt-old" wsSend={vi.fn()} onEventCreated={onEventCreated} />);

    act(() => {
      latestWsHandler!({ type: 'event_created', event_id: 'evt-x', followup_from: 'evt-someone-else' } as WsMsg);
    });

    expect(onEventCreated).not.toHaveBeenCalled();
  });
});
