// ui/src/hooks/useComposerAttachments.ts
// @ai-rules:
// 1. [Constraint]: <= 100 lines. Shared attachment state for WorkspacePromptForm and ChatInput.
// 2. [Pattern]: Tracks dragDepthRef so nested child dragEnter/dragLeave transitions never flicker isDragging.
import { useState, useRef, useCallback, useEffect, type ClipboardEvent, type DragEvent } from 'react';
import type { TurnAttachment } from '../api/types';
import { buildPastedSnippetAttachment, processFilesForAttachment, shouldAutoAttachPastedText } from '../utils/fileAttachments';

export function useComposerAttachments() {
  const [attachments, setAttachmentsState] = useState<TurnAttachment[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const attachmentsRef = useRef<TurnAttachment[]>([]);
  const dragDepthRef = useRef(0), epochRef = useRef(0);
  const queueRef = useRef<Promise<void>>(Promise.resolve());

  useEffect(() => {
    const fn = () => { dragDepthRef.current = 0; setIsDragging(false); };
    window.addEventListener('dragend', fn); window.addEventListener('drop', fn);
    return () => { window.removeEventListener('dragend', fn); window.removeEventListener('drop', fn); };
  }, []);

  const commit = useCallback((next: TurnAttachment[]) => {
    attachmentsRef.current = next;
    setAttachmentsState(next);
  }, []);

  const setAttachments = useCallback((next: TurnAttachment[] | ((prev: TurnAttachment[]) => TurnAttachment[])) => {
    epochRef.current += 1;
    commit(typeof next === 'function' ? next(attachmentsRef.current) : next);
  }, [commit]);

  const addFiles = useCallback((files: File[] | FileList) => {
    const list = Array.from(files), startEpoch = epochRef.current;
    const run = queueRef.current.then(async () => {
      if (epochRef.current !== startEpoch) return;
      const { added, errors } = await processFilesForAttachment(list, attachmentsRef.current);
      if (epochRef.current !== startEpoch) return;
      if (added.length > 0) commit([...attachmentsRef.current, ...added]);
      setError(errors.length > 0 ? errors[0] : null);
    });
    queueRef.current = run.catch(() => {});
    return run;
  }, [commit]);

  const removeAttachment = useCallback((index: number) => {
    setAttachments((prev) => prev.filter((_, idx) => idx !== index));
    setError(null);
  }, [setAttachments]);

  const clearAttachments = useCallback(() => {
    setAttachments([]);
    setError(null);
  }, [setAttachments]);

  const handlePaste = useCallback(async (e: ClipboardEvent) => {
    const cd = e.clipboardData;
    if (!cd) return;
    const itemFiles = Array.from(cd.items ?? []).filter((it) => it.kind === 'file').map((it) => it.getAsFile()).filter((f): f is File => f !== null);
    const files = itemFiles.length > 0 ? itemFiles : Array.from(cd.files ?? []);
    if (files.length > 0) {
      e.preventDefault();
      await addFiles(files);
      return;
    }
    const text = cd.getData('text/plain');
    if (text && shouldAutoAttachPastedText(text)) {
      e.preventDefault();
      const { attachment, error: snippetErr } = buildPastedSnippetAttachment(text, attachmentsRef.current);
      if (snippetErr) { setError(snippetErr); return; }
      if (attachment) {
        setAttachments((prev) => [...prev, attachment]);
        setError(null);
      }
    }
  }, [addFiles, setAttachments]);

  const dragHandlers = {
    onDragEnter: (e: DragEvent) => {
      e.preventDefault(); e.stopPropagation(); dragDepthRef.current += 1; setIsDragging(true);
    },
    onDragOver: (e: DragEvent) => { e.preventDefault(); e.stopPropagation(); },
    onDragLeave: (e: DragEvent) => {
      e.preventDefault(); e.stopPropagation();
      dragDepthRef.current = Math.max(0, dragDepthRef.current - 1);
      if (dragDepthRef.current === 0) setIsDragging(false);
    },
    onDrop: (e: DragEvent) => {
      e.preventDefault(); e.stopPropagation(); dragDepthRef.current = 0; setIsDragging(false);
      if (e.dataTransfer?.files?.length) void addFiles(e.dataTransfer.files);
    },
  };

  return { attachments, setAttachments, error, setError, isDragging, addFiles, removeAttachment, clearAttachments, handlePaste, dragHandlers };
}
