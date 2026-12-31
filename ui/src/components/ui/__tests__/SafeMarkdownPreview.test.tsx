// BlackBoard/ui/src/components/ui/__tests__/SafeMarkdownPreview.test.tsx
// @ai-rules:
// 1. [Constraint]: Verifies XSS vectors are stripped after rehypeRaw/rehypeAttrs while safe markdown/mermaid render intact.
import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import SafeMarkdownPreview from '../SafeMarkdownPreview';

describe('SafeMarkdownPreview', () => {
  it('strips script, iframe, inline event handlers, and unsafe link schemes', () => {
    const xss = [
      '<script>alert(1)</script>',
      '<img src="x" onerror="alert(1)" alt="broken" />',
      '<iframe srcdoc="<p>evil</p>"></iframe>',
      '<form action="/steal"><input name="x" /></form>',
      '[badjs](javascript:alert(1))',
      '[badctrl](java\tscript:alert(1))',
      '[baddata](data:text/html,<script>alert(1)</script>)',
      '[badproto](//evil.example/payload)',
      '[badvb](vbscript:msgbox(1))',
    ].join('\n\n');

    const { container } = render(<SafeMarkdownPreview source={xss} />);
    expect(container.querySelector('script')).toBeNull();
    expect(container.querySelector('iframe')).toBeNull();
    expect(container.querySelector('form')).toBeNull();
    const img = container.querySelector('img');
    expect(img?.getAttribute('onerror')).toBeNull();

    for (const label of ['badjs', 'badctrl', 'baddata', 'badproto', 'badvb']) {
      const link = screen.queryByText(label)?.closest('a');
      expect(link?.getAttribute('href') ?? '').toBe('');
    }
    expect(container.querySelectorAll('a[href]:not([href=""])')).toHaveLength(0);
  });

  it('preserves safe links, HTML entities, line breaks, and language-mermaid className', () => {
    const md = [
      '[ok](https://example.com/docs)',
      '[mail](mailto:ops@example.com)',
      '[anchor](#section-1)',
      '[rel](/events/123)',
      'Tom &amp; Jerry &#x27;quoted&#x27;<br/>Next line',
      '```mermaid\ngraph TD\n  A-->B\n```',
    ].join('\n\n');

    const { container } = render(<SafeMarkdownPreview source={md} />);
    expect(screen.getByText('ok').closest('a')?.getAttribute('href')).toBe('https://example.com/docs');
    expect(screen.getByText('mail').closest('a')?.getAttribute('href')).toBe('mailto:ops@example.com');
    expect(screen.getByText('anchor').closest('a')?.getAttribute('href')).toBe('#section-1');
    expect(screen.getByText('rel').closest('a')?.getAttribute('href')).toBe('/events/123');
    expect(container.textContent).toContain("Tom & Jerry 'quoted'");
    expect(container.querySelector('br')).not.toBeNull();
    expect(container.querySelector('code.language-mermaid')).not.toBeNull();
  });
});
