// ui/src/components/ops/__tests__/InlineMarkdownViewer.test.tsx
// @ai-rules:
// 1. [Security]: Tests the REAL unmocked @uiw/react-markdown-preview@5.1.5 renderer in JSDOM (T-14, S-2).
// 2. [Constraint]: Never mock @uiw/react-markdown-preview or rehype-rewrite here; must catch raw HTML & URL-scheme bypasses.
import { describe, it, expect, afterEach } from 'vitest';
import { render, cleanup } from '@testing-library/react';
import InlineMarkdownViewer from '../InlineMarkdownViewer';

afterEach(() => {
  cleanup();
});

const stripControlAndWhitespace = (value: string) =>
  value.replace(/[\u0000-\u0020\u007f]+/g, '').toLowerCase(); // eslint-disable-line no-control-regex

describe('InlineMarkdownViewer XSS hardening (T-14, S-2)', () => {
  it('blocks raw <img> tags with onerror handlers', () => {
    const { container } = render(
      <InlineMarkdownViewer content={'<img src=x onerror="alert(1)">'} />,
    );
    expect(container.querySelectorAll('img[onerror]')).toHaveLength(0);
    expect(container.querySelectorAll('img[onload]')).toHaveLength(0);
    Array.from(container.querySelectorAll('img')).forEach((img) => {
      const eventAttrs = Array.from(img.attributes).filter((a) =>
        a.name.toLowerCase().startsWith('on'),
      );
      expect(eventAttrs).toHaveLength(0);
      const src = stripControlAndWhitespace(img.getAttribute('src') ?? '');
      expect(src.startsWith('javascript:')).toBe(false);
    });
  });

  it('blocks raw <script> tags', () => {
    const { container } = render(
      <InlineMarkdownViewer content={'<script>alert(1)</script>'} />,
    );
    expect(container.querySelectorAll('script')).toHaveLength(0);
  });

  it('blocks raw HTML anchor tags with javascript: href', () => {
    const { container } = render(
      <InlineMarkdownViewer content={'<a href="javascript:alert(1)">click</a>'} />,
    );
    const bad = Array.from(container.querySelectorAll('a')).filter((a) =>
      stripControlAndWhitespace(a.getAttribute('href') ?? '').startsWith('javascript:'),
    );
    expect(bad).toHaveLength(0);
  });

  it('blocks markdown links with javascript: scheme', () => {
    const { container } = render(
      <InlineMarkdownViewer content={'[xss](javascript:alert(1))'} />,
    );
    const bad = Array.from(container.querySelectorAll('a')).filter((a) =>
      stripControlAndWhitespace(a.getAttribute('href') ?? '').startsWith('javascript:'),
    );
    expect(bad).toHaveLength(0);
  });

  it('blocks protocol-relative // links', () => {
    const { container } = render(
      <InlineMarkdownViewer content={'[proto](//evil.com/x)'} />,
    );
    const bad = Array.from(container.querySelectorAll('a')).filter((a) =>
      (a.getAttribute('href') ?? '').trim().startsWith('//'),
    );
    expect(bad).toHaveLength(0);
  });

  it('blocks tab/control obfuscated java\\tscript: links', () => {
    const { container } = render(
      <InlineMarkdownViewer content={'[tab](java\tscript:alert(1))'} />,
    );
    const bad = Array.from(container.querySelectorAll('a')).filter((a) =>
      stripControlAndWhitespace(a.getAttribute('href') ?? '').startsWith('javascript:'),
    );
    expect(bad).toHaveLength(0);
  });

  it('blocks data: URL links', () => {
    const { container } = render(
      <InlineMarkdownViewer content={'[data](data:text/html,<script>alert(1)</script>)'} />,
    );
    const bad = Array.from(container.querySelectorAll('a')).filter((a) =>
      stripControlAndWhitespace(a.getAttribute('href') ?? '').startsWith('data:'),
    );
    expect(bad).toHaveLength(0);
  });

  it('blocks vbscript: URL links', () => {
    const { container } = render(
      <InlineMarkdownViewer content={'[vb](vbscript:msgbox(1))'} />,
    );
    const bad = Array.from(container.querySelectorAll('a')).filter((a) =>
      stripControlAndWhitespace(a.getAttribute('href') ?? '').startsWith('vbscript:'),
    );
    expect(bad).toHaveLength(0);
  });

  it.each([
    ['uppercase JAVASCRIPT: scheme', '[xss](JAVASCRIPT:alert(1))'],
    ['leading-space javascript: scheme', '[xss](  javascript:alert(1))'],
    ['protocol-relative backslash /\\evil.com', '[xss](/\\evil.com)'],
    ['image markdown with javascript: src', '![x](javascript:alert(1))'],
    ['raw <svg onload=...>', '<svg onload=alert(1)>'],
    ['raw <iframe src=...>', '<iframe src=https://evil.example></iframe>'],
    ['rehype directive HTML comment', '<!--rehype:style=background:url(javascript:alert(1))-->'],
    ['HTML entity &#106;avascript: link', '[xss](&#106;avascript:alert(1))'],
  ])('blocks XSS vector: %s', (_label, payload) => {
    const { container } = render(<InlineMarkdownViewer content={payload} />);
    expect(container.querySelectorAll('svg[onload]')).toHaveLength(0);
    expect(container.querySelectorAll('iframe')).toHaveLength(0);
    expect(container.querySelectorAll('img[onerror]')).toHaveLength(0);
    const imgsWithSrc = Array.from(container.querySelectorAll('img')).filter((img) =>
      (img.getAttribute('src') ?? '').trim().length > 0,
    );
    expect(imgsWithSrc).toHaveLength(0);
    const unsafeLinks = Array.from(container.querySelectorAll('a')).filter((a) => {
      const href = a.getAttribute('href') ?? '';
      const norm = stripControlAndWhitespace(href);
      return (
        norm.startsWith('javascript:')
        || norm.startsWith('vbscript:')
        || norm.startsWith('data:')
        || norm.startsWith('//')
        || norm.startsWith('/\\')
      );
    });
    expect(unsafeLinks).toHaveLength(0);
    const styled = Array.from(container.querySelectorAll('[style]')).filter((el) =>
      stripControlAndWhitespace(el.getAttribute('style') ?? '').includes('javascript:'),
    );
    expect(styled).toHaveLength(0);
  });

  it('renders empty string without crashing', () => {
    const { container } = render(<InlineMarkdownViewer content="" />);
    expect(container.querySelector('.wmde-markdown')).not.toBeNull();
  });

  it('preserves safe headings, GFM tables, https, mailto, root-relative, and fragment links', () => {
    const safeMarkdown = [
      '# Mission Plan',
      '',
      '| Key | Status |',
      '| --- | --- |',
      '| PROJ-123 | Planning |',
      '',
      '[safe](https://jira.example.com/browse/PROJ-123)',
      '[mail](mailto:ops@example.com)',
      '[rel](/workspace/evt-1)',
      '[frag](#section)',
    ].join('\n');

    const { container, getByRole, getByText } = render(
      <InlineMarkdownViewer content={safeMarkdown} />,
    );

    expect(getByRole('heading', { level: 1, name: /Mission Plan/i })).toBeInTheDocument();
    expect(container.querySelector('table')).not.toBeNull();
    expect(getByText('PROJ-123')).toBeInTheDocument();
    expect(getByText('Planning')).toBeInTheDocument();

    const hrefOf = (label: string) =>
      Array.from(container.querySelectorAll('a')).find((a) => a.textContent === label)?.getAttribute('href');

    expect(hrefOf('safe')).toBe('https://jira.example.com/browse/PROJ-123');
    expect(hrefOf('mail')).toBe('mailto:ops@example.com');
    expect(hrefOf('rel')).toBe('/workspace/evt-1');
    expect(hrefOf('frag')).toBe('#section');
  });
});
