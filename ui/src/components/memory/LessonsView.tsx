// BlackBoard/ui/src/components/memory/LessonsView.tsx
// @ai-rules:
// 1. [Pattern]: Table view of lessons learned with creation form and delete.
// 2. [Pattern]: 3 states: loading, empty, populated. Same pattern as IncidentsPage.
// 3. [Pattern]: useLessonsScroll (useInfiniteQuery) replaces the old full-collection useLessons.
//    Channel filter is post-fetch (no Qdrant index on `channel`) -- pages may look sparse when
//    filtered, an accepted limitation (see plan T-5b).
import { useState, useMemo, useRef } from 'react';
import { Link } from 'react-router-dom';
import { Plus, Trash2, Search, Loader2, Network } from 'lucide-react';
import ConfirmDialog from '../ui/ConfirmDialog';
import { EmptyState, ErrorState, LoadingSkeleton } from '../ui/EmptyErrorState';
import { useLessonsScroll, useCreateLesson, useDeleteLesson } from '../../hooks/useMemory';
import { useDebouncedValue } from '../../hooks/useDebouncedValue';

interface LessonForm {
  title: string;
  pattern: string;
  anti_pattern: string;
  keywords: string;
  event_references: string;
}

const EMPTY_FORM: LessonForm = { title: '', pattern: '', anti_pattern: '', keywords: '', event_references: '' };

export default function LessonsView() {
  const [channelFilter, setChannelFilter] = useState<'external' | 'experience' | ''>('');
  const [search, setSearch] = useState('');
  const debouncedSearch = useDebouncedValue(search);

  const {
    data, isLoading, isError, error, refetch, fetchNextPage, hasNextPage, isFetchingNextPage,
  } = useLessonsScroll({ channel: channelFilter || undefined, q: debouncedSearch || undefined });
  const createMutation = useCreateLesson();
  const deleteMutation = useDeleteLesson();
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState<LessonForm>(EMPTY_FORM);
  const [expanded, setExpanded] = useState<string | null>(null);
  const [pendingDelete, setPendingDelete] = useState<{ id: string; title: string } | null>(null);
  const deletingRef = useRef(false);

  const items = useMemo(() => data?.pages.flatMap(p => p.items) ?? [], [data]);
  const isFiltered = Boolean(channelFilter || search.trim());

  if (isLoading) {
    return (
      <div className="p-4">
        <LoadingSkeleton rows={4} label="Loading lessons…" />
      </div>
    );
  }
  if (isError) {
    return (
      <div className="p-4">
        <ErrorState
          message="Failed to load lessons."
          detail={error instanceof Error ? error.message : undefined}
          onRetry={() => refetch()}
        />
      </div>
    );
  }

  const submitLesson = () => {
    createMutation.mutate({
      title: form.title,
      pattern: form.pattern,
      anti_pattern: form.anti_pattern || undefined,
      keywords: form.keywords ? form.keywords.split(',').map(k => k.trim()).filter(Boolean) : undefined,
      event_references: form.event_references ? form.event_references.split(',').map(e => e.trim()).filter(Boolean) : undefined,
    }, {
      onSuccess: () => { setForm(EMPTY_FORM); setShowForm(false); },
    });
  };

  return (
    <div className="h-full overflow-auto p-4">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-sm font-semibold text-text-primary">
          Lessons Learned <span className="text-text-muted font-normal">(loaded {items.length}{hasNextPage ? '+' : ''})</span>
        </h2>
        <button onClick={() => setShowForm(!showForm)}
          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded text-xs font-medium bg-accent/20 text-accent hover:bg-accent/30 transition-colors">
          <Plus size={12} /> New Lesson
        </button>
      </div>

      <div className="mb-3 flex items-center gap-2">
        <div className="relative flex-1 max-w-xs">
          <Search size={12} className="absolute left-2 top-1/2 -translate-y-1/2 text-text-muted" />
          <input className="w-full bg-bg-primary border border-border rounded pl-7 pr-2 py-1.5 text-xs text-text-primary"
            value={search} onChange={e => setSearch(e.target.value)}
            placeholder="Search title or pattern..." />
        </div>
        <select className="bg-bg-primary border border-border rounded px-2 py-1.5 text-xs text-text-primary"
          value={channelFilter} onChange={e => setChannelFilter(e.target.value as 'external' | 'experience' | '')}>
          <option value="">All channels</option>
          <option value="external">external</option>
          <option value="experience">experience</option>
        </select>
      </div>

      {showForm && (
        <div className="mb-4 border border-border rounded-lg p-4 bg-bg-secondary space-y-2">
          <div>
            <label className="block text-[10px] text-text-muted mb-1">Title</label>
            <input className="w-full bg-bg-primary border border-border rounded px-2 py-1.5 text-xs text-text-primary"
              value={form.title} onChange={e => setForm({ ...form, title: e.target.value })}
              placeholder="Pipeline failure triage: infrastructure vs. compliance" />
          </div>
          <div>
            <label className="block text-[10px] text-text-muted mb-1">Pattern (what the correct behavior should be)</label>
            <textarea className="w-full bg-bg-primary border border-border rounded px-2 py-1.5 text-xs text-text-primary resize-none"
              rows={3} value={form.pattern} onChange={e => setForm({ ...form, pattern: e.target.value })}
              placeholder="When multiple tasks fail in a pipeline, infrastructure failures take precedence..." />
          </div>
          <div>
            <label className="block text-[10px] text-text-muted mb-1">Anti-pattern (what the wrong behavior looks like)</label>
            <textarea className="w-full bg-bg-primary border border-border rounded px-2 py-1.5 text-xs text-text-primary resize-none"
              rows={2} value={form.anti_pattern} onChange={e => setForm({ ...form, anti_pattern: e.target.value })}
              placeholder="Selecting the most parseable output as root cause..." />
          </div>
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="block text-[10px] text-text-muted mb-1">Keywords (comma-separated)</label>
              <input className="w-full bg-bg-primary border border-border rounded px-2 py-1.5 text-xs text-text-primary"
                value={form.keywords} onChange={e => setForm({ ...form, keywords: e.target.value })}
                placeholder="pipeline, infrastructure, image-pull" />
            </div>
            <div>
              <label className="block text-[10px] text-text-muted mb-1">Event References (comma-separated)</label>
              <input className="w-full bg-bg-primary border border-border rounded px-2 py-1.5 text-xs text-text-primary"
                value={form.event_references} onChange={e => setForm({ ...form, event_references: e.target.value })}
                placeholder="evt-1b7bb120, evt-f2e5db65" />
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2 pt-1">
            <button onClick={submitLesson} disabled={!form.title || !form.pattern || createMutation.isPending}
              className="px-3 py-1.5 rounded text-xs font-medium bg-green-500/20 text-green-400 hover:bg-green-500/30 transition-colors disabled:opacity-50">
              {createMutation.isPending ? 'Storing...' : 'Store Lesson'}
            </button>
            <button onClick={() => { createMutation.reset?.(); setShowForm(false); setForm(EMPTY_FORM); }}
              className="px-3 py-1.5 rounded text-xs font-medium text-text-muted hover:bg-bg-tertiary transition-colors">
              Cancel
            </button>
            {createMutation.isError && (
              <span role="alert" className="text-xs text-rose-400">Failed to store lesson. Try again.</span>
            )}
          </div>
        </div>
      )}

      {items.length === 0 && !showForm ? (
        <EmptyState
          message="No lessons learned yet. Create one manually or use the Extract wizard to extract from a document."
          isFiltered={isFiltered}
          filterHint="No lessons match your active filters."
          onClearFilter={() => { setSearch(''); setChannelFilter(''); }}
        />
      ) : (
        <div className="space-y-2">
          {items.map((l) => {
            const p = l.payload;
            const isExpanded = expanded === p.lesson_id;
            return (
              <div key={p.lesson_id}
                className="border border-border rounded-lg bg-bg-secondary hover:bg-bg-tertiary transition-colors cursor-pointer"
                onClick={() => setExpanded(isExpanded ? null : p.lesson_id)}>
                <div className="px-4 py-3 flex items-start justify-between gap-3">
                  <div className="flex-1 min-w-0">
                    <div className="text-xs font-medium text-text-primary">{p.title}</div>
                    <div className="text-[11px] text-text-muted mt-1 line-clamp-2">{p.pattern}</div>
                    {p.keywords.length > 0 && (
                      <div className="flex gap-1 mt-1.5 flex-wrap">
                        {p.keywords.map(kw => (
                          <span key={kw} className="px-1.5 py-0.5 rounded text-[9px] font-medium bg-accent/10 text-accent">{kw}</span>
                        ))}
                      </div>
                    )}
                  </div>
                  <div className="flex items-center gap-1 flex-shrink-0">
                    <Link
                      to={`/cortex?view=nebulae&focus=${encodeURIComponent(`lesson:${l.id}`)}`}
                      onClick={(e) => e.stopPropagation()}
                      className="inline-flex items-center gap-1 px-2 py-1 rounded text-[11px] font-medium text-text-muted hover:text-accent hover:bg-accent/10 transition-colors"
                      title="View in Cortex">
                      <Network size={11} /> View in Cortex
                    </Link>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        deleteMutation.reset?.();
                        setPendingDelete({ id: p.lesson_id, title: p.title });
                      }}
                      className="p-1.5 rounded text-text-muted hover:text-red-400 hover:bg-red-400/10 transition-colors"
                      aria-label={`Delete lesson ${p.title}`}
                      title="Delete lesson"
                    >
                      <Trash2 size={12} />
                    </button>
                  </div>
                </div>
                {isExpanded && (
                  <div className="px-4 pb-3 border-t border-border pt-3 space-y-2 text-xs">
                    {p.anti_pattern && (
                      <div><span className="text-text-muted">Anti-pattern:</span> <span className="text-text-secondary">{p.anti_pattern}</span></div>
                    )}
                    {p.event_references.length > 0 && (
                      <div><span className="text-text-muted">Events:</span> <span className="text-text-secondary font-mono">{p.event_references.join(', ')}</span></div>
                    )}
                    <div><span className="text-text-muted">Created:</span> <span className="text-text-secondary">{new Date(p.created_at * 1000).toLocaleString()}</span></div>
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
        title="Delete Lesson"
        description={pendingDelete ? `Delete lesson "${pendingDelete.title}"? This cannot be undone.` : undefined}
        confirmLabel="Delete"
        tone="danger"
        busy={deleteMutation.isPending}
        error={deleteMutation.isError ? 'Failed to delete lesson. Try again.' : null}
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
