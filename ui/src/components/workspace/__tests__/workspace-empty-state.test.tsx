// BlackBoard/ui/src/components/workspace/__tests__/workspace-empty-state.test.tsx
// @ai-rules:
// 1. [Pattern]: Verifies cold-boot WorkspaceEmptyState chips, prompt submission, single-navigation delegation, attachments, and smart paste.
// 2. [Constraint]: Preserve exact 2-arg createChatEvent(text, 'general') assertions when attachments are empty.
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import WorkspaceEmptyState from '../WorkspaceEmptyState';
import * as client from '../../../api/client';

vi.mock('../../../api/client', () => ({
  createChatEvent: vi.fn(),
}));

const navigateMock = vi.hoisted(() => vi.fn());
vi.mock('react-router-dom', async (importOriginal) => ({
  ...(await importOriginal<typeof import('react-router-dom')>()),
  useNavigate: () => navigateMock,
}));

describe('WorkspaceEmptyState (T-5)', () => {
  const mockOnSelectEvent = vi.fn();
  let queryClient: QueryClient;

  beforeEach(() => {
    vi.clearAllMocks();
    queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
  });

  const renderWithProviders = (ui: React.ReactElement) => {
    return render(
      <QueryClientProvider client={queryClient}>
        {ui}
      </QueryClientProvider>
    );
  };

  it('renders greeting title and prompt chips', () => {
    renderWithProviders(<WorkspaceEmptyState onSelectEvent={mockOnSelectEvent} />);

    expect(screen.getByRole('heading', { name: /What would you like to build|Ask Darwin|How can I help/i })).toBeInTheDocument();
    expect(screen.getByText('FRIDAY • Workspace')).toBeInTheDocument();
    // Chips
    expect(screen.getByText(/Review PR/i)).toBeInTheDocument();
    expect(screen.getByText(/Debug Pipeline/i)).toBeInTheDocument();
  });

  it('populates prompt or submits when prompt chip is clicked', () => {
    renderWithProviders(<WorkspaceEmptyState onSelectEvent={mockOnSelectEvent} />);

    const chip = screen.getByText(/Review PR/i);
    fireEvent.click(chip);

    const input = screen.getByPlaceholderText(/message|ask|prompt|instruct/i) as HTMLInputElement | HTMLTextAreaElement;
    expect(input.value).toMatch(/Review PR/i);
  });

  it('calls createChatEvent and onSelectEvent on submission', async () => {
    vi.mocked(client.createChatEvent).mockResolvedValueOnce({
      event_id: 'evt-new-123',
      status: 'created',
    } as never);

    renderWithProviders(<WorkspaceEmptyState onSelectEvent={mockOnSelectEvent} />);

    const input = screen.getByPlaceholderText(/message|ask|prompt|instruct/i);
    fireEvent.change(input, { target: { value: 'Diagnose memory leak' } });
    fireEvent.keyDown(input, { key: 'Enter', code: 'Enter' });

    expect(client.createChatEvent).toHaveBeenCalledWith(
      'Diagnose memory leak',
      'general'
    );
  });

  const submit = (text: string) => {
    const input = screen.getByPlaceholderText(/message|ask|prompt|instruct/i);
    fireEvent.change(input, { target: { value: text } });
    fireEvent.keyDown(input, { key: 'Enter', code: 'Enter' });
  };

  it('delegates selection AND navigation to onSelectEvent: called once, no duplicate navigate()', async () => {
    vi.mocked(client.createChatEvent).mockResolvedValueOnce({ event_id: 'evt-new-123', status: 'created' } as never);
    renderWithProviders(<WorkspaceEmptyState onSelectEvent={mockOnSelectEvent} />);

    submit('Diagnose memory leak');

    await waitFor(() => expect(mockOnSelectEvent).toHaveBeenCalledTimes(1));
    expect(mockOnSelectEvent).toHaveBeenCalledWith('evt-new-123');
    expect(navigateMock).not.toHaveBeenCalled();
  });

  it('navigates directly to /workspace/:id only when onSelectEvent is not provided', async () => {
    vi.mocked(client.createChatEvent).mockResolvedValueOnce({ event_id: 'evt/new 1', status: 'created' } as never);
    renderWithProviders(<WorkspaceEmptyState />);

    submit('Diagnose memory leak');

    await waitFor(() => expect(navigateMock).toHaveBeenCalledTimes(1));
    expect(navigateMock).toHaveBeenCalledWith('/workspace/evt%2Fnew%201');
  });

  it('T-1: Shift+Enter in cold-boot textarea does not submit; Enter submits multi-line prompt', async () => {
    vi.mocked(client.createChatEvent).mockResolvedValueOnce({
      event_id: 'evt-multiline-1',
      status: 'created',
    } as never);

    renderWithProviders(<WorkspaceEmptyState onSelectEvent={mockOnSelectEvent} />);

    const input = screen.getByPlaceholderText(/message|ask|prompt|instruct/i);
    expect(input.tagName).toBe('TEXTAREA');

    fireEvent.change(input, { target: { value: 'Line 1\nLine 2' } });
    fireEvent.keyDown(input, { key: 'Enter', code: 'Enter', shiftKey: true });
    expect(client.createChatEvent).not.toHaveBeenCalled();

    fireEvent.keyDown(input, { key: 'Enter', code: 'Enter', shiftKey: false });
    await waitFor(() => {
      expect(client.createChatEvent).toHaveBeenCalledWith('Line 1\nLine 2', 'general');
      expect(mockOnSelectEvent).toHaveBeenCalledWith('evt-multiline-1');
    });
  });

  it('T-3: attaching a valid file enables submit with empty prompt and sends attachments in createChatEvent', async () => {
    vi.mocked(client.createChatEvent).mockResolvedValueOnce({
      event_id: 'evt-att-1',
      status: 'created',
    } as never);

    const { container } = renderWithProviders(<WorkspaceEmptyState onSelectEvent={mockOnSelectEvent} />);

    expect(screen.getByRole('button', { name: 'Attach files' })).toBeInTheDocument();
    const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement | null;
    expect(fileInput).not.toBeNull();

    const logFile = new File(['pod crash log'], 'pod.log', { type: 'text/plain' });
    fireEvent.change(fileInput!, { target: { files: [logFile] } });

    await waitFor(() => {
      expect(screen.getByText('pod.log')).toBeInTheDocument();
    });

    const submitBtn = container.querySelector('button[type="submit"]') as HTMLButtonElement;
    expect(submitBtn).not.toBeDisabled();
    fireEvent.click(submitBtn);

    await waitFor(() => {
      expect(client.createChatEvent).toHaveBeenCalledWith(
        '',
        'general',
        undefined,
        {
          attachments: [
            expect.objectContaining({
              name: 'pod.log',
              kind: 'text',
              text_content: 'pod crash log',
            }),
          ],
        }
      );
      expect(mockOnSelectEvent).toHaveBeenCalledWith('evt-att-1');
    });
  });

  it('T-8: short paste stays inline while > 150 lines or > 8 KB plain-text paste auto-attaches pasted-snippet-1.txt', async () => {
    renderWithProviders(<WorkspaceEmptyState onSelectEvent={mockOnSelectEvent} />);
    const input = screen.getByPlaceholderText(/message|ask|prompt|instruct/i);
    expect(input.tagName).toBe('TEXTAREA');

    const smallPaste = new Event('paste', { bubbles: true, cancelable: true }) as unknown as ClipboardEvent;
    Object.defineProperty(smallPaste, 'clipboardData', {
      value: {
        getData: (mime: string) => (mime === 'text/plain' ? 'short inline snippet' : ''),
        items: [],
        files: [],
      },
    });
    fireEvent(input, smallPaste);
    expect(screen.queryByLabelText('Remove pasted-snippet-1.txt')).toBeNull();

    const largeLines = Array.from({ length: 151 }, (_, i) => `line-${i + 1}`).join('\n');
    const largePaste = new Event('paste', { bubbles: true, cancelable: true }) as unknown as ClipboardEvent;
    Object.defineProperty(largePaste, 'clipboardData', {
      value: {
        getData: (mime: string) => (mime === 'text/plain' ? largeLines : ''),
        items: [],
        files: [],
      },
    });
    fireEvent(input, largePaste);

    await waitFor(() => {
      expect(screen.getByText('pasted-snippet-1.txt')).toBeInTheDocument();
      expect(screen.getByLabelText('Remove pasted-snippet-1.txt')).toBeInTheDocument();
    });
  });

  it('C9-4: After submitting a prompt, textarea is cleared and Enter again does not invoke createChatEvent a second time', async () => {
    vi.mocked(client.createChatEvent).mockResolvedValue({
      event_id: 'evt-clear-1',
      status: 'created',
    } as never);

    renderWithProviders(<WorkspaceEmptyState onSelectEvent={mockOnSelectEvent} />);

    const input = screen.getByPlaceholderText(/message|ask|prompt|instruct/i) as HTMLTextAreaElement;
    fireEvent.change(input, { target: { value: 'First prompt' } });
    fireEvent.keyDown(input, { key: 'Enter', code: 'Enter' });

    await waitFor(() => {
      expect(client.createChatEvent).toHaveBeenCalledWith('First prompt', 'general');
      expect(input.value).toBe('');
    });

    vi.mocked(client.createChatEvent).mockClear();
    
    // Press enter again
    fireEvent.keyDown(input, { key: 'Enter', code: 'Enter' });
    expect(client.createChatEvent).not.toHaveBeenCalled();
  });
});
