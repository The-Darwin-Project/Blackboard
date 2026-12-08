// ui/src/utils/fileAttachments.ts
// @ai-rules:
// 1. [Constraint]: <= 100 lines. Client attachment caps, magic-byte/credential guards, and D-5 smart paste.
// 2. [Security]: Reject SVG, archives, Office docs, executables, credential files, PEM keys, NUL bytes, forged PDFs.
import type { TurnAttachment } from '../api/types';
import { resizeImage } from './imageResize';

export const MAX_ATTACHMENTS = 5, MAX_IMAGE_DATA_URI_LEN = 1_400_000, MAX_PDF_BYTES = 2_097_152, MAX_PDF_DATA_URI_LEN = 2_800_000;
export const MAX_TEXT_BYTES = 102_400, MAX_TURN_TOTAL_BYTES = 3_500_000, SMART_PASTE_LINE_THRESHOLD = 150, SMART_PASTE_BYTE_THRESHOLD = 8_192;

const ENV_ALLOW = new Set(['.env.example', '.env.sample', '.env.template']);
const CRED_EXACT = new Set(['.env', '.npmrc', '.netrc', 'kubeconfig', 'sa.json', 'credentials', 'credentials.json', 'service-account.json']);
const CRED_EXTS = ['.pem', '.key', '.p12', '.pfx'];
const BLOCKED_EXTS = ['.svg', '.zip', '.tar', '.gz', '.tgz', '.7z', '.rar', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx', '.exe', '.dll', '.so', '.dylib', '.bin', '.wasm', '.pyc', '.class', '.jar'];
const BLOCKED_MIMES = new Set(['image/svg+xml', 'application/zip', 'application/gzip', 'application/x-tar', 'application/x-msdownload']);
const ALLOWED_IMAGE_MIMES = new Set(['image/png', 'image/jpeg', 'image/webp', 'image/gif']);
const encoder = new TextEncoder();

export function isCredentialFilename(name: string): boolean {
  const base = name.replace(/\\/g, '/').split('/').pop()?.trim().toLowerCase() ?? '';
  return CRED_EXACT.has(base) || (base.startsWith('.env.') && !ENV_ALLOW.has(base)) || CRED_EXTS.some((e) => base.endsWith(e)) || base.startsWith('id_rsa') || base.startsWith('id_ed25519');
}

export function shouldAutoAttachPastedText(text: string): boolean {
  return encoder.encode(text).length > SMART_PASTE_BYTE_THRESHOLD || text.split('\n').length > SMART_PASTE_LINE_THRESHOLD;
}

function payloadBytes(att: TurnAttachment): number {
  if (att.kind === 'text') return att.text_content != null ? encoder.encode(att.text_content).length : att.size_bytes;
  return att.data_url ? att.data_url.length : att.size_bytes;
}

export function buildPastedSnippetAttachment(text: string, existing: TurnAttachment[]): { attachment?: TurnAttachment; error?: string } {
  if (existing.length >= MAX_ATTACHMENTS) return { error: `Maximum ${MAX_ATTACHMENTS} attachments allowed per message.` };
  if (text.includes('\0') || text.includes('PRIVATE KEY-----')) return { error: 'Rejected NUL bytes or private key material.' };
  const sizeBytes = encoder.encode(text).length;
  if (sizeBytes > MAX_TEXT_BYTES) return { error: 'Pasted snippet exceeds 100 KB limit.' };
  if (existing.reduce((s, a) => s + payloadBytes(a), 0) + sizeBytes > MAX_TURN_TOTAL_BYTES) return { error: 'Combined attachments exceed 3.5 MB turn limit.' };
  const names = new Set(existing.map((a) => a.name));
  let idx = 1;
  while (names.has(`pasted-snippet-${idx}.txt`)) idx += 1;
  return { attachment: { name: `pasted-snippet-${idx}.txt`, mime_type: 'text/plain', kind: 'text', size_bytes: sizeBytes, text_content: text } };
}

function readAsDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => (typeof reader.result === 'string' ? resolve(reader.result) : reject(new Error('Read failed')));
    reader.onerror = () => reject(new Error('Read failed'));
    reader.readAsDataURL(file);
  });
}

async function processSingleFile(file: File, totalBytes: number): Promise<{ attachment?: TurnAttachment; bytes?: number; error?: string }> {
  const lower = file.name.trim().toLowerCase();
  const mime = (file.type || '').split(';')[0].trim().toLowerCase();
  if (isCredentialFilename(file.name)) return { error: `${file.name}: credential files cannot be attached (rejected for security).` };
  if (BLOCKED_EXTS.some((e) => lower.endsWith(e)) || BLOCKED_MIMES.has(mime) || mime.startsWith('application/vnd.openxmlformats') || mime.startsWith('application/vnd.ms-') || mime.startsWith('application/msword')) return { error: `${file.name}: unsupported or blocked file type.` };
  if (mime.startsWith('image/')) {
    if (!ALLOWED_IMAGE_MIMES.has(mime)) return { error: `${file.name}: unsupported image type (${mime}).` };
    const dataUrl = await resizeImage(file, 1024, MAX_IMAGE_DATA_URI_LEN);
    if (!dataUrl) return { error: `${file.name}: image exceeds 1.4 MB or failed to process.` };
    if (totalBytes + dataUrl.length > MAX_TURN_TOTAL_BYTES) return { error: `${file.name}: exceeds 3.5 MB turn limit.` };
    return { attachment: { name: file.name, mime_type: dataUrl.slice(5).split(';')[0] || mime, kind: 'image', size_bytes: file.size, data_url: dataUrl }, bytes: dataUrl.length };
  }
  if (mime === 'application/pdf' || lower.endsWith('.pdf')) {
    if (file.size > MAX_PDF_BYTES) return { error: `${file.name}: PDF exceeds 2 MB limit.` };
    const hdr = new Uint8Array(await file.slice(0, 5).arrayBuffer());
    if (hdr.length < 5 || hdr[0] !== 0x25 || hdr[1] !== 0x50 || hdr[2] !== 0x44 || hdr[3] !== 0x46 || hdr[4] !== 0x2d) return { error: `${file.name}: invalid PDF signature.` };
    const rawUrl = await readAsDataUrl(file);
    const dataUrl = rawUrl.startsWith('data:application/pdf;base64,') ? rawUrl : `data:application/pdf;base64,${rawUrl.split(',')[1] ?? ''}`;
    if (dataUrl.length > MAX_PDF_DATA_URI_LEN || totalBytes + dataUrl.length > MAX_TURN_TOTAL_BYTES) return { error: `${file.name}: PDF exceeds size limit.` };
    return { attachment: { name: file.name, mime_type: 'application/pdf', kind: 'pdf', size_bytes: file.size, data_url: dataUrl }, bytes: dataUrl.length };
  }
  if (file.size > MAX_TEXT_BYTES) return { error: `${file.name}: text file exceeds 100 KB limit.` };
  let text: string;
  try { text = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer()); } catch { return { error: `${file.name}: binary or non-UTF-8 file rejected.` }; }
  if (text.includes('\0') || text.includes('PRIVATE KEY-----')) return { error: `${file.name}: rejected NUL bytes or private key.` };
  const textBytes = encoder.encode(text).length;
  if (textBytes > MAX_TEXT_BYTES || totalBytes + textBytes > MAX_TURN_TOTAL_BYTES) return { error: `${file.name}: exceeds size limit.` };
  return { attachment: { name: file.name, mime_type: mime || 'text/plain', kind: 'text', size_bytes: textBytes, text_content: text }, bytes: textBytes };
}

export async function processFilesForAttachment(files: File[] | FileList, existing: TurnAttachment[]): Promise<{ added: TurnAttachment[]; errors: string[] }> {
  const added: TurnAttachment[] = [], errors: string[] = [];
  let totalBytes = existing.reduce((sum, a) => sum + payloadBytes(a), 0);
  for (const file of Array.from(files)) {
    if (existing.length + added.length >= MAX_ATTACHMENTS) { errors.push(`${file.name}: maximum ${MAX_ATTACHMENTS} attachments allowed.`); continue; }
    const res = await processSingleFile(file, totalBytes);
    if (res.error) errors.push(res.error);
    else if (res.attachment) { added.push(res.attachment); totalBytes += res.bytes ?? 0; }
  }
  return { added, errors };
}
