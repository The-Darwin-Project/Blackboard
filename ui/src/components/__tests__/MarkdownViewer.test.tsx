// BlackBoard/ui/src/components/__tests__/MarkdownViewer.test.tsx
// @ai-rules:
// 1. [Constraint]: Tests MarkdownViewer LIFO Escape, Tab focus trap, button/right-click drag guard, blur cleanup, and safe focus restore.
import { useState } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { OverlayDepthContext } from '../../utils/overlayStack';
import MarkdownViewer from '../MarkdownViewer';
import Modal from '../ui/Modal';

vi.mock('../ui/SafeMarkdownPreview', () => ({
  default: ({ source }: { source: string }) => <div data-testid="safe-md">{source}</div>,
}));

describe('MarkdownViewer', () => {
  it('focuses close button, traps Tab, closes on Escape without bubbling, and restores trigger focus', () => {
    function Harness() {
      const [open, setOpen] = useState(false);
      return (
        <div>
          <button type="button" onClick={() => setOpen(true)}>Open doc</button>
          {open && <MarkdownViewer filename="report.md" content="# Report" onClose={() => setOpen(false)} />}
        </div>
      );
    }

    render(<Harness />);
    const trigger = screen.getByRole('button', { name: 'Open doc' });
    trigger.focus();
    fireEvent.click(trigger);

    const maxBtn = screen.getByRole('button', { name: 'Maximize' });
    const closeBtn = screen.getByRole('button', { name: 'Close viewer' });
    expect(document.activeElement).toBe(closeBtn);

    // Tab wraps within the viewer
    fireEvent.keyDown(window, { key: 'Tab' });
    expect(document.activeElement).toBe(maxBtn);
    fireEvent.keyDown(window, { key: 'Tab', shiftKey: true });
    expect(document.activeElement).toBe(closeBtn);

    // Escape closes viewer and stops propagation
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

  it('ignores non-primary button and header button mousedown for drag, and cleans up drag on window blur', () => {
    render(<MarkdownViewer filename="notes.md" content="hello" onClose={vi.fn()} />);
    const dialog = screen.getByRole('dialog');
    const initialLeft = dialog.style.left;
    const closeBtn = screen.getByRole('button', { name: 'Close viewer' });
    const header = closeBtn.closest('div')!.parentElement!;

    // Right-click on header does not drag
    fireEvent.mouseDown(header, { button: 2, clientX: 10, clientY: 10 });
    fireEvent.mouseMove(document, { clientX: 200, clientY: 200 });
    expect(dialog.style.left).toBe(initialLeft);

    // Left-click on header button does not drag
    fireEvent.mouseDown(closeBtn, { button: 0, clientX: 10, clientY: 10 });
    fireEvent.mouseMove(document, { clientX: 200, clientY: 200 });
    expect(dialog.style.left).toBe(initialLeft);

    // Left-click drag stops when window blurs
    fireEvent.mouseDown(header, { button: 0, clientX: 100, clientY: 60 });
    fireEvent.mouseMove(document, { clientX: 150, clientY: 80 });
    const movedLeft = dialog.style.left;
    expect(movedLeft).not.toBe(initialLeft);

    fireEvent.blur(window);
    fireEvent.mouseMove(document, { clientX: 300, clientY: 200 });
    expect(dialog.style.left).toBe(movedLeft);
  });

  it('yields Tab focus trap when a higher-depth Modal is open and resumes after unmount', () => {
    const { rerender } = render(
      <div>
        <MarkdownViewer filename="base.md" content="hi" onClose={vi.fn()} />
        <OverlayDepthContext.Provider value={1}>
          <Modal open onClose={vi.fn()} title="Higher">
            <button type="button">Higher action</button>
          </Modal>
        </OverlayDepthContext.Provider>
      </div>,
    );
    const higherClose = screen.getByRole('button', { name: 'Close dialog' });
    const higherAction = screen.getByRole('button', { name: 'Higher action' });
    higherAction.focus();
    fireEvent.keyDown(window, { key: 'Tab' });
    expect(document.activeElement).toBe(higherClose);
    expect(document.activeElement).not.toBe(screen.getByRole('button', { name: 'Close viewer' }));

    rerender(
      <div>
        <MarkdownViewer filename="base.md" content="hi" onClose={vi.fn()} />
      </div>,
    );
    const viewerClose = screen.getByRole('button', { name: 'Close viewer' });
    const viewerMax = screen.getByRole('button', { name: 'Maximize' });
    viewerClose.focus();
    fireEvent.keyDown(window, { key: 'Tab' });
    expect(document.activeElement).toBe(viewerMax);
  });

  it('uses OverlayDepthContext-aligned zIndex matching Modal tier (1100 + depth * 20)', () => {
    const { rerender } = render(<MarkdownViewer filename="z0.md" content="hi" onClose={vi.fn()} />);
    const dialog0 = screen.getByRole('dialog');
    expect(dialog0.style.zIndex).toBe('1101');
    expect((dialog0.previousElementSibling as HTMLElement).style.zIndex).toBe('1100');

    rerender(
      <OverlayDepthContext.Provider value={1}>
        <MarkdownViewer filename="z1.md" content="hi" onClose={vi.fn()} />
      </OverlayDepthContext.Provider>,
    );
    const dialog1 = screen.getByRole('dialog');
    expect(dialog1.style.zIndex).toBe('1121');
    expect((dialog1.previousElementSibling as HTMLElement).style.zIndex).toBe('1120');
  });
});
