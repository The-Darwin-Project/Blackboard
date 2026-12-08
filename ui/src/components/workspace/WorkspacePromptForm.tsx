// BlackBoard/ui/src/components/workspace/WorkspacePromptForm.tsx
// @ai-rules:
// 1. [Pattern]: Controlled component; the parent owns prompt text, attachments, and submission state.
// 2. [Constraint]: <= 100 lines. Enter submits (unless Shift+Enter or IME composing / keyCode 229).
/**
 * Multi-line prompt composer with file/paste/drag attachments for cold-boot Workspace perspective.
 */
import { useEffect, useRef, type ClipboardEvent, type DragEvent, type FormEvent, type KeyboardEvent } from 'react';
import { AlertCircle, Loader2, Paperclip, Send, X } from 'lucide-react';
import type { TurnAttachment } from '../../api/types';
import AttachmentTray from '../AttachmentTray';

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
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const canSubmit = (Boolean(prompt.trim()) || attachments.length > 0) && !isSubmitting;

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(Math.max(el.scrollHeight, 56), 240)}px`;
  }, [prompt]);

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
    <form onSubmit={handleSubmit} {...dragHandlers} className="w-full max-w-2xl">
      <div className={`rounded-xl bg-bg-secondary border p-3 transition-colors shadow-inner ${isDragging ? 'border-accent ring-1 ring-accent/40' : 'border-border focus-within:border-accent'}`}>
        {attachmentError && (
          <div className="mb-2 flex items-center justify-between gap-2 rounded-lg border border-rose-800/50 bg-rose-950/40 px-2.5 py-1.5 text-xs text-rose-300">
            <span className="flex items-center gap-1.5 truncate"><AlertCircle size={14} className="shrink-0" />{attachmentError}</span>
            <button type="button" aria-label="Dismiss error" onClick={onDismissAttachmentError} className="shrink-0 rounded p-0.5 hover:bg-rose-900/50 cursor-pointer"><X size={13} /></button>
          </div>
        )}
        <AttachmentTray attachments={attachments} onRemove={(idx) => onRemoveAttachment?.(idx)} />
        <textarea
          ref={textareaRef}
          rows={2}
          value={prompt}
          onChange={(e) => onChangePrompt(e.target.value)}
          onKeyDown={handleKeyDown}
          onPaste={onPaste}
          placeholder="Instruct the swarm or enter prompt..."
          disabled={isSubmitting}
          className="w-full min-h-[56px] max-h-[240px] resize-none bg-transparent text-sm text-text-primary placeholder-text-muted focus:outline-none overflow-y-auto"
        />
        <div className="mt-2 flex items-center justify-between">
          <input ref={fileInputRef} type="file" multiple className="hidden" onChange={(e) => { if (e.target.files?.length) onAddFiles?.(e.target.files); e.target.value = ''; }} />
          <button type="button" aria-label="Attach files" disabled={isSubmitting} onClick={() => fileInputRef.current?.click()} className="p-1.5 rounded-lg text-text-muted hover:text-text-primary hover:bg-bg-tertiary disabled:opacity-30 transition-colors cursor-pointer">
            <Paperclip size={16} />
          </button>
          <button type="submit" disabled={!canSubmit} className="p-2 rounded-lg bg-accent text-white hover:bg-accent/90 disabled:opacity-30 disabled:hover:bg-accent transition-all cursor-pointer">
            {isSubmitting ? <Loader2 size={16} className="animate-spin" /> : <Send size={16} />}
          </button>
        </div>
      </div>
    </form>
  );
}
