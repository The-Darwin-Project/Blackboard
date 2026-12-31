// ui/src/components/NodeInspector.test.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; verifies NodeInspector overlay dialog, Tab trap, child Modal Escape order, dismiss paths, and focus-return guard.
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup } from '@testing-library/react';
import NodeInspector from './NodeInspector';
import Modal from './ui/Modal';
import { OverlayDepthContext } from '../utils/overlayStack';

vi.mock('../hooks', () => ({
  useService: () => ({ data: { version: '1.0', last_seen: 1700000000, dependencies: ['db'] }, isLoading: false }),
  useEvents: () => ({ data: [] }),
}));

afterEach(() => cleanup());

describe('NodeInspector dialog semantics, focus trap, and LIFO Escape', () => {
  it('closes only the topmost overlay on Escape (child Modal first) and restores trigger focus', () => {
    const trigger = document.createElement('button');
    document.body.appendChild(trigger);
    trigger.focus();

    const onClose = vi.fn();
    const onChildClose = vi.fn();
    const { rerender } = render(<NodeInspector serviceName="api-svc" onClose={onClose} />);
    expect(screen.getByRole('dialog', { name: 'Service details: api-svc' }).getAttribute('aria-modal')).toBe('true');

    rerender(
      <>
        <NodeInspector serviceName="api-svc" onClose={onClose} />
        <OverlayDepthContext.Provider value={1}>
          <Modal open onClose={onChildClose} title="Child Modal"><button type="button">Inner</button></Modal>
        </OverlayDepthContext.Provider>
      </>,
    );
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(onChildClose).toHaveBeenCalledTimes(1);
    expect(onClose).not.toHaveBeenCalled();

    rerender(<NodeInspector serviceName="api-svc" onClose={onClose} />);
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(onClose).toHaveBeenCalledTimes(1);

    cleanup();
    expect(document.activeElement).toBe(trigger);
    trigger.remove();
  });

  it('traps Tab and Shift+Tab inside the overlay panel and supports Close/backdrop dismiss', () => {
    const onClose = vi.fn();
    render(<NodeInspector serviceName="api-svc" onClose={onClose} />);
    const closeBtn = screen.getByRole('button', { name: 'Close inspector' });
    closeBtn.focus();

    fireEvent.keyDown(window, { key: 'Tab' });
    expect(document.activeElement).toBe(closeBtn);
    fireEvent.keyDown(window, { key: 'Tab', shiftKey: true });
    expect(document.activeElement).toBe(closeBtn);

    fireEvent.click(closeBtn);
    const backdrop = screen.getByRole('dialog', { name: 'Service details: api-svc' }).previousElementSibling as HTMLElement;
    fireEvent.click(backdrop);
    expect(onClose).toHaveBeenCalledTimes(2);
  });

  it('does not steal focus back to trigger when focus moved outside before unmount', () => {
    const trigger = document.createElement('button');
    const outside = document.createElement('input');
    document.body.append(trigger, outside);
    trigger.focus();

    const { unmount } = render(<NodeInspector serviceName="api-svc" onClose={vi.fn()} />);
    outside.focus();
    unmount();
    expect(document.activeElement).toBe(outside);
    trigger.remove();
    outside.remove();
  });

  it('renders as non-modal region inline without hijacking Escape', () => {
    const onClose = vi.fn();
    render(<NodeInspector serviceName="api-svc" onClose={onClose} inline />);
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(screen.getByRole('region', { name: 'Service details: api-svc' })).toBeInTheDocument();
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(onClose).not.toHaveBeenCalled();
  });
});
