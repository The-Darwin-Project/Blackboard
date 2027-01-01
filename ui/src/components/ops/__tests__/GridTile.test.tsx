// ui/src/components/ops/__tests__/GridTile.test.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; verifies GridTile has no nested interactive controls (WCAG 4.1.2) and isolates inner button keys from hotspot toggle.
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup } from '@testing-library/react';
import GridTile from '../GridTile';

afterEach(() => {
  cleanup();
});

describe('GridTile accessibility and hotspot interaction', () => {
  it('renders no nested buttons or role=button controls inside agent-stream tiles', () => {
    const { container } = render(
      <GridTile
        type="agent-stream"
        tileId="dev-1"
        isHotspot={false}
        onTileClick={vi.fn()}
        agentName="developer"
        agentState={{ actor: 'developer', eventId: 'evt-1', messages: ['hi'], isActive: true }}
      />,
    );

    const interactive = container.querySelectorAll('button, [role="button"]');
    for (const el of interactive) {
      expect(el.parentElement?.closest('button, [role="button"]')).toBeNull();
    }
  });

  it('toggles hotspot via sibling focus button without triggering on inner Copy/Pop out buttons', () => {
    const onTileClick = vi.fn();
    render(
      <GridTile
        type="agent-stream"
        tileId="dev-1"
        isHotspot={false}
        onTileClick={onTileClick}
        agentName="developer"
        agentState={{ actor: 'developer', eventId: 'evt-1', messages: ['hi'], isActive: true }}
      />,
    );

    const focusBtn = screen.getByRole('button', { name: /Focus developer stream/i });
    expect(focusBtn.getAttribute('aria-pressed')).toBe('false');

    const copyBtn = screen.getByRole('button', { name: 'Copy stream' });
    fireEvent.click(copyBtn);
    fireEvent.keyDown(copyBtn, { key: 'Enter' });
    fireEvent.keyDown(copyBtn, { key: ' ' });
    expect(onTileClick).not.toHaveBeenCalled();

    fireEvent.click(focusBtn);
    expect(onTileClick).toHaveBeenCalledWith('dev-1');
  });

  it('reflects active hotspot state via aria-pressed and exit focus label', () => {
    render(
      <GridTile
        type="agent-stream"
        tileId="dev-1"
        isHotspot={true}
        onTileClick={vi.fn()}
        agentName="developer"
        agentState={{ actor: 'developer', eventId: 'evt-1', messages: ['hi'], isActive: true }}
      />,
    );

    const exitBtn = screen.getByRole('button', { name: /Exit focus on developer stream/i });
    expect(exitBtn.getAttribute('aria-pressed')).toBe('true');
  });

  it('labels the content-viewer close button accessibly', () => {
    const onClose = vi.fn();
    render(
      <GridTile
        type="content-viewer"
        tileId="content-1"
        isHotspot={false}
        onTileClick={vi.fn()}
        contentTile={{ id: 'content-1', title: 'Report: test', content: 'hello' }}
        onCloseContent={onClose}
      />,
    );

    const closeBtn = screen.getByRole('button', { name: 'Close tile' });
    fireEvent.click(closeBtn);
    expect(onClose).toHaveBeenCalledWith('content-1');
  });
});
