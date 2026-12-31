// BlackBoard/ui/src/components/workspace/WorkspacePromptForm.tsx
// @ai-rules:
// 1. [Pattern]: Controlled floating composer; parent owns prompt text, attachments, and submission state.
// 2. [Constraint]: <= 100 lines. Enter submits (unless Shift+Enter or IME composing / keyCode 229).
/**
 * Floating Antigravity-style multi-line prompt composer built on FloatingComposerCard.
 */
import type { ClipboardEvent, DragEvent, FormEvent, KeyboardEvent } from 'react';
import type { TurnAttachment } from '../../api/types';
import FloatingComposerCard from '../ui/FloatingComposerCard';

interface WorkspacePromptFormProps {
  prompt: string;
  isSubmitting: boolean;
  onChangePrompt: (value: string) => void;
  onSubmitPrompt: (value: string) => void;
  attachments?: TurnAttachment[];
  attachmentError?: string | null;
  isDragging?: boolean;
  onAddFiles?: (files: FileList | File[]) => void;
  onRemoveAttachment?: (index: number) => void;
  onDismissAttachmentError?: () => void;
  onPaste?: (e: ClipboardEvent<HTMLTextAreaElement>) => void;
  dragHandlers?: {
    onDragEnter: (e: DragEvent) => void;
    onDragOver: (e: DragEvent) => void;
    onDragLeave: (e: DragEvent) => void;
    onDrop: (e: DragEvent) => void;
  };
}

export default function WorkspacePromptForm({
  prompt, isSubmitting, onChangePrompt, onSubmitPrompt,
  attachments = [], attachmentError, isDragging = false,
  onAddFiles, onRemoveAttachment, onDismissAttachmentError, onPaste, dragHandlers,
}: WorkspacePromptFormProps) {
  const canSubmit = (Boolean(prompt.trim()) || attachments.length > 0) && !isSubmitting;

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (canSubmit) onSubmitPrompt(prompt);
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing && e.keyCode !== 229) {
      e.preventDefault();
      if (canSubmit) onSubmitPrompt(prompt);
    }
  };

  return (
    <FloatingComposerCard
      value={prompt}
      onChange={onChangePrompt}
      onKeyDown={handleKeyDown}
      onSubmit={handleSubmit}
      onPaste={onPaste}
      placeholder="Instruct the swarm or enter prompt..."
      textareaLabel="Prompt"
      submitLabel="Send prompt"
      disabled={isSubmitting}
      canSubmit={canSubmit}
      isSubmitting={isSubmitting}
      attachments={attachments}
      onRemoveAttachment={onRemoveAttachment}
      onAddFiles={onAddFiles}
      error={attachmentError}
      onDismissError={onDismissAttachmentError}
      isDragging={isDragging}
      dragHandlers={dragHandlers}
      statusPill={
        <span className="inline-flex items-center rounded-full bg-bg-tertiary/70 px-2.5 py-0.5 text-xs text-text-secondary">
          FRIDAY • Workspace
        </span>
      }
    />
  );
}
