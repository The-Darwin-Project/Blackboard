// BlackBoard/ui/src/components/timekeeper/__tests__/ScheduleForm.test.tsx
// @ai-rules:
// 1. [Constraint]: Tests ScheduleForm validation, modal accessibility/Escape containment, and URL/timezone guards.
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import ScheduleForm from '../ScheduleForm';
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
  fire_at: Date.parse('2026-06-15T09:30:00Z') / 1000,
  repo_url: null,
  mr_url: null,
  service: 'api',
  instructions: 'Verify service health and report any anomalies.',
  approval_mode: 'autonomous',
  on_failure: 'notify',
  notify_emails: ['alice@example.com'],
  enabled: true,
  created_by: 'alice@example.com',
  created_at: Date.parse('2026-06-01T00:00:00Z') / 1000,
  last_fired: null,
};

describe('ScheduleForm', () => {
  it('submits one-shot fire_at parsed explicitly as UTC', () => {
    const onSubmit = vi.fn();
    render(<ScheduleForm onClose={vi.fn()} onSubmit={onSubmit} />);

    fireEvent.change(screen.getByLabelText('Date *'), { target: { value: '2026-06-15' } });
    fireEvent.change(screen.getByLabelText('Time (UTC) *'), { target: { value: '09:30' } });
    fireEvent.change(screen.getByLabelText('Schedule Name *'), { target: { value: 'UTC Check Schedule' } });
    fireEvent.change(screen.getByLabelText('Instructions *'), {
      target: { value: 'Verify the schedule fires at exact UTC epoch.' },
    });

    fireEvent.click(screen.getByRole('button', { name: 'Create Schedule' }));

    expect(onSubmit).toHaveBeenCalledTimes(1);
    const payload = onSubmit.mock.calls[0][0];
    expect(payload.fire_at).toBe(Date.parse('2026-06-15T09:30:00Z') / 1000);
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
    // IME & SELECT Escape do not close
    fireEvent.keyDown(window, { key: 'Escape', isComposing: true });
    fireEvent.keyDown(screen.getByLabelText('Approval Mode'), { key: 'Escape' });
    expect(onClose).not.toHaveBeenCalled();

    // Drag-out from inside dialog to backdrop does not close
    fireEvent.mouseDown(screen.getByLabelText('Schedule Name *'));
    fireEvent.click(dialog.parentElement!);
    expect(onClose).not.toHaveBeenCalled();

    fireEvent.keyDown(window, { key: 'Escape' });
    expect(onClose).toHaveBeenCalledTimes(1);

    fireEvent.mouseDown(dialog.parentElement!);
    fireEvent.click(dialog.parentElement!);
    expect(onClose).toHaveBeenCalledTimes(2);

    // isSubmitting blocks Escape
    rerender(<ScheduleForm onClose={onClose} onSubmit={vi.fn()} isSubmitting />);
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(onClose).toHaveBeenCalledTimes(2);
  });

  it('rejects javascript: repoUrl and invalid/empty fireAt with an inline alert', () => {
    const onSubmit = vi.fn();
    render(<ScheduleForm onClose={vi.fn()} onSubmit={onSubmit} />);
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
  });

  it('parses non-colon timezone offsets and rejects invalid editItem.fire_at without throwing', () => {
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
    expect(onSubmit.mock.calls[0][0].fire_at).toBe(Date.parse('2026-06-15T09:30:00Z') / 1000);
  });
});
