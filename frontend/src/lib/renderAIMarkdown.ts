import { unified, type Plugin } from 'unified';
import remarkParse from 'remark-parse';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';
import remarkRehype from 'remark-rehype';
import rehypeKatex from 'rehype-katex';
import rehypeStringify from 'rehype-stringify';
import { normalizeAIMarkdown } from './normalizeAIMarkdown';

interface HastNode {
  type: string;
  tagName?: string;
  value?: string;
  properties?: Record<string, unknown>;
  children?: HastNode[];
}

function getClassList(node: HastNode): string[] {
  const cls = node.properties?.className;
  if (Array.isArray(cls)) return cls.map(String);
  if (typeof cls === 'string') return cls.split(/\s+/).filter(Boolean);
  return [];
}

function addClass(node: HastNode, classes: string): void {
  const existing = getClassList(node);
  node.properties = node.properties || {};
  node.properties.className = [...existing, ...classes.split(/\s+/).filter(Boolean)];
}

function extractText(node: HastNode): string {
  if (node.type === 'text') return node.value || '';
  if (!node.children) return '';
  return node.children.map(extractText).join('');
}

function isSafeHref(rawHref: unknown): boolean {
  if (typeof rawHref !== 'string') return false;
  // Strip ASCII control characters and whitespace before protocol check to block obfuscated javascript: URIs
  // eslint-disable-next-line no-control-regex
  const cleaned = rawHref.replace(/[\u0000-\u0020]+/g, '').toLowerCase();
  if (!cleaned) return false;
  if (cleaned.startsWith('#') || (cleaned.startsWith('/') && !cleaned.startsWith('//'))) {
    return true;
  }
  return cleaned.startsWith('http://') || cleaned.startsWith('https://') || cleaned.startsWith('mailto:');
}

function sanitizeLinkNode(node: HastNode): void {
  node.properties = node.properties || {};
  if (!isSafeHref(node.properties.href)) {
    delete node.properties.href;
  }
}

function isKatexNode(node: HastNode): boolean {
  const classes = getClassList(node);
  return classes.includes('katex') || classes.includes('katex-display');
}

function transformChildren(
  children: HastNode[],
  isUser: boolean,
  insidePre = false,
): HastNode[] {
  const result: HastNode[] = [];

  for (const node of children) {
    if (node.type !== 'element' || !node.tagName) {
      result.push(node);
      continue;
    }

    if (isKatexNode(node)) {
      result.push(node);
      continue;
    }

    const tag = node.tagName;

    // Code block: <pre><code>...</code></pre>
    if (tag === 'pre' && !isUser) {
      const codeChild = node.children?.find((c) => c.type === 'element' && c.tagName === 'code');
      if (codeChild) {
        const codeClasses = getClassList(codeChild);
        const langClass = codeClasses.find((c) => c.startsWith('language-'));
        const lang = langClass ? langClass.replace('language-', '') : '';
        const rawCode = extractText(codeChild).replace(/\n$/, '');

        const styledPre: HastNode = {
          type: 'element',
          tagName: 'pre',
          properties: {
            className: [
              'p-3.5 overflow-x-auto text-xs font-mono leading-relaxed text-slate-100 font-semibold',
            ],
          },
          children: [
            {
              type: 'element',
              tagName: 'code',
              properties: { ...codeChild.properties },
              children: [{ type: 'text', value: rawCode }],
            },
          ],
        };

        const headerNode: HastNode = {
          type: 'element',
          tagName: 'div',
          properties: {
            className: [
              'flex items-center justify-between px-3.5 py-1.5 bg-slate-800/90 border-b border-slate-700/80 text-[11px] font-mono text-slate-300',
            ],
          },
          children: [
            {
              type: 'element',
              tagName: 'span',
              properties: { className: ['uppercase font-bold tracking-wider'] },
              children: [{ type: 'text', value: lang || 'CODE' }],
            },
            {
              type: 'element',
              tagName: 'button',
              properties: {
                type: 'button',
                'data-copy-code': 'true',
                'aria-label': 'Sao chép mã nguồn',
                className: [
                  'inline-flex items-center gap-1 px-2 py-1 text-[11px] font-mono rounded bg-slate-700 hover:bg-slate-600 text-slate-200 transition-colors cursor-pointer select-none',
                ],
              },
              children: [{ type: 'text', value: 'Sao chép' }],
            },
          ],
        };

        result.push({
          type: 'element',
          tagName: 'div',
          properties: {
            className: [
              'my-3 rounded-xl overflow-hidden border border-slate-700 bg-slate-900 text-slate-100 shadow-xs',
            ],
          },
          children: [headerNode, styledPre],
        });
        continue;
      }
    }

    if (node.children) {
      node.children = transformChildren(node.children, isUser, tag === 'pre');
    }

    if (tag === 'a') {
      sanitizeLinkNode(node);
    }

    if (isUser) {
      if (tag === 'p') addClass(node, 'my-1 leading-relaxed');
      else if (tag === 'strong') addClass(node, 'font-bold text-white');
      else if (tag === 'code' && !insidePre) {
        addClass(
          node,
          'px-1.5 py-0.5 rounded font-mono text-xs bg-white/20 text-white border border-white/20',
        );
      }
      result.push(node);
      continue;
    }

    if (tag === 'h1') {
      addClass(node, 'text-xl sm:text-2xl font-black text-slate-950 dark:text-white mt-4 mb-2 tracking-tight');
    } else if (tag === 'h2') {
      addClass(node, 'text-lg sm:text-xl font-black text-slate-950 dark:text-white mt-3.5 mb-1.5');
    } else if (tag === 'h3') {
      addClass(node, 'text-base sm:text-lg font-bold text-slate-950 dark:text-white mt-3 mb-1');
    } else if (tag === 'h4') {
      addClass(node, 'text-sm sm:text-base font-bold text-slate-900 dark:text-slate-100 mt-2.5 mb-1');
    } else if (tag === 'p') {
      addClass(node, 'my-1.5 leading-relaxed text-slate-900 dark:text-slate-100 font-medium');
    } else if (tag === 'strong') {
      addClass(node, 'font-bold text-slate-950 dark:text-white');
    } else if (tag === 'em') {
      addClass(node, 'italic text-slate-900 dark:text-slate-100');
    } else if (tag === 'blockquote') {
      addClass(
        node,
        'my-2.5 border-l-4 border-[#7C3AED] bg-[#EDE9FE]/50 dark:bg-primary-container/50 p-3.5 rounded-r-xl text-slate-900 dark:text-slate-100 font-medium italic space-y-1.5 [&_blockquote]:border-l-0 [&_blockquote]:bg-transparent [&_blockquote]:p-0 [&_blockquote]:my-0',
      );
    } else if (tag === 'ul') {
      addClass(node, 'list-disc pl-5 my-2 space-y-1.5 text-slate-900 dark:text-slate-100 font-medium');
    } else if (tag === 'ol') {
      addClass(node, 'list-decimal pl-5 my-2 space-y-1.5 text-slate-900 dark:text-slate-100 font-medium');
    } else if (tag === 'li') {
      addClass(node, 'pl-1 leading-relaxed text-slate-900 dark:text-slate-100 font-medium');
    } else if (tag === 'a') {
      node.properties = node.properties || {};
      node.properties.target = '_blank';
      node.properties.rel = 'noopener noreferrer';
      addClass(node, 'text-[#6D28D9] dark:text-primary-text hover:underline font-bold break-all');
    } else if (tag === 'hr') {
      addClass(node, 'my-3 border-slate-200 dark:border-border');
    } else if (tag === 'table') {
      addClass(
        node,
        'min-w-full divide-y divide-slate-300 dark:divide-border text-left text-xs sm:text-sm border-collapse bg-white dark:bg-surface',
      );
      result.push({
        type: 'element',
        tagName: 'div',
        properties: {
          className: [
            'my-3.5 w-full overflow-x-auto rounded-xl border border-slate-300 dark:border-border shadow-2xs bg-white dark:bg-surface',
          ],
        },
        children: [node],
      });
      continue;
    } else if (tag === 'thead') {
      addClass(
        node,
        'bg-slate-100 dark:bg-surface-container text-slate-950 dark:text-text-primary font-bold border-b border-slate-300 dark:border-border',
      );
    } else if (tag === 'tbody') {
      addClass(node, 'divide-y divide-slate-200 dark:divide-border bg-white dark:bg-surface');
    } else if (tag === 'tr') {
      addClass(
        node,
        'odd:bg-white dark:odd:bg-surface even:bg-slate-50/70 dark:even:bg-surface-container-low hover:bg-[#EDE9FE]/20 dark:hover:bg-primary-container/30 transition-colors',
      );
    } else if (tag === 'th') {
      addClass(node, 'px-3.5 py-2.5 font-bold text-slate-950 dark:text-white whitespace-nowrap');
    } else if (tag === 'td') {
      addClass(node, 'px-3.5 py-2.5 text-slate-900 dark:text-slate-100 font-medium leading-relaxed');
    } else if (tag === 'code' && !insidePre) {
      addClass(
        node,
        'px-1.5 py-0.5 rounded font-mono text-xs font-bold bg-slate-100 text-[#5B34E6] border border-slate-300 break-all',
      );
    }

    result.push(node);
  }

  return result;
}

function rehypeEduSenseStyles(options: { isUser: boolean }) {
  return (tree: HastNode) => {
    if (tree.children) {
      tree.children = transformChildren(tree.children, options.isUser);
    }
  };
}

export function renderAIMarkdownHtml(
  content?: string | null,
  options: { isUser?: boolean; isStreaming?: boolean } = {},
): string {
  const isUser = Boolean(options.isUser);
  const normalized = normalizeAIMarkdown(content, { isStreaming: options.isStreaming });
  if (!normalized) {
    return '';
  }

  const katexPlugin = rehypeKatex as unknown as Plugin<[{ throwOnError?: boolean; errorColor?: string }]>;

  const file = unified()
    .use(remarkParse)
    .use(remarkGfm)
    .use(remarkMath)
    .use(remarkRehype, { allowDangerousHtml: false })
    .use(katexPlugin, {
      throwOnError: false,
      errorColor: isUser ? '#fca5a5' : '#dc2626',
    })
    .use(rehypeEduSenseStyles, { isUser })
    .use(rehypeStringify)
    .processSync(normalized);

  return String(file);
}
