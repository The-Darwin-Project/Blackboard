// BlackBoard/ui/src/components/ui/__tests__/primitives.test.tsx
// @ai-rules:
// 1. [Constraint]: < 400L; verifies Modal, ConfirmDialog, Tabs, EmptyErrorState, TimeRangePicker, SparkCard, TokenUsageMini, and InlineTitleEditor.
// 2. [Hygiene]: Clears localStorage in both beforeEach and afterEach.
import { useState } from 'react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import {
  Modal, ConfirmDialog, Tabs, TabPanel, LoadingSkeleton, EmptyState, ErrorState,
  TimeRangePicker, SparkCard, TokenUsageMini, InlineTitleEditor,
} from '../index';

describe('Shared UI Primitives', () => {
  beforeEach(() => { localStorage.clear(); });
  afterEach(() => { localStorage.clear(); });

  it('Modal moves initial focus, traps Tab/Shift+Tab, skips SELECT/IME Escape, closes on Escape & backdrop, and restores focus', () => {
    function Harness() {
      const [open, setOpen] = useState(false);
      return (
        <div>
          <button type="button" onClick={() => setOpen(true)}>Open modal</button>
          <Modal open={open} onClose={() => setOpen(false)} title="Settings">
            <select aria-label="Role"><option value="a">A</option></select>
            <input aria-label="Name" />
          </Modal>
        </div>
      );
    }
    render(<Harness />);
    const trigger = screen.getByRole('button', { name: 'Open modal' });
    trigger.focus();
    fireEvent.click(trigger);

    const dialog = screen.getByRole('dialog', { name: 'Settings' });
    const closeBtn = screen.getByRole('button', { name: 'Close dialog' });
    const select = screen.getByLabelText('Role');
    const input = screen.getByLabelText('Name');
    expect(document.activeElement).toBe(closeBtn);

    // Tab wraps from last to first; Shift+Tab wraps from first to last
    input.focus();
    fireEvent.keyDown(window, { key: 'Tab' });
    expect(document.activeElement).toBe(closeBtn);
    fireEvent.keyDown(window, { key: 'Tab', shiftKey: true });
    expect(document.activeElement).toBe(input);

    // IME composition & SELECT Escape do NOT close modal
    fireEvent.keyDown(window, { key: 'Escape', isComposing: true });
    fireEvent.keyDown(select, { key: 'Escape' });
    expect(dialog).toBeInTheDocument();

    // Drag-out from panel onto backdrop MUST NOT close modal
    fireEvent.mouseDown(input);
    fireEvent.click(dialog.parentElement!);
    expect(dialog).toBeInTheDocument();

    // Backdrop click on outer overlay closes modal and restores trigger focus
    fireEvent.mouseDown(dialog.parentElement!);
    fireEvent.click(dialog.parentElement!);
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(document.activeElement).toBe(trigger);

    // Reopen and close via capture Escape
    fireEvent.click(trigger);
    const bubbleEscape = vi.fn();
    window.addEventListener('keydown', bubbleEscape);
    try {
      fireEvent.keyDown(window, { key: 'Escape' });
    } finally {
      window.removeEventListener('keydown', bubbleEscape);
    }
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(bubbleEscape).not.toHaveBeenCalled();
    expect(document.activeElement).toBe(trigger);
  });

  it('ConfirmDialog supports confirm, cancel, and required prompt mode', () => {
    const onConfirm = vi.fn();
    const onCancel = vi.fn();
    const { rerender } = render(
      <ConfirmDialog open title="Delete team?" description="Cannot be undone." confirmLabel="Delete" tone="danger" onConfirm={onConfirm} onCancel={onCancel} />,
    );
    fireEvent.click(screen.getByRole('button', { name: 'Delete' }));
    expect(onConfirm).toHaveBeenCalledWith(undefined);
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(onCancel).toHaveBeenCalledTimes(1);

    rerender(
      <ConfirmDialog open title="Force close" promptLabel="Reason" promptRequired defaultValue="" confirmLabel="Close Event" onConfirm={onConfirm} onCancel={onCancel} />,
    );
    const submitBtn = screen.getByRole('button', { name: 'Close Event' });
    expect(submitBtn).toBeDisabled();
    fireEvent.change(screen.getByLabelText('Reason'), { target: { value: '  Duplicate alert  ' } });
    expect(submitBtn).not.toBeDisabled();
    fireEvent.click(submitBtn);
    expect(onConfirm).toHaveBeenLastCalledWith('Duplicate alert');
  });

  it('Tabs implements WAI-ARIA tablist/tab/tabpanel with roving tabIndex and Arrow/Home/End keys', () => {
    function Harness() {
      const [active, setActive] = useState<'a' | 'b' | 'c'>('a');
      return (
        <Tabs
          ariaLabel="Demo tabs" idPrefix="demo" activeId={active} onChange={setActive}
          tabs={[{ id: 'a', label: 'Alpha', badge: 2 }, { id: 'b', label: 'Beta' }, { id: 'c', label: 'Gamma' }]}
        >
          <TabPanel id={active} idPrefix="demo">Panel {active}</TabPanel>
        </Tabs>
      );
    }
    render(<Harness />);
    const tablist = screen.getByRole('tablist', { name: 'Demo tabs' });
    const tabA = screen.getByRole('tab', { name: 'Alpha (2)' });
    const tabB = screen.getByRole('tab', { name: 'Beta' });
    const tabC = screen.getByRole('tab', { name: 'Gamma' });
    expect(tabA.getAttribute('aria-selected')).toBe('true');
    expect(tabA.getAttribute('tabindex')).toBe('0');
    expect(tabB.getAttribute('tabindex')).toBe('-1');
    expect(screen.getByRole('tabpanel').textContent).toBe('Panel a');

    tabA.focus();
    fireEvent.keyDown(tablist, { key: 'ArrowRight' });
    expect(document.activeElement).toBe(tabB);
    expect(tabB.getAttribute('aria-selected')).toBe('true');
    expect(screen.getByRole('tabpanel').textContent).toBe('Panel b');

    fireEvent.keyDown(tablist, { key: 'End' });
    expect(document.activeElement).toBe(tabC);
    fireEvent.keyDown(tablist, { key: 'Home' });
    expect(document.activeElement).toBe(tabA);
    fireEvent.keyDown(tablist, { key: 'ArrowLeft' });
    expect(document.activeElement).toBe(tabC);
  });

  it('EmptyErrorState distinguishes empty vs filtered state and triggers onRetry', () => {
    const onClear = vi.fn();
    const onRetry = vi.fn();
    const { rerender } = render(<LoadingSkeleton rows={2} label="Fetching items" />);
    expect(screen.getByRole('status', { name: 'Fetching items' })).toBeInTheDocument();

    rerender(<EmptyState message="No events yet." />);
    expect(screen.getByText('No events yet.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Clear filters' })).toBeNull();

    rerender(<EmptyState message="No events yet." isFiltered onClearFilter={onClear} />);
    fireEvent.click(screen.getByRole('button', { name: 'Clear filters' }));
    expect(onClear).toHaveBeenCalledTimes(1);

    rerender(<ErrorState message="Load failed" detail="HTTP 503" onRetry={onRetry} />);
    expect(screen.getByRole('alert')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it('TimeRangePicker renders role="group" with aria-pressed and SparkCard supports latest & rms modes', () => {
    const onChange = vi.fn();
    const sample = [{ timestamp: 1700000000, value: 3 }, { timestamp: 1700000060, value: 5 }];
    render(
      <div>
        <TimeRangePicker ranges={[{ label: '1h' }, { label: '6h' }]} activeIndex={1} onChange={onChange} />
        <SparkCard title="Queue" data={sample} dataKey="value" color="#3b82f6" />
        <SparkCard title="Tokens" data={sample} dataKey="value" color="#10b981" mode="rms" />
      </div>,
    );
    expect(screen.getByRole('group', { name: 'Time range' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '6h' }).getAttribute('aria-pressed')).toBe('true');
    fireEvent.click(screen.getByRole('button', { name: '1h' }));
    expect(onChange).toHaveBeenCalledWith(0);
    expect(screen.getByText('5')).toBeInTheDocument();
    expect(screen.getByText('4')).toBeInTheDocument();
    expect(screen.getByText('8 total')).toBeInTheDocument();
  });

  it('TokenUsageMini renders all 5 token segments, calls count, and live badge', () => {
    render(
      <TokenUsageMini
        isLive
        usage={{ input_tokens: 1000, output_tokens: 500, thinking_tokens: 200, cached_tokens: 200, tool_use_tokens: 100, total_tokens: 2000, calls: 4 }}
      />,
    );
    expect(screen.getByText('live')).toBeInTheDocument();
    expect(screen.getByText('2.0K')).toBeInTheDocument();
    expect(screen.getByText('4 calls')).toBeInTheDocument();
    for (const seg of ['input_tokens', 'output_tokens', 'thinking_tokens', 'cached_tokens', 'tool_use_tokens']) {
      expect(screen.getByTestId(`token-seg-${seg}`)).toBeInTheDocument();
    }
  });

  it('stacks Modal + ConfirmDialog with LIFO Escape and focuses prompt input', () => {
    function Stacked() {
      const [modalOpen, setModalOpen] = useState(true);
      const [confirmOpen, setConfirmOpen] = useState(true);
      return (
        <Modal open={modalOpen} onClose={() => setModalOpen(false)} title="Outer">
          <ConfirmDialog
            open={confirmOpen} title="Inner" promptLabel="Reason"
            onConfirm={() => setConfirmOpen(false)} onCancel={() => setConfirmOpen(false)}
          />
        </Modal>
      );
    }
    render(<Stacked />);
    expect(document.activeElement).toBe(screen.getByLabelText('Reason'));
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(screen.queryByRole('dialog', { name: 'Inner' })).toBeNull();
    expect(screen.getByRole('dialog', { name: 'Outer' })).toBeInTheDocument();
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(screen.queryByRole('dialog', { name: 'Outer' })).toBeNull();
  });

  it('Tabs derives idPrefix via context and falls back roving tabIndex to first enabled tab', () => {
    render(
      <Tabs
        ariaLabel="Auto tabs" activeId={'x' as 'x' | 'y' | 'z'} onChange={vi.fn()}
        tabs={[{ id: 'x', label: 'X', disabled: true }, { id: 'y', label: 'Y' }, { id: 'z', label: 'Z' }]}
      >
        <TabPanel id="y">Auto panel</TabPanel>
      </Tabs>,
    );
    const tabY = screen.getByRole('tab', { name: 'Y' });
    const panel = screen.getByRole('tabpanel');
    expect(tabY.getAttribute('aria-controls')).toBe(panel.id);
    expect(tabY.getAttribute('tabindex')).toBe('0');
    expect(screen.getByRole('tab', { name: 'X' }).getAttribute('tabindex')).toBe('-1');
  });

  it('SparkCard handles empty, NaN, and Infinity safely; TokenUsageMini sums segments when total_tokens omitted', () => {
    render(
      <div>
        <SparkCard title="Empty" data={[]} dataKey="v" color="#fff" />
        <SparkCard title="Bad" data={[{ timestamp: 1, v: Number.NaN }, { timestamp: 2, v: Number.POSITIVE_INFINITY }]} dataKey="v" color="#fff" />
        <TokenUsageMini usage={{ input_tokens: 400, output_tokens: 600 }} />
      </div>,
    );
    expect(screen.getByText('No data')).toBeInTheDocument();
    expect(screen.getByText('—')).toBeInTheDocument();
    expect(screen.getByText('1.0K')).toBeInTheDocument();
  });

  it('InlineTitleEditor clears error on change and exits edit mode if disabled flips true mid-edit', async () => {
    const onSave = vi.fn().mockRejectedValueOnce(new Error('Nope'));
    const { rerender } = render(<InlineTitleEditor value="Initial" onSave={onSave} editButtonLabel="Rename Event" />);
    fireEvent.click(screen.getByRole('button', { name: 'Rename Event' }));
    const input = screen.getByRole('textbox', { name: 'Title' });
    fireEvent.change(input, { target: { value: 'Next' } });
    fireEvent.keyDown(input, { key: 'Enter' });
    await waitFor(() => expect(screen.getByRole('alert')).toBeInTheDocument());
    expect(input.getAttribute('aria-invalid')).toBe('true');

    fireEvent.change(input, { target: { value: 'Fixed' } });
    expect(screen.queryByRole('alert')).toBeNull();

    rerender(<InlineTitleEditor value="Initial" onSave={onSave} disabled editButtonLabel="Rename Event" />);
    expect(screen.queryByRole('textbox')).toBeNull();
  });

  it('InlineTitleEditor guards read-only mode, keeps error visible on blur, and restores focus to pencil button on Escape/save', async () => {
    const onSave = vi.fn().mockRejectedValueOnce(new Error('Rename denied')).mockResolvedValueOnce(undefined);
    const { rerender } = render(<InlineTitleEditor value="Initial" onSave={onSave} disabled disabledTitle="Read-Only Global Fleet" editButtonLabel="Rename Event" />);
    const disabledBtn = screen.getByRole('button', { name: 'Rename Event' });
    expect(disabledBtn).toBeDisabled();
    fireEvent.click(screen.getByText('Initial'));
    expect(screen.queryByRole('textbox')).toBeNull();

    rerender(<InlineTitleEditor value="Initial" onSave={onSave} editButtonLabel="Rename Event" />);
    const editBtn = screen.getByRole('button', { name: 'Rename Event' });
    fireEvent.click(editBtn);
    const input = screen.getByRole('textbox', { name: 'Title' });
    fireEvent.change(input, { target: { value: 'Updated' } });
    fireEvent.keyDown(input, { key: 'Enter' });
    await waitFor(() => expect(screen.getByRole('alert').textContent).toBe('Rename denied'));

    // Blur while error is shown MUST keep editor and error visible
    fireEvent.blur(input);
    expect(screen.getByRole('alert').textContent).toBe('Rename denied');
    expect(screen.getByRole('textbox', { name: 'Title' })).toBeInTheDocument();

    // Retry save -> closes and restores focus to pencil button
    fireEvent.keyDown(input, { key: 'Enter' });
    await waitFor(() => expect(screen.queryByRole('textbox')).toBeNull());
    expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Rename Event' }));

    // Escape closes and restores focus to pencil button
    fireEvent.click(screen.getByRole('button', { name: 'Rename Event' }));
    fireEvent.keyDown(screen.getByRole('textbox', { name: 'Title' }), { key: 'Escape' });
    expect(screen.queryByRole('textbox')).toBeNull();
    expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Rename Event' }));
  });
});
