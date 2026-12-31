// BlackBoard/ui/src/components/ui/InlineTitleEditor.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; click/pencil inline rename respecting disabled/read-only, keeping error visible on blur.
// 2. [Pattern]: Escape registers at current OverlayDepthContext when focus is inside editor or error is visible; double-Enter guarded by isSubmittingRef.
import { useCallback, useContext, useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent } from 'react';
import { Pencil } from 'lucide-react';
import { OverlayDepthContext, pushOverlayEscape } from '../../utils/overlayStack';

export interface InlineTitleEditorProps {
  value: string; fallbackLabel?: string; onSave: (nextTitle: string) => Promise<void> | void;
  disabled?: boolean; disabledTitle?: string; ariaLabel?: string; editButtonLabel?: string;
  maxLength?: number; className?: string; textClassName?: string; showEditButton?: boolean;
}

export default function InlineTitleEditor({
  value, fallbackLabel = '', onSave, disabled = false, disabledTitle = 'Read-only view',
  ariaLabel = 'Title', editButtonLabel = 'Rename', maxLength = 200,
  className = '', textClassName = 'text-xs font-mono text-text-secondary truncate max-w-[200px]', showEditButton = true,
}: InlineTitleEditorProps) {
  const depth = useContext(OverlayDepthContext);
  const [isEditing, setIsEditing] = useState(false), [draft, setDraft] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false), [errorMessage, setErrorMessage] = useState<string | null>(null);
  const containerRef = useRef<HTMLDivElement>(null), editBtnRef = useRef<HTMLButtonElement>(null);
  const restoreFocusRef = useRef(false), mountedRef = useRef(true), isSubmittingRef = useRef(false), errorMessageRef = useRef<string | null>(null);

  if (disabled && (isEditing || errorMessage)) { setIsEditing(false); setErrorMessage(null); }
  const finishEditing = useCallback((restoreFocus: boolean) => { restoreFocusRef.current = restoreFocus; setErrorMessage(null); setIsEditing(false); }, []);

  useEffect(() => { mountedRef.current = true; return () => { mountedRef.current = false; }; }, []);
  useLayoutEffect(() => { isSubmittingRef.current = isSubmitting; errorMessageRef.current = errorMessage; });
  useLayoutEffect(() => { if ((!isEditing || disabled) && restoreFocusRef.current) { restoreFocusRef.current = false; editBtnRef.current?.focus(); } }, [isEditing, disabled]);
  useEffect(() => {
    if (!isEditing || disabled) return;
    return pushOverlayEscape(() => { if (!isSubmittingRef.current) finishEditing(true); }, depth, () => Boolean(errorMessageRef.current || containerRef.current?.contains(document.activeElement)));
  }, [isEditing, disabled, depth, finishEditing]);

  const startEditing = () => { if (!disabled) { setErrorMessage(null); setDraft(value); setIsEditing(true); } };

  const handleKeyDown = async (e: KeyboardEvent<HTMLInputElement>) => {
    if (disabled || e.nativeEvent.isComposing || isSubmittingRef.current) return;
    if (e.key === 'Escape') { e.preventDefault(); finishEditing(true); return; }
    if (e.key !== 'Enter') return;
    e.preventDefault();
    const clean = draft.trim().replace(/\s+/g, ' ');
    if (!clean || clean === value) { finishEditing(true); return; }
    isSubmittingRef.current = true; setIsSubmitting(true); setErrorMessage(null);
    try {
      await onSave(clean);
      if (mountedRef.current) {
        const active = document.activeElement;
        finishEditing(!active || active === document.body || Boolean(containerRef.current?.contains(active)));
      }
    } catch (err) {
      if (mountedRef.current) setErrorMessage(err instanceof Error && err.message ? err.message : 'Failed to rename');
    } finally {
      isSubmittingRef.current = false;
      if (mountedRef.current) setIsSubmitting(false);
    }
  };

  if (isEditing && !disabled) {
    return (
      <div ref={containerRef} className={`flex items-center gap-1.5 min-w-0 ${className}`}>
        <input
          type="text" aria-label={ariaLabel} aria-invalid={errorMessage ? true : undefined} autoFocus
          disabled={isSubmitting} maxLength={maxLength} value={draft}
          onChange={(e) => { setDraft(e.target.value); if (errorMessage) setErrorMessage(null); }}
          onKeyDown={handleKeyDown}
          onBlur={() => { if (!isSubmittingRef.current && !errorMessage) finishEditing(false); }}
          className="text-xs font-mono bg-bg-tertiary border border-accent rounded px-1.5 py-0.5 text-text-primary outline-none max-w-[220px] disabled:opacity-50"
        />
        {errorMessage && <span className="text-xs text-rose-400 font-sans" role="alert">{errorMessage}</span>}
      </div>
    );
  }

  return (
    <div ref={containerRef} className={`flex items-center gap-1.5 min-w-0 ${className}`}>
      <span
        onClick={disabled ? undefined : startEditing}
        className={`${textClassName} ${disabled ? 'cursor-default' : 'cursor-pointer hover:text-text-primary'}`}
        title={disabled ? disabledTitle : (value ? `${value} (Click to rename)` : undefined)}
      >
        {value || fallbackLabel}
      </span>
      {showEditButton && (
        <button
          ref={editBtnRef} type="button" onClick={startEditing} disabled={disabled}
          aria-label={editButtonLabel} title={disabled ? disabledTitle : editButtonLabel}
          className="p-1 text-text-muted hover:text-text-secondary rounded hover:bg-bg-tertiary transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
        >
          <Pencil size={11} />
        </button>
      )}
    </div>
  );
}
