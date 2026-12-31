// BlackBoard/ui/src/components/ChatInput.tsx
// @ai-rules:
// 1. [Pattern]: Dual send path -- WS user_message when connected, REST otherwise. eventId is always
//    threaded through so the REST fallback appends to the selected event instead of creating a new one.
// 2. [Pattern]: Shared multi-file/paste/drag attachment state via useComposerAttachments().
// 3. [Constraint]: wsSend is optional; falls back to useChat REST when not available. Preserve exact 4-arg sendMessage arity when attachments are empty.
// 4. [Pattern]: Per-event draft isolation via draftsRef Map<string, Draft>. On eventId change,
//    saves current message and attachments to the old event's draft and restores the new event's draft.
// 5. [Pattern]: Step 9 resilience -- captures lastSubmissionRef on send, listens to WS error envelopes
//    via useWSMessage, restores draft non-clobbering on error, and renders dismissible alert banner.
// 6. [Pattern]: VMER-2983 -- WS event_created{followup_from === eventId} (reply to a CLOSED event) and REST
//    followup_created both hand the new follow-up id to onEventCreated (caller navigates).
/**
 * Event-aware chat input with multi-file attachment, smart paste, and resilient error feedback.
 * Handles both "reply to event" (WS) and "create new event" (REST) modes.
 */
import { useState, useRef, useCallback, type FormEvent, type KeyboardEvent } from 'react';
import { Send, Loader2, AlertCircle, Paperclip, X } from 'lucide-react';
import { useChat, useEventDocument } from '../hooks';
import type { TurnAttachment } from '../api/types';
import { useResizablePanel } from '../hooks/useResizablePanel';
import { useComposerAttachments } from '../hooks/useComposerAttachments';
import { useWSMessage } from '../contexts/WebSocketContext';
import AttachmentTray from './AttachmentTray';

interface ChatInputProps {
  eventId?: string | null;
  wsSend?: (msg: object) => void;
  hideReplyBadge?: boolean;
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

function ChatInput({ eventId, wsSend, hideReplyBadge, onEventCreated }: ChatInputProps) {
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
    if (!trimmed && attachments.length === 0) return;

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

  return (
    <form
      ref={formRef}
      onSubmit={handleSubmit}
      {...dragHandlers}
      style={{
        flexShrink: 0, display: 'flex', flexDirection: 'column', minHeight: formHeight,
        ...(isDragging ? { outline: '2px solid #3b82f6', outlineOffset: -2 } : {}),
      }}
    >
      {/* Top-edge resize handle (drag up to expand) */}
      <div className={`flex-shrink-0 flex items-center justify-center cursor-row-resize group ${isResizing ? 'bg-accent/20' : ''}`}
        style={{ height: 6, borderTop: '1px solid #334155' }}
        onMouseDown={startResize}>
        <div className={`h-0.5 w-12 rounded-full transition-colors ${isResizing ? 'bg-accent' : 'bg-border group-hover:bg-accent/60'}`} />
      </div>

      <div style={{ flex: 1, display: 'flex', flexDirection: 'column', padding: '6px 12px 12px' }}>
        {/* Error Alert Banner */}
        {activeError && (
          <div style={{
            display: 'flex', alignItems: 'center', justifyContent: 'space-between',
            padding: '6px 10px', marginBottom: 6, borderRadius: 6,
            background: '#ef444415', border: '1px solid #ef444440',
            color: '#f87171', fontSize: 12, flexShrink: 0,
          }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6, minWidth: 0 }}>
              <AlertCircle className="w-4 h-4 flex-shrink-0" />
              <span className="truncate">{activeError}</span>
            </div>
            <button
              type="button"
              onClick={() => { setErrorMessage(null); setAttachmentError(null); }}
              style={{ background: 'transparent', border: 'none', color: '#f87171', cursor: 'pointer', padding: '0 4px', display: 'flex', alignItems: 'center' }}
              aria-label="Dismiss error"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        )}

        {/* Event context indicator */}
        {eventId && !hideReplyBadge && (
          <div style={{
            display: 'flex', alignItems: 'center', gap: 6, marginBottom: 6, flexShrink: 0,
            padding: '4px 10px', borderRadius: 6,
            background: '#3b82f615', border: '1px solid #3b82f630',
          }}>
            <span style={{ width: 6, height: 6, borderRadius: '50%', background: '#3b82f6', flexShrink: 0 }} />
            <span style={{ fontSize: 12, color: '#93c5fd', fontWeight: 600 }}>Replying to</span>
            <span style={{ fontSize: 12, color: '#64748b', fontFamily: 'monospace' }}>{eventId.slice(0, 16)}</span>
          </div>
        )}
        {isWaitingApproval && (
          <div style={{ display: 'flex', gap: 8, flexShrink: 0, alignItems: 'center', justifyContent: 'center', marginBottom: 8 }}>
            <button
              type="button"
              onClick={() => document.querySelector('[data-pending-approval="true"]')?.scrollIntoView({ behavior: 'smooth', block: 'center' })}
              style={{ padding: '8px 16px', background: '#3b82f6', color: '#fff', border: 'none', borderRadius: 8, cursor: 'pointer', fontWeight: 600 }}
            >
              Pending decision above — select an option or Write-in ↑
            </button>
          </div>
        )}
        <AttachmentTray attachments={attachments} onRemove={removeAttachment} />
        <div style={{ display: 'flex', gap: 8, flex: 1, minHeight: 0 }}>
          <input
            ref={fileInputRef}
            type="file"
            multiple
            style={{ display: 'none' }}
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
            style={{
              background: '#1e293b', color: '#94a3b8', border: '1px solid #334155',
              padding: '8px 10px', borderRadius: 8, cursor: 'pointer',
              display: 'flex', alignItems: 'center', justifyContent: 'center', alignSelf: 'flex-end',
            }}
            title="Attach files"
          >
            <Paperclip className="w-4 h-4" />
          </button>
          <textarea
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            onKeyDown={handleKeyDown}
            onPaste={(e) => void handlePaste(e)}
            placeholder={eventId ? 'Reply to event... (Ctrl+V to paste screenshot)' : 'Ask the Brain...'}
            style={{
              flex: 1, minHeight: 52, background: '#1e293b', border: '1px solid #334155',
              borderRadius: 8, padding: '8px 12px', color: '#e2e8f0', fontSize: 14,
              resize: 'none', overflow: 'auto',
              fontFamily: 'inherit', lineHeight: '1.4',
            }}
            disabled={isPending || isWaitingApproval}
          />
          <button
            type="submit"
            disabled={(!message.trim() && attachments.length === 0) || isPending || isWaitingApproval}
            style={{
              background: '#3b82f6', color: '#fff', border: 'none',
              padding: '8px 12px', borderRadius: 8, cursor: 'pointer',
              opacity: isPending ? 0.5 : 1, display: 'flex', alignItems: 'center',
              justifyContent: 'center', alignSelf: 'flex-end',
            }}
            title="Send (Enter)"
          >
            {isPending ? (
              <Loader2 className="w-5 h-5 animate-spin" />
            ) : (
              <Send className="w-5 h-5" />
            )}
          </button>
        </div>
      </div>
    </form>
  );
}

export default ChatInput;
