// BlackBoard/ui/src/components/ui/SafeMarkdownPreview.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; sanitizes MarkdownPreview via rehype-sanitize AFTER rehypeRaw/rehypeAttrs.
// 2. [Pattern]: Strictly allows http:, https:, mailto:, #, and single-slash relative URLs (blocks js/data/vbscript///).
// 3. [Pattern]: Preserves code/span className for syntax highlighting and mermaid blocks while stripping unsafe tags/attrs.
import { forwardRef } from 'react';
import MarkdownPreview, { type MarkdownPreviewProps, type MarkdownPreviewRef } from '@uiw/react-markdown-preview';
import rehypeSanitize, { defaultSchema } from 'rehype-sanitize';

const FORBIDDEN_TAGS = new Set(['script', 'iframe', 'object', 'embed', 'form', 'style']);
const SAFE_SCHEMES = new Set(['http:', 'https:', 'mailto:']);
const CONTROL_OR_WS_RE = /[\u0000-\u001f\u007f\s]+/g; // eslint-disable-line no-control-regex

const SANITIZE_SCHEMA = {
  ...defaultSchema,
  tagNames: (defaultSchema.tagNames ?? []).filter((tag) => !FORBIDDEN_TAGS.has(tag)),
  attributes: {
    ...defaultSchema.attributes,
    code: [...(defaultSchema.attributes?.code ?? []), 'className'],
    span: [...(defaultSchema.attributes?.span ?? []), 'className'],
    a: [...(defaultSchema.attributes?.a ?? []), 'title', 'rel'],
  },
  protocols: {
    ...defaultSchema.protocols,
    href: ['http', 'https', 'mailto'],
    src: ['http', 'https'],
  },
};

function sanitizeUrl(url: string): string {
  const trimmed = url.trim();
  if (!trimmed) return '';
  if (trimmed.startsWith('#')) return trimmed;
  const compact = trimmed.replace(CONTROL_OR_WS_RE, '');
  if (compact.startsWith('//') || compact.startsWith('\\\\')) return '';
  if (compact.startsWith('/') || compact.startsWith('./') || compact.startsWith('../')) return trimmed;
  if (/^[a-zA-Z][a-zA-Z0-9+.-]*:/.test(compact)) {
    try {
      const parsed = new URL(compact);
      return SAFE_SCHEMES.has(parsed.protocol) ? parsed.href : '';
    } catch {
      return '';
    }
  }
  return trimmed;
}

const SafeMarkdownPreview = forwardRef<MarkdownPreviewRef, MarkdownPreviewProps>(
  function SafeMarkdownPreview({ rehypePlugins, urlTransform, ...rest }, ref) {
    const mergedPlugins: MarkdownPreviewProps['rehypePlugins'] = [
      ...(rehypePlugins ?? []),
      [rehypeSanitize, SANITIZE_SCHEMA],
    ];
    return (
      <MarkdownPreview
        {...rest}
        ref={ref}
        rehypePlugins={mergedPlugins}
        urlTransform={(url, key, node) => {
          const safe = sanitizeUrl(url);
          if (!safe) return '';
          return urlTransform ? urlTransform(safe, key, node) : safe;
        }}
      />
    );
  },
);

export default SafeMarkdownPreview;
