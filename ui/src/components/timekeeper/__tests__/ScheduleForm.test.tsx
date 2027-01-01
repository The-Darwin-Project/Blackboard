// BlackBoard/ui/src/components/timekeeper/__tests__/ScheduleForm.test.tsx
// @ai-rules:
// 1. [Constraint]: Tests ScheduleForm validation, modal accessibility/Escape containment, and URL/timezone guards.
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi, afterEach } from 'vitest';
import ScheduleForm from '../ScheduleForm';
import { parseFireAtEpoch } from '../scheduleTime';
import type { ScheduleItem } from '../../../api/client';

vi.mock('../../../contexts/AuthContext', () => ({
  useAuth: () => ({ user: { profile: { email: 'alice@example.com' } } }),
}));

vi.mock('../../../hooks/useTimeKeeper', () => ({
  useRefineInstructions: () => ({
    mutateAsync: vi.fn(),
    isPending: false,
  }),
}));

const editFixture: ScheduleItem = {
  id: 'sched-1',
  name: 'Morning Health Check',
  schedule_type: 'one_shot',
  cron: null,
  fire_at: Date.UTC(2026, 5, 15, 9, 30) / 1000,
  repo_url: null,
  mr_url: null,
  service: 'api',
  instructions: 'Verify service health and report any anomalies.',
  approval_mode: 'autonomous',
  on_failure: 'notify',
  notify_emails: ['alice@example.com'],
  enabled: true,
  created_by: 'alice@example.com',
  created_at: Date.UTC(2026, 5, 1, 0, 0) / 1000,
  last_fired: null,
};

describe('ScheduleForm', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('submits one-shot fire_at parsed explicitly as UTC (TZ-independent via Date.parse spy)', () => {
    const parseSpy = vi.spyOn(Date, 'parse');
    const onSubmit = vi.fn();
    render(<ScheduleForm onClose={vi.fn()} onSubmit={onSubmit} />);

    fireEvent.change(screen.getByLabelText('Date *'), { target: { value: '2026-06-15' } });
    fireEvent.change(screen.getByLabelText('Time (UTC) *'), { target: { value: '09:30' } });
    fireEvent.change(screen.getByLabelText('Schedule Name *'), { target: { value: 'UTC Check Schedule' } });
    fireEvent.change(screen.getByLabelText('Instructions *'), {
      target: { value: 'Verify the schedule fires at exact UTC epoch.' },
    });

    fireEvent.click(screen.getByRole('button', { name: 'Create Schedule' }));

    expect(parseSpy).toHaveBeenCalledWith('2026-06-15T09:30Z');
    expect(onSubmit).toHaveBeenCalledTimes(1);
    const payload = onSubmit.mock.calls[0][0];
    expect(payload.fire_at).toBe(Date.UTC(2026, 5, 15, 9, 30) / 1000);
  });

  it('normalizes compact +0200/+0530 offsets and rejects rollover dates and named zones', () => {
    const parseSpy = vi.spyOn(Date, 'parse');
    const epoch = parseFireAtEpoch('2026-06-15T09:30+0200');
    expect(parseSpy).toHaveBeenCalledWith('2026-06-15T09:30+02:00');
    expect(epoch).toBe(Date.UTC(2026, 5, 15, 7, 30) / 1000);
    expect(parseFireAtEpoch('2026-06-15T15:00+0530')).toBe(Date.UTC(2026, 5, 15, 9, 30) / 1000);
    expect(parseFireAtEpoch('2026-02-31T12:00')).toBeNull();
    expect(parseFireAtEpoch('2026-06-15T12:00 America/New_York')).toBeNull();
    expect(parseFireAtEpoch('2026-06-15T12:00EST')).toBeNull();
    expect(parseFireAtEpoch('2026-06-15T12:00UTC')).toBeNull();
    expect(parseFireAtEpoch('2026-06-15T09:30+2500')).toBeNull();
    expect(parseFireAtEpoch('2026-06-15T09:30+0260')).toBeNull();
    expect(parseFireAtEpoch('')).toBeNull();
    expect(parseFireAtEpoch('not-a-date')).toBeNull();
  });

  it('shows "Saving..." submit copy when submitting in edit mode', () => {
    render(
      <ScheduleForm
        onClose={vi.fn()}
        onSubmit={vi.fn()}
        editItem={editFixture}
        isSubmitting
      />,
    );

    const dialog = screen.getByRole('dialog');
    expect(dialog.getAttribute('aria-modal')).toBe('true');
    const submitBtn = screen.getByRole('button', { name: 'Saving...' }) as HTMLButtonElement;
    expect(submitBtn.disabled).toBe(true);
  });

  it('closes on Escape key (capture phase) and backdrop click, but ignores drag-out, SELECT, IME, and isSubmitting Escape', () => {
    const onClose = vi.fn();
    const { rerender } = render(<ScheduleForm onClose={onClose} onSubmit={vi.fn()} />);

    const dialog = screen.getByRole('dialog');
    fireEvent.keyDown(window, { key: 'Escape', isComposing: true });
    fireEvent.keyDown(screen.getByLabelText('Approval Mode'), { key: 'Escape' });
    expect(onClose).not.toHaveBeenCalled();

    fireEvent.mouseDown(screen.getByLabelText('Schedule Name *'));
    fireEvent.click(dialog.parentElement!);
    expect(onClose).not.toHaveBeenCalled();

    fireEvent.keyDown(window, { key: 'Escape' });
    expect(onClose).toHaveBeenCalledTimes(1);

    fireEvent.mouseDown(dialog.parentElement!);
    fireEvent.click(dialog.parentElement!);
    expect(onClose).toHaveBeenCalledTimes(2);

    rerender(<ScheduleForm onClose={onClose} onSubmit={vi.fn()} isSubmitting />);
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(onClose).toHaveBeenCalledTimes(2);
  });

  it('rejects javascript: repoUrl and invalid/empty fireAt with an inline alert and allows Cancel escape hatch', () => {
    const onSubmit = vi.fn();
    const onClose = vi.fn();
    render(<ScheduleForm onClose={onClose} onSubmit={onSubmit} />);
    const form = screen.getByRole('dialog').querySelector('form')!;

    fireEvent.change(screen.getByLabelText('Schedule Name *'), { target: { value: 'Bad Repo Schedule' } });
    fireEvent.change(screen.getByLabelText('Instructions *'), { target: { value: 'Run something safe here.' } });
    fireEvent.change(screen.getByLabelText('Repository URL'), { target: { value: 'javascript:alert(1)' } });
    fireEvent.submit(form);
    expect(onSubmit).not.toHaveBeenCalled();
    expect(screen.getByRole('alert').textContent).toMatch(/http/i);

    fireEvent.change(screen.getByLabelText('Repository URL'), { target: { value: '' } });
    fireEvent.submit(form);
    expect(onSubmit).not.toHaveBeenCalled();
    expect(screen.getByRole('alert').textContent).toMatch(/date and time/i);

    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it('handles invalid editItem.fire_at without throwing', () => {
    const onSubmit = vi.fn();
    render(
      <ScheduleForm
        onClose={vi.fn()}
        onSubmit={onSubmit}
        editItem={{ ...editFixture, fire_at: Number.NaN }}
      />,
    );
    expect((screen.getByLabelText('Date *') as HTMLInputElement).value).toBe('');
    fireEvent.change(screen.getByLabelText('Date *'), { target: { value: '2026-06-15' } });
    fireEvent.change(screen.getByLabelText('Time (UTC) *'), { target: { value: '09:30' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }));
    expect(onSubmit).toHaveBeenCalledTimes(1);
    expect(onSubmit.mock.calls[0][0].fire_at).toBe(Date.UTC(2026, 5, 15, 9, 30) / 1000);
  });
});
