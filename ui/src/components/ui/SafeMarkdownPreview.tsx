// BlackBoard/ui/src/components/ui/SafeMarkdownPreview.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; sanitizes MarkdownPreview via rehype-sanitize AFTER rehypeRaw/rehypeAttrs and BEFORE slug/headings/rehypeRewrite/rehypePrism.
// 2. [Pattern]: Strictly allows http:, https:, mailto:, #, and single-slash relative URLs (blocks js/data/vbscript///, /\, \/).
// 3. [Pattern]: Restricts span/code className to syntax-highlighting/language tokens while preserving library-generated copy buttons and anchors.
import { forwardRef } from 'react';
import MarkdownPreview, { type MarkdownPreviewProps, type MarkdownPreviewRef } from '@uiw/react-markdown-preview';
import rehypeSanitize, { defaultSchema } from 'rehype-sanitize';

type PluginList = Parameters<NonNullable<MarkdownPreviewProps['pluginsFilter']>>[1];

const FORBIDDEN_TAGS = new Set(['script', 'iframe', 'object', 'embed', 'form', 'style']);
const SAFE_SCHEMES = new Set(['http:', 'https:', 'mailto:']);
const CONTROL_OR_WS_RE = /[\u0000-\u001f\u007f\s]+/g; // eslint-disable-line no-control-regex
const HIGHLIGHT_CLASS_RE = /^(?:token|hljs[\w-]*|language-[\w-]+|code-highlight|code-line)$/;

const SANITIZE_SCHEMA = {
  ...defaultSchema,
  tagNames: (defaultSchema.tagNames ?? []).filter((tag) => !FORBIDDEN_TAGS.has(tag)),
  attributes: {
    ...defaultSchema.attributes,
    code: [...(defaultSchema.attributes?.code ?? [])],
    span: [...(defaultSchema.attributes?.span ?? []), ['className', HIGHLIGHT_CLASS_RE]],
    a: [...(defaultSchema.attributes?.a ?? []), 'title', 'rel'],
  },
  protocols: {
    ...defaultSchema.protocols,
    href: ['http', 'https', 'mailto'],
    src: ['http', 'https'],
  },
};

const UNSAFE_PREFIX_RE = /^(?:\/\/|\\\\|\/\\|\\\/)/;

function sanitizeUrl(url: string): string {
  const trimmed = url.trim();
  if (!trimmed) return '';
  if (trimmed.startsWith('#')) return trimmed;
  const compact = trimmed.replace(CONTROL_OR_WS_RE, '');
  let decoded = compact;
  try {
    decoded = decodeURIComponent(compact).replace(CONTROL_OR_WS_RE, '');
  } catch { /* malformed percent sequence */ }
  if (UNSAFE_PREFIX_RE.test(compact) || UNSAFE_PREFIX_RE.test(decoded)) return '';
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

function insertSanitizePlugin(plugins: PluginList, callerCount: number): PluginList {
  // @uiw/react-markdown-preview builds:
  // [reservedMeta(0), rehypeRaw(1), retrieveMeta(2), slug(3), headings(4), rehypeIgnore(5), rehypeRewrite(6), rehypeAttrs(7), ...caller, rehypePrism, ...optionalRaw]
  const minLen = 8 + callerCount + 1;
  if (plugins.length < minLen) return [...plugins, [rehypeSanitize, SANITIZE_SCHEMA]];
  const rawPhase = plugins.slice(0, 3);
  const generatedPhase = plugins.slice(3, 7);
  const attrsPhase = plugins.slice(7, 8);
  const callerAndPrism = plugins.slice(8, minLen);
  const trailingRaw = plugins.slice(minLen);
  return [...rawPhase, ...attrsPhase, ...trailingRaw, [rehypeSanitize, SANITIZE_SCHEMA], ...generatedPhase, ...callerAndPrism];
}

const SafeMarkdownPreview = forwardRef<MarkdownPreviewRef, MarkdownPreviewProps>(
  function SafeMarkdownPreview({ rehypePlugins, pluginsFilter, urlTransform, ...rest }, ref) {
    const callerCount = rehypePlugins?.length ?? 0;
    const filterPlugins: NonNullable<MarkdownPreviewProps['pluginsFilter']> = (type, plugins) => {
      const ordered = type === 'rehype' ? insertSanitizePlugin(plugins, callerCount) : plugins;
      return pluginsFilter ? pluginsFilter(type, ordered) : ordered;
    };
    return (
      <MarkdownPreview
        {...rest}
        ref={ref}
        rehypePlugins={rehypePlugins}
        pluginsFilter={filterPlugins}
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
