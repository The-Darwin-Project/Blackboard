// BlackBoard/ui/src/components/__tests__/OpsNavPillars.test.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; verifies OpsNavPillars roving ArrowDown/ArrowUp focus, blur-out close, and useDismissOnOutsideOrEscape focus restore.
import { useEffect, useRef, useState } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import OpsNavPillars from '../OpsNavPillars';
import { OPS_BASE_TABS } from '../../constants/navigation';
import { useDismissOnOutsideOrEscape } from '../../hooks/useDismissOnOutsideOrEscape';

describe('OpsNavPillars and useDismissOnOutsideOrEscape', () => {
  it('supports ArrowDown/ArrowUp roving focus and closes menu on blur-out', () => {
    const onSelectTab = vi.fn();
    render(
      <div>
        <OpsNavPillars tabs={OPS_BASE_TABS} activeTab="/" onSelectTab={onSelectTab} />
        <button type="button">Outside</button>
      </div>,
    );

    const liveBtn = screen.getByRole('button', { name: 'Live' });
    liveBtn.focus();
    fireEvent.click(liveBtn);

    const menu = screen.getByRole('menu', { name: 'Live' });
    const streams = screen.getByRole('menuitem', { name: 'Streams' });
    const topology = screen.getByRole('menuitem', { name: 'Topology' });
    expect(document.activeElement).toBe(streams);

    fireEvent.keyDown(menu, { key: 'ArrowDown' });
    expect(document.activeElement).toBe(topology);
    fireEvent.keyDown(menu, { key: 'ArrowUp' });
    expect(document.activeElement).toBe(streams);
    fireEvent.keyDown(menu, { key: 'ArrowUp' });
    expect(document.activeElement).toBe(topology);

    const outside = screen.getByRole('button', { name: 'Outside' });
    // Safari mouse clicks dispatch blur with relatedTarget === null; menu must stay open for onClick.
    fireEvent.blur(topology, { relatedTarget: null });
    expect(screen.getByRole('menu', { name: 'Live' })).toBeInTheDocument();

    fireEvent.blur(topology, { relatedTarget: outside });
    expect(screen.queryByRole('menu', { name: 'Live' })).toBeNull();
  });

  it('restores focus to trigger on Escape in useDismissOnOutsideOrEscape', () => {
    function Harness() {
      const [open, setOpen] = useState(false);
      const wrapRef = useRef<HTMLDivElement>(null);
      const itemRef = useRef<HTMLButtonElement>(null);
      useDismissOnOutsideOrEscape(open, wrapRef, () => setOpen(false));
      useEffect(() => { if (open) itemRef.current?.focus(); }, [open]);
      return (
        <div ref={wrapRef}>
          <button type="button" onClick={() => setOpen(true)}>Open popover</button>
          {open && <button ref={itemRef} type="button">Inside item</button>}
        </div>
      );
    }

    render(<Harness />);
    const trigger = screen.getByRole('button', { name: 'Open popover' });
    trigger.focus();
    fireEvent.click(trigger);
    expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Inside item' }));

    fireEvent.keyDown(window, { key: 'Escape' });
    expect(screen.queryByRole('button', { name: 'Inside item' })).toBeNull();
    expect(document.activeElement).toBe(trigger);
  });
});
