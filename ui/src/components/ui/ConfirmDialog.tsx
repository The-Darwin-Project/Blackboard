// BlackBoard/ui/src/components/ui/ConfirmDialog.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; built on Modal to replace blocking window.confirm/alert/prompt dialogs.
// 2. [Pattern]: Inner form mounts only when open; passes trimmed string in prompt mode or undefined in confirm mode.
import { useId, useRef, useState, type FormEvent, type ReactNode, type RefObject } from 'react';
import Modal from './Modal';

export interface ConfirmDialogProps {
  open: boolean;
  title: string;
  description?: ReactNode;
  confirmLabel?: string;
  cancelLabel?: string;
  tone?: 'danger' | 'warning' | 'default';
  busy?: boolean;
  error?: string | null;
  promptLabel?: string;
  promptPlaceholder?: string;
  defaultValue?: string;
  promptRequired?: boolean;
  onConfirm: (value?: string) => void;
  onCancel: () => void;
}

const CONFIRM_TONE: Record<NonNullable<ConfirmDialogProps['tone']>, string> = {
  danger: 'bg-rose-950/60 border-rose-600/50 text-rose-200 hover:bg-rose-900/70',
  warning: 'bg-amber-950/60 border-amber-600/50 text-amber-200 hover:bg-amber-900/70',
  default: 'bg-accent/20 border-accent/40 text-accent-text hover:bg-accent/30',
};

function ConfirmDialogBody({
  description, confirmLabel = 'Confirm', cancelLabel = 'Cancel', tone = 'default', busy = false,
  error, promptLabel, promptPlaceholder, defaultValue = '', promptRequired = false, onConfirm, onCancel,
  inputRef, confirmRef,
}: ConfirmDialogProps & { inputRef: RefObject<HTMLInputElement | null>; confirmRef: RefObject<HTMLButtonElement | null> }) {
  const inputId = useId();
  const [value, setValue] = useState(defaultValue);
  const hasPrompt = promptLabel !== undefined;

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (busy) return;
    const trimmed = value.trim();
    if (hasPrompt && promptRequired && !trimmed) return;
    onConfirm(hasPrompt ? trimmed : undefined);
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      {description && <div className="text-xs text-text-secondary leading-relaxed">{description}</div>}
      {error && (
        <div role="alert" className="rounded border border-rose-500/40 bg-rose-950/50 px-3 py-2 text-xs text-rose-200">
          {error}
        </div>
      )}
      {hasPrompt && (
        <div className="space-y-1">
          <label htmlFor={inputId} className="block text-xs font-medium text-text-secondary">{promptLabel}</label>
          <input
            ref={inputRef} id={inputId} type="text" value={value} placeholder={promptPlaceholder}
            required={promptRequired} disabled={busy} onChange={(e) => setValue(e.target.value)}
            className="w-full rounded border border-border bg-bg-primary px-2.5 py-1.5 text-xs text-text-primary focus:border-accent focus:outline-none disabled:opacity-50"
          />
        </div>
      )}
      <div className="flex justify-end gap-2 pt-1">
        <button
          type="button" disabled={busy} onClick={onCancel}
          className="rounded border border-border bg-bg-tertiary px-3 py-1.5 text-xs font-medium text-text-secondary hover:text-text-primary disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
        >
          {cancelLabel}
        </button>
        <button
          ref={hasPrompt ? undefined : confirmRef} type="submit" disabled={busy || (hasPrompt && promptRequired && !value.trim())}
          className={`rounded border px-3 py-1.5 text-xs font-medium disabled:opacity-40 disabled:cursor-not-allowed transition-colors ${CONFIRM_TONE[tone]}`}
        >
          {busy ? 'Working…' : confirmLabel}
        </button>
      </div>
    </form>
  );
}

export default function ConfirmDialog(props: ConfirmDialogProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const confirmRef = useRef<HTMLButtonElement>(null);
  const hasPrompt = props.promptLabel !== undefined;
  return (
    <Modal
      open={props.open} onClose={props.onCancel} title={props.title} closeDisabled={props.busy}
      maxWidthClass="max-w-sm" initialFocusRef={hasPrompt ? inputRef : confirmRef}
    >
      {props.open && <ConfirmDialogBody {...props} inputRef={inputRef} confirmRef={confirmRef} />}
    </Modal>
  );
}
