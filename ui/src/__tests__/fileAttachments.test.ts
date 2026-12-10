// BlackBoard/ui/src/__tests__/fileAttachments.test.ts
// @ai-rules:
// 1. [Pattern]: 4-layer ATDD executable spec for Step 4 attachment utilities, smart paste, image resize, composer hook, and tray.
// 2. [Constraint]: Do not import @testing-library/jest-dom; use matchers registered in testSetup.ts only.
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { renderHook, act } from '@testing-library/react';
import { createElement } from 'react';
import type React from 'react';
import type { TurnAttachment } from '../api/types';
import {
  MAX_ATTACHMENTS,
  MAX_IMAGE_DATA_URI_LEN,
  MAX_PDF_BYTES,
  MAX_PDF_DATA_URI_LEN,
  MAX_TEXT_BYTES,
  MAX_TURN_TOTAL_BYTES,
  SMART_PASTE_LINE_THRESHOLD,
  SMART_PASTE_BYTE_THRESHOLD,
  isCredentialFilename,
  shouldAutoAttachPastedText,
  buildPastedSnippetAttachment,
  processFilesForAttachment,
} from '../utils/fileAttachments';
import { resizeImage } from '../utils/imageResize';
import { useComposerAttachments } from '../hooks/useComposerAttachments';
import { AttachmentTray } from '../components/AttachmentTray';

// =============================================================================
// Layer 2 / Layer 3 Helpers (Domain DSL & Test Drivers)
// =============================================================================

function makeTextFile(name: string, content: string, type = 'text/plain'): File {
  return new File([content], name, { type });
}

function makeBinaryFile(name: string, bytes: Uint8Array, type: string): File {
  return new File([bytes], name, { type });
}

function makePdfFile(name = 'runbook.pdf', validHeader = true, extraBytes = 64): File {
  const header = new TextEncoder().encode(validHeader ? '%PDF-1.4\n' : 'NOT_PDF_\n');
  const payload = new Uint8Array(header.length + extraBytes);
  payload.set(header, 0);
  return makeBinaryFile(name, payload, 'application/pdf');
}

function makeDummyAttachment(overrides: Partial<TurnAttachment> = {}): TurnAttachment {
  return {
    name: 'sample.txt',
    mime_type: 'text/plain',
    kind: 'text',
    size_bytes: 12,
    text_content: 'hello world\n',
    ...overrides,
  };
}

function makePasteEvent(text: string) {
  const preventDefault = vi.fn();
  const event = {
    clipboardData: {
      getData: (mime: string) => (mime === 'text/plain' ? text : ''),
      items: [],
      files: [],
    },
    preventDefault,
  } as unknown as React.ClipboardEvent;
  return { event, preventDefault };
}

function makeDragEvent(files: File[] = []) {
  const preventDefault = vi.fn();
  const stopPropagation = vi.fn();
  return {
    preventDefault,
    stopPropagation,
    dataTransfer: { files },
  } as unknown as React.DragEvent;
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

// =============================================================================
// Layer 1 Scenarios: Validation Constants & Credential File Policy (T-4)
// =============================================================================

describe('Given attachment limits and credential filename policy', () => {
  it('exposes locked D-3 payload budget and D-5 smart-paste constants', () => {
    expect(MAX_ATTACHMENTS).toBe(5);
    expect(MAX_IMAGE_DATA_URI_LEN).toBe(1_400_000);
    expect(MAX_PDF_BYTES).toBe(2_097_152);
    expect(MAX_PDF_DATA_URI_LEN).toBe(2_800_000);
    expect(MAX_TEXT_BYTES).toBe(100_000);
    expect(MAX_TURN_TOTAL_BYTES).toBe(3_500_000);
    expect(SMART_PASTE_LINE_THRESHOLD).toBe(150);
    expect(SMART_PASTE_BYTE_THRESHOLD).toBe(8_192);
  });

  it.each([
    '.env',
    '.env.local',
    'secrets/.env.production',
    'server.pem',
    'tls.key',
    'cert.p12',
    'id_rsa',
    '.npmrc',
    '.netrc',
    'kubeconfig',
    'sa.json',
    'credentials',
    '.aws/credentials',
    'credentials.json',
    'service-account.json',
  ])('When checking credential file %s, Then it is rejected', (filename) => {
    expect(isCredentialFilename(filename)).toBe(true);
  });

  it.each([
    '.env.example',
    '.env.sample',
    '.env.template',
    'app.log',
    'deployment.yaml',
  ])('When checking allowed file %s, Then it is permitted', (filename) => {
    expect(isCredentialFilename(filename)).toBe(false);
  });
});

// =============================================================================
// Layer 1 Scenarios: Smart Large-Text Paste Threshold & Snippet Builder (T-8)
// =============================================================================

describe('Given clipboard plain text for smart paste detection (T-8)', () => {
  it('When text has <= 150 lines and <= 8_192 UTF-8 bytes, Then shouldAutoAttachPastedText returns false', () => {
    const exact150Lines = Array.from({ length: 150 }, (_, i) => `line ${i + 1}`).join('\n');
    const exact8192Ascii = 'a'.repeat(8_192);

    expect(shouldAutoAttachPastedText('short prompt')).toBe(false);
    expect(shouldAutoAttachPastedText(exact150Lines)).toBe(false);
    expect(shouldAutoAttachPastedText(exact8192Ascii)).toBe(false);
  });

  it('When text exceeds 150 lines, Then shouldAutoAttachPastedText returns true', () => {
    const lines151 = Array.from({ length: 151 }, (_, i) => `l${i + 1}`).join('\n');
    expect(shouldAutoAttachPastedText(lines151)).toBe(true);
  });

  it('When text exceeds 8_192 UTF-8 bytes including multi-byte Unicode under 8_192 chars, Then it returns true', () => {
    const ascii8193 = 'a'.repeat(8_193);
    const unicode3000Chars = '中'.repeat(3_000); // 3,000 UTF-16 chars, 9,000 UTF-8 bytes

    expect(unicode3000Chars.length).toBeLessThanOrEqual(8_192);
    expect(new TextEncoder().encode(unicode3000Chars).length).toBeGreaterThan(8_192);
    expect(shouldAutoAttachPastedText(ascii8193)).toBe(true);
    expect(shouldAutoAttachPastedText(unicode3000Chars)).toBe(true);
  });

  it('When building a pasted snippet within 100_000 UTF-8 bytes, Then it creates pasted-snippet-{n}.txt', () => {
    const text = '中'.repeat(3_000); // 9,000 UTF-8 bytes
    const first = buildPastedSnippetAttachment(text, []);
    expect(first.error).toBeUndefined();
    expect(first.attachment).toEqual({
      name: 'pasted-snippet-1.txt',
      kind: 'text',
      mime_type: 'text/plain',
      size_bytes: 9_000,
      text_content: text,
    });

    const second = buildPastedSnippetAttachment('more logs\n', [first.attachment!]);
    expect(second.error).toBeUndefined();
    expect(second.attachment?.name).toBe('pasted-snippet-2.txt');

    // M-7 Boundary assertions
    const exact100k = 'a'.repeat(100_000);
    expect(buildPastedSnippetAttachment(exact100k, []).error).toBeUndefined();
    
    const over100k = 'a'.repeat(100_001);
    expect(buildPastedSnippetAttachment(over100k, []).error).toBeTruthy();
  });

  it('When pasted snippet exceeds 100_000 UTF-8 bytes, 5-file cap, or 3.5 MB turn cap, Then it returns an error', () => {
    const overTextLimit = 'a'.repeat(100_001);
    const multiByteOverLimit = '中'.repeat(35_000); // 105,000 UTF-8 bytes > 100_000
    expect(buildPastedSnippetAttachment(overTextLimit, []).error).toBeTruthy();
    expect(buildPastedSnippetAttachment(multiByteOverLimit, []).error).toBeTruthy();

    const fiveExisting = Array.from({ length: 5 }, (_, i) => makeDummyAttachment({ name: `f${i}.txt` }));
    expect(buildPastedSnippetAttachment('valid text', fiveExisting).error).toBeTruthy();

    const nearTurnCap = [makeDummyAttachment({ name: 'big.pdf', kind: 'pdf', size_bytes: 3_495_000 })];
    expect(buildPastedSnippetAttachment('a'.repeat(9_000), nearTurnCap).error).toBeTruthy();
  });
});

// =============================================================================
// Layer 1 Scenarios: Batch File Processing & Security Rejection (T-3, T-4)
// =============================================================================

describe('Given files selected for attachment', () => {
  it('When valid text, log, YAML, JSON, and %PDF- files are processed, Then all are accepted', async () => {
    const files = [
      makeTextFile('app.log', '2026-12-08 INFO ready\n'),
      makeTextFile('deploy.yaml', 'apiVersion: v1\nkind: Pod\n', 'application/x-yaml'),
      makeTextFile('config.json', '{"replicas": 3}', 'application/json'),
      makePdfFile('architecture.pdf', true, 32),
    ];

    const result = await processFilesForAttachment(files, []);

    expect(result.errors).toEqual([]);
    expect(result.added).toHaveLength(4);
    expect(result.added.map((a) => a.name)).toEqual([
      'app.log',
      'deploy.yaml',
      'config.json',
      'architecture.pdf',
    ]);
    expect(result.added[0].kind).toBe('text');
    expect(result.added[3].kind).toBe('pdf');
    expect(result.added[3].mime_type).toBe('application/pdf');
    expect(result.added[3].data_url?.startsWith('data:application/pdf;base64,')).toBe(true);
  });

  it('When batch exceeds 5-file cap or 3.5 MB turn cap, Then excess files are rejected with errors', async () => {
    const fourExisting = Array.from({ length: 4 }, (_, i) =>
      makeDummyAttachment({ name: `existing-${i}.log`, size_bytes: 1_000_000 }),
    );
    const batch = [
      makeTextFile('fifth.log', 'ok\n'),
      makeTextFile('sixth.log', 'overflow\n'),
    ];
    const capRes = await processFilesForAttachment(batch, fourExisting);
    expect(capRes.added).toHaveLength(1);
    expect(capRes.added[0].name).toBe('fifth.log');
    expect(capRes.errors.length).toBeGreaterThanOrEqual(1);

    const nearTurnLimit = [
      makeDummyAttachment({ name: 'heavy.pdf', kind: 'pdf', size_bytes: 3_490_000 }),
    ];
    const turnCapRes = await processFilesForAttachment(
      [makeTextFile('extra.log', 'x'.repeat(20_000))],
      nearTurnLimit,
    );
    expect(turnCapRes.added).toEqual([]);
    expect(turnCapRes.errors.length).toBeGreaterThanOrEqual(1);
  });

  it('When SVG, archive, binary, executable, credential file, NUL-byte text, or forged PDF is attached, Then each is rejected', async () => {
    const unsafeFiles = [
      makeTextFile('diagram.svg', '<svg><script>alert(1)</script></svg>', 'image/svg+xml'),
      makeBinaryFile('bundle.zip', new Uint8Array([0x50, 0x4b, 0x03, 0x04]), 'application/zip'),
      makeBinaryFile('spec.docx', new Uint8Array([0x50, 0x4b, 0x03, 0x04]), 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'),
      makeBinaryFile('tool.exe', new Uint8Array([0x4d, 0x5a]), 'application/x-msdownload'),
      makeTextFile('.env', 'SECRET=123'),
      makeTextFile('credentials', 'SECRET=123'),
      makeTextFile('server.pem', 'cert body'),
      makeTextFile('id_rsa', 'key body'),
      makeTextFile('kubeconfig', 'clusters: []'),
      makeTextFile('sa.json', '{}', 'application/json'),
      makeTextFile('binary-disguised.log', 'hello\x00world'),
      makePdfFile('forged.pdf', false, 16),
    ];

    const result = await processFilesForAttachment(unsafeFiles, []);

    expect(result.added).toEqual([]);
    expect(result.errors).toHaveLength(unsafeFiles.length);
  });
});

// =============================================================================
// Layer 1 Scenarios: Image Alpha & GIF Preservation (T-3, T-4)
// =============================================================================

describe('Given resizeImage handling GIF and PNG transparency', () => {
  it('When image/gif <= 1 MB is resized, Then it preserves GIF data URI via FileReader without JPEG flattening', async () => {
    const gifHeader = new Uint8Array([0x47, 0x49, 0x46, 0x38, 0x39, 0x61, 0x01, 0x00]);
    const gifFile = makeBinaryFile('spinner.gif', gifHeader, 'image/gif');

    const result = await resizeImage(gifFile, 1024, 1_400_000);

    expect(result).not.toBeNull();
    expect(result!.startsWith('data:image/gif;base64,')).toBe(true);
  });

  it('When image/png fits within maxSizeBytes, Then PNG alpha transparency is preserved without JPEG conversion', async () => {
    vi.stubGlobal('Image', class MockImage {
      width = 200;
      height = 100;
      onload: (() => void) | null = null;
      onerror: (() => void) | null = null;
      set src(_val: string) {
        queueMicrotask(() => this.onload?.());
      }
    });
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
      drawImage: vi.fn(),
    } as unknown as CanvasRenderingContext2D);
    vi.spyOn(HTMLCanvasElement.prototype, 'toDataURL').mockImplementation((mime?: string) => {
      if (mime === 'image/png') return 'data:image/png;base64,AAAA';
      return 'data:image/jpeg;base64,BBBB';
    });

    const pngFile = makeBinaryFile('icon.png', new Uint8Array([0x89, 0x50, 0x4e, 0x47]), 'image/png');
    const result = await resizeImage(pngFile, 1024, 1_400_000);

    expect(result).toBe('data:image/png;base64,AAAA');
  });

  it('When image/png exceeds maxSizeBytes, Then it falls back to JPEG compression', async () => {
    vi.stubGlobal('Image', class MockImage {
      width = 1024;
      height = 1024;
      onload: (() => void) | null = null;
      onerror: (() => void) | null = null;
      set src(_val: string) {
        queueMicrotask(() => this.onload?.());
      }
    });
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
      drawImage: vi.fn(),
    } as unknown as CanvasRenderingContext2D);
    vi.spyOn(HTMLCanvasElement.prototype, 'toDataURL').mockImplementation((mime?: string) => {
      if (mime === 'image/png') return `data:image/png;base64,${'A'.repeat(2_000)}`;
      return 'data:image/jpeg;base64,SMALL_JPEG';
    });

    const pngFile = makeBinaryFile('huge.png', new Uint8Array([0x89, 0x50, 0x4e, 0x47]), 'image/png');
    const result = await resizeImage(pngFile, 1024, 500);

    expect(result).toBe('data:image/jpeg;base64,SMALL_JPEG');
  });
});

// =============================================================================
// Layer 1 Scenarios: useComposerAttachments Hook & AttachmentTray (T-3, T-8)
// =============================================================================

describe('Given useComposerAttachments hook', () => {
  it('When short plain text is pasted, Then it stays inline without preventDefault or adding a chip', async () => {
    const { result } = renderHook(() => useComposerAttachments());
    const { event, preventDefault } = makePasteEvent('hello brain');

    await act(async () => {
      await result.current.handlePaste(event);
    });

    expect(preventDefault).not.toHaveBeenCalled();
    expect(result.current.attachments).toEqual([]);
  });

  it('When > 150 lines or > 8_192 bytes plain text is pasted, Then it auto-converts to pasted-snippet-1.txt and calls preventDefault', async () => {
    const { result } = renderHook(() => useComposerAttachments());
    const largeLog = Array.from({ length: 151 }, (_, i) => `log line ${i + 1}`).join('\n');
    const { event, preventDefault } = makePasteEvent(largeLog);

    await act(async () => {
      await result.current.handlePaste(event);
    });

    expect(preventDefault).toHaveBeenCalledTimes(1);
    expect(result.current.attachments).toHaveLength(1);
    expect(result.current.attachments[0].name).toBe('pasted-snippet-1.txt');
    expect(result.current.attachments[0].kind).toBe('text');

    act(() => {
      result.current.removeAttachment(0);
    });
    expect(result.current.attachments).toEqual([]);
  });

  it('When nested dragEnter and dragLeave fire, Then isDragging tracks depth cleanly until outermost leave', () => {
    const { result } = renderHook(() => useComposerAttachments());

    act(() => {
      result.current.dragHandlers.onDragEnter(makeDragEvent());
      result.current.dragHandlers.onDragEnter(makeDragEvent());
    });
    expect(result.current.isDragging).toBe(true);

    act(() => {
      result.current.dragHandlers.onDragLeave(makeDragEvent());
    });
    expect(result.current.isDragging).toBe(true);

    act(() => {
      result.current.dragHandlers.onDragLeave(makeDragEvent());
    });
    expect(result.current.isDragging).toBe(false);
  });

  it('C1-1: dragHandlers.onDrop ingests dropped File items and resets isDragging to false', async () => {
    const { result } = renderHook(() => useComposerAttachments());
    const file = makeTextFile('drop.txt', 'dropped file');
    const event = makeDragEvent([file]);

    act(() => {
      result.current.dragHandlers.onDragEnter(makeDragEvent());
    });
    expect(result.current.isDragging).toBe(true);

    await act(async () => {
      await result.current.dragHandlers.onDrop(event);
    });

    expect(result.current.isDragging).toBe(false);
    expect(result.current.attachments).toHaveLength(1);
    expect(result.current.attachments[0].name).toBe('drop.txt');
  });

  it('C1-2: handlePaste with a clipboard File item ingests the attachment and calls preventDefault()', async () => {
    const { result } = renderHook(() => useComposerAttachments());
    const file = makeTextFile('paste.txt', 'pasted file');
    const preventDefault = vi.fn();
    const event = {
      clipboardData: {
        getData: () => '',
        items: [{ kind: 'file', getAsFile: () => file }],
        files: [file],
      },
      preventDefault,
    } as unknown as React.ClipboardEvent;

    await act(async () => {
      await result.current.handlePaste(event);
    });

    expect(preventDefault).toHaveBeenCalled();
    expect(result.current.attachments).toHaveLength(1);
    expect(result.current.attachments[0].name).toBe('paste.txt');
  });

  it('C1-3: addFiles with a rejected file sets error to a non-null message', async () => {
    const { result } = renderHook(() => useComposerAttachments());
    await act(async () => {
      await result.current.addFiles([makeTextFile('.env', 'secret')]);
    });
    expect(result.current.attachments).toHaveLength(0);
    expect(result.current.error).toMatch(/security|reject/i);
  });

  it('C1-4: handlePaste with a >150-line snippet when 5 attachments are already present sets error and keeps attachments length at 5', async () => {
    const { result } = renderHook(() => useComposerAttachments());
    await act(async () => {
      await result.current.addFiles(Array.from({ length: 5 }, (_, i) => makeTextFile(`f${i}.txt`, 'a')));
    });
    expect(result.current.attachments).toHaveLength(5);

    const largeLog = Array.from({ length: 151 }, (_, i) => `log line ${i + 1}`).join('\n');
    const { event } = makePasteEvent(largeLog);

    await act(async () => {
      await result.current.handlePaste(event);
    });

    expect(result.current.attachments).toHaveLength(5);
    expect(result.current.error).toMatch(/maximum|limit/i);
  });

  it('C1-5: clearAttachments() resets attachments to [] and error to null', async () => {
    const { result } = renderHook(() => useComposerAttachments());
    await act(async () => {
      await result.current.addFiles([makeTextFile('.env', 'secret')]); // sets error
    });
    expect(result.current.error).toBeTruthy();
    
    act(() => {
      result.current.clearAttachments();
    });
    expect(result.current.attachments).toEqual([]);
    expect(result.current.error).toBeNull();
  });

  it('C9-1: Firing two concurrent addFiles calls back-to-back serializes validation so attachments has length 5 and error reports limit', async () => {
    const { result } = renderHook(() => useComposerAttachments());
    const originalArrayBuffer = File.prototype.arrayBuffer;
    let resolveFirst: () => void;
    const firstPromise = new Promise<void>(r => { resolveFirst = r; });
    
    vi.spyOn(File.prototype, 'arrayBuffer').mockImplementation(async function(this: File) {
      if (this.name.startsWith('group1')) {
        await firstPromise;
      }
      return originalArrayBuffer.call(this);
    });

    const group1 = Array.from({ length: 3 }, (_, i) => makeTextFile(`group1-${i}.txt`, 'a'));
    const group2 = Array.from({ length: 4 }, (_, i) => makeTextFile(`group2-${i}.txt`, 'a'));

    await act(async () => {
      const p1 = result.current.addFiles(group1);
      const p2 = result.current.addFiles(group2);
      resolveFirst();
      await Promise.all([p1, p2]);
    });

    expect(result.current.attachments).toHaveLength(5);
    expect(result.current.error).toBeTruthy();
  });

  it('C9-2: clearAttachments() BEFORE deferred promise resolves discards stale in-flight result', async () => {
    const { result } = renderHook(() => useComposerAttachments());
    const originalArrayBuffer = File.prototype.arrayBuffer;
    let resolveFirst: () => void;
    const firstPromise = new Promise<void>(r => { resolveFirst = r; });
    
    vi.spyOn(File.prototype, 'arrayBuffer').mockImplementation(async function(this: File) {
      await firstPromise;
      return originalArrayBuffer.call(this);
    });

    let p: Promise<void>;
    act(() => {
      p = result.current.addFiles([makeTextFile('slow.txt', 'a')]);
    });

    act(() => {
      result.current.clearAttachments();
    });

    await act(async () => {
      resolveFirst();
      await p;
    });

    expect(result.current.attachments).toEqual([]);
  });

  it('L4: removeAttachment() and handlePaste() during in-flight addFiles do NOT drop the incoming files', async () => {
    const { result } = renderHook(() => useComposerAttachments());
    
    // First, add an initial attachment so we can remove it
    await act(async () => {
      await result.current.addFiles([makeTextFile('initial.txt', 'init')]);
    });
    expect(result.current.attachments).toHaveLength(1);

    const originalArrayBuffer = File.prototype.arrayBuffer;
    let resolveFlight: () => void;
    const flightPromise = new Promise<void>(r => { resolveFlight = r; });
    
    vi.spyOn(File.prototype, 'arrayBuffer').mockImplementation(async function(this: File) {
      if (this.name === 'slow.txt') {
        await flightPromise;
      }
      return originalArrayBuffer.call(this);
    });

    let p: Promise<void>;
    act(() => {
      p = result.current.addFiles([makeTextFile('slow.txt', 'slow')]);
    });

    // While slow.txt is in-flight, remove the initial attachment
    act(() => {
      result.current.removeAttachment(0);
    });

    // Also paste a large snippet (should auto-attach as text file)
    const longText = Array.from({ length: 200 }).map((_, i) => `Line ${i}`).join('\n');
    await act(async () => {
      await result.current.handlePaste(makePasteEvent(longText).event);
    });

    // Resolve the in-flight slow.txt
    await act(async () => {
      resolveFlight();
      await p;
    });

    expect(result.current.attachments.map(a => a.name)).toEqual([
      'pasted-snippet-1.txt',
      'slow.txt'
    ]);
  });

  it('C9-6: dragend event on window resets isDragging to false', async () => {
    const { result } = renderHook(() => useComposerAttachments());
    act(() => {
      result.current.dragHandlers.onDragEnter(makeDragEvent());
    });
    expect(result.current.isDragging).toBe(true);

    act(() => {
      window.dispatchEvent(new Event('dragend'));
    });
    expect(result.current.isDragging).toBe(false);
  });
});

describe('Given AttachmentTray component', () => {
  it('When rendered with chips/thumbnails, Then clicking Remove <filename> invokes onRemove(index)', () => {
    const onRemove = vi.fn();
    const attachments: TurnAttachment[] = [
      makeDummyAttachment({ name: 'app.log', kind: 'text', size_bytes: 2048 }),
      makeDummyAttachment({
        name: 'screenshot.png',
        kind: 'image',
        mime_type: 'image/png',
        size_bytes: 4096,
        data_url: 'data:image/png;base64,iVBORw0KGgo=',
        text_content: undefined,
      }),
    ];

    render(createElement(AttachmentTray, { attachments, onRemove }));

    expect(screen.getByText('app.log')).toBeInTheDocument();
    expect(screen.getByText('screenshot.png')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Remove app.log' }));
    expect(onRemove).toHaveBeenCalledWith(0);

    fireEvent.click(screen.getByRole('button', { name: 'Remove screenshot.png' }));
    expect(onRemove).toHaveBeenCalledWith(1);
  });
});
