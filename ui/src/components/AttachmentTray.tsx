// ui/src/components/AttachmentTray.tsx
// @ai-rules:
// 1. [Constraint]: <= 100 lines. Reusable removable attachment chip/thumbnail tray for composers.
// 2. [Accessibility]: Each remove button exposes aria-label="Remove <filename>".
import { FileCode, FileText, X } from 'lucide-react';
import type { TurnAttachment } from '../api/types';

interface AttachmentTrayProps {
  attachments: TurnAttachment[];
  onRemove: (index: number) => void;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1_048_576) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1_048_576).toFixed(1)} MB`;
}

export function AttachmentTray({ attachments, onRemove }: AttachmentTrayProps) {
  if (attachments.length === 0) return null;

  return (
    <div className="flex flex-wrap gap-2 pb-2" data-testid="attachment-tray">
      {attachments.map((att, idx) => (
        <div
          key={`${att.name}-${idx}`}
          className="inline-flex items-center gap-2 rounded-lg border border-border bg-bg-tertiary/80 px-2.5 py-1.5 text-xs text-text-primary max-w-[260px]"
        >
          {att.kind === 'image' && att.data_url ? (
            <img
              src={att.data_url}
              alt={att.name}
              className="h-7 w-7 rounded object-cover border border-border shrink-0"
            />
          ) : att.kind === 'pdf' ? (
            <FileText size={14} className="text-red-400 shrink-0" />
          ) : (
            <FileCode size={14} className="text-accent shrink-0" />
          )}
          <span className="truncate font-mono text-[11px]">{att.name}</span>
          <span className="text-[10px] text-text-muted shrink-0">{formatBytes(att.size_bytes)}</span>
          <button
            type="button"
            aria-label={`Remove ${att.name}`}
            onClick={() => onRemove(idx)}
            className="ml-0.5 rounded p-0.5 text-text-muted hover:text-text-primary hover:bg-bg-secondary transition-colors cursor-pointer"
          >
            <X size={12} />
          </button>
        </div>
      ))}
    </div>
  );
}

export default AttachmentTray;
