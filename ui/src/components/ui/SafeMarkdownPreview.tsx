// BlackBoard/ui/src/components/ui/SafeMarkdownPreview.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; sanitizes MarkdownPreview via rehype-sanitize AFTER rehypeRaw/rehypeAttrs and BEFORE slug/headings/rehypeRewrite/rehypePrism.
// 2. [Pattern]: Schema and URL guard live in ./safeMarkdownSchema; clobber dedup, unsafe-slug prefixer, and Prism highlight-range cap live in ./safeMarkdownPlugins.
import { forwardRef } from 'react';
import MarkdownPreview, { type MarkdownPreviewProps, type MarkdownPreviewRef } from '@uiw/react-markdown-preview';
import rehypeSanitize from 'rehype-sanitize';
import { SANITIZE_SCHEMA, sanitizeUrl } from './safeMarkdownSchema';
import { capHighlightMetaPlugin, dedupClobberPrefixPlugin, prefixUnsafeSlugPlugin } from './safeMarkdownPlugins';

type PluginList = Parameters<NonNullable<MarkdownPreviewProps['pluginsFilter']>>[1];

function insertSanitizePlugin(plugins: PluginList, callerCount: number): PluginList {
  // @uiw/react-markdown-preview builds:
  // [reservedMeta(0), rehypeRaw(1), retrieveMeta(2), slug(3), headings(4), rehypeIgnore(5), rehypeRewrite(6), rehypeAttrs(7), ...caller, rehypePrism, ...optionalRaw]
  const minLen = 8 + callerCount + 1;
  if (plugins.length < minLen) {
    const insertAt = Math.max(0, plugins.length - 1);
    return [
      ...plugins.slice(0, insertAt),
      [rehypeSanitize, SANITIZE_SCHEMA],
      dedupClobberPrefixPlugin,
      prefixUnsafeSlugPlugin,
      capHighlightMetaPlugin,
      ...plugins.slice(insertAt),
    ];
  }
  const rawPhase = plugins.slice(0, 3);
  const generatedPhase = plugins.slice(3, 7);
  const attrsPhase = plugins.slice(7, 8);
  const callerAndPrism = plugins.slice(8, minLen);
  const trailingRaw = plugins.slice(minLen);
  return [
    ...rawPhase,
    ...attrsPhase,
    ...trailingRaw,
    [rehypeSanitize, SANITIZE_SCHEMA],
    dedupClobberPrefixPlugin,
    ...generatedPhase,
    prefixUnsafeSlugPlugin,
    capHighlightMetaPlugin,
    ...callerAndPrism,
  ];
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
