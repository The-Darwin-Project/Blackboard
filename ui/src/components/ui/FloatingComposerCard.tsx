// BlackBoard/ui/src/components/ui/FloatingComposerCard.tsx
// @ai-rules:
// 1. [Constraint]: <= 95L; shared rounded-2xl floating composer shell for WorkspacePromptForm and ChatInput(variant="floating").
// 2. [Accessibility]: Exposes aria-labels for textarea, Attach files, Dismiss error, and submit; alert role on error banner.
import { useEffect, useRef, type ClipboardEvent, type DragEvent, type FormEvent, type KeyboardEvent, type ReactNode, type Ref } from 'react';
import { AlertCircle, ArrowUp, Loader2, Paperclip, X } from 'lucide-react';
import type { TurnAttachment } from '../../api/types';
import AttachmentTray from '../AttachmentTray';

export interface FloatingComposerCardProps {
  value: string;
  onChange: (value: string) => void;
  onKeyDown: (e: KeyboardEvent<HTMLTextAreaElement>) => void;
  onSubmit: (e: FormEvent) => void;
  onPaste?: (e: ClipboardEvent<HTMLTextAreaElement>) => void;
  placeholder: string;
  textareaLabel: string;
  submitLabel: string;
  disabled?: boolean;
  canSubmit: boolean;
  isSubmitting?: boolean;
  attachments?: TurnAttachment[];
  onRemoveAttachment?: (index: number) => void;
  onAddFiles?: (files: FileList | File[]) => void;
  error?: string | null;
  onDismissError?: () => void;
  isDragging?: boolean;
  dragHandlers?: {
    onDragEnter: (e: DragEvent) => void;
    onDragOver: (e: DragEvent) => void;
    onDragLeave: (e: DragEvent) => void;
    onDrop: (e: DragEvent) => void;
  };
  statusPill: ReactNode;
  formRef?: Ref<HTMLFormElement>;
  className?: string;
}

export default function FloatingComposerCard({
  value, onChange, onKeyDown, onSubmit, onPaste, placeholder, textareaLabel, submitLabel,
  disabled = false, canSubmit, isSubmitting = false, attachments = [], onRemoveAttachment,
  onAddFiles, error, onDismissError, isDragging = false, dragHandlers, statusPill,
  formRef, className = 'w-full max-w-3xl text-left',
}: FloatingComposerCardProps) {
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(Math.max(el.scrollHeight, 56), 240)}px`;
  }, [value]);

  return (
    <form ref={formRef} onSubmit={onSubmit} {...dragHandlers} className={className}>
      <div className={`rounded-2xl bg-bg-secondary/90 border p-3 shadow-lg transition-colors ${isDragging ? 'border-accent ring-1 ring-accent/40' : 'border-border/80 focus-within:border-accent'}`}>
        {error && (
          <div role="alert" className="mb-2 flex items-center justify-between gap-2 rounded-lg border border-rose-500/40 bg-rose-950/50 px-2.5 py-1.5 text-xs text-rose-200">
            <span className="flex items-center gap-1.5 min-w-0"><AlertCircle size={14} className="shrink-0" /><span className="truncate">{error}</span></span>
            <button type="button" aria-label="Dismiss error" onClick={onDismissError} className="shrink-0 rounded p-0.5 hover:bg-rose-900/50 cursor-pointer"><X size={13} /></button>
          </div>
        )}
        <AttachmentTray attachments={attachments} onRemove={(idx) => onRemoveAttachment?.(idx)} />
        <textarea
          ref={textareaRef} rows={2} aria-label={textareaLabel} value={value}
          onChange={(e) => onChange(e.target.value)} onKeyDown={onKeyDown} onPaste={onPaste}
          placeholder={placeholder} disabled={disabled}
          className="w-full min-h-[56px] max-h-[240px] resize-none bg-transparent text-sm text-text-primary placeholder-text-muted focus:outline-none overflow-y-auto disabled:opacity-50"
        />
        <div className="mt-2 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 min-w-0">
            <input ref={fileInputRef} type="file" multiple className="hidden" onChange={(e) => { if (e.target.files?.length) onAddFiles?.(e.target.files); e.target.value = ''; }} />
            <button type="button" aria-label="Attach files" title="Attach files" disabled={disabled} onClick={() => fileInputRef.current?.click()} className="p-1.5 rounded-full text-text-muted hover:text-text-primary hover:bg-bg-tertiary disabled:opacity-30 disabled:cursor-not-allowed transition-colors cursor-pointer shrink-0">
              <Paperclip size={16} />
            </button>
            {statusPill}
          </div>
          <button type="submit" aria-label={submitLabel} title="Send (Enter)" disabled={!canSubmit} className="p-2 rounded-full bg-accent-strong text-text-primary hover:bg-accent disabled:opacity-30 disabled:cursor-not-allowed transition-all cursor-pointer shrink-0">
            {isSubmitting ? <Loader2 size={16} className="animate-spin" /> : <ArrowUp size={16} />}
          </button>
        </div>
      </div>
    </form>
  );
}
