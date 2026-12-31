// BlackBoard/ui/src/components/admin/ArgoCDInstanceRow.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; pure table row, feedback banner, and header helpers for AdminArgoCDTab.
// 2. [Pattern]: Renders status/access_mode badges, enabled/alerting toggles, and Test/Edit/Delete actions.
import type { ArgoCDInstance, ArgoCDTestResult } from '../../api/types';
import { AdminBtn, Badge } from './AdminPrimitives';

const statusTone = (s: string) =>
  s === 'connected' ? 'emerald' : s === 'degraded' ? 'amber' : s === 'starting' ? 'indigo' : 'slate';

export interface ArgoCDInstanceRowProps {
  inst: ArgoCDInstance;
  busy: boolean;
  onToggleEnabled: (slug: string, enabled: boolean) => void;
  onToggleAlerting: (slug: string, alerting: boolean) => void;
  onTest: (slug: string) => void;
  onEdit: (inst: ArgoCDInstance) => void;
  onDelete: (slug: string) => void;
}

export default function ArgoCDInstanceRow({
  inst, busy, onToggleEnabled, onToggleAlerting, onTest, onEdit, onDelete,
}: ArgoCDInstanceRowProps) {
  return (
    <tr>
      <td className="py-2 pr-3">
        <div className="font-mono font-semibold text-text-primary">{inst.slug}</div>
        <div className="text-[11px] text-text-muted">{inst.display_name || inst.server_url} · {inst.secret_name}</div>
      </td>
      <td className="py-2 pr-3">
        <Badge tone={statusTone(inst.runtime.status)} title={inst.runtime.last_error ?? undefined}>
          {inst.runtime.status}
        </Badge>
        <div className="text-[11px] text-text-muted mt-0.5">{inst.runtime.app_count} apps · {inst.runtime.service_count} svc</div>
      </td>
      <td className="py-2 pr-3">
        <Badge tone={inst.access_mode === 'readwrite' ? 'amber' : 'indigo'}>{inst.access_mode}</Badge>
      </td>
      <td className="py-2 pr-3">
        <div className="flex flex-col gap-1">
          <label className="inline-flex items-center gap-1.5">
            <input type="checkbox" checked={inst.enabled} disabled={busy} aria-label={`Enable ${inst.slug}`}
              onChange={(e) => onToggleEnabled(inst.slug, e.target.checked)} />
            Enabled
          </label>
          <label className="inline-flex items-center gap-1.5">
            <input type="checkbox" checked={inst.alerting_enabled} disabled={busy} aria-label={`Alerting ${inst.slug}`}
              onChange={(e) => onToggleAlerting(inst.slug, e.target.checked)} />
            Alerting
          </label>
        </div>
      </td>
      <td className="py-2 text-right space-x-1.5 whitespace-nowrap">
        <AdminBtn disabled={busy} aria-label={`Test connection for ${inst.slug}`} onClick={() => onTest(inst.slug)}>Test Connection</AdminBtn>
        <AdminBtn disabled={busy} aria-label={`Edit ${inst.slug}`} onClick={() => onEdit(inst)}>Edit</AdminBtn>
        <AdminBtn disabled={busy} aria-label={`Delete ${inst.slug}`} onClick={() => onDelete(inst.slug)}>Delete</AdminBtn>
      </td>
    </tr>
  );
}

export function ArgoCDTestFeedbackBanner({ feedback }: { feedback: { slug: string; result: ArgoCDTestResult } | null }) {
  if (!feedback) return null;
  const { slug, result } = feedback;
  const tone = result.ok
    ? 'border-emerald-500/40 bg-emerald-950/40 text-emerald-200'
    : 'border-rose-500/40 bg-rose-950/50 text-rose-200';
  const ver = result.server_version ? `, ${result.server_version}` : '';
  const text = result.ok
    ? `${slug}: OK (${result.app_count} apps, ${result.latency_ms}ms${ver})`
    : `${slug}: failed (${result.error || 'error'})`;
  return <div role={result.ok ? 'status' : 'alert'} className={`rounded border px-3 py-2 text-xs ${tone}`}>{text}</div>;
}

export function ArgoCDInstanceTable({
  instances, pendingSlugs, ...handlers
}: Omit<ArgoCDInstanceRowProps, 'inst' | 'busy'> & { instances: ArgoCDInstance[]; pendingSlugs: ReadonlySet<string> }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-xs">
        <thead className="border-b border-border text-text-muted">
          <tr>
            <th className="py-1.5 pr-3">Instance</th><th className="py-1.5 pr-3">Status</th>
            <th className="py-1.5 pr-3">Mode</th><th className="py-1.5 pr-3">Toggles</th>
            <th className="py-1.5 text-right">Actions</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-border/60">
          {instances.map((inst) => (
            <ArgoCDInstanceRow key={inst.slug} inst={inst} busy={pendingSlugs.has(inst.slug)} {...handlers} />
          ))}
        </tbody>
      </table>
    </div>
  );
}
