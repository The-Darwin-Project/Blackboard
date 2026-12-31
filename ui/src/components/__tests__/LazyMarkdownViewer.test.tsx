// BlackBoard/ui/src/components/__tests__/LazyMarkdownViewer.test.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; verifies stalled-chunk Cancel/Escape fallback and retryable chunk-reject recovery.
import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';

describe('LazyMarkdownViewer', () => {
  beforeEach(() => {
    vi.resetModules();
    vi.spyOn(console, 'error').mockImplementation(() => {});
  });

  afterEach(() => {
    vi.doUnmock('../MarkdownViewer');
    vi.restoreAllMocks();
  });

  it('shows Cancel loading pill at z-[1100] and dismisses on Escape when chunk is stalled', async () => {
    vi.doMock('../MarkdownViewer', () => new Promise(() => {}));
    const { default: LazyMarkdownViewer } = await import('../LazyMarkdownViewer');
    const onClose = vi.fn();
    render(<LazyMarkdownViewer filename="stalled.md" content="# Wait" onClose={onClose} />);

    const pill = await screen.findByRole('status');
    expect(pill.style.zIndex).toBe('1100');
    expect(screen.getByRole('button', { name: 'Cancel' })).toBeInTheDocument();

    fireEvent.keyDown(window, { key: 'Escape' });
    expect(onClose).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(onClose).toHaveBeenCalledTimes(2);
  });

  it('recovers via Retry after a chunk load rejection instead of poisoning the lazy cache', async () => {
    let attempts = 0;
    vi.doMock('../MarkdownViewer', () => {
      attempts += 1;
      if (attempts === 1) return Promise.reject(new Error('net err'));
      return Promise.resolve({
        default: ({ filename, onClose }: { filename: string; onClose: () => void }) => (
          <div data-testid="recovered-viewer">
            <span>{filename}</span>
            <button type="button" onClick={onClose}>Done</button>
          </div>
        ),
      });
    });
    const { default: LazyMarkdownViewer } = await import('../LazyMarkdownViewer');
    render(<LazyMarkdownViewer filename="recover.md" content="# Hello" onClose={vi.fn()} />);

    const alert = await screen.findByRole('alert');
    expect(alert.style.zIndex).toBe('1100');
    expect(attempts).toBe(1);

    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(await screen.findByTestId('recovered-viewer')).toBeInTheDocument();
    expect(attempts).toBe(2);
  });

  it('closes error alert when Close is clicked', async () => {
    vi.doMock('../MarkdownViewer', () => Promise.reject(new Error('boom')));
    const { default: LazyMarkdownViewer } = await import('../LazyMarkdownViewer');
    const onClose = vi.fn();
    render(<LazyMarkdownViewer filename="fail.md" content="# Fail" onClose={onClose} />);

    await screen.findByRole('alert');
    fireEvent.click(screen.getByRole('button', { name: 'Close' }));
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});
