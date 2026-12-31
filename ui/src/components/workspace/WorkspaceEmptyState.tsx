// BlackBoard/ui/src/components/workspace/WorkspaceEmptyState.tsx
// @ai-rules:
// 1. [Constraint]: <= 100 lines. When onSelectEvent is provided it owns selection AND navigation; do not also call navigate().
// 2. [Pattern]: Preserve exact 2-arg createChatEvent(text, 'general') arity when attachments are empty.
/**
 * Cold-boot empty state for Agent Workspace when no session is selected.
 * Offers subtle starter chips and dispatches new sessions via POST /chat/ (createChatEvent).
 */
import { useState, useRef, useEffect } from 'react';
import { Bot } from 'lucide-react';
import { createChatEvent } from '../../api/client';
import { useOpsControlSafe } from '../../contexts/OpsStateContext';
import { useQueueInvalidation } from '../../hooks/useQueue';
import { useComposerAttachments } from '../../hooks/useComposerAttachments';
import WorkspaceStarterChips from './WorkspaceStarterChips';
import WorkspacePromptForm from './WorkspacePromptForm';
import { useSafeNavigate } from './useSafeNavigate';

interface WorkspaceEmptyStateProps {
  onSelectEvent?: (eventId: string) => void;
}

export default function WorkspaceEmptyState({ onSelectEvent }: WorkspaceEmptyStateProps) {
  const [prompt, setPrompt] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const isMountedRef = useRef(true);
  const opsControl = useOpsControlSafe();
  const navigate = useSafeNavigate();
  const { invalidateActive } = useQueueInvalidation();
  const {
    attachments, error: attachmentError, setError: setAttachmentError,
    isDragging, addFiles, removeAttachment, clearAttachments, handlePaste, dragHandlers,
  } = useComposerAttachments();

  useEffect(() => {
    isMountedRef.current = true;
    return () => { isMountedRef.current = false; };
  }, []);

  const handleStartSession = async (messageText: string) => {
    const trimmed = messageText.trim();
    if ((!trimmed && attachments.length === 0) || isSubmitting) return;
    setIsSubmitting(true);
    setError(null);
    try {
      const firstImage = attachments.find((a) => a.kind === 'image')?.data_url ?? undefined;
      const res = attachments.length === 0
        ? await createChatEvent(trimmed, 'general')
        : await createChatEvent(trimmed, 'general', undefined, {
            ...(firstImage ? { image: firstImage } : {}),
            attachments,
          });
      if (res?.event_id) {
        clearAttachments();
        setPrompt('');
        invalidateActive();
        if (onSelectEvent) onSelectEvent(res.event_id);
        else {
          opsControl?.selectEvent(res.event_id);
          navigate?.(`/workspace/${encodeURIComponent(res.event_id)}`);
        }
      }
    } catch (err: unknown) {
      if (isMountedRef.current) setError(err instanceof Error ? err.message : 'Failed to start session');
    } finally {
      if (isMountedRef.current) setIsSubmitting(false);
    }
  };

  return (
    <div className="flex-1 flex flex-col items-center justify-center px-6 py-8 text-center max-w-3xl mx-auto w-full h-full">
      <div className="w-12 h-12 rounded-2xl bg-accent/15 border border-accent/25 flex items-center justify-center mb-4 text-accent shadow-lg shadow-accent/10">
        <Bot size={26} />
      </div>
      <h1 className="text-2xl font-semibold text-text-primary tracking-tight mb-2">How can I help you today?</h1>
      <p className="text-sm text-text-muted mb-6 max-w-md">
        Pick a workflow or describe your objective to coordinate the swarm.
      </p>
      <WorkspaceStarterChips onSelectPrompt={setPrompt} disabled={isSubmitting} />
      <WorkspacePromptForm
        prompt={prompt}
        isSubmitting={isSubmitting}
        onChangePrompt={setPrompt}
        onSubmitPrompt={(p) => void handleStartSession(p)}
        attachments={attachments}
        attachmentError={attachmentError}
        isDragging={isDragging}
        onAddFiles={(files) => void addFiles(files)}
        onRemoveAttachment={removeAttachment}
        onDismissAttachmentError={() => setAttachmentError(null)}
        onPaste={(e) => void handlePaste(e)}
        dragHandlers={dragHandlers}
      />
      {error && <div role="alert" className="mt-3 text-xs text-rose-300 bg-rose-950/50 px-3 py-1.5 rounded-lg border border-rose-500/40">{error}</div>}
    </div>
  );
}
