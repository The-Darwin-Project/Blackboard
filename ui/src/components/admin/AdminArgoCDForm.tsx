// BlackBoard/ui/src/components/admin/AdminArgoCDForm.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; K8s secret_name pointer only -- ZERO plaintext password/token inputs.
// 2. [Pattern]: G1 inline guidance documents label darwin.io/secret-type: argocd and Secret keys in darwin namespace.
import { useState, useRef, type FormEvent } from 'react';
import type { ArgoCDInstance, ArgoCDInstanceCreateInput, ArgoCDInstanceUpdateInput } from '../../api/types';
import { AdminBtn, AdminInput, AdminSelect } from './AdminPrimitives';

interface Props {
  initial?: ArgoCDInstance | null;
  busy: boolean;
  onSubmit: (payload: ArgoCDInstanceCreateInput | ArgoCDInstanceUpdateInput, slug?: string) => Promise<void>;
  onCancel: () => void;
}

export default function AdminArgoCDForm({ initial, busy, onSubmit, onCancel }: Props) {
  const isEdit = Boolean(initial);
  const [slug, setSlug] = useState(initial?.slug ?? '');
  const [displayName, setDisplayName] = useState(initial?.display_name ?? '');
  const [serverUrl, setServerUrl] = useState(initial?.server_url ?? '');
  const [secretName, setSecretName] = useState(initial?.secret_name ?? '');
  const [nsFilter, setNsFilter] = useState(initial?.app_namespace_filter ?? '');
  const [accessMode, setAccessMode] = useState<'readonly' | 'readwrite'>(initial?.access_mode ?? 'readonly');
  const [insecureTls, setInsecureTls] = useState(initial?.insecure_tls ?? true);
  const [enabled, setEnabled] = useState(initial?.enabled ?? true);
  const [alertingEnabled, setAlertingEnabled] = useState(initial?.alerting_enabled ?? true);
  const submittingRef = useRef(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (submittingRef.current || busy) return;
    submittingRef.current = true;
    try {
      const shared = {
        display_name: displayName.trim(),
        server_url: serverUrl.trim(),
        secret_name: secretName.trim(),
        insecure_tls: insecureTls,
        access_mode: accessMode,
        enabled,
        alerting_enabled: alertingEnabled,
        app_namespace_filter: nsFilter.trim(),
      };
      if (isEdit && initial) await onSubmit(shared, initial.slug);
      else await onSubmit({ slug: slug.trim().toLowerCase(), ...shared });
    } finally {
      submittingRef.current = false;
    }
  };

  return (
    <form onSubmit={handleSubmit} className="rounded border border-border bg-bg-primary p-3 space-y-3">
      <div className="rounded border border-indigo-700/40 bg-indigo-950/30 px-2.5 py-2 text-[11px] text-indigo-200">
        Reference a Kubernetes Secret in the <code className="font-mono">darwin</code> namespace with label{' '}
        <code className="font-mono">darwin.io/secret-type: argocd</code>, required key{' '}
        <code className="font-mono">auth-token</code>, and optional <code className="font-mono">server</code> key.
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
        <AdminInput name="slug" placeholder="Slug (e.g. prod-eu-gitops)" value={slug} onChange={e => setSlug(e.target.value.toLowerCase())} disabled={isEdit} required />
        <AdminInput name="display_name" placeholder="Display name" value={displayName} onChange={e => setDisplayName(e.target.value)} />
        <AdminInput name="server_url" placeholder="Server URL (https://argocd.example.com)" value={serverUrl} onChange={e => setServerUrl(e.target.value)} />
        <AdminInput name="secret_name" placeholder="K8s Secret name" value={secretName} onChange={e => setSecretName(e.target.value)} required />
        <AdminInput name="app_namespace_filter" placeholder="App namespace filter (comma-sep)" value={nsFilter} onChange={e => setNsFilter(e.target.value)} />
        <AdminSelect name="access_mode" value={accessMode} onChange={e => setAccessMode(e.target.value as 'readonly' | 'readwrite')}>
          <option value="readonly">readonly</option>
          <option value="readwrite">readwrite</option>
        </AdminSelect>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-text-secondary">
        <div className="flex flex-wrap items-center gap-4">
          <label className="inline-flex items-center gap-1.5"><input type="checkbox" checked={insecureTls} onChange={e => setInsecureTls(e.target.checked)} />Insecure TLS</label>
          <label className="inline-flex items-center gap-1.5"><input type="checkbox" checked={enabled} onChange={e => setEnabled(e.target.checked)} />Enabled</label>
          <label className="inline-flex items-center gap-1.5"><input type="checkbox" checked={alertingEnabled} onChange={e => setAlertingEnabled(e.target.checked)} />Alerting</label>
        </div>
        <div className="flex items-center gap-2">
          <AdminBtn onClick={onCancel} disabled={busy}>Cancel</AdminBtn>
          <AdminBtn type="submit" variant="primary" disabled={busy}>{isEdit ? 'Save' : 'Create'}</AdminBtn>
        </div>
      </div>
    </form>
  );
}
