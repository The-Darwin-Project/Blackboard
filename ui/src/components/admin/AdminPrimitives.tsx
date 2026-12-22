// BlackBoard/ui/src/components/admin/AdminPrimitives.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; exports ONLY React components (react-refresh/only-export-components clean).
// 2. [Pattern]: Shared dark-theme primitives for /admin 5-tab console.
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, SelectHTMLAttributes } from 'react';

export function ErrorBanner({ message, onDismiss }: { message: string | null; onDismiss?: () => void }) {
  if (!message) return null;
  return (
    <div role="alert" className="flex items-center justify-between gap-2 rounded border border-rose-500/40 bg-rose-950/50 px-3 py-2 text-xs text-rose-200">
      <span>{message}</span>
      {onDismiss && <button type="button" onClick={onDismiss} className="text-rose-300 hover:text-white">Dismiss</button>}
    </div>
  );
}

export function AdminCard({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) {
  return (
    <section className="rounded-lg border border-border bg-bg-secondary p-4 space-y-3">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-sm font-semibold text-text-primary">{title}</h2>
        {action}
      </div>
      {children}
    </section>
  );
}

const TONE_CLS: Record<string, string> = {
  slate: 'bg-slate-800 text-slate-300 border-slate-700',
  indigo: 'bg-indigo-950/60 text-indigo-300 border-indigo-700/50',
  amber: 'bg-amber-950/60 text-amber-300 border-amber-700/50',
  emerald: 'bg-emerald-950/60 text-emerald-300 border-emerald-700/50',
  rose: 'bg-rose-950/60 text-rose-300 border-rose-700/50',
};

export function Badge({ children, tone = 'slate', title }: { children: ReactNode; tone?: keyof typeof TONE_CLS; title?: string }) {
  return (
    <span title={title} className={`inline-flex items-center rounded border px-1.5 py-0.5 text-[11px] font-medium ${TONE_CLS[tone] ?? TONE_CLS.slate}`}>
      {children}
    </span>
  );
}

export function EmptyHint({ text }: { text: string }) {
  return <p className="text-xs italic text-text-muted py-2">{text}</p>;
}

export function AdminInput({ className = '', ...props }: InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={`min-w-0 rounded border border-border bg-bg-primary px-2.5 py-1.5 text-xs text-text-primary focus:border-accent focus:outline-none ${className}`} />;
}

export function AdminSelect({ className = '', ...props }: SelectHTMLAttributes<HTMLSelectElement>) {
  return <select {...props} className={`rounded border border-border bg-bg-primary px-2.5 py-1.5 text-xs text-text-primary focus:border-accent focus:outline-none ${className}`} />;
}

export function AdminBtn({ variant = 'default', className = '', type = 'button', ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'default' | 'primary' }) {
  const base = variant === 'primary'
    ? 'bg-accent/20 border-accent/40 text-accent hover:bg-accent/30'
    : 'bg-bg-tertiary border-border text-text-secondary hover:text-text-primary';
  return <button type={type} {...props} className={`rounded border px-2.5 py-1 text-xs font-medium disabled:opacity-40 disabled:cursor-not-allowed ${base} ${className}`} />;
}
