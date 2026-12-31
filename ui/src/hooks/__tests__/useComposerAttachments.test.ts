// BlackBoard/ui/src/hooks/__tests__/useComposerAttachments.test.ts
// @ai-rules:
// 1. [Constraint]: <= 100L; verifies same-tick composition, draftKey isolation, epoch cancel, >20 LRU, file-over-text paste, and snippet error.
import { act, renderHook } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import type { ClipboardEvent } from 'react';
import type { TurnAttachment } from '../../api/types';
import { useComposerAttachments } from '../useComposerAttachments';

const makeTextAtt = (name: string): TurnAttachment => ({
  name, mime_type: 'text/plain', kind: 'text', size_bytes: 5, text_content: 'hello',
});

function makePasteEvent(text: string, files: File[] = []): ClipboardEvent {
  return {
    preventDefault: vi.fn(),
    clipboardData: {
      items: files.map((f) => ({ kind: 'file', getAsFile: () => f })),
      files,
      getData: (type: string) => (type === 'text/plain' ? text : ''),
    },
  } as unknown as ClipboardEvent;
}

describe('useComposerAttachments', () => {
  it('composes setAttachments, removeAttachment, and handlePaste called back-to-back in the same tick', async () => {
    const { result } = renderHook(() => useComposerAttachments('evt-1'));
    const pasteEvent = makePasteEvent('x'.repeat(9_000));
    await act(async () => {
      result.current.setAttachments([makeTextAtt('a.txt'), makeTextAtt('b.txt')]);
      result.current.removeAttachment(0);
      await result.current.handlePaste(pasteEvent);
    });
    expect(pasteEvent.preventDefault).toHaveBeenCalledTimes(1);
    expect(result.current.attachments.map((a) => a.name)).toEqual(['b.txt', 'pasted-snippet-1.txt']);
  });

  it('isolates drafts per draftKey and evicts oldest entries past the 20-key LRU cap', () => {
    const { result, rerender } = renderHook(({ key }) => useComposerAttachments(key), { initialProps: { key: 'k-0' } });
    for (let i = 0; i <= 20; i += 1) {
      rerender({ key: `k-${i}` });
      act(() => { result.current.setAttachments([makeTextAtt(`f-${i}.txt`)]); });
    }
    rerender({ key: 'k-20' });
    expect(result.current.attachments.map((a) => a.name)).toEqual(['f-20.txt']);
    rerender({ key: 'k-0' });
    expect(result.current.attachments).toEqual([]);
  });

  it('cancels stale in-flight addFiles on clearAttachments (epoch guard)', async () => {
    const { result } = renderHook(() => useComposerAttachments('evt-epoch'));
    const file = new File(['hello'], 'late.txt', { type: 'text/plain' });
    await act(async () => {
      const pending = result.current.addFiles([file]);
      result.current.clearAttachments();
      await pending;
    });
    expect(result.current.attachments).toEqual([]);
  });

  it('prefers pasted files over text and surfaces snippet validation errors', async () => {
    const { result } = renderHook(() => useComposerAttachments('evt-paste'));
    const file = new File(['data'], 'note.txt', { type: 'text/plain' });
    const fileEvt = makePasteEvent('ignored'.repeat(2_000), [file]);
    await act(async () => { await result.current.handlePaste(fileEvt); });
    expect(result.current.attachments.map((a) => a.name)).toEqual(['note.txt']);

    const badSnippet = makePasteEvent(`${'a'.repeat(9_000)}\n-----BEGIN PRIVATE KEY-----`);
    await act(async () => { await result.current.handlePaste(badSnippet); });
    expect(result.current.error).toMatch(/private key/i);
  });
});
