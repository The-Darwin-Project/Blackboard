// BlackBoard/ui/src/components/ChatInput.tsx
// @ai-rules:
// 1. [Pattern]: Dual send path -- WS user_message when connected, REST otherwise. eventId is always
//    threaded through so the REST fallback appends to the selected event instead of creating a new one.
// 2. [Pattern]: Shared multi-file/paste/drag attachment state via useComposerAttachments().
// 3. [Constraint]: wsSend is optional; falls back to useChat REST when not available. Preserve exact 4-arg sendMessage arity when attachments are empty.
// 4. [Pattern]: Per-event text draft isolation via render-time Map reset; attachments isolated per draftKey inside useComposerAttachments.
// 5. [Pattern]: Step 9 resilience -- captures lastSubmissionRef on send, listens to WS error envelopes
//    via useWSMessage, restores draft non-clobbering on error, and renders dismissible alert banner.
// 6. [Pattern]: VMER-2983 -- WS event_created{followup_from === eventId} (reply to a CLOSED event) and REST
//    followup_created both hand the new follow-up id to onEventCreated (caller navigates).
// 7. [Pattern]: variant="floating" consumes shared FloatingComposerCard without top resize bar or duplicate waiting-approval button.
/**
 * Event-aware chat input with multi-file attachment, smart paste, and resilient error feedback.
 * Supports both 'ops' (vertically resizable slab) and 'floating' (Antigravity rounded card) variants.
 */
import { useState, useRef, useCallback, type FormEvent, type KeyboardEvent } from 'react';
import { Send, Loader2, AlertCircle, Paperclip, X } from 'lucide-react';
import { useChat, useEventDocument } from '../hooks';
import type { TurnAttachment } from '../api/types';
import { useResizablePanel } from '../hooks/useResizablePanel';
import { useComposerAttachments } from '../hooks/useComposerAttachments';
import { useWSMessage } from '../contexts/WebSocketContext';
import AttachmentTray from './AttachmentTray';
import FloatingComposerCard from './ui/FloatingComposerCard';

interface ChatInputProps {
  eventId?: string | null;
  wsSend?: (msg: object) => void;
  hideReplyBadge?: boolean;
  variant?: 'ops' | 'floating';
  onEventCreated?: (eventId: string) => void;
}

interface LastSubmission {
  text: string;
  attachments: TurnAttachment[];
  eventId: string | null;
  timestamp: number;
}

const MIN_INPUT_HEIGHT = 80;
const MAX_INPUT_HEIGHT = 400;
const DEFAULT_INPUT_HEIGHT = 120;
const MAX_DRAFTS = 20;
const NEW_EVENT_DRAFT_KEY = '__new__';

function deriveStatusLabel(status: string | undefined, isPending: boolean): string {
  if (isPending) return 'Sending…';
  if (status === 'closed') return 'FRIDAY • Closed (Follow-up)';
  if (status === 'deferred') return 'FRIDAY • Deferred';
  if (status === 'waiting_approval') return 'FRIDAY • Waiting approval';
  return 'FRIDAY • Active';
}

function ChatInput({ eventId, wsSend, hideReplyBadge, variant = 'ops', onEventCreated }: ChatInputProps) {
  const isFloating = variant === 'floating';
  const draftKey = eventId || NEW_EVENT_DRAFT_KEY;
  const { data: eventDoc } = useEventDocument(eventId ?? null);
  const isWaitingApproval = Boolean(eventId) && eventDoc?.status === 'waiting_approval';
  const [message, setMessage] = useState('');
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const { sendMessage, isPending } = useChat(wsSend, onEventCreated);
  const {
    attachments, setAttachments, error: attachmentError, setError: setAttachmentError,
    isDragging, addFiles, removeAttachment, clearAttachments, handlePaste, dragHandlers,
  } = useComposerAttachments(draftKey);
  const [drafts, setDrafts] = useState<Map<string, string>>(() => new Map());
  const [prevDraftKey, setPrevDraftKey] = useState(draftKey);
  const lastSubmissionRef = useRef<LastSubmission | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Per-event text draft isolation during render (pure state; attachments are isolated per draftKey in useComposerAttachments).
  if (prevDraftKey !== draftKey) {
    const nextDrafts = new Map(drafts);
    nextDrafts.delete(prevDraftKey);
    if (message.trim()) {
      nextDrafts.set(prevDraftKey, message);
      if (nextDrafts.size > MAX_DRAFTS) {
        const oldest = nextDrafts.keys().next().value;
        if (oldest !== undefined) nextDrafts.delete(oldest);
      }
    }
    setDrafts(nextDrafts);
    setPrevDraftKey(draftKey);
    setMessage(nextDrafts.get(draftKey) ?? '');
    setErrorMessage(null);
    setAttachmentError(null);
  }

  // Listen for WS error envelopes (Step 9)
  useWSMessage(useCallback((msg) => {
    if (msg.type === 'event_created' && eventId && msg.followup_from === eventId && typeof msg.event_id === 'string') {
      onEventCreated?.(msg.event_id);
      return;
    }
    if (msg.type !== 'error') return;
    if (msg.event_id && msg.event_id !== eventId) return;

    console.warn('[ChatInput] Received error envelope:', msg);
    const errText = typeof msg.message === 'string' ? msg.message : 'Message rejected by server';
    setErrorMessage(errText);
    if (msg.kind === 'sha_drift' || msg.kind === 'sha_unresolvable' || msg.kind === 'closed') return;

    const lastSub = lastSubmissionRef.current;
    if (lastSub && (!lastSub.eventId || lastSub.eventId === eventId)) {
      setMessage((cur) => cur.trim() ? cur : lastSub.text);
      setAttachments((cur) => cur.length > 0 ? cur : lastSub.attachments);
    }
  }, [eventId, setAttachments, onEventCreated]));

  const { size: formHeight, isResizing, startResize, panelRef: formRef } = useResizablePanel<HTMLFormElement>({
    direction: 'vertical', min: MIN_INPUT_HEIGHT, max: MAX_INPUT_HEIGHT, defaultSize: DEFAULT_INPUT_HEIGHT,
  });

  const submitMessage = () => {
    const trimmed = message.trim();
    if ((!trimmed && attachments.length === 0) || isPending || isWaitingApproval) return;

    lastSubmissionRef.current = {
      text: trimmed,
      attachments,
      eventId: eventId || null,
      timestamp: Date.now(),
    };

    setDrafts((prev) => {
      if (!prev.has(draftKey)) return prev;
      const next = new Map(prev);
      next.delete(draftKey);
      return next;
    });
    setErrorMessage(null);
    setAttachmentError(null);

    const firstImage = attachments.find((a) => a.kind === 'image')?.data_url ?? undefined;
    if (eventId && wsSend) {
      wsSend({
        type: 'user_message',
        event_id: eventId,
        message: trimmed,
        ...(firstImage ? { image: firstImage } : {}),
        ...(attachments.length > 0 ? { attachments } : {}),
      });
    } else if (attachments.length === 0) {
      sendMessage(trimmed, undefined, undefined, eventId || undefined);
    } else {
      sendMessage(trimmed, undefined, firstImage, eventId || undefined, attachments);
    }
    setMessage('');
    clearAttachments();
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    submitMessage();
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing && e.keyCode !== 229) {
      e.preventDefault();
      submitMessage();
    }
  };

  const activeError = errorMessage ?? attachmentError;
  const canSubmit = (Boolean(message.trim()) || attachments.length > 0) && !isPending && !isWaitingApproval;
  const statusLabel = deriveStatusLabel(eventDoc?.status, isPending);

  const scrollToPending = () => {
    document.querySelector('[data-pending-approval="true"]')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
  };

  if (isFloating) {
    const statusPill = isWaitingApproval && !isPending ? (
      <button
        type="button"
        onClick={scrollToPending}
        className="inline-flex items-center rounded-full bg-amber-950/60 border border-amber-500/40 hover:bg-amber-900/60 px-2.5 py-0.5 text-xs text-amber-200 transition-colors cursor-pointer"
      >
        {statusLabel}
      </button>
    ) : (
      <span className="inline-flex items-center rounded-full bg-bg-tertiary/70 px-2.5 py-0.5 text-xs text-text-secondary">
        {statusLabel}
      </span>
    );
    return (
      <FloatingComposerCard
        formRef={formRef}
        className="flex-shrink-0 w-full max-w-3xl mx-auto px-4 pb-3 pt-1"
        value={message}
        onChange={setMessage}
        onKeyDown={handleKeyDown}
        onSubmit={handleSubmit}
        onPaste={(e) => void handlePaste(e)}
        placeholder={eventId ? 'Reply to event... (Ctrl+V to paste screenshot)' : 'Ask the Brain...'}
        textareaLabel="Message"
        submitLabel="Send message"
        disabled={isPending || isWaitingApproval}
        canSubmit={canSubmit}
        isSubmitting={isPending}
        attachments={attachments}
        onRemoveAttachment={removeAttachment}
        onAddFiles={(files) => void addFiles(files)}
        error={activeError}
        onDismissError={() => { setErrorMessage(null); setAttachmentError(null); }}
        isDragging={isDragging}
        dragHandlers={dragHandlers}
        statusPill={statusPill}
      />
    );
  }

  return (
    <form
      ref={formRef}
      onSubmit={handleSubmit}
      {...dragHandlers}
      className={`flex-shrink-0 flex flex-col ${isDragging ? 'outline-2 outline-accent -outline-offset-2' : ''}`}
      style={{ minHeight: formHeight }}
    >
      {/* Top-edge resize handle (drag up to expand) */}
      <div
        className={`flex-shrink-0 h-1.5 border-t border-border flex items-center justify-center cursor-row-resize group ${isResizing ? 'bg-accent/20' : ''}`}
        onMouseDown={startResize}
      >
        <div className={`h-0.5 w-12 rounded-full transition-colors ${isResizing ? 'bg-accent' : 'bg-border group-hover:bg-accent/60'}`} />
      </div>

      <div className="flex-1 flex flex-col px-3 pt-1.5 pb-3">
        {activeError && (
          <div
            role="alert"
            className="flex items-center justify-between gap-2 px-2.5 py-1.5 mb-2 rounded-lg bg-rose-950/50 border border-rose-500/40 text-rose-200 text-xs flex-shrink-0"
          >
            <div className="flex items-center gap-1.5 min-w-0">
              <AlertCircle className="w-4 h-4 flex-shrink-0" />
              <span className="truncate">{activeError}</span>
            </div>
            <button
              type="button"
              onClick={() => { setErrorMessage(null); setAttachmentError(null); }}
              className="bg-transparent border-0 text-rose-200 cursor-pointer p-0.5 flex items-center rounded hover:bg-rose-900/50"
              aria-label="Dismiss error"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        )}

        {/* Event context indicator */}
        {eventId && !hideReplyBadge && (
          <div className="flex items-center gap-1.5 mb-1.5 flex-shrink-0 px-2.5 py-1 rounded-md bg-accent/10 border border-accent/25">
            <span className="w-1.5 h-1.5 rounded-full bg-accent flex-shrink-0" />
            <span className="text-xs text-accent-text font-semibold">Replying to</span>
            <span className="text-xs text-text-muted font-mono">{eventId.slice(0, 16)}</span>
          </div>
        )}
        {isWaitingApproval && (
          <div className="flex gap-2 flex-shrink-0 items-center justify-center mb-2">
            <button
              type="button"
              onClick={scrollToPending}
              className="px-4 py-2 bg-accent-strong hover:bg-indigo-700 text-text-primary border-0 rounded-lg cursor-pointer font-semibold text-xs transition-colors"
            >
              Pending decision above — select an option or Write-in ↑
            </button>
          </div>
        )}
        <AttachmentTray attachments={attachments} onRemove={removeAttachment} />
        <div className="flex gap-2 flex-1 min-h-0">
          <input
            ref={fileInputRef}
            type="file"
            multiple
            className="hidden"
            onChange={(e) => {
              if (e.target.files?.length) void addFiles(e.target.files);
              e.target.value = '';
            }}
          />
          <button
            type="button"
            aria-label="Attach files"
            disabled={isPending || isWaitingApproval}
            onClick={() => fileInputRef.current?.click()}
            className="bg-bg-secondary text-text-secondary border border-border hover:text-text-primary hover:border-accent/40 px-2.5 py-2 rounded-lg cursor-pointer flex items-center justify-center self-end disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
            title="Attach files"
          >
            <Paperclip className="w-4 h-4" />
          </button>
          <textarea
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            onKeyDown={handleKeyDown}
            onPaste={(e) => void handlePaste(e)}
            aria-label="Message"
            placeholder={eventId ? 'Reply to event... (Ctrl+V to paste screenshot)' : 'Ask the Brain...'}
            className="flex-1 min-h-[52px] bg-bg-secondary border border-border rounded-lg px-3 py-2 text-text-primary placeholder-text-muted text-sm resize-none overflow-auto leading-[1.4] focus:outline-none focus:border-accent disabled:opacity-50"
            disabled={isPending || isWaitingApproval}
          />
          <button
            type="submit"
            aria-label="Send message"
            disabled={!canSubmit}
            className="bg-accent-strong hover:bg-accent text-text-primary border-0 px-3 py-2 rounded-lg cursor-pointer disabled:opacity-30 disabled:cursor-not-allowed flex items-center justify-center self-end transition-colors"
            title="Send (Enter)"
          >
            {isPending ? <Loader2 className="w-5 h-5 animate-spin" /> : <Send className="w-5 h-5" />}
          </button>
        </div>
      </div>
    </form>
  );
}

export default ChatInput;
