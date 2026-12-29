// ui/src/utils/safeOpen.ts
// @ai-rules:
// 1. [Constraint]: Only for external URLs from API data (GitLab, Jira, Kargo).
// 2. [Constraint]: Do NOT use for DOM-sourced URLs (img.src, blob:, data:) — those are safe by origin.
// 3. [Pattern]: Validates scheme before opening. Requires absolute http(s) URL (no base); rejects relative, protocol-relative, and javascript:/data:/blob: URLs.
export function parseHttpUrl(url: string | null | undefined): URL | null {
  if (!url) return null;
  try {
    const parsed = new URL(url);
    return parsed.protocol === 'https:' || parsed.protocol === 'http:' ? parsed : null;
  } catch { /* malformed or relative URL — silently drop */
    return null;
  }
}

export function safeHttpUrl(url: string | null | undefined): string | null {
  return parseHttpUrl(url)?.href ?? null;
}

export function safeOpen(url: string | undefined | null): void {
  const safe = safeHttpUrl(url);
  if (safe) window.open(safe, '_blank', 'noopener,noreferrer');
}
