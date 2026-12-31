// BlackBoard/ui/src/components/timekeeper/TimeKeeperPage.tsx
import { useEffect, useRef, useState } from 'react';
import { Plus } from 'lucide-react';
import { useSchedules, useCreateSchedule, useUpdateSchedule, useDeleteSchedule, useToggleSchedule } from '../../hooks/useTimeKeeper';
import type { ScheduleCreatePayload, ScheduleItem } from '../../api/client';
import ScheduleStats from './ScheduleStats';
import ScheduleList from './ScheduleList';
import ScheduleForm from './ScheduleForm';
import ConfirmDialog from '../ui/ConfirmDialog';
import { ErrorState, LoadingSkeleton } from '../ui/EmptyErrorState';

export default function TimeKeeperPage() {
  const { data: schedulesData, isLoading, isError, refetch } = useSchedules();
  const schedules = schedulesData ?? [];
  const createMutation = useCreateSchedule();
  const updateMutation = useUpdateSchedule();
  const deleteMutation = useDeleteSchedule();
  const toggleMutation = useToggleSchedule();

  const [showForm, setShowForm] = useState(false);
  const [editItem, setEditItem] = useState<ScheduleItem | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<ScheduleItem | null>(null);
  const [nowMs, setNowMs] = useState(() => Date.now());
  const deletingRef = useRef(false);

  useEffect(() => {
    const id = setInterval(() => setNowMs(Date.now()), 30_000);
    return () => clearInterval(id);
  }, []);

  function handleCreate(payload: ScheduleCreatePayload) {
    createMutation.mutate(payload, { onSuccess: () => setShowForm(false) });
  }

  function handleUpdate(payload: ScheduleCreatePayload) {
    if (!editItem) return;
    updateMutation.mutate({ id: editItem.id, payload }, { onSuccess: () => setEditItem(null) });
  }

  function handleDelete(id: string) {
    const target = schedules.find((s) => s.id === id) ?? null;
    deleteMutation.reset();
    setDeleteTarget(target);
  }

  function confirmDelete() {
    if (!deleteTarget || deletingRef.current || deleteMutation.isPending) return;
    deletingRef.current = true;
    deleteMutation.mutate(deleteTarget.id, {
      onSuccess: () => setDeleteTarget(null),
      onSettled: () => { deletingRef.current = false; },
    });
  }

  return (
    <div className="h-full flex flex-col p-6 gap-5">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-bold text-text-primary">TimeKeeper</h1>
        <button
          onClick={() => setShowForm(true)}
          className="flex items-center gap-1.5 px-4 py-2 rounded-lg bg-accent text-white text-sm font-semibold hover:bg-accent/80 transition-colors cursor-pointer"
        >
          <Plus className="w-4 h-4" />
          New Schedule
        </button>
      </div>

      <ScheduleStats schedules={schedules} nowMs={nowMs} />

      {isLoading ? (
        <LoadingSkeleton rows={4} heightClass="h-12" label="Loading schedules…" />
      ) : isError && !schedulesData ? (
        <ErrorState message="Failed to load schedules." onRetry={() => void refetch()} />
      ) : (
        <>
          {isError && schedulesData && (
            <div role="alert" className="flex items-center justify-between gap-2 rounded-lg border border-red-500/40 bg-red-950/30 px-3 py-2 text-xs text-red-200">
              <span>Failed to refresh schedules. Showing last loaded schedules.</span>
              <button
                type="button"
                onClick={() => void refetch()}
                className="text-red-100 underline hover:text-white cursor-pointer"
              >
                Retry
              </button>
            </div>
          )}
          <div className="flex-1 min-h-0 rounded-xl bg-bg-secondary border border-border overflow-hidden">
            <ScheduleList
              schedules={schedules}
              nowMs={nowMs}
              onEdit={(s) => setEditItem(s)}
              onToggle={(id) => toggleMutation.mutate(id)}
              onDelete={handleDelete}
            />
          </div>
        </>
      )}

      <div className="text-xs text-text-secondary">
        Showing {schedules.length} schedules (max {import.meta.env.VITE_TK_MAX_PER_USER || 10}/user, {import.meta.env.VITE_TK_MAX_TOTAL || 50} system)
      </div>

      {showForm && (
        <ScheduleForm
          onClose={() => setShowForm(false)}
          onSubmit={handleCreate}
          isSubmitting={createMutation.isPending}
        />
      )}

      {editItem && (
        <ScheduleForm
          key={editItem.id}
          onClose={() => setEditItem(null)}
          onSubmit={handleUpdate}
          editItem={editItem}
          isSubmitting={updateMutation.isPending}
        />
      )}

      <ConfirmDialog
        open={deleteTarget !== null}
        title="Delete Schedule"
        description={deleteTarget ? `Delete schedule "${deleteTarget.name}"?` : 'Delete this schedule?'}
        confirmLabel="Delete"
        tone="danger"
        busy={deleteMutation.isPending}
        error={deleteMutation.isError ? 'Failed to delete schedule. Please try again.' : null}
        onConfirm={confirmDelete}
        onCancel={() => {
          if (deletingRef.current || deleteMutation.isPending) return;
          deleteMutation.reset();
          setDeleteTarget(null);
        }}
      />
    </div>
  );
}
