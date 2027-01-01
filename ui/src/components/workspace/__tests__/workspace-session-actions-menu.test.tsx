// BlackBoard/ui/src/components/workspace/__tests__/workspace-session-actions-menu.test.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; verifies keyboard tab-out closes menu while Safari null relatedTarget keeps it open.
import { describe, expect, it } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import WorkspaceSessionActionsMenu from '../WorkspaceSessionActionsMenu';

describe('WorkspaceSessionActionsMenu', () => {
  it('closes when keyboard focus tabs outside, but ignores null relatedTarget blur', () => {
    render(
      <div>
        <WorkspaceSessionActionsMenu eventId="evt-1" status="active" source="chat" />
        <button type="button">Outside control</button>
      </div>,
    );

    const trigger = screen.getByRole('button', { name: 'Session actions' });
    fireEvent.click(trigger);

    const menu = screen.getByRole('menu');
    const firstItem = screen.getByRole('menuitem', { name: 'Copy Event ID' });
    expect(document.activeElement).toBe(firstItem);

    // Safari mouse click fires blur with relatedTarget === null
    fireEvent.blur(firstItem, { relatedTarget: null });
    expect(screen.getByRole('menu')).toBe(menu);

    // Moving focus to another item inside the menu keeps it open
    const secondItem = screen.getByRole('menuitem', { name: 'View Report' });
    fireEvent.blur(firstItem, { relatedTarget: secondItem });
    expect(screen.getByRole('menu')).toBe(menu);

    // Tabbing focus outside closes the menu
    const outside = screen.getByRole('button', { name: 'Outside control' });
    fireEvent.blur(secondItem, { relatedTarget: outside });
    expect(screen.queryByRole('menu')).toBeNull();
  });
});
