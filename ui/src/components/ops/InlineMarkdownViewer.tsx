// BlackBoard/ui/src/components/ops/InlineMarkdownViewer.tsx
// @ai-rules:
// 1. [Pattern]: Lightweight inline markdown renderer for grid content tiles. No drag/resize/maximize.
// 2. [Pattern]: Shares the MarkdownPreview + MermaidBlock rendering core with MarkdownViewer.tsx.
// 3. [Constraint]: Renders inline (no position:fixed). Used inside GridTile content-viewer mode.
// 4. [Security]: @uiw/react-markdown-preview@5.1.5 injects rehypeRaw/rehypeAttrs, inverts skipHtml, and sets
//    defaultUrlTransform = url => url. Always keep all three: skipHtml={true}, pluginsFilter stripping all
//    rehype plugins (minification-safe), and strict urlTransform (https/http/mailto/root-relative/fragment only).
import MarkdownPreview, { type MarkdownPreviewProps } from '@uiw/react-markdown-preview';
import { getCodeString } from 'rehype-rewrite';
import MermaidBlock from '../MermaidBlock';

interface InlineMarkdownViewerProps {
  content: string;
}

const ALLOWED_PROTOCOLS = new Set(['https:', 'http:', 'mailto:']);
const STRIP_REHYPE_PLUGINS: NonNullable<MarkdownPreviewProps['pluginsFilter']> = (type, plugins) =>
  type === 'rehype' ? [] : plugins;

function safeUrlTransform(url: string): string {
  if (typeof url !== 'string') return '';
  const cleaned = url.replace(/[\u0000-\u001f\u007f]+/g, '').trim();
  if (!cleaned) return '';
  if (cleaned.startsWith('#')) return cleaned;
  if (cleaned.startsWith('//') || cleaned.startsWith('/\\')) return '';
  if (cleaned.startsWith('/')) return cleaned;
  try {
    const parsed = new URL(cleaned);
    return ALLOWED_PROTOCOLS.has(parsed.protocol) ? cleaned : '';
  } catch {
    return '';
  }
}

export default function InlineMarkdownViewer({ content }: InlineMarkdownViewerProps) {
  return (
    <div className="h-full overflow-auto">
      <MarkdownPreview
        source={content ?? ''}
        skipHtml={true}
        pluginsFilter={STRIP_REHYPE_PLUGINS}
        urlTransform={safeUrlTransform}
        style={{ padding: 12, background: 'transparent', fontSize: 15, lineHeight: 1.6 }}
        wrapperElement={{ 'data-color-mode': 'dark' }}
        components={{
          code: ({ children, className, ...props }) => {
            const code = props.node?.children
              ? getCodeString(props.node.children)
              : (Array.isArray(children) ? String(children[0] ?? '') : String(children ?? ''));
            if (typeof code === 'string' && typeof className === 'string' && /^language-mermaid/.test(className.toLowerCase())) {
              return <MermaidBlock code={code} />;
            }
            return <code className={String(className ?? '')}>{children}</code>;
          },
        }}
      />
    </div>
  );
}
