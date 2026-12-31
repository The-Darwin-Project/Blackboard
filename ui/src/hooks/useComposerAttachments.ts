// ui/src/hooks/useComposerAttachments.ts
// @ai-rules:
// 1. [Constraint]: <= 100 lines. Shared attachment state for WorkspacePromptForm and ChatInput.
// 2. [Pattern]: Per-draftKey Map (LRU capped at 20) isolates attachments across event switches without remounting or render-phase ref writes.
import { useState, useRef, useCallback, useEffect, type ClipboardEvent, type DragEvent } from 'react';
import type { TurnAttachment } from '../api/types';
import { buildPastedSnippetAttachment, processFilesForAttachment, shouldAutoAttachPastedText } from '../utils/fileAttachments';

const EMPTY: TurnAttachment[] = [];
const MAX_KEYS = 20;

export function useComposerAttachments(draftKey = '__default__') {
  const [byKey, setByKey] = useState<Map<string, TurnAttachment[]>>(() => new Map());
  const [error, setError] = useState<string | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const keyRef = useRef(draftKey);
  const byKeyRef = useRef(byKey);
  const dragDepthRef = useRef(0), epochMapRef = useRef<Map<string, number>>(new Map());
  const queueRef = useRef<Promise<void>>(Promise.resolve());

  useEffect(() => { keyRef.current = draftKey; byKeyRef.current = byKey; }, [draftKey, byKey]);
  useEffect(() => {
    const fn = () => { dragDepthRef.current = 0; setIsDragging(false); };
    window.addEventListener('dragend', fn); window.addEventListener('drop', fn);
    return () => { window.removeEventListener('dragend', fn); window.removeEventListener('drop', fn); };
  }, []);

  const commitFor = useCallback((key: string, next: TurnAttachment[]) => {
    setByKey((prev) => {
      const map = new Map(prev);
      map.delete(key);
      if (next.length > 0) {
        map.set(key, next);
        if (map.size > MAX_KEYS) {
          const oldest = map.keys().next().value;
          if (oldest !== undefined) map.delete(oldest);
        }
      }
      byKeyRef.current = map;
      return map;
    });
  }, []);

  const setAttachments = useCallback((next: TurnAttachment[] | ((prev: TurnAttachment[]) => TurnAttachment[])) => {
    const key = keyRef.current;
    epochMapRef.current.set(key, (epochMapRef.current.get(key) ?? 0) + 1);
    const cur = byKeyRef.current.get(key) ?? EMPTY;
    commitFor(key, typeof next === 'function' ? next(cur) : next);
  }, [commitFor]);

  const addFiles = useCallback((files: File[] | FileList) => {
    const key = keyRef.current, list = Array.from(files), startEpoch = epochMapRef.current.get(key) ?? 0;
    const run = queueRef.current.then(async () => {
      if ((epochMapRef.current.get(key) ?? 0) !== startEpoch) return;
      const cur = byKeyRef.current.get(key) ?? EMPTY;
      const { added, errors } = await processFilesForAttachment(list, cur);
      if ((epochMapRef.current.get(key) ?? 0) !== startEpoch) return;
      if (added.length > 0) commitFor(key, [...(byKeyRef.current.get(key) ?? EMPTY), ...added]);
      if (keyRef.current === key) setError(errors.length > 0 ? errors[0] : null);
    });
    queueRef.current = run.catch(() => {});
    return run;
  }, [commitFor]);

  const removeAttachment = useCallback((index: number) => {
    const key = keyRef.current, cur = byKeyRef.current.get(key) ?? EMPTY;
    commitFor(key, cur.filter((_, idx) => idx !== index)); setError(null);
  }, [commitFor]);

  const clearAttachments = useCallback(() => {
    setAttachments([]); setError(null);
  }, [setAttachments]);

  const handlePaste = useCallback(async (e: ClipboardEvent) => {
    const cd = e.clipboardData;
    if (!cd) return;
    const itemFiles = Array.from(cd.items ?? []).filter((it) => it.kind === 'file').map((it) => it.getAsFile()).filter((f): f is File => f !== null);
    const files = itemFiles.length > 0 ? itemFiles : Array.from(cd.files ?? []);
    if (files.length > 0) { e.preventDefault(); await addFiles(files); return; }
    const text = cd.getData('text/plain');
    if (text && shouldAutoAttachPastedText(text)) {
      e.preventDefault();
      const key = keyRef.current, cur = byKeyRef.current.get(key) ?? EMPTY;
      const { attachment, error: snippetErr } = buildPastedSnippetAttachment(text, cur);
      if (snippetErr) { setError(snippetErr); return; }
      if (attachment) { commitFor(key, [...cur, attachment]); setError(null); }
    }
  }, [addFiles, commitFor]);

  const dragHandlers = {
    onDragEnter: (e: DragEvent) => { e.preventDefault(); e.stopPropagation(); dragDepthRef.current += 1; setIsDragging(true); },
    onDragOver: (e: DragEvent) => { e.preventDefault(); e.stopPropagation(); },
    onDragLeave: (e: DragEvent) => { e.preventDefault(); e.stopPropagation(); dragDepthRef.current = Math.max(0, dragDepthRef.current - 1); if (dragDepthRef.current === 0) setIsDragging(false); },
    onDrop: (e: DragEvent) => { e.preventDefault(); e.stopPropagation(); dragDepthRef.current = 0; setIsDragging(false); if (e.dataTransfer?.files?.length) void addFiles(e.dataTransfer.files); },
  };

  return { attachments: byKey.get(draftKey) ?? EMPTY, setAttachments, error, setError, isDragging, addFiles, removeAttachment, clearAttachments, handlePaste, dragHandlers };
}
