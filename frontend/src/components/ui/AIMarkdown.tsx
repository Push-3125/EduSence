import React, { useMemo, useState } from 'react';
import Markdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';
import rehypeKatex from 'rehype-katex';
import { Copy, Check } from 'lucide-react';
import { normalizeAIMarkdown } from '../../lib/normalizeAIMarkdown';

export interface AIMarkdownProps {
  content?: string | null;
  isUser?: boolean;
  isStreaming?: boolean;
  className?: string;
}

/**
 * Copy button for code blocks with temporary feedback state.
 */
const CodeCopyButton: React.FC<{ codeText: string }> = ({ codeText }) => {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(codeText);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Fallback if clipboard API is unavailable
      setCopied(false);
    }
  };

  return (
    <button
      type="button"
      onClick={handleCopy}
      aria-label="Sao chép mã nguồn"
      className="inline-flex items-center gap-1 px-2 py-1 text-[11px] font-mono rounded bg-slate-700 hover:bg-slate-600 text-slate-200 transition-colors cursor-pointer select-none"
    >
      {copied ? (
        <>
          <Check className="w-3 h-3 text-emerald-400" />
          <span className="text-emerald-400">Đã sao chép</span>
        </>
      ) : (
        <>
          <Copy className="w-3 h-3 text-slate-300" />
          <span>Sao chép</span>
        </>
      )}
    </button>
  );
};

/**
 * Universal AIMarkdown Renderer Component for EduSense.
 * Supports:
 * - GitHub-Flavored Markdown (tables with alignment, task lists, strikethrough, autolinks)
 * - KaTeX Mathematics (inline $...$ and display $$...$$ with throwOnError: false)
 * - Safe HTML handling (raw HTML disabled by default)
 * - Beautiful responsive tables with zebra stripes and mobile horizontal scroll
 * - Monospace code blocks with language labels and one-click copy button
 * - Normalized input via pure function normalizeAIMarkdown
 */
export const AIMarkdown: React.FC<AIMarkdownProps> = ({
  content,
  isUser = false,
  isStreaming = false,
  className = '',
}) => {
  // Normalize markdown and LaTeX delimiters prior to AST parsing
  const normalizedContent = useMemo(() => {
    return normalizeAIMarkdown(content, { isStreaming });
  }, [content, isStreaming]);

  if (!normalizedContent) {
    return null;
  }

  // User chat bubbles: keep clean white text with transparent accents
  if (isUser) {
    return (
      <div className={`space-y-1.5 text-sm leading-relaxed text-white ${className}`}>
        <Markdown
          remarkPlugins={[remarkGfm, remarkMath]}
          rehypePlugins={[[rehypeKatex, { throwOnError: false, errorColor: '#fca5a5' }]]}
          components={{
            p: ({ children }) => <p className="my-1 leading-relaxed">{children}</p>,
            strong: ({ children }) => <strong className="font-bold text-white">{children}</strong>,
            code: ({ children }) => (
              <code className="px-1.5 py-0.5 rounded font-mono text-xs bg-white/20 text-white border border-white/20">
                {children}
              </code>
            ),
          }}
        >
          {normalizedContent}
        </Markdown>
      </div>
    );
  }

  return (
    <div
      className={`ai-markdown-content text-sm leading-relaxed text-slate-800 dark:text-slate-100 max-w-full space-y-2 overflow-hidden ${className}`}
    >
      <Markdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[[rehypeKatex, { throwOnError: false, errorColor: '#dc2626' }]]}
        components={{
          // Headings
          h1: ({ children }) => (
            <h1 className="text-lg sm:text-xl font-extrabold text-slate-900 dark:text-white mt-4 mb-2">
              {children}
            </h1>
          ),
          h2: ({ children }) => (
            <h2 className="text-base sm:text-lg font-extrabold text-slate-900 dark:text-white mt-3.5 mb-1.5">
              {children}
            </h2>
          ),
          h3: ({ children }) => (
            <h3 className="text-sm sm:text-base font-extrabold text-slate-850 dark:text-slate-100 mt-3 mb-1">
              {children}
            </h3>
          ),
          h4: ({ children }) => (
            <h4 className="text-xs sm:text-sm font-bold text-slate-800 dark:text-slate-200 mt-2 mb-1">
              {children}
            </h4>
          ),

          // Paragraphs
          p: ({ children }) => (
            <p className="my-1.5 leading-relaxed text-[#334155] dark:text-slate-200">{children}</p>
          ),

          // Bold & Italic
          strong: ({ children }) => (
            <strong className="font-bold text-slate-900 dark:text-white">{children}</strong>
          ),
          em: ({ children }) => <em className="italic">{children}</em>,

          // Blockquotes
          blockquote: ({ children }) => (
            <blockquote className="my-2.5 border-l-4 border-[#7C3AED] bg-[#EDE9FE]/30 dark:bg-slate-800/60 p-3 rounded-r-xl text-slate-700 dark:text-slate-300 italic">
              {children}
            </blockquote>
          ),

          // Lists
          ul: ({ children }) => (
            <ul className="list-disc pl-5 my-2 space-y-1 text-slate-700 dark:text-slate-300">
              {children}
            </ul>
          ),
          ol: ({ children }) => (
            <ol className="list-decimal pl-5 my-2 space-y-1 text-slate-700 dark:text-slate-300">
              {children}
            </ol>
          ),
          li: ({ children }) => <li className="pl-1 leading-relaxed">{children}</li>,

          // Links
          a: ({ href, children }) => (
            <a
              href={href}
              target="_blank"
              rel="noopener noreferrer"
              className="text-[#6D28D9] dark:text-violet-400 hover:underline font-medium break-all"
            >
              {children}
            </a>
          ),

          // Pre tag unwrapping (handled inside custom code block)
          pre: ({ children }) => <>{children}</>,

          // Horizontal rule
          hr: () => <hr className="my-3 border-[#E5E7EB] dark:border-slate-800" />,

          // Tables (Wrapped in responsive overflow container)
          table: ({ children }) => (
            <div className="my-3 w-full overflow-x-auto rounded-xl border border-[#E5E7EB] dark:border-slate-700 shadow-2xs">
              <table className="min-w-full divide-y divide-[#E5E7EB] dark:divide-slate-700 text-left text-xs sm:text-sm border-collapse bg-white dark:bg-slate-900">
                {children}
              </table>
            </div>
          ),
          thead: ({ children }) => (
            <thead className="bg-[#F8FAFC] dark:bg-slate-800 text-[#334155] dark:text-slate-200 font-bold border-b border-[#E5E7EB] dark:border-slate-700">
              {children}
            </thead>
          ),
          tbody: ({ children }) => (
            <tbody className="divide-y divide-[#F1F5F9] dark:divide-slate-800">{children}</tbody>
          ),
          tr: ({ children }) => (
            <tr className="odd:bg-white even:bg-[#F8FAFC]/60 dark:odd:bg-slate-900 dark:even:bg-slate-800/40 hover:bg-[#EDE9FE]/20 transition-colors">
              {children}
            </tr>
          ),
          th: ({ children, style, align }) => (
            <th
              style={{ textAlign: (align as any) || style?.textAlign || 'left' }}
              className="px-3.5 py-2.5 font-extrabold text-[#334155] dark:text-slate-200 whitespace-nowrap"
            >
              {children}
            </th>
          ),
          td: ({ children, style, align }) => (
            <td
              style={{ textAlign: (align as any) || style?.textAlign || 'left' }}
              className="px-3.5 py-2.5 text-[#334155] dark:text-slate-300 leading-relaxed"
            >
              {children}
            </td>
          ),

          // Code blocks and inline code
          code: ({ className: codeClassName, children, ...props }) => {
            const match = /language-(\w+)/.exec(codeClassName || '');
            const isCodeBlock = Boolean(match) || (typeof children === 'string' && children.includes('\n'));
            const codeString = String(children).replace(/\n$/, '');

            if (isCodeBlock) {
              const lang = match ? match[1] : '';
              return (
                <div className="my-3 rounded-xl overflow-hidden border border-slate-700 bg-slate-900 text-slate-100 shadow-xs">
                  <div className="flex items-center justify-between px-3.5 py-1.5 bg-slate-800/90 border-b border-slate-700/80 text-[11px] font-mono text-slate-300">
                    <span className="uppercase font-bold tracking-wider">{lang || 'CODE'}</span>
                    <CodeCopyButton codeText={codeString} />
                  </div>
                  <pre className="p-3.5 overflow-x-auto text-xs font-mono leading-relaxed text-slate-100">
                    <code className={codeClassName} {...props}>
                      {children}
                    </code>
                  </pre>
                </div>
              );
            }

            // Inline code
            return (
              <code
                className="px-1.5 py-0.5 rounded font-mono text-xs bg-slate-100 dark:bg-slate-800 text-[#6D28D9] dark:text-violet-300 border border-slate-200 dark:border-slate-700 break-all"
                {...props}
              >
                {children}
              </code>
            );
          },
        }}
      >
        {normalizedContent}
      </Markdown>
    </div>
  );
};

export default AIMarkdown;
