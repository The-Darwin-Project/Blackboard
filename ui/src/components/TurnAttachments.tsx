// ui/src/components/TurnAttachments.tsx
// @ai-rules:
// 1. [Constraint]: <= 100 lines. Deduplicates legacy image when attachments exist; opens binary via Blob URL (60s + unmount revoke).
// 2. [Security]: Strictly allowlists data:image/(png|jpeg|jpg|webp|gif);base64, and data:application/pdf;base64, for blobs & img src; wraps text.
import { useEffect, useRef, useState } from 'react';
import { FileCode, FileText } from 'lucide-react';
import type { TurnAttachment } from '../api/types';
import MarkdownViewer from './MarkdownViewer';

const DATA_URL_RE = /^data:(image\/(?:png|jpeg|jpg|webp|gif)|application\/pdf);base64,([A-Za-z0-9+/=]+)$/i;
const isSafeImageSrc = (u?: string | null): u is string => Boolean(u && (/^data:image\/(?:png|jpeg|jpg|webp|gif);base64,[A-Za-z0-9+/=]+$/i.test(u) || /^https?:\/\/|^blob:/i.test(u)));

function formatBytes(bytes: number): string {
  return bytes < 1024 ? `${bytes} B` : bytes < 1_048_576 ? `${(bytes / 1024).toFixed(1)} KB` : `${(bytes / 1_048_576).toFixed(1)} MB`;
}

function fenceTextAttachment(name: string, text: string): string {
  const maxRun = (text.match(/`+/g) ?? []).reduce((m, r) => Math.max(m, r.length), 0);
  const fence = '`'.repeat(Math.max(4, maxRun + 1));
  const ext = name.includes('.') ? (name.split('.').pop()?.replace(/[^A-Za-z0-9_-]/g, '') ?? '') : '';
  return `${fence}${ext}\n${text.replace(/\n$/, '')}\n${fence}`;
}

export default function TurnAttachments({ attachments, legacyImage }: { attachments?: TurnAttachment[] | null; legacyImage?: string | null }) {
  const [viewer, setViewer] = useState<{ filename: string; content: string } | null>(null);
  const blobUrlsRef = useRef<Set<string>>(new Set());
  const timersRef = useRef<Set<ReturnType<typeof setTimeout>>>(new Set());

  useEffect(() => {
    const urls = blobUrlsRef.current;
    const timers = timersRef.current;
    return () => {
      timers.forEach((t) => clearTimeout(t));
      timers.clear();
      urls.forEach((u) => URL.revokeObjectURL(u));
      urls.clear();
    };
  }, []);

  const openSafeBlob = (url: string) => {
    if (url.startsWith('http://') || url.startsWith('https://') || url.startsWith('blob:')) {
      window.open(url, '_blank', 'noopener,noreferrer');
      return;
    }
    const match = DATA_URL_RE.exec(url);
    if (!match) return;
    const bin = atob(match[2]);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    const blobUrl = URL.createObjectURL(new Blob([bytes], { type: match[1] }));
    blobUrlsRef.current.add(blobUrl);
    window.open(blobUrl, '_blank', 'noopener,noreferrer');
    const tid = setTimeout(() => {
      URL.revokeObjectURL(blobUrl);
      blobUrlsRef.current.delete(blobUrl);
      timersRef.current.delete(tid);
    }, 60_000);
    timersRef.current.add(tid);
  };

  const showLegacy = Boolean(legacyImage && isSafeImageSrc(legacyImage) && !attachments?.some((a) => a.kind === 'image'));
  const hasAtts = Boolean(attachments && attachments.length > 0);
  if (!hasAtts && !showLegacy) return null;

  return (
    <div style={{ marginTop: 6, display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
      {showLegacy && (
        <img
          src={legacyImage!}
          alt="User attachment"
          onClick={() => openSafeBlob(legacyImage!)}
          style={{ maxWidth: 400, maxHeight: 300, borderRadius: 8, border: '1px solid #334155', cursor: 'pointer', marginLeft: 0, display: 'block' }}
        />
      )}
      {hasAtts && attachments!.map((att, idx) =>
          att.kind === 'image' && isSafeImageSrc(att.data_url) ? (
            <img
              key={`${att.name}-${idx}`}
              src={att.data_url}
              alt={att.name}
              onClick={() => openSafeBlob(att.data_url!)}
              style={{ maxWidth: 400, maxHeight: 300, borderRadius: 8, border: '1px solid #334155', cursor: 'pointer', marginLeft: 0, display: 'block' }}
            />
          ) : (
            <button
              key={`${att.name}-${idx}`}
              type="button"
              onClick={() => att.kind === 'pdf' ? (att.data_url && openSafeBlob(att.data_url)) : setViewer({ filename: att.name, content: fenceTextAttachment(att.name, att.text_content ?? '') })}
              style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '5px 10px', borderRadius: 6, border: '1px solid #334155', background: '#1e293b', color: '#e2e8f0', fontSize: 12, cursor: 'pointer' }}
            >
              {att.kind === 'pdf' ? <FileText size={14} className="text-red-400" /> : <FileCode size={14} className="text-blue-400" />}
              <span style={{ fontFamily: 'monospace' }}>{att.name}</span>
              <span style={{ fontSize: 10, color: '#94a3b8' }}>{formatBytes(att.size_bytes)}</span>
            </button>
          )
      )}
      {viewer && <MarkdownViewer filename={viewer.filename} content={viewer.content} onClose={() => setViewer(null)} />}
    </div>
  );
}
