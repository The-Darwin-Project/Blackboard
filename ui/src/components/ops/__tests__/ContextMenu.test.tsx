// BlackBoard/ui/src/components/ops/__tests__/ContextMenu.test.tsx
// @ai-rules:
// 1. [Constraint]: Tests ContextMenu LIFO Escape containment, arrow-key skipping disabled items, outside click, and resize clamping.
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import ContextMenu from '../ContextMenu';

describe('ContextMenu', () => {
  it('supports arrow navigation skipping disabled items, Escape containment, and outside mousedown dismiss', () => {
    const onClose = vi.fn();
    const onFirst = vi.fn();
    const onThird = vi.fn();
    const bubbleEscape = vi.fn();
    const onEscape = (e: KeyboardEvent) => { if (e.key === 'Escape') bubbleEscape(e); };
    window.addEventListener('keydown', onEscape);

    try {
      render(
        <ContextMenu
          x={100}
          y={100}
          onClose={onClose}
          items={[
            { id: '1', label: 'First', icon: null, onClick: onFirst },
            { id: '2', label: 'Disabled', icon: null, disabled: true, onClick: vi.fn() },
            { id: '3', label: 'Third', icon: null, onClick: onThird },
          ]}
        />,
      );

      const first = screen.getByRole('menuitem', { name: 'First' });
      const third = screen.getByRole('menuitem', { name: 'Third' });
      expect(document.activeElement).toBe(first);

      fireEvent.keyDown(first, { key: 'ArrowDown' });
      expect(document.activeElement).toBe(third);
      fireEvent.keyDown(third, { key: 'ArrowUp' });
      expect(document.activeElement).toBe(first);

      fireEvent.keyDown(window, { key: 'Escape' });
      expect(onClose).toHaveBeenCalledTimes(1);
      expect(bubbleEscape).not.toHaveBeenCalled();

      fireEvent.mouseDown(document.body);
      expect(onClose).toHaveBeenCalledTimes(2);
    } finally {
      window.removeEventListener('keydown', onEscape);
    }
  });

  it('re-clamps menu position inside viewport on window resize', () => {
    render(
      <ContextMenu
        x={900}
        y={700}
        onClose={vi.fn()}
        items={[{ id: '1', label: 'Open', icon: null, onClick: vi.fn() }]}
      />,
    );
    const menu = screen.getByRole('menu');
    Object.defineProperty(window, 'innerWidth', { value: 500, configurable: true });
    Object.defineProperty(window, 'innerHeight', { value: 400, configurable: true });
    fireEvent.resize(window);
    expect(Number.parseFloat(menu.style.left)).toBeLessThanOrEqual(500);
    expect(Number.parseFloat(menu.style.top)).toBeLessThanOrEqual(400);
  });
});
