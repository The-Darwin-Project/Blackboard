// BlackBoard/ui/src/components/ui/safeMarkdownPlugins.ts
// @ai-rules:
// 1. [Constraint]: <= 100L; rehype AST helpers for SafeMarkdownPreview (clobber dedup, unsafe-slug prefixer, highlight meta cap).
// 2. [Pattern]: Runs dedup after rehypeSanitize, unsafe-slug prefix after rehype-slug/headings, and meta cap before rehypePrism.
const CLOBBER_DEDUP_RE = /^(?:user-content-){2,}/;
const JS_PROTO_KEY_RE = /^(?:__proto__|constructor|prototype)$/i;
const HIGHLIGHT_META_RE = /\{([\d,\s-]+)\}/g;
const HEADING_TAGS = new Set(['h1', 'h2', 'h3', 'h4', 'h5', 'h6']);
const MAX_HIGHLIGHT_SPAN = 500;

const BUILTIN_GLOBAL_NAMES = new Set<string>([
  ...Object.getOwnPropertyNames(globalThis), ...Object.getOwnPropertyNames(Object.getPrototypeOf(globalThis) ?? {}),
  ...(typeof Document !== 'undefined' ? Object.getOwnPropertyNames(Document.prototype) : []),
  ...(typeof EventTarget !== 'undefined' ? Object.getOwnPropertyNames(EventTarget.prototype) : []),
  '__proto__', 'constructor', 'prototype',
]);

type HastNode = { type?: string; tagName?: string; data?: { meta?: unknown }; properties?: Record<string, unknown>; children?: HastNode[] };

function walkHast(node: HastNode | undefined, fn: (n: HastNode) => void): void {
  if (!node) return;
  fn(node);
  if (Array.isArray(node.children)) for (const child of node.children) walkHast(child, fn);
}

function isRangeSpanTooLarge(spec: string): boolean {
  let total = 0;
  for (const part of spec.split(',')) {
    const clean = part.trim();
    if (!clean) continue;
    const match = clean.match(/^(\d+)(?:-(\d+))?$/);
    if (!match) return true;
    const [start, end] = [Number(match[1]), match[2] !== undefined ? Number(match[2]) : Number(match[1])];
    if (!Number.isSafeInteger(start) || !Number.isSafeInteger(end)) return true;
    total += Math.abs(end - start) + 1;
    if (total > MAX_HIGHLIGHT_SPAN) return true;
  }
  return false;
}

const capMetaString = (meta: string): string => {
  if (/\{[^}]*\{/.test(meta)) return meta.replace(/[{}]/g, '').trim();
  let cur = meta, prev = '';
  while (cur !== prev) { prev = cur; cur = cur.replace(HIGHLIGHT_META_RE, (full, spec: string) => (isRangeSpanTooLarge(spec) ? ' ' : full)); }
  return cur.trim();
};

export function dedupClobberPrefixPlugin() {
  const dedup = (v: string) => v.replace(CLOBBER_DEDUP_RE, 'user-content-');
  const isAlertTitle = (n: HastNode) => n.tagName === 'p' && Array.isArray(n.properties?.className) && n.properties.className.includes('markdown-alert-title');
  const pruneOrphanSvgs = (node: HastNode) => {
    if (!Array.isArray(node.children)) return;
    node.children = node.children.filter((c) => (c.tagName === 'svg'
      ? isAlertTitle(node) && Boolean(c.children?.some((k) => k.tagName === 'path'))
      : c.tagName !== 'path' || node.tagName === 'svg'));
    for (const c of node.children) pruneOrphanSvgs(c);
  };
  return (tree: HastNode) => {
    pruneOrphanSvgs(tree);
    walkHast(tree, (node) => {
      if (node.tagName === 'svg') Object.assign((node.properties ??= {}), { width: '16', height: '16', viewBox: '0 0 16 16' });
      const props = node.properties;
      if (!props) return;
      if (node.tagName === 'svg' || node.tagName === 'path') {
        delete props.id; delete props.name; delete props.tabIndex;
        if (node.tagName === 'path') { delete props.width; delete props.height; }
      }
      for (const key of ['id', 'name', 'ariaDescribedBy', 'ariaLabelledBy'] as const) {
        const val = props[key];
        if (typeof val === 'string') props[key] = dedup(val);
        else if (Array.isArray(val)) props[key] = val.map((item) => (typeof item === 'string' ? dedup(item) : item));
      }
    });
  };
}

function isUnsafeSlug(id: string): boolean {
  return !id.startsWith('user-content-') && (BUILTIN_GLOBAL_NAMES.has(id) || JS_PROTO_KEY_RE.test(id));
}

export function prefixUnsafeSlugPlugin() {
  return (tree: HastNode) => walkHast(tree, (node) => {
    if (!node.tagName || !HEADING_TAGS.has(node.tagName) || typeof node.properties?.id !== 'string') return;
    const rawId = node.properties.id;
    if (!isUnsafeSlug(rawId)) return;
    const safeId = `user-content-${rawId}`;
    node.properties.id = safeId;
    walkHast(node, (child) => {
      if (child.tagName === 'a' && child.properties?.href === `#${rawId}`) child.properties.href = `#${safeId}`;
    });
  });
}

export function capHighlightMetaPlugin() {
  return (tree: HastNode) => walkHast(tree, (node) => {
    if (node.tagName !== 'code') return;
    if (typeof node.data?.meta === 'string') node.data.meta = capMetaString(node.data.meta);
    if (typeof node.properties?.metastring === 'string') node.properties.metastring = capMetaString(node.properties.metastring);
  });
}
