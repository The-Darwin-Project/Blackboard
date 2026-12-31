// BlackBoard/ui/src/components/__tests__/LoginPage.test.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; covers bg-bg-void token, keyboard/touch/reduced-motion CSS declarations, and blob URL revoke cleanup.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import LoginPage from '../LoginPage';

vi.mock('../../contexts/AuthContext', () => ({
  useAuth: () => ({ login: vi.fn(), authConfig: { enabled: true, loginDisclaimer: 'Test disclaimer' }, isLoading: false }),
}));

describe('LoginPage accessibility and hygiene', () => {
  beforeEach(() => {
    localStorage.clear();
    sessionStorage.clear();
  });

  afterEach(() => {
    localStorage.clear();
    sessionStorage.clear();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it('uses bg-bg-void token class and exposes accessible Login button with focus/touch/reduced-motion rules', () => {
    const { container } = render(<LoginPage />);
    expect(container.firstElementChild?.classList.contains('bg-bg-void')).toBe(true);
    expect(screen.getByRole('button', { name: 'Login' })).toBeInTheDocument();
    expect(screen.getByText('Test disclaimer')).toBeInTheDocument();

    const styleText = container.querySelector('style')?.textContent ?? '';
    expect(styleText).toMatch(/\.title-zone:focus-within\s+\.login-btn[\s\S]*?opacity:\s*1[\s\S]*?pointer-events:\s*auto/);
    expect(styleText).toMatch(/@media\s*\(hover:\s*none\)[\s\S]*?opacity:\s*1[\s\S]*?pointer-events:\s*auto/);
    expect(styleText).toMatch(/@media\s*\(prefers-reduced-motion:\s*reduce\)[\s\S]*?\.energy-particle[\s\S]*?animation:\s*none/);
  });

  it('revokes cached background object URL on unmount via spies', async () => {
    const origCreate = Object.getOwnPropertyDescriptor(URL, 'createObjectURL');
    const origRevoke = Object.getOwnPropertyDescriptor(URL, 'revokeObjectURL');
    if (!origCreate) Object.defineProperty(URL, 'createObjectURL', { value: () => '', configurable: true, writable: true });
    if (!origRevoke) Object.defineProperty(URL, 'revokeObjectURL', { value: () => {}, configurable: true, writable: true });
    const createSpy = vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:http://localhost/cached-bg');
    const revokeSpy = vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {});
    const mockBlob = new Blob(['webp'], { type: 'image/webp' });
    vi.stubGlobal('caches', {
      open: vi.fn(async () => ({
        match: vi.fn(async () => ({ blob: async () => mockBlob })),
        put: vi.fn(),
      })),
    });

    try {
      const { unmount } = render(<LoginPage />);
      await waitFor(() => expect(createSpy).toHaveBeenCalledTimes(1));
      unmount();
      expect(revokeSpy).toHaveBeenCalledWith('blob:http://localhost/cached-bg');
    } finally {
      if (!origCreate) Reflect.deleteProperty(URL, 'createObjectURL');
      if (!origRevoke) Reflect.deleteProperty(URL, 'revokeObjectURL');
    }
  });
});
