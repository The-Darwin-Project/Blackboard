// BlackBoard/ui/src/components/workspace/__tests__/workspace-prompt-form.test.tsx
// @ai-rules:
// 1. [Pattern]: 4-layer ATDD executable spec for WorkspacePromptForm (T-1, T-2, T-3, T-8).
// 2. [Constraint]: Do not import @testing-library/jest-dom; use matchers registered in testSetup.ts only.
import type { ComponentProps } from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import WorkspacePromptForm from '../WorkspacePromptForm';
import type { TurnAttachment } from '../../../api/types';

// =============================================================================
// Layer 2 / Layer 3 Helpers (Domain DSL & RTL Protocol Driver)
// =============================================================================

type ExtendedPromptFormProps = ComponentProps<typeof WorkspacePromptForm> & {
  attachments?: TurnAttachment[];
  attachmentError?: string | null;
  isDragging?: boolean;
  onAddFiles?: (files: FileList | File[]) => void;
  onRemoveAttachment?: (index: number) => void;
  onDismissAttachmentError?: () => void;
  onPaste?: (e: React.ClipboardEvent<HTMLTextAreaElement>) => void;
  dragHandlers?: {
    onDragEnter: (e: React.DragEvent) => void;
    onDragOver: (e: React.DragEvent) => void;
    onDragLeave: (e: React.DragEvent) => void;
    onDrop: (e: React.DragEvent) => void;
  };
};

function renderPromptForm(overrides: Partial<ExtendedPromptFormProps> = {}) {
  const props: ExtendedPromptFormProps = {
    prompt: '',
    isSubmitting: false,
    onChangePrompt: vi.fn(),
    onSubmitPrompt: vi.fn(),
    ...overrides,
  };
  const view = render(<WorkspacePromptForm {...props} />);
  return { ...view, props };
}

function getPromptInput() {
  return screen.getByPlaceholderText(/message|ask|prompt|instruct/i);
}

function makeTextAttachment(name = 'trace.log'): TurnAttachment {
  return {
    name,
    mime_type: 'text/plain',
    kind: 'text',
    size_bytes: 120,
    text_content: 'error trace line\n',
  };
}

// =============================================================================
// Layer 1 Scenarios
// =============================================================================

describe('WorkspacePromptForm (T-1, T-2, T-3, T-8)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('T-1: Given WorkspacePromptForm, When rendered, Then it uses a multi-line textarea, preserves Shift+Enter, and submits on plain Enter', () => {
    const onSubmitPrompt = vi.fn();
    renderPromptForm({
      prompt: 'Line 1\nLine 2',
      onSubmitPrompt,
    });

    const input = getPromptInput();
    expect(input.tagName).toBe('TEXTAREA');

    fireEvent.keyDown(input, { key: 'Enter', code: 'Enter', shiftKey: true });
    expect(onSubmitPrompt).not.toHaveBeenCalled();

    fireEvent.keyDown(input, { key: 'Enter', code: 'Enter', shiftKey: false });
    expect(onSubmitPrompt).toHaveBeenCalledTimes(1);
    expect(onSubmitPrompt).toHaveBeenCalledWith('Line 1\nLine 2');
  });

  it('T-2: Given an active IME composition session, When Enter is pressed with isComposing or keyCode 229, Then prompt is not submitted', () => {
    const onSubmitPrompt = vi.fn();
    renderPromptForm({
      prompt: '日本語入力',
      onSubmitPrompt,
    });

    const input = getPromptInput();
    const composingEvent = new KeyboardEvent('keydown', {
      key: 'Enter',
      code: 'Enter',
      isComposing: true,
      bubbles: true,
      cancelable: true,
    });
    fireEvent(input, composingEvent);
    expect(onSubmitPrompt).not.toHaveBeenCalled();

    fireEvent.keyDown(input, { key: 'Enter', code: 'Enter', keyCode: 229 });
    expect(onSubmitPrompt).not.toHaveBeenCalled();
  });

  it('T-3: Given attachments and empty prompt, When rendered, Then submit is enabled, picker/tray/remove work, and attachmentError is dismissible', () => {
    const onSubmitPrompt = vi.fn();
    const onAddFiles = vi.fn();
    const onRemoveAttachment = vi.fn();
    const onDismissAttachmentError = vi.fn();

    const { container } = renderPromptForm({
      prompt: '',
      attachments: [makeTextAttachment('trace.log')],
      attachmentError: 'Blocked .env file',
      onSubmitPrompt,
      onAddFiles,
      onRemoveAttachment,
      onDismissAttachmentError,
    });

    const attachBtn = screen.getByRole('button', { name: 'Attach files' });
    expect(attachBtn).toBeInTheDocument();

    const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement | null;
    expect(fileInput).not.toBeNull();
    expect(fileInput!.multiple).toBe(true);

    const logFile = new File(['hello'], 'app.log', { type: 'text/plain' });
    fireEvent.change(fileInput!, { target: { files: [logFile] } });
    expect(onAddFiles).toHaveBeenCalledTimes(1);

    expect(screen.getByText('trace.log')).toBeInTheDocument();
    const removeBtn = screen.getByRole('button', { name: 'Remove trace.log' });
    fireEvent.click(removeBtn);
    expect(onRemoveAttachment).toHaveBeenCalledWith(0);

    expect(screen.getByText('Blocked .env file')).toBeInTheDocument();
    const dismissBtn = screen.getByRole('button', { name: /dismiss/i });
    fireEvent.click(dismissBtn);
    expect(onDismissAttachmentError).toHaveBeenCalledTimes(1);

    const submitBtn = container.querySelector('button[type="submit"]') as HTMLButtonElement;
    expect(submitBtn).not.toBeDisabled();
    fireEvent.click(submitBtn);
    expect(onSubmitPrompt).toHaveBeenCalledWith('');
  });

  it('T-8: Given an onPaste handler, When pasting into the textarea, Then onPaste is invoked', () => {
    const onPaste = vi.fn();
    renderPromptForm({ onPaste });

    const input = getPromptInput();
    fireEvent.paste(input, {
      clipboardData: {
        getData: () => 'pasted text',
        items: [],
        files: [],
      },
    });

    expect(onPaste).toHaveBeenCalledTimes(1);
  });
});
