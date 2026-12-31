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

    for (const label of ['badjs', 'badctrl', 'baddata', 'badproto', 'badbs', 'badbshtml', 'badbs2', 'badvb']) {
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
});
