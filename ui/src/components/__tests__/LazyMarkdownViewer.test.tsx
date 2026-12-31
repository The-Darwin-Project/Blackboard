// BlackBoard/ui/src/components/__tests__/LazyMarkdownViewer.test.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; verifies Cancel/Escape, Reload page, retry recovery, and doc-switch error reset.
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
    fireEvent.keyDown(window, { key: 'Escape' });
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(onClose).toHaveBeenCalledTimes(2);
  });

  it('recovers via Retry after chunk rejection and exposes Reload page and Close', async () => {
    let attempts = 0;
    vi.doMock('../MarkdownViewer', () => {
      attempts += 1;
      if (attempts === 1) return Promise.reject(new Error('net err'));
      return Promise.resolve({
        default: ({ filename }: { filename: string }) => <div data-testid="recovered-viewer">{filename}</div>,
      });
    });
    const onClose = vi.fn();
    const { default: LazyMarkdownViewer } = await import('../LazyMarkdownViewer');
    render(<LazyMarkdownViewer filename="recover.md" content="# Hello" onClose={onClose} />);

    const alert = await screen.findByRole('alert');
    expect(alert.style.zIndex).toBe('1100');
    expect(screen.getByRole('button', { name: 'Reload page' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Close' }));
    expect(onClose).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(await screen.findByTestId('recovered-viewer')).toBeInTheDocument();
    expect(attempts).toBe(2);
  });

  it('resets error state and retries when resetKey or filename changes after failure', async () => {
    let attempts = 0;
    vi.doMock('../MarkdownViewer', () => {
      attempts += 1;
      if (attempts === 1) return Promise.reject(new Error('chunk fail'));
      return Promise.resolve({
        default: ({ filename }: { filename: string }) => <div data-testid="switched-viewer">{filename}</div>,
      });
    });
    const { default: LazyMarkdownViewer } = await import('../LazyMarkdownViewer');
    const { rerender } = render(<LazyMarkdownViewer filename="first.md" resetKey="doc-1" content="# A" onClose={vi.fn()} />);
    await screen.findByRole('alert');
    expect(attempts).toBe(1);

    rerender(<LazyMarkdownViewer filename="second.md" resetKey="doc-2" content="# B" onClose={vi.fn()} />);
    expect((await screen.findByTestId('switched-viewer')).textContent).toBe('second.md');
    expect(attempts).toBe(2);
  });
});
