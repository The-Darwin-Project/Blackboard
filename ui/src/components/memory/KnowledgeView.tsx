// BlackBoard/ui/src/components/memory/KnowledgeView.tsx
// @ai-rules:
// 1. [Pattern]: Table view of knowledge facts with create form, inline edit, and delete.
// 2. [Pattern]: 3 states: loading, empty, populated. Same pattern as LessonsView + NotebookPanel inline edit.
// 3. [Constraint]: Scope values match backend regex: convention | ownership | historical | relationship.
// 4. [Gotcha]: Identity fields (topic, scope) are immutable after creation -- PATCH only allows fact, source, confidence, valid_until.
// 5. [Pattern]: useKnowledgeScroll (useInfiniteQuery) replaces the old full-collection useKnowledge --
//    "loaded N" + "Load more" never implies N is the corpus size. Scope filter is server-side
//    (Qdrant indexed); q is a free-text substring applied on each fetched page only.
import { useState, useCallback, useMemo, useRef } from 'react';
import { Link } from 'react-router-dom';
import { Plus, Trash2, Pencil, Check, X, AlertTriangle, Search, Loader2, Network } from 'lucide-react';
import ConfirmDialog from '../ui/ConfirmDialog';
import { EmptyState, ErrorState, LoadingSkeleton } from '../ui/EmptyErrorState';
import { useKnowledgeScroll, useCreateKnowledge, useUpdateKnowledge, useDeleteKnowledge } from '../../hooks/useMemory';
import { useDebouncedValue } from '../../hooks/useDebouncedValue';
import type { KnowledgeScope } from '../../api/types';

const SCOPES: KnowledgeScope[] = ['convention', 'ownership', 'historical', 'relationship'];

const SCOPE_COLORS: Record<KnowledgeScope, string> = {
  convention: 'bg-emerald-500/20 text-emerald-300',
  ownership: 'bg-blue-500/20 text-blue-300',
  historical: 'bg-purple-500/20 text-purple-300',
  relationship: 'bg-amber-500/20 text-amber-300',
};

const SOURCE_COLORS: Record<string, string> = {
  admin: 'bg-cyan-500/20 text-cyan-300',
  field_notes: 'bg-orange-500/20 text-orange-300',
};

interface CreateForm {
  topic: string;
  fact: string;
  scope: KnowledgeScope;
  source: string;
  confidence: string;
}

const EMPTY_FORM: CreateForm = {
  topic: '',
  fact: '',
  scope: 'convention',
  source: 'admin',
  confidence: '1.0',
};

function ConfidenceBadge({ value }: { value: number }) {
  const color = value >= 0.7
    ? 'bg-emerald-500/20 text-emerald-300'
    : value >= 0.3
      ? 'bg-amber-500/20 text-amber-300'
      : 'bg-red-500/20 text-red-300';
  return (
    <span className={`inline-flex px-1.5 py-0.5 rounded text-[9px] font-mono font-medium ${color}`}>
      {value.toFixed(1)}
    </span>
  );
}

function StaleBadge({ validUntil }: { validUntil: number | null }) {
  const [nowSec] = useState(() => Date.now() / 1000);
  if (!validUntil || validUntil > nowSec) return null;
  return (
    <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded text-[9px] font-medium bg-red-500/20 text-red-300">
      <AlertTriangle size={9} /> STALE
    </span>
  );
}

export default function KnowledgeView() {
  const [scopeFilter, setScopeFilter] = useState<KnowledgeScope | ''>('');
  const [search, setSearch] = useState('');
  const debouncedSearch = useDebouncedValue(search);

  const {
    data, isLoading, isError, error, refetch, fetchNextPage, hasNextPage, isFetchingNextPage,
  } = useKnowledgeScroll({ scope: scopeFilter || undefined, q: debouncedSearch || undefined });
  const createMutation = useCreateKnowledge();
  const updateMutation = useUpdateKnowledge();
  const deleteMutation = useDeleteKnowledge();

  const items = useMemo(() => data?.pages.flatMap(p => p.items) ?? [], [data]);
  const isFiltered = Boolean(scopeFilter || search.trim());

  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState<CreateForm>(EMPTY_FORM);
  const [expanded, setExpanded] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editFact, setEditFact] = useState('');
  const [pendingDelete, setPendingDelete] = useState<{ id: string; topic: string } | null>(null);
  const deletingRef = useRef(false);

  const submitFact = () => {
    const trimmedTopic = form.topic.trim();
    const trimmedFact = form.fact.trim();
    if (!trimmedTopic || !trimmedFact) return;
    const confidence = parseFloat(form.confidence);
    if (isNaN(confidence) || confidence < 0 || confidence > 1) return;
    createMutation.mutate({
      topic: trimmedTopic,
      fact: trimmedFact,
      scope: form.scope,
      source: form.source.trim() || 'admin',
      confidence,
    }, {
      onSuccess: () => { setForm(EMPTY_FORM); setShowForm(false); },
    });
  };

  const startEdit = useCallback((knowledgeId: string, currentFact: string) => {
    setEditingId(knowledgeId);
    setEditFact(currentFact);
  }, []);

  const commitEdit = useCallback((knowledgeId: string) => {
    if (editFact.trim()) {
      updateMutation.mutate({ id: knowledgeId, updates: { fact: editFact.trim() } }, {
        onSuccess: () => setEditingId(prev => prev === knowledgeId ? null : prev),
      });
    } else {
      setEditingId(null);
    }
  }, [editFact, updateMutation]);

  if (isLoading) {
    return (
      <div className="p-4">
        <LoadingSkeleton rows={4} label="Loading reference facts…" />
      </div>
    );
  }
  if (isError) {
    return (
      <div className="p-4">
        <ErrorState
          message="Failed to load reference facts."
          detail={error instanceof Error ? error.message : undefined}
          onRetry={() => refetch()}
        />
      </div>
    );
  }

  return (
    <div className="h-full overflow-auto p-4">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-sm font-semibold text-text-primary">
          Reference Facts <span className="text-text-muted font-normal">(loaded {items.length}{hasNextPage ? '+' : ''})</span>
        </h2>
        <button onClick={() => setShowForm(!showForm)}
          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded text-xs font-medium bg-accent/20 text-accent hover:bg-accent/30 transition-colors">
          <Plus size={12} /> New Fact
        </button>
      </div>

      <div className="mb-3 flex items-center gap-2">
        <div className="relative flex-1 max-w-xs">
          <Search size={12} className="absolute left-2 top-1/2 -translate-y-1/2 text-text-muted" />
          <input className="w-full bg-bg-primary border border-border rounded pl-7 pr-2 py-1.5 text-xs text-text-primary"
            value={search} onChange={e => setSearch(e.target.value)}
            placeholder="Search topic or fact..." />
        </div>
        <select className="bg-bg-primary border border-border rounded px-2 py-1.5 text-xs text-text-primary"
          value={scopeFilter} onChange={e => setScopeFilter(e.target.value as KnowledgeScope | '')}>
          <option value="">All scopes</option>
          {SCOPES.map(s => <option key={s} value={s}>{s}</option>)}
        </select>
      </div>

      {showForm && (
        <div className="mb-4 border border-border rounded-lg p-4 bg-bg-secondary space-y-2">
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="block text-[10px] text-text-muted mb-1">Topic</label>
              <input className="w-full bg-bg-primary border border-border rounded px-2 py-1.5 text-xs text-text-primary"
                value={form.topic} onChange={e => setForm({ ...form, topic: e.target.value })}
                placeholder="e.g. CNV nightly pipeline owner" maxLength={200} />
            </div>
            <div>
              <label className="block text-[10px] text-text-muted mb-1">Scope</label>
              <select className="w-full bg-bg-primary border border-border rounded px-2 py-1.5 text-xs text-text-primary"
                value={form.scope} onChange={e => setForm({ ...form, scope: e.target.value as KnowledgeScope })}>
                {SCOPES.map(s => <option key={s} value={s}>{s}</option>)}
              </select>
            </div>
          </div>
          <div>
            <label className="block text-[10px] text-text-muted mb-1">Fact</label>
            <textarea className="w-full bg-bg-primary border border-border rounded px-2 py-1.5 text-xs text-text-primary resize-none"
              rows={3} value={form.fact} onChange={e => setForm({ ...form, fact: e.target.value })}
              placeholder="The nightly pipeline is owned by the Release Engineering team..." maxLength={2000} />
          </div>
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="block text-[10px] text-text-muted mb-1">Source</label>
              <input className="w-full bg-bg-primary border border-border rounded px-2 py-1.5 text-xs text-text-primary"
                value={form.source} onChange={e => setForm({ ...form, source: e.target.value })}
                placeholder="admin" maxLength={200} />
            </div>
            <div>
              <label className="block text-[10px] text-text-muted mb-1">Confidence (0.0 - 1.0)</label>
              <input className="w-full bg-bg-primary border border-border rounded px-2 py-1.5 text-xs text-text-primary"
                type="number" min="0" max="1" step="0.1"
                value={form.confidence} onChange={e => setForm({ ...form, confidence: e.target.value })} />
            </div>
          </div>
          <div className="flex gap-2 pt-1 items-center">
            <button onClick={submitFact}
              disabled={!form.topic.trim() || !form.fact.trim() || createMutation.isPending}
              className="px-3 py-1.5 rounded text-xs font-medium bg-green-500/20 text-green-400 hover:bg-green-500/30 transition-colors disabled:opacity-50">
              {createMutation.isPending ? 'Storing...' : 'Store Fact'}
            </button>
            <button onClick={() => { setShowForm(false); setForm(EMPTY_FORM); }}
              className="px-3 py-1.5 rounded text-xs font-medium text-text-muted hover:bg-bg-tertiary transition-colors">
              Cancel
            </button>
            {createMutation.isError && (
              <span className="text-[10px] text-red-400">Failed to store fact. Try again.</span>
            )}
          </div>
        </div>
      )}

      {items.length === 0 && !showForm ? (
        <EmptyState
          message="No reference facts yet. Create one manually or let the Nightwatcher digest them from Field Notes."
          isFiltered={isFiltered}
          filterHint="No reference facts match your active filters."
          onClearFilter={() => { setSearch(''); setScopeFilter(''); }}
        />
      ) : (
        <div className="space-y-2">
          {items.map((point) => {
            const p = point.payload;
            const isExpanded = expanded === p.knowledge_id;
            const isEditing = editingId === p.knowledge_id;
            return (
              <div key={p.knowledge_id}
                className="group border border-border rounded-lg bg-bg-secondary hover:bg-bg-tertiary transition-colors cursor-pointer"
                onClick={() => { if (!isEditing) setExpanded(isExpanded ? null : p.knowledge_id); }}>
                <div className="px-4 py-3 flex items-start justify-between gap-3">
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-1.5 mb-1.5 flex-wrap">
                      <span className={`inline-flex px-1.5 py-0.5 rounded text-[10px] font-medium ${SCOPE_COLORS[p.scope] ?? 'bg-gray-500/20 text-gray-300'}`}>
                        {p.scope}
                      </span>
                      <span className={`inline-flex px-1.5 py-0.5 rounded text-[10px] font-medium ${SOURCE_COLORS[p.source] ?? 'bg-gray-500/20 text-gray-300'}`}>
                        {p.source}
                      </span>
                      <ConfidenceBadge value={p.confidence} />
                      <StaleBadge validUntil={p.valid_until} />
                    </div>
                    <div className="text-xs font-medium text-text-primary">{p.topic}</div>
                    {isEditing ? (
                      <div className="mt-1.5 flex items-start gap-1" onClick={e => e.stopPropagation()}>
                        <textarea
                          className="flex-1 bg-bg-primary border border-border rounded px-2 py-1 text-xs text-text-primary resize-none focus:outline-none focus:border-accent"
                          value={editFact}
                          onChange={e => setEditFact(e.target.value)}
                          onKeyDown={e => {
                            if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); commitEdit(p.knowledge_id); }
                            if (e.key === 'Escape') setEditingId(null);
                          }}
                          rows={3}
                          maxLength={2000}
                          autoFocus
                        />
                        <button onClick={() => commitEdit(p.knowledge_id)} className="p-1 text-emerald-400 hover:text-emerald-300" title="Save">
                          <Check size={14} />
                        </button>
                        <button onClick={() => setEditingId(null)} className="p-1 text-text-muted hover:text-text-secondary" title="Cancel">
                          <X size={14} />
                        </button>
                        {updateMutation.isError && (
                          <span className="text-[10px] text-red-400 ml-1">Save failed</span>
                        )}
                      </div>
                    ) : (
                      <div className="text-[11px] text-text-muted mt-1 line-clamp-2">{p.fact}</div>
                    )}
                  </div>
                  {!isEditing && (
                    <div className="flex items-center gap-1 flex-shrink-0">
                      <Link
                        to={`/cortex?view=nebulae&focus=${encodeURIComponent(`knowledge:${point.id}`)}`}
                        onClick={(e) => e.stopPropagation()}
                        className="inline-flex items-center gap-1 px-2 py-1 rounded text-[11px] font-medium text-text-muted hover:text-accent hover:bg-accent/10 transition-colors"
                        title="View in Cortex">
                        <Network size={11} /> View in Cortex
                      </Link>
                      <div className="flex items-center gap-0.5 opacity-0 group-hover:opacity-100 focus-within:opacity-100 transition-opacity">
                        <button
                          type="button"
                          onClick={(e) => { e.stopPropagation(); startEdit(p.knowledge_id, p.fact); }}
                          className="p-1 text-text-muted hover:text-accent"
                          aria-label={`Edit fact ${p.topic}`}
                          title="Edit fact"
                        >
                          <Pencil size={12} />
                        </button>
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            deleteMutation.reset?.();
                            setPendingDelete({ id: p.knowledge_id, topic: p.topic });
                          }}
                          className="p-1.5 rounded text-text-muted hover:text-red-400 hover:bg-red-400/10 transition-colors"
                          aria-label={`Delete fact ${p.topic}`}
                          title="Delete fact"
                        >
                          <Trash2 size={12} />
                        </button>
                      </div>
                    </div>
                  )}
                </div>
                {isExpanded && !isEditing && (
                  <div className="px-4 pb-3 border-t border-border pt-3 space-y-2 text-xs">
                    <div><span className="text-text-muted">Full fact:</span> <span className="text-text-secondary">{p.fact}</span></div>
                    <div><span className="text-text-muted">Source:</span> <span className="text-text-secondary">{p.source}</span></div>
                    <div><span className="text-text-muted">Confidence:</span> <span className="text-text-secondary">{p.confidence}</span></div>
                    {p.valid_until && (
                      <div><span className="text-text-muted">Valid until:</span> <span className="text-text-secondary">{new Date(p.valid_until * 1000).toLocaleString()}</span></div>
                    )}
                    <div><span className="text-text-muted">Created:</span> <span className="text-text-secondary">{new Date(p.created_at * 1000).toLocaleString()}</span></div>
                    {p.updated_at !== p.created_at && (
                      <div><span className="text-text-muted">Updated:</span> <span className="text-text-secondary">{new Date(p.updated_at * 1000).toLocaleString()}</span></div>
                    )}
                  </div>
                )}
              </div>
            );
          })}
          {hasNextPage && (
            <button onClick={() => fetchNextPage()} disabled={isFetchingNextPage}
              className="w-full py-2 rounded text-xs font-medium text-text-muted hover:text-text-secondary hover:bg-bg-tertiary transition-colors disabled:opacity-50 flex items-center justify-center gap-1.5">
              {isFetchingNextPage ? <><Loader2 size={12} className="animate-spin" /> Loading...</> : 'Load more'}
            </button>
          )}
        </div>
      )}

      <ConfirmDialog
        open={pendingDelete !== null}
        title="Delete Fact"
        description={pendingDelete ? `Delete fact "${pendingDelete.topic}"? This cannot be undone.` : undefined}
        confirmLabel="Delete"
        tone="danger"
        busy={deleteMutation.isPending}
        error={deleteMutation.isError ? 'Failed to delete fact. Try again.' : null}
        onCancel={() => { if (deleteMutation.isPending || deletingRef.current) return; deleteMutation.reset?.(); setPendingDelete(null); }}
        onConfirm={() => {
          if (!pendingDelete || deleteMutation.isPending || deletingRef.current) return;
          const targetId = pendingDelete.id;
          deletingRef.current = true;
          deleteMutation.mutate(targetId, {
            onSuccess: () => setPendingDelete(prev => (prev?.id === targetId ? null : prev)),
            onSettled: () => { deletingRef.current = false; },
          });
        }}
      />
    </div>
  );
}
