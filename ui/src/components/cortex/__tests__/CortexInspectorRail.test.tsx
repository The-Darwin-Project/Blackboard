// BlackBoard/ui/src/components/cortex/__tests__/CortexInspectorRail.test.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; verifies narrow-viewport overlay dialog, Escape close, focus restore, and keyboard separator resize.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup } from '@testing-library/react';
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
});
