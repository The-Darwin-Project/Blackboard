// BlackBoard/ui/src/components/ui/__tests__/SafeMarkdownPreview.test.tsx
// @ai-rules:
// 1. [Constraint]: Verifies XSS/rehypeAttrs vectors are stripped while copy buttons, anchors, syntax tokens, and mermaid render intact.
import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import SafeMarkdownPreview from '../SafeMarkdownPreview';

describe('SafeMarkdownPreview', () => {
  it('strips script, iframe, inline event handlers, and unsafe link schemes (including backslash-relative)', () => {
    const xss = [
      '<script>alert(1)</script>',
      '<img src="x" onerror="alert(1)" alt="broken" />',
      '<iframe srcdoc="<p>evil</p>"></iframe>',
      '<form action="/steal"><input name="x" /></form>',
      '[badjs](javascript:alert(1))',
      '[badctrl](java\tscript:alert(1))',
      '[baddata](data:text/html,<script>alert(1)</script>)',
      '[badproto](//evil.example/payload)',
      '[badbs](/\\evil.com)',
      '<a href="\\evil.com">badbsonly</a>',
      '<a href="/\\evil.com">badbshtml</a>',
      '<a href="\\/evil.com">badbs2</a>',
      '[badvb](vbscript:msgbox(1))',
    ].join('\n\n');

    const { container } = render(<SafeMarkdownPreview source={xss} />);
    expect(container.querySelector('script')).toBeNull();
    expect(container.querySelector('iframe')).toBeNull();
    expect(container.querySelector('form')).toBeNull();
    const img = container.querySelector('img');
    expect(img?.getAttribute('onerror')).toBeNull();

    for (const label of ['badjs', 'badctrl', 'baddata', 'badproto', 'badbs', 'badbsonly', 'badbshtml', 'badbs2', 'badvb']) {
      const link = screen.queryByText(label)?.closest('a');
      expect(link?.getAttribute('href') ?? '').toBe('');
    }
    expect(container.querySelectorAll('a[href]:not([href=""])')).toHaveLength(0);
  });

  it('restricts span className to highlighting tokens and neutralizes rehypeAttrs class injections', () => {
    const md = [
      '<span class="fixed inset-0">overlay</span>',
      '<span class="fixed inset-0 token">mixed</span>',
      '<span class="hljs-keyword">const</span>',
      'Hijack paragraph<!--rehype:class=fixed inset-0-->',
    ].join('\n\n');

    const { container } = render(<SafeMarkdownPreview source={md} />);
    const overlay = screen.getByText('overlay');
    expect(overlay.getAttribute('class') || '').toBe('');
    const mixed = screen.getByText('mixed');
    expect(mixed.getAttribute('class')).toBe('token');
    const kw = screen.getByText('const');
    expect(kw.getAttribute('class')).toBe('hljs-keyword');
    const hijack = screen.getByText('Hijack paragraph');
    expect(hijack.getAttribute('class') || '').toBe('');
    expect(container.querySelector('.fixed')).toBeNull();
    expect(container.querySelector('.inset-0')).toBeNull();
  });

  it('preserves safe links, HTML entities, line breaks, mermaid, copy buttons, and heading anchors', () => {
    const md = [
      '# Heading',
      '[ok](https://example.com/docs)',
      '[mail](mailto:ops@example.com)',
      '[anchor](#section-1)',
      '[rel](/events/123)',
      'Tom &amp; Jerry &#x27;quoted&#x27;<br/>Next line',
      '```ts\nconst x = 1;\n```',
      '```mermaid\ngraph TD\n  A-->B\n```',
    ].join('\n\n');

    const callerFilter = vi.fn((_type: 'rehype' | 'remark', plugins) => plugins);
    const { container } = render(<SafeMarkdownPreview source={md} pluginsFilter={callerFilter} />);

    expect(screen.getByText('ok').closest('a')?.getAttribute('href')).toBe('https://example.com/docs');
    expect(screen.getByText('mail').closest('a')?.getAttribute('href')).toBe('mailto:ops@example.com');
    expect(screen.getByText('anchor').closest('a')?.getAttribute('href')).toBe('#section-1');
    expect(screen.getByText('rel').closest('a')?.getAttribute('href')).toBe('/events/123');
    expect(container.textContent).toContain("Tom & Jerry 'quoted'");
    expect(container.querySelector('br')).not.toBeNull();
    expect(container.querySelector('code.language-mermaid')).not.toBeNull();

    const heading = container.querySelector('h1');
    expect(heading?.getAttribute('id')).toBe('heading');
    expect(heading?.querySelector('a.anchor')?.getAttribute('href')).toBe('#heading');
    expect(container.querySelector('pre .copied')).not.toBeNull();
    expect(container.querySelector('code.language-ts .token.keyword')).not.toBeNull();
    expect(callerFilter).toHaveBeenCalledWith('rehype', expect.any(Array));
  });

  it('renders GitHub alerts with alert classes and static octicon SVGs while stripping arbitrary and orphan SVGs', () => {
    const md = [
      '> [!NOTE]\n> Helpful note text',
      '> [!WARNING]\n> Watch out',
      '<svg viewBox="0 0 16 16"><path d="M0 0L10 10" /><script>alert(1)</script></svg>',
      '<path d="M0 8a8 8 0 1 1 16 0" />',
    ].join('\n\n');

    const { container } = render(<SafeMarkdownPreview source={md} />);
    const note = container.querySelector('.markdown-alert.markdown-alert-note');
    const warn = container.querySelector('.markdown-alert.markdown-alert-warning');
    expect(note).not.toBeNull();
    expect(warn).not.toBeNull();
    expect(note?.querySelector('.markdown-alert-title svg.octicon path')?.getAttribute('d')).toBeTruthy();
    expect(warn?.querySelector('.markdown-alert-title svg.octicon path')?.getAttribute('d')).toBeTruthy();
    expect(container.querySelectorAll('svg')).toHaveLength(2);
    expect(container.querySelector('path[d="M0 0L10 10"]')).toBeNull();
    expect(container.querySelector('path[d="M0 8a8 8 0 1 1 16 0"]')).toBeNull();
    expect(container.querySelector('script')).toBeNull();
  });

  it('strips picture/source tags and preserves valid spaces in http(s) URLs', () => {
    const md = [
      '<picture><source srcset="//evil.example/a.png" /><img src="https://example.com/ok.png" alt="ok" /></picture>',
      '<a href="http://example.com/a b">spaced</a>',
    ].join('\n\n');
    const { container } = render(<SafeMarkdownPreview source={md} />);
    expect(container.querySelector('picture')).toBeNull();
    expect(container.querySelector('source')).toBeNull();
    expect(screen.getByText('spaced').closest('a')?.getAttribute('href')).toBe('http://example.com/a%20b');
  });

  it('caps oversized and nested code-fence highlight ranges while keeping valid {1-2} highlighting', () => {
    const md = [
      '```ts {1-999999}\nconst a = 1;\nconst b = 2;\n```',
      '```ts {1-{2-999}1000000}\nconst c = 3;\n```',
      '```ts {1-2}\nconst d = 4;\nconst e = 5;\nconst f = 6;\n```',
    ].join('\n\n');
    const { container } = render(<SafeMarkdownPreview source={md} />);
    const blocks = container.querySelectorAll('code.language-ts');
    expect(blocks).toHaveLength(3);
    expect(blocks[0].querySelectorAll('.code-line')).toHaveLength(2);
    expect(blocks[0].querySelector('.highlight-line')).toBeNull();
    expect(blocks[1].querySelectorAll('.code-line')).toHaveLength(1);
    expect(blocks[1].querySelector('.highlight-line')).toBeNull();
    expect(blocks[2].querySelectorAll('.code-line')).toHaveLength(3);
    expect(blocks[2].querySelectorAll('.highlight-line')).toHaveLength(2);
  });

  it('keeps footnote href matching rendered id, dedups clobber prefixes, and prefixes unsafe slugs/id/name', () => {
    const md = [
      '# document',
      '# location',
      '# `__proto__`',
      'Fact[^1] and <a id="fetch" name="cookie" href="https://example.com">safe</a>',
      '[^1]: Footnote body.',
    ].join('\n\n');

    const { container } = render(<SafeMarkdownPreview source={md} />);
    const fnLink = container.querySelector('a[data-footnote-ref]');
    const fnHref = fnLink?.getAttribute('href') ?? '';
    expect(fnHref).toMatch(/^#user-content-fn-/);
    expect(container.querySelector(`[id="${fnHref.slice(1)}"]`)).not.toBeNull();
    expect(container.querySelector('[id^="user-content-user-content-"]')).toBeNull();

    for (const bad of ['document', 'location', '__proto__']) {
      expect(container.querySelector(`[id="${bad}"]`)).toBeNull();
      const h = container.querySelector(`[id="user-content-${bad}"]`);
      expect(h).not.toBeNull();
      expect(h?.querySelector('a.anchor')?.getAttribute('href')).toBe(`#user-content-${bad}`);
    }

    const safeLink = screen.getByText('safe').closest('a');
    expect(safeLink?.getAttribute('id')).toBe('user-content-fetch');
    expect(safeLink?.getAttribute('name')).toBe('user-content-cookie');
  });
});
