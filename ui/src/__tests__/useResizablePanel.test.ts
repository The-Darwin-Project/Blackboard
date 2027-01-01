// BlackBoard/ui/src/__tests__/useResizablePanel.test.ts
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { renderHook, act } from '@testing-library/react';
import { useResizablePanel } from '../hooks/useResizablePanel';

const origInnerWidth = window.innerWidth;

function mockPanelRect(el: { current: HTMLElement | null }, right = 1000) {
  const div = document.createElement('div');
  div.getBoundingClientRect = () => ({ left: 0, right, top: 0, bottom: 600, width: right, height: 600, x: 0, y: 0, toJSON: () => ({}) });
  el.current = div;
}

beforeEach(() => {
  vi.clearAllMocks();
  localStorage.clear();
  document.body.style.cursor = '';
  document.body.style.userSelect = '';
});

afterEach(() => {
  localStorage.clear();
  document.body.style.cursor = '';
  document.body.style.userSelect = '';
  Object.defineProperty(window, 'innerWidth', { configurable: true, value: origInnerWidth });
});

describe('useResizablePanel', () => {
  it('initializes with default size when no storageKey', () => {
    const { result } = renderHook(() =>
      useResizablePanel({ direction: 'horizontal', min: 100, max: 800, defaultSize: 400 }),
    );
    expect(result.current.size).toBe(400);
    expect(result.current.isResizing).toBe(false);
  });

  it('reads initial size from localStorage when storageKey provided', () => {
    localStorage.setItem('test:width', '600');
    const { result } = renderHook(() =>
      useResizablePanel({ direction: 'horizontal', min: 100, max: 800, defaultSize: 400, storageKey: 'test:width' }),
    );
    expect(result.current.size).toBe(600);
  });

  it('falls back to defaultSize on invalid localStorage value', () => {
    localStorage.setItem('test:width', 'NaN');
    const { result } = renderHook(() =>
      useResizablePanel({ direction: 'horizontal', min: 100, max: 800, defaultSize: 400, storageKey: 'test:width' }),
    );
    expect(result.current.size).toBe(400);
  });

  it('does not write defaultSize to localStorage on mount', () => {
    const { result } = renderHook(() =>
      useResizablePanel({ direction: 'horizontal', min: 100, max: 800, defaultSize: 400, storageKey: 'test:persist' }),
    );
    expect(localStorage.getItem('test:persist')).toBeNull();
    expect(result.current.size).toBe(400);
  });

  it('does not persist when storageKey is omitted', () => {
    const setItemSpy = vi.spyOn(Storage.prototype, 'setItem');
    const { result } = renderHook(() =>
      useResizablePanel({ direction: 'vertical', min: 80, max: 400, defaultSize: 120 }),
    );
    act(() => { result.current.setSize(220); });
    expect(result.current.size).toBe(220);
    expect(setItemSpy).not.toHaveBeenCalled();
    expect(localStorage.length).toBe(0);
  });

  it('does not persist or update size via setSize when enabled is false', () => {
    const setItemSpy = vi.spyOn(Storage.prototype, 'setItem');
    const { result } = renderHook(() =>
      useResizablePanel({ direction: 'horizontal', min: 100, max: 800, defaultSize: 400, storageKey: 'test:disabled', enabled: false }),
    );
    act(() => { result.current.setSize(550); });
    expect(result.current.size).toBe(400);
    expect(setItemSpy).not.toHaveBeenCalled();
    expect(localStorage.getItem('test:disabled')).toBeNull();
  });

  it('startResize sets isResizing to true', () => {
    const { result } = renderHook(() =>
      useResizablePanel({ direction: 'horizontal', min: 100, max: 800, defaultSize: 400 }),
    );
    act(() => {
      result.current.startResize({ preventDefault: vi.fn() } as unknown as React.MouseEvent);
    });
    expect(result.current.isResizing).toBe(true);
  });

  it('returns a panelRef', () => {
    const { result } = renderHook(() =>
      useResizablePanel({ direction: 'vertical', min: 80, max: 400, defaultSize: 120 }),
    );
    expect(result.current.panelRef).toBeDefined();
    expect(result.current.panelRef.current).toBeNull();
  });

  it('updates size on mousemove and enforces maxViewportRatio during drag', () => {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1000 });
    const { result } = renderHook(() =>
      useResizablePanel({
        direction: 'horizontal', anchor: 'right', min: 300, max: 560, defaultSize: 384,
        maxViewportRatio: 0.45, storageKey: 'test:drag',
      }),
    );
    mockPanelRect(result.current.panelRef, 1000);
    expect(result.current.maxSize).toBe(450);

    act(() => { result.current.startResize({ preventDefault: vi.fn() } as unknown as React.MouseEvent); });
    act(() => { document.dispatchEvent(new MouseEvent('mousemove', { clientX: 600 })); });
    expect(result.current.size).toBe(400);
    expect(localStorage.getItem('test:drag')).toBe('400');

    act(() => { document.dispatchEvent(new MouseEvent('mousemove', { clientX: 400 })); });
    expect(result.current.size).toBe(450);
    expect(localStorage.getItem('test:drag')).toBe('450');

    act(() => { document.dispatchEvent(new MouseEvent('mouseup')); });
    expect(result.current.isResizing).toBe(false);
  });

  it('resets drag state, listeners, and body styles when enabled flips false mid-drag', () => {
    const { result, rerender } = renderHook(
      ({ enabled }) => useResizablePanel({
        direction: 'horizontal', anchor: 'right', min: 300, max: 560, defaultSize: 384,
        storageKey: 'test:midoff', enabled,
      }),
      { initialProps: { enabled: true } },
    );
    mockPanelRect(result.current.panelRef, 1000);

    act(() => { result.current.startResize({ preventDefault: vi.fn() } as unknown as React.MouseEvent); });
    expect(result.current.isResizing).toBe(true);
    expect(document.body.style.cursor).toBe('col-resize');
    expect(document.body.style.userSelect).toBe('none');

    rerender({ enabled: false });
    expect(result.current.isResizing).toBe(false);
    expect(document.body.style.cursor).toBe('');
    expect(document.body.style.userSelect).toBe('');

    act(() => { document.dispatchEvent(new MouseEvent('mousemove', { clientX: 500 })); });
    expect(result.current.size).toBe(384);
    expect(localStorage.getItem('test:midoff')).toBeNull();
  });

  it('ignores startResize while enabled is false', () => {
    const { result } = renderHook(() =>
      useResizablePanel({ direction: 'horizontal', anchor: 'right', min: 100, max: 800, defaultSize: 400, enabled: false }),
    );
    mockPanelRect(result.current.panelRef, 1000);
    act(() => { result.current.startResize({ preventDefault: vi.fn() } as unknown as React.MouseEvent); });
    act(() => { document.dispatchEvent(new MouseEvent('mousemove', { clientX: 500 })); });
    expect(result.current.isResizing).toBe(false);
    expect(result.current.size).toBe(400);
    expect(document.body.style.cursor).toBe('');
  });

  it('ends active drag cleanly on window blur', () => {
    const { result } = renderHook(() =>
      useResizablePanel({ direction: 'horizontal', anchor: 'right', min: 300, max: 560, defaultSize: 384 }),
    );
    mockPanelRect(result.current.panelRef, 1000);

    act(() => { result.current.startResize({ preventDefault: vi.fn() } as unknown as React.MouseEvent); });
    expect(result.current.isResizing).toBe(true);

    act(() => { window.dispatchEvent(new Event('blur')); });
    expect(result.current.isResizing).toBe(false);
    expect(document.body.style.cursor).toBe('');
    expect(document.body.style.userSelect).toBe('');

    act(() => { document.dispatchEvent(new MouseEvent('mousemove', { clientX: 500 })); });
    expect(result.current.size).toBe(384);
  });

  it('setSize clamps to [min, effectiveMax] and persists to localStorage', () => {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1000 });
    const { result } = renderHook(() =>
      useResizablePanel({
        direction: 'horizontal', min: 300, max: 560, defaultSize: 384,
        maxViewportRatio: 0.45, storageKey: 'test:setsize',
      }),
    );
    act(() => { result.current.setSize(900); });
    expect(result.current.size).toBe(450);
    expect(localStorage.getItem('test:setsize')).toBe('450');

    act(() => { result.current.setSize(100); });
    expect(result.current.size).toBe(300);
    expect(localStorage.getItem('test:setsize')).toBe('300');

    act(() => { result.current.setSize(410); });
    expect(result.current.size).toBe(410);
    expect(localStorage.getItem('test:setsize')).toBe('410');
  });

  it('clamps size in a narrow viewport without overwriting a wider saved width', () => {
    localStorage.setItem('test:narrow', '520');
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1000 });
    const { result } = renderHook(() =>
      useResizablePanel({
        direction: 'horizontal', min: 300, max: 560, defaultSize: 384,
        maxViewportRatio: 0.45, storageKey: 'test:narrow',
      }),
    );
    expect(result.current.size).toBe(450);
    expect(result.current.maxSize).toBe(450);
    expect(localStorage.getItem('test:narrow')).toBe('520');

    // Pushing at the narrow viewport cap must not overwrite the wider saved desktop width.
    act(() => { result.current.setSize(474); });
    expect(result.current.size).toBe(450);
    expect(localStorage.getItem('test:narrow')).toBe('520');

    act(() => {
      Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1440 });
      window.dispatchEvent(new Event('resize'));
    });
    expect(result.current.maxSize).toBe(560);
    expect(result.current.size).toBe(520);
    expect(localStorage.getItem('test:narrow')).toBe('520');

    // Explicitly shrinking below the narrow cap persists the new width.
    act(() => {
      Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1000 });
      window.dispatchEvent(new Event('resize'));
    });
    act(() => { result.current.setSize(420); });
    expect(result.current.size).toBe(420);
    expect(localStorage.getItem('test:narrow')).toBe('420');
  });
});
