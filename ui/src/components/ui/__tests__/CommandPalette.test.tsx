// BlackBoard/ui/src/components/ui/__tests__/CommandPalette.test.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; tests Cmd/Ctrl+K toggle, Arrow wrap, IME guard, Shifts/Admin gating, focus restore, and root MarkdownViewer layering.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import CommandPalette, { OPEN_COMMAND_PALETTE_EVENT } from '../CommandPalette';
import MarkdownViewer from '../../MarkdownViewer';
import { buildCommandPaletteItems } from '../../../constants/navigation';
import { OverlayDepthContext } from '../../../utils/overlayStack';

const ITEMS = [{ id: '/', label: 'Streams', group: 'Live' }, { id: '/incidents', label: 'Incidents', group: 'History' }, { id: '/timekeeper', label: 'TimeKeeper', group: 'TimeKeeper' }];

function renderPalette() {
  return render(
    <MemoryRouter initialEntries={['/']}>
      <button type="button">Launcher</button>
      <Routes>
        <Route path="/" element={<div data-testid="route-streams">streams</div>} />
        <Route path="/incidents" element={<div data-testid="route-incidents">incidents</div>} />
        <Route path="/timekeeper" element={<div data-testid="route-timekeeper">timekeeper</div>} />
      </Routes>
      <CommandPalette items={ITEMS} />
    </MemoryRouter>,
  );
}

describe('CommandPalette', () => {
  beforeEach(() => { localStorage.clear(); sessionStorage.clear(); });
  afterEach(() => { localStorage.clear(); sessionStorage.clear(); vi.unstubAllGlobals(); });

  it('toggles via Ctrl+K, wraps ArrowUp, ignores Enter while composing/empty, and restores trigger focus on Escape', () => {
    renderPalette();
    const launcher = screen.getByRole('button', { name: 'Launcher' });
    launcher.focus();

    fireEvent.keyDown(window, { key: 'k', ctrlKey: true });
    const input = screen.getByRole('combobox', { name: 'Search destinations' });
    expect(document.activeElement).toBe(input);

    fireEvent.keyDown(input, { key: 'Enter', isComposing: true });
    expect(screen.getByTestId('route-streams')).toBeInTheDocument();

    fireEvent.keyDown(input, { key: 'ArrowUp' });
    expect(screen.getByRole('option', { name: /TimeKeeper/i }).getAttribute('aria-selected')).toBe('true');

    fireEvent.change(input, { target: { value: 'zzzz-no-match' } });
    fireEvent.keyDown(input, { key: 'Enter' });
    expect(screen.getByText('No matching views.')).toBeInTheDocument();

    fireEvent.keyDown(window, { key: 'Escape' });
    expect(screen.queryByRole('dialog', { name: 'Quick jump' })).not.toBeInTheDocument();
    expect(document.activeElement).toBe(launcher);

    fireEvent.keyDown(window, { key: 'k', ctrlKey: true });
    expect(screen.getByRole('dialog', { name: 'Quick jump' })).toBeInTheDocument();
    fireEvent.keyDown(window, { key: 'k', ctrlKey: true });
    expect(screen.queryByRole('dialog', { name: 'Quick jump' })).not.toBeInTheDocument();
    fireEvent.keyDown(window, { key: 'k', ctrlKey: true });
    fireEvent.click(screen.getByRole('option', { name: /Incidents/i }));
    expect(screen.getByTestId('route-incidents')).toBeInTheDocument();
    expect(buildCommandPaletteItems(false, false).some((item) => item.id === '/admin')).toBe(false);
  });

  it('opens above a nested depth-1 MarkdownViewer (z > 1121) and captures Escape first', () => {
    const onCloseViewer = vi.fn();
    render(
      <MemoryRouter>
        <OverlayDepthContext.Provider value={1}><MarkdownViewer filename="report.md" content="# Hello" onClose={onCloseViewer} /></OverlayDepthContext.Provider>
        <CommandPalette items={ITEMS} />
      </MemoryRouter>,
    );
    fireEvent.keyDown(window, { key: 'k', ctrlKey: true });
    const viewerZ = Number(screen.getByRole('dialog', { name: 'report.md' }).style.zIndex);
    const paletteZ = Number((screen.getByRole('dialog', { name: 'Quick jump' }).parentElement as HTMLElement).style.zIndex);
    expect(viewerZ).toBe(1121);
    expect(paletteZ).toBeGreaterThan(1121);
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(screen.queryByRole('dialog', { name: 'Quick jump' })).not.toBeInTheDocument();
    expect(onCloseViewer).not.toHaveBeenCalled();
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(onCloseViewer).toHaveBeenCalledTimes(1);
  });

  it('gates Shifts and Admin items via QueryClient config and IAM me queries', async () => {
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      if (String(url).startsWith('/config')) return new Response(JSON.stringify({ nightwatcher: { enabled: true }, auth: { enabled: false }, contactEmail: '', feedbackFormUrl: '', appVersion: '1' }), { status: 200, headers: { 'Content-Type': 'application/json' } });
      if (String(url).startsWith('/api/iam/me')) return new Response(JSON.stringify({ email: 'a@example.com', iam_enabled: true, is_platform_admin: true, managed_team_slugs: [], break_glass_eligible: false }), { status: 200, headers: { 'Content-Type': 'application/json' } });
      return new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } });
    }));
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={qc}><MemoryRouter><CommandPalette /></MemoryRouter></QueryClientProvider>);
    fireEvent(window, new CustomEvent(OPEN_COMMAND_PALETTE_EVENT));
    await waitFor(() => {
      expect(screen.getByRole('option', { name: /Shifts/i })).toBeInTheDocument();
      expect(screen.getByRole('option', { name: /Admin/i })).toBeInTheDocument();
    });
  });
});
