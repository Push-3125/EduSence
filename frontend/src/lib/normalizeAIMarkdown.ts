/**
 * Pure normalization utility for AI-generated Markdown and LaTeX content.
 * Guarantees proper GitHub-Flavored Markdown (GFM) tables, KaTeX delimiters,
 * code fence cleaning, currency symbol protection, and safe incremental streaming.
 */

export interface NormalizeOptions {
  isStreaming?: boolean;
}

/**
 * Ensures Markdown tables have blank lines before and after them.
 * CommonMark and Remark require blank lines around tables to separate them from paragraphs.
 */
export function ensureTableBlankLines(text: string): string {
  const lines = text.split('\n');
  const isDelimiter = (line: string) =>
    /^\s*\|?\s*:?-+:?(?:\s*\|\s*:?-+:?)+\s*\|?\s*$/.test(line);
  const isTableRow = (line: string) => /^\s*\|.*\|\s*$/.test(line);

  const result: string[] = [];
  let inTable = false;

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const nextLine = lines[i + 1];

    // Detect table start: current line is header row and next line is delimiter
    if (!inTable && isTableRow(line) && nextLine && isDelimiter(nextLine)) {
      if (result.length > 0 && result[result.length - 1].trim() !== '') {
        result.push('');
      }
      inTable = true;
      result.push(line);
      continue;
    }

    if (inTable) {
      result.push(line);
      // Check if table ends here: next line is not a table row
      if (!nextLine || !isTableRow(nextLine)) {
        inTable = false;
        if (nextLine && nextLine.trim() !== '') {
          result.push('');
        }
      }
      continue;
    }

    result.push(line);
  }

  return result.join('\n');
}

/**
 * Protects standalone currency symbols (e.g., $100, $50.00, $1,000, $20/month)
 * from being mistaken as LaTeX inline math delimiters by escaping them as \$.
 * Does NOT touch actual math formulas like $1.44 \log n$, $2 \log(n+1)$, $O(n)$, $x^2$.
 */
export function protectCurrencySymbols(text: string): string {
  // If text has no dollar sign, nothing to do
  if (!text.includes('$')) return text;

  // Check if a segment between two $ signs looks like a math expression
  const isMathContent = (content: string): boolean => {
    // Math cannot start or end with space
    if (content.startsWith(' ') || content.endsWith(' ')) return false;
    // If it contains LaTeX commands like \log, \frac, \sqrt, \le, etc.
    if (/\\(?:[a-zA-Z]+|[,\.;])/.test(content)) return true;
    // If it contains math operators like ^, _, =, \pm, \times
    if (/[\^_=+\-*/<>~%]/.test(content)) return true;
    // If it contains complexity notation like O(n), \Omega(n), etc.
    if (/\b(?:O|o|Omega|Theta)\s*\([^)]+\)/i.test(content)) return true;
    // If it contains single-letter variables with numbers or parentheses (e.g., 2n, n+1, x, y)
    if (/\b[a-zA-Z]\b/.test(content) && !/\b(?:USD|VND|k|K|M|B)\b/.test(content)) {
      // Check if it has multi-word Vietnamese or English prose
      const words = content.split(/\s+/);
      const proseWords = words.filter(
        (w) => w.length > 2 && /^[a-zA-Zà-ỹÀ-Ỹ]+$/i.test(w) && !/^(?:log|sin|cos|tan|lim|max|min|det|gcd|deg)$/i.test(w)
      );
      if (proseWords.length === 0) return true;
    }
    return false;
  };

  // Temporarily mask valid math formulas ($...$ and $$...$$)
  const mathTokens: string[] = [];
  const mathPlaceholder = (idx: number) => `@@@MATH_TOKEN_${idx}@@@`;

  // 1. Mask display math $$...$$
  let masked = text.replace(/\$\$([\s\S]*?)\$\$/g, (match) => {
    const idx = mathTokens.length;
    mathTokens.push(match);
    return mathPlaceholder(idx);
  });

  // 2. Mask valid inline math $...$
  masked = masked.replace(/(?<!\\)\$([^\$\n]+?)(?<!\\)\$/g, (match, inner) => {
    if (isMathContent(inner)) {
      const idx = mathTokens.length;
      mathTokens.push(match);
      return mathPlaceholder(idx);
    }
    return match;
  });

  // 3. Now, any remaining dollar signs followed by digits (like $100, $50/tháng, $10,000)
  // are guaranteed to be currency and should be escaped to \$
  masked = masked.replace(
    /(?<!\\)\$([0-9]+(?:[.,][0-9]+)*(?:\s*(?:USD|VND|k|K|M|triệu|nghìn|đ|đồng|\/tháng|\/năm|\/month|\/year))?)/gi,
    (_match, group1) => `\\$${group1}`
  );

  // 4. Restore masked math tokens
  masked = masked.replace(/@@@MATH_TOKEN_(\d+)@@@/g, (_m, idxStr) => {
    const idx = parseInt(idxStr, 10);
    return mathTokens[idx] ?? '';
  });

  return masked;
}

/**
 * Normalizes list items, bullet points, and prevents run-on text in AI outputs.
 * Handles:
 * - Converting non-standard bullet glyphs (•, ▪, , ▫, ⁃, ‣, ·) to standard Markdown list markers (- )
 * - Splitting inline bullet runs (e.g., "Change Advocate • Point 1 • Point 2") into multi-line lists
 * - Splitting inline numbered lists (e.g., "1. Bước một 2. Bước hai") into multi-line lists
 * - Ensuring empty line/blockquote separators between intro titles and list items
 * - Removing slide artifacts / dirty text like copyright footers and isolated page numbers in citations
 */
export function normalizeLineBreaksAndLists(text: string): string {
  if (!text || typeof text !== 'string') return '';

  const lines = text.split('\n');
  const processedLines: string[] = [];

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const isBQ = line.startsWith('>');
    const prefix = isBQ ? '> ' : '';
    const content = isBQ ? line.replace(/^>[ \t]*/, '') : line;

    // 1. Skip copyright footers or isolated slide page numbers in citations
    if (/^(?:©|\(c\)|copyright|\d+\s*$)/i.test(content.trim())) {
      continue;
    }

    // 2. Check if content has inline bullets: e.g. "Title • Point 1 • Point 2"
    const bulletParts = content.split(/[ \t]+[•▪▫⁃‣·][ \t]+/);
    if (bulletParts.length > 1) {
      for (let j = 0; j < bulletParts.length; j++) {
        let part = bulletParts[j].trim();
        part = part.replace(/^[•▪▫⁃‣·][ \t]*/, '').trim();
        if (!part) continue;
        if (
          j === 0 &&
          !content.trim().startsWith('•') &&
          !content.trim().startsWith('▪') &&
          !content.trim().startsWith('')
        ) {
          processedLines.push(`${prefix}${part}`);
          processedLines.push(isBQ ? '>' : '');
        } else {
          processedLines.push(`${prefix}- ${part}`);
        }
      }
      continue;
    }

    // 3. Line starting with a bullet marker (•, ▪, , ▫, ⁃, ‣, ·)
    if (/^[•▪▫⁃‣·][ \t]*/.test(content)) {
      const cleanContent = content.replace(/^[•▪▫⁃‣·][ \t]*/, '').trim();
      if (processedLines.length > 0) {
        const prev = processedLines[processedLines.length - 1];
        const prevContent = isBQ ? prev.replace(/^>[ \t]*/, '') : prev;
        if (
          prevContent.trim() !== '' &&
          !prevContent.startsWith('- ') &&
          !prevContent.startsWith('* ')
        ) {
          processedLines.push(isBQ ? '>' : '');
        }
      }
      processedLines.push(`${prefix}- ${cleanContent}`);
      continue;
    }

    // 4. Inline numbered points concatenated on a single line (e.g. "1. Bước một 2. Bước hai")
    if (/(?:^|\s)1\.\s+.*?\s+2\.\s+/.test(content)) {
      const parts = content.split(/(?=\s+\d+\.\s+)/);
      for (let k = 0; k < parts.length; k++) {
        const p = parts[k].trim();
        if (!p) continue;
        if (k === 0 && !p.startsWith('1.')) {
          processedLines.push(`${prefix}${p}`);
          processedLines.push(isBQ ? '>' : '');
        } else {
          processedLines.push(`${prefix}${p}`);
        }
      }
      continue;
    }

    processedLines.push(line);
  }

  return processedLines.join('\n');
}

/**
 * Main normalization function for AI Markdown content.
 * Pure function with zero DOM side effects.
 */
export function normalizeAIMarkdown(
  rawContent: string | null | undefined,
  options: NormalizeOptions = {}
): string {
  if (!rawContent || typeof rawContent !== 'string') {
    return '';
  }

  // 1. Normalize line endings (\r\n -> \n, \r -> \n)
  let text = rawContent.replace(/\r\n/g, '\n').replace(/\r/g, '\n');

  // 2. Strip outer ```markdown ... ``` or ```md ... ``` code fence if LLM wrapped whole reply
  const trimmed = text.trim();
  const wrapperMatch = trimmed.match(/^```(?:markdown|md)\s*\n([\s\S]*?)\n```$/i);
  if (wrapperMatch) {
    text = wrapperMatch[1];
  }

  // 3. Protect code blocks (multiline and inline) so we don't alter formulas/tables inside code
  const codeBlocks: string[] = [];
  const placeholderPrefix = '@@@EDUSENSE_CODE_BLOCK_';
  const placeholderSuffix = '@@@';

  // Replace fenced code blocks (``` ... ``` or ~~~ ... ~~~)
  text = text.replace(/(```[\s\S]*?```|~~~[\s\S]*?~~~)/g, (match) => {
    const idx = codeBlocks.length;
    codeBlocks.push(match);
    return `${placeholderPrefix}${idx}${placeholderSuffix}`;
  });

  // Replace inline code (`...`)
  text = text.replace(/(`[^`\n]+`)/g, (match) => {
    const idx = codeBlocks.length;
    codeBlocks.push(match);
    return `${placeholderPrefix}${idx}${placeholderSuffix}`;
  });

  // 4. Normalize LaTeX display math \[ ... \] to $$ ... $$
  text = text.replace(/\\\[([\s\S]*?)\\\]/g, (_match, math) => {
    const inner = math.trim();
    return `\n\n$$\n${inner}\n$$\n\n`;
  });

  // 5. Normalize LaTeX inline math \( ... \) to $ ... $
  text = text.replace(/\\\(([\s\S]*?)\\\)/g, (_match, math) => {
    const inner = math.trim();
    return `$${inner}$`;
  });

  // 6. Protect currency signs from breaking inline math
  text = protectCurrencySymbols(text);

  // 7. Ensure GFM tables have blank lines before and after
  text = ensureTableBlankLines(text);

  // 8. Normalize list items, bullet points, and prevent run-on text
  text = normalizeLineBreaksAndLists(text);

  // 9. Handle active streaming: close unclosed $$ or table if mid-stream
  if (options.isStreaming) {
    // Count unescaped $$
    const displayMathCount = (text.match(/(?<!\\)\$\$/g) || []).length;
    if (displayMathCount % 2 !== 0) {
      text = `${text}\n$$\n`;
    }
  }

  // 10. Restore protected code blocks
  text = text.replace(
    new RegExp(`${placeholderPrefix}(\\d+)${placeholderSuffix}`, 'g'),
    (_match, idStr) => {
      const id = parseInt(idStr, 10);
      return codeBlocks[id] ?? '';
    }
  );

  return text;
}
