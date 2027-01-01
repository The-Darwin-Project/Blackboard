// BlackBoard/ui/src/components/cortex/__tests__/CortexInspectorRail.test.tsx
// @ai-rules:
// 1. [Constraint]: Verifies narrow-viewport overlay dialog, Escape close, focus trap, and keyboard/drag separator resize.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup } from '@testing-library/react';
import Modal from '../../ui/Modal';
import CortexInspectorRail from '../CortexInspectorRail';

vi.mock('../CortexLiveFeed', () => ({ default: () => <div>Feed</div> }));
vi.mock('../EventDrillDown', () => ({ default: () => <div>DrillDown</div> }));
vi.mock('../NeuronInfoPanel', () => ({ default: () => <div>Inspector</div> }));

function baseProps(overrides: Partial<Parameters<typeof CortexInspectorRail>[0]> = {}) {
  return {
    open: true,
    onToggleOpen: vi.fn(),
    activeTab: 'inspector' as const,
    onTabChange: vi.fn(),
    selectedNeuron: null,
    onSelectNode: vi.fn(),
    onCloseInspector: vi.fn(),
    selectedEventId: null,
    onCloseEventDrillDown: vi.fn(),
    allNeurons: [],
    liveBatches: [],
    thinkingEntries: [],
    shadowEntries: [],
    whisperEntries: [],
    glowingIds: new Set<string>(),
    ...overrides,
  };
}

describe('CortexInspectorRail overlay & keyboard controls', () => {
  const origInnerWidth = window.innerWidth;

  beforeEach(() => {
    localStorage.clear();
  });

  afterEach(() => {
    cleanup();
    localStorage.clear();
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: origInnerWidth });
    vi.restoreAllMocks();
  });

  it('opens as modal dialog on narrow viewport and closes on Escape', () => {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 800 });
    const onToggleOpen = vi.fn();
    render(<CortexInspectorRail {...baseProps({ onToggleOpen })} />);

    const dialog = screen.getByRole('dialog');
    expect(dialog.getAttribute('aria-modal')).toBe('true');

    fireEvent.keyDown(window, { key: 'Escape' });
    expect(onToggleOpen).toHaveBeenCalledTimes(1);
  });

  it('supports keyboard ArrowLeft/ArrowRight resizing and clamps width on desktop', () => {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1440 });
    localStorage.setItem('darwin:cortexInspectorWidth', '900');
    render(<CortexInspectorRail {...baseProps()} />);

    const sep = screen.getByRole('separator', { name: /Resize Cortex inspector rail/i });
    expect(sep.getAttribute('aria-valuenow')).toBe('560');
    expect(sep.getAttribute('aria-valuemin')).toBe('300');
    expect(sep.getAttribute('aria-valuemax')).toBe('560');

    fireEvent.keyDown(sep, { key: 'ArrowRight' });
    expect(sep.getAttribute('aria-valuenow')).toBe('536');
    fireEvent.keyDown(sep, { key: 'ArrowLeft' });
    expect(sep.getAttribute('aria-valuenow')).toBe('560');
  });

  it('caps keyboard resize at 45% viewport width below 1245px and reflects aria-valuemax', () => {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1000 });
    localStorage.setItem('darwin:cortexInspectorWidth', '440');
    render(<CortexInspectorRail {...baseProps()} />);

    const sep = screen.getByRole('separator', { name: /Resize Cortex inspector rail/i });
    expect(sep.getAttribute('aria-valuemax')).toBe('450');
    expect(sep.getAttribute('aria-valuenow')).toBe('440');

    fireEvent.keyDown(sep, { key: 'ArrowLeft' });
    expect(sep.getAttribute('aria-valuenow')).toBe('450');
    expect(localStorage.getItem('darwin:cortexInspectorWidth')).toBe('450');
    expect(screen.getByRole('complementary').style.width).toBe('450px');
  });

  it('does not snap back on mousedown after keyboard resize', () => {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1440 });
    render(<CortexInspectorRail {...baseProps()} />);

    const sep = screen.getByRole('separator', { name: /Resize Cortex inspector rail/i });
    expect(sep.getAttribute('aria-valuenow')).toBe('384');

    fireEvent.keyDown(sep, { key: 'ArrowLeft' });
    expect(sep.getAttribute('aria-valuenow')).toBe('408');

    fireEvent.mouseDown(sep, { clientX: 1032 });
    expect(sep.getAttribute('aria-valuenow')).toBe('408');
    fireEvent.mouseUp(document);
  });

  it('preserves keyboard-resized width across collapse and expand', () => {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1440 });
    const { rerender } = render(<CortexInspectorRail {...baseProps({ open: true })} />);

    const sep = screen.getByRole('separator', { name: /Resize Cortex inspector rail/i });
    fireEvent.keyDown(sep, { key: 'ArrowLeft' });
    fireEvent.keyDown(sep, { key: 'ArrowLeft' });
    expect(sep.getAttribute('aria-valuenow')).toBe('432');
    expect(localStorage.getItem('darwin:cortexInspectorWidth')).toBe('432');

    rerender(<CortexInspectorRail {...baseProps({ open: false })} />);
    expect(screen.queryByRole('separator', { name: /Resize Cortex inspector rail/i })).toBeNull();

    rerender(<CortexInspectorRail {...baseProps({ open: true })} />);
    expect(screen.getByRole('separator', { name: /Resize Cortex inspector rail/i }).getAttribute('aria-valuenow')).toBe('432');
    expect(screen.getByRole('complementary').style.width).toBe('432px');
    expect(localStorage.getItem('darwin:cortexInspectorWidth')).toBe('432');
  });

  it('moves focus inside overlay on open and traps Tab / Shift+Tab', () => {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 800 });
    const { rerender } = render(
      <div>
        <button type="button">Outside trigger</button>
        <CortexInspectorRail {...baseProps({ open: false })} />
      </div>,
    );
    screen.getByRole('button', { name: 'Outside trigger' }).focus();

    rerender(
      <div>
        <button type="button">Outside trigger</button>
        <CortexInspectorRail {...baseProps({ open: true })} />
      </div>,
    );

    const dialog = screen.getByRole('dialog');
    const closeBtn = screen.getByRole('button', { name: /Collapse Cortex rail/i });
    expect(dialog.contains(closeBtn)).toBe(true);
    expect(document.activeElement).toBe(closeBtn);

    const tabpanel = screen.getByRole('tabpanel');
    tabpanel.focus();
    fireEvent.keyDown(window, { key: 'Tab' });
    expect(document.activeElement).toBe(closeBtn);

    closeBtn.focus();
    fireEvent.keyDown(window, { key: 'Tab', shiftKey: true });
    expect(document.activeElement).toBe(tabpanel);
  });

  it('restores focus to the opener button when overlay closes', () => {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 800 });
    const { rerender } = render(
      <div>
        <button type="button">Outside opener</button>
        <CortexInspectorRail {...baseProps({ open: false })} />
      </div>,
    );
    const opener = screen.getByRole('button', { name: 'Outside opener' });
    opener.focus();

    rerender(
      <div>
        <button type="button">Outside opener</button>
        <CortexInspectorRail {...baseProps({ open: true })} />
      </div>,
    );
    expect(document.activeElement).toBe(screen.getByRole('button', { name: /Collapse Cortex rail/i }));

    rerender(
      <div>
        <button type="button">Outside opener</button>
        <CortexInspectorRail {...baseProps({ open: false })} />
      </div>,
    );
    expect(document.activeElement).toBe(opener);
  });

  it('yields Tab and Escape to a Modal opened above the overlay rail (even if rail activates after Modal)', () => {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 800 });
    const onToggleOpen = vi.fn();
    const onCloseModal = vi.fn();
    const { rerender } = render(
      <div>
        <Modal open={true} onClose={onCloseModal} title="Report modal">
          <button type="button">Modal action</button>
        </Modal>
        <CortexInspectorRail {...baseProps({ open: false, onToggleOpen })} />
      </div>,
    );

    // Activate overlay rail while Modal is already open: rail depth (0) stays below Modal depth (0.5).
    rerender(
      <div>
        <Modal open={true} onClose={onCloseModal} title="Report modal">
          <button type="button">Modal action</button>
        </Modal>
        <CortexInspectorRail {...baseProps({ open: true, onToggleOpen })} />
      </div>,
    );

    const modalClose = screen.getByRole('button', { name: 'Close dialog' });
    const modalAction = screen.getByRole('button', { name: 'Modal action' });
    expect(document.activeElement).toBe(modalClose);

    // Tab wraps within Modal rather than leaking into the rail underneath.
    modalAction.focus();
    fireEvent.keyDown(window, { key: 'Tab' });
    expect(document.activeElement).toBe(modalClose);

    // First Escape closes the Modal only; rail stays open underneath.
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(onCloseModal).toHaveBeenCalledTimes(1);
    expect(onToggleOpen).not.toHaveBeenCalled();

    // Once Modal closes, Escape closes the overlay rail.
    rerender(
      <div>
        <Modal open={false} onClose={onCloseModal} title="Report modal">
          <button type="button">Modal action</button>
        </Modal>
        <CortexInspectorRail {...baseProps({ open: true, onToggleOpen })} />
      </div>,
    );
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(onToggleOpen).toHaveBeenCalledTimes(1);
  });
});
