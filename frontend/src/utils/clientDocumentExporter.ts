import type {
  AttemptDetailDTO,
  CourseData,
  ExportFileFormat,
  PracticeQuestionBankDTO,
  PracticeQuestionDTO,
  QuestionBankExportMode,
  RubricCriterionGrade,
} from '../types';

const DOCX_MIME =
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document';
const PDF_MIME = 'application/pdf';

const W_NS = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main';
const M_NS = 'http://schemas.openxmlformats.org/officeDocument/2006/math';
const R_NS = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships';

// Printable A4 width in twips (dxa): 11906 - 2 * 1008 = 9890 dxa
const PAGE_CONTENT_DXA = 9890;

interface NormalizedRubricRow {
  criterionName: string;
  awardedPoints: number;
  maxPoints: number;
  comment: string;
}

interface NormalizedExportQuestion {
  index: number;
  questionType: string;
  content: string;
  options: string[];
  correctAnswer: string | null;
  explanation: string | null;
  difficulty: string;
  taxonomyLevel: string | null;
  cloCodes: string[];
  documentName: string | null;
  pageNumber: string | number | null;
  studentAnswer: string | null;
  awardedScore: number | null;
  maxScore: number | null;
  aiFeedback: string | null;
  aiRationale: string | null;
  referenceAnswer: string | null;
  rubricRows: NormalizedRubricRow[];
}

interface NormalizedExportDoc {
  exportKind: 'bank' | 'attempt';
  mode: QuestionBankExportMode;
  categoryBadge: string;
  title: string;
  courseLabel: string | null;
  studentName: string | null;
  submittedAtLabel: string | null;
  totalScore10: number | null;
  percentageLabel: string | null;
  maxScoreQuestionsCount: string | null;
  allCloCodes: string[];
  suggestedMinutes: number;
  questions: NormalizedExportQuestion[];
}

// ---------------------------------------------------------------------------
// 1. Pure-TypeScript PKZIP Builder (ECMA-376 Open Packaging Conventions)
// ---------------------------------------------------------------------------

const CRC32_TABLE = (() => {
  const tbl = new Uint32Array(256);
  for (let i = 0; i < 256; i++) {
    let c = i;
    for (let k = 0; k < 8; k++) {
      c = (c & 1) !== 0 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    }
    tbl[i] = c >>> 0;
  }
  return tbl;
})();

function crc32(bytes: Uint8Array): number {
  let crc = 0xffffffff;
  for (let i = 0; i < bytes.length; i++) {
    crc = CRC32_TABLE[(crc ^ bytes[i]) & 0xff] ^ (crc >>> 8);
  }
  return (crc ^ 0xffffffff) >>> 0;
}

function buildZipArchive(entries: ReadonlyArray<{ name: string; data: Uint8Array }>): Uint8Array {
  const encoder = new TextEncoder();
  const localParts: Uint8Array[] = [];
  const centralParts: Uint8Array[] = [];
  let offset = 0;

  for (const entry of entries) {
    const nameBytes = encoder.encode(entry.name);
    const data = entry.data;
    const sum = crc32(data);

    // Local file header (30 bytes + name)
    const lfh = new Uint8Array(30 + nameBytes.length);
    const lv = new DataView(lfh.buffer);
    lv.setUint32(0, 0x04034b50, true); // Local file header signature
    lv.setUint16(4, 20, true); // Version needed to extract (2.0)
    lv.setUint16(6, 0x0800, true); // General purpose bit flag (UTF-8 filename)
    lv.setUint16(8, 0, true); // Compression method: 0 = STORE
    lv.setUint16(10, 0, true); // Mod time
    lv.setUint16(12, 0x5979, true); // Mod date
    lv.setUint32(14, sum, true);
    lv.setUint32(18, data.length, true);
    lv.setUint32(22, data.length, true);
    lv.setUint16(26, nameBytes.length, true);
    lv.setUint16(28, 0, true);
    lfh.set(nameBytes, 30);

    localParts.push(lfh, data);

    // Central directory file header (46 bytes + name)
    const cdh = new Uint8Array(46 + nameBytes.length);
    const cv = new DataView(cdh.buffer);
    cv.setUint32(0, 0x02014b50, true);
    cv.setUint16(4, 20, true);
    cv.setUint16(6, 20, true);
    cv.setUint16(8, 0x0800, true);
    cv.setUint16(10, 0, true);
    cv.setUint16(12, 0, true);
    cv.setUint16(14, 0x5979, true);
    cv.setUint32(16, sum, true);
    cv.setUint32(20, data.length, true);
    cv.setUint32(24, data.length, true);
    cv.setUint16(28, nameBytes.length, true);
    cv.setUint16(30, 0, true);
    cv.setUint16(32, 0, true);
    cv.setUint16(34, 0, true);
    cv.setUint16(36, 0, true);
    cv.setUint32(38, 0, true);
    cv.setUint32(42, offset, true);
    cdh.set(nameBytes, 46);
    centralParts.push(cdh);

    offset += lfh.length + data.length;
  }

  const centralSize = centralParts.reduce((acc, arr) => acc + arr.length, 0);
  const eocd = new Uint8Array(22);
  const ev = new DataView(eocd.buffer);
  ev.setUint32(0, 0x06054b50, true); // End of central directory signature
  ev.setUint16(4, 0, true);
  ev.setUint16(6, 0, true);
  ev.setUint16(8, entries.length, true);
  ev.setUint16(10, entries.length, true);
  ev.setUint32(12, centralSize, true);
  ev.setUint32(16, offset, true);
  ev.setUint16(20, 0, true);

  const totalLen = offset + centralSize + eocd.length;
  const result = new Uint8Array(totalLen);
  let pos = 0;
  for (const part of localParts) {
    result.set(part, pos);
    pos += part.length;
  }
  for (const part of centralParts) {
    result.set(part, pos);
    pos += part.length;
  }
  result.set(eocd, pos);
  return result;
}

// ---------------------------------------------------------------------------
// 2. XML, Markdown, GFM Table & LaTeX -> Word OMML (<m:oMath>) Helpers
// ---------------------------------------------------------------------------

function xmlEscape(raw: string): string {
  return raw
    .replace(/[\x00-\x08\x0B\x0C\x0E-\x1F]/g, '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function sanitizeFileSlug(title: string, fallback = 'Bai_on_tap_EduSense'): string {
  const clean = title
    .replace(/[<>:"/\\|?*\x00-\x1f]+/g, ' ')
    .replace(/\s+/g, '_')
    .replace(/^[_.\s]+|[_.\s]+$/g, '');
  return clean ? clean.slice(0, 80) : fallback;
}

const LATEX_SYMBOLS: ReadonlyArray< readonly [RegExp, string] > = [
  [/\\Theta\b/g, 'Θ'],
  [/\\Omega\b/g, 'Ω'],
  [/\\Delta\b/g, 'Δ'],
  [/\\Sigma\b/g, 'Σ'],
  [/\\alpha\b/g, 'α'],
  [/\\beta\b/g, 'β'],
  [/\\gamma\b/g, 'γ'],
  [/\\lambda\b/g, 'λ'],
  [/\\pi\b/g, 'π'],
  [/\\le\b|\\leq\b/g, '≤'],
  [/\\ge\b|\\geq\b/g, '≥'],
  [/\\ne\b|\\neq\b/g, '≠'],
  [/\\approx\b/g, '≈'],
  [/\\pm\b/g, '±'],
  [/\\times\b/g, '×'],
  [/\\cdot\b/g, '·'],
  [/\\infty\b/g, '∞'],
  [/\\Rightarrow\b|\\implies\b/g, '⇒'],
  [/\\rightarrow\b|\\to\b/g, '→'],
  [/\\in\b/g, '∈'],
  [/\\log\b/g, 'log'],
  [/\\ln\b/g, 'ln'],
];

function latexToReadableUnicode(latex: string): string {
  let s = latex.trim();
  s = s.replace(/\\text\{([^{}]*)\}/g, '$1').replace(/\\mathrm\{([^{}]*)\}/g, '$1');
  s = s.replace(/\\frac\{([^{}]+)\}\{([^{}]+)\}/g, '($1)/($2)');
  s = s.replace(/\\sqrt\{([^{}]+)\}/g, '√($1)');
  s = s.replace(/\\sum_\{([^{}]+)\}\^\{([^{}]+)\}/g, '∑($1→$2)');
  for (const [re, sym] of LATEX_SYMBOLS) {
    s = s.replace(re, sym);
  }
  s = s
    .replace(/\^2\b|\^\{2\}/g, '²')
    .replace(/\^3\b|\^\{3\}/g, '³')
    .replace(/_2\b|_\{2\}/g, '₂')
    .replace(/_\{([^{}]+)\}/g, '_$1')
    .replace(/\^\{([^{}]+)\}/g, '^$1')
    .replace(/[{}]/g, '');
  return s.trim();
}

function mRun(text: string): string {
  if (!text) return '';
  return `<m:r><w:rPr><w:rFonts w:ascii="Cambria Math" w:hAnsi="Cambria Math"/></w:rPr><m:t xml:space="preserve">${xmlEscape(text)}</m:t></m:r>`;
}

/** Converts LaTeX expression into genuine Microsoft Word OMML (<m:oMath> / <m:oMathPara>). */
function latexToOmmlXml(rawLatex: string, display = false): string {
  let s = rawLatex.trim();
  s = s.replace(/\\text\{([^{}]*)\}/g, '$1').replace(/\\mathrm\{([^{}]*)\}/g, '$1');
  for (const [re, sym] of LATEX_SYMBOLS) {
    s = s.replace(re, sym);
  }

  function buildNodes(expr: string): string {
    let out = '';
    let i = 0;
    while (i < expr.length) {
      const rest = expr.slice(i);

      // \sum_{sub}^{sup}
      const sumMatch = rest.match(/^\\sum_\{([^{}]*)\}\^\{([^{}]*)\}\s*([^\s=+−-]+)?/);
      if (sumMatch) {
        const sub = buildNodes(sumMatch[1]);
        const sup = buildNodes(sumMatch[2]);
        const body = buildNodes(sumMatch[3] || 'i');
        out += `<m:nary><m:naryPr><m:chr m:val="∑"/><m:limLoc m:val="subSup"/></m:naryPr><m:sub>${sub}</m:sub><m:sup>${sup}</m:sup><m:e>${body}</m:e></m:nary>`;
        i += sumMatch[0].length;
        continue;
      }

      // \frac{num}{den}
      const fracMatch = rest.match(/^\\frac\{([^{}]*)\}\{([^{}]*)\}/);
      if (fracMatch) {
        out += `<m:f><m:num>${buildNodes(fracMatch[1])}</m:num><m:den>${buildNodes(fracMatch[2])}</m:den></m:f>`;
        i += fracMatch[0].length;
        continue;
      }

      // \sqrt{inner}
      const sqrtMatch = rest.match(/^\\sqrt\{([^{}]*)\}/);
      if (sqrtMatch) {
        out += `<m:rad><m:radPr><m:degHide m:val="1"/></m:radPr><m:deg/><m:e>${buildNodes(sqrtMatch[1])}</m:e></m:rad>`;
        i += sqrtMatch[0].length;
        continue;
      }

      // Base_{sub}^{sup} or Base^{sup} or Base_{sub}
      const supSubMatch = rest.match(/^([A-Za-z0-9ΘΩαβλ()]+)(?:_(\{[^{}]+\}|[A-Za-z0-9]))?(?:\^(\{[^{}]+\}|[A-Za-z0-9]))?/);
      if (supSubMatch && (supSubMatch[2] || supSubMatch[3])) {
        const base = mRun(supSubMatch[1]);
        const cleanSub = supSubMatch[2]?.replace(/^\{|\}$/g, '');
        const cleanSup = supSubMatch[3]?.replace(/^\{|\}$/g, '');
        if (cleanSub && cleanSup) {
          out += `<m:sSubSup><m:e>${base}</m:e><m:sub>${buildNodes(cleanSub)}</m:sub><m:sup>${buildNodes(cleanSup)}</m:sup></m:sSubSup>`;
        } else if (cleanSup) {
          out += `<m:sSup><m:e>${base}</m:e><m:sup>${buildNodes(cleanSup)}</m:sup></m:sSup>`;
        } else if (cleanSub) {
          out += `<m:sSub><m:e>${base}</m:e><m:sub>${buildNodes(cleanSub)}</m:sub></m:sSub>`;
        }
        i += supSubMatch[0].length;
        continue;
      }

      // Plain chunk up to next backslash or script operator
      const plainMatch = rest.match(/^[^\\_^{}]+/);
      if (plainMatch) {
        out += mRun(plainMatch[0]);
        i += plainMatch[0].length;
        continue;
      }

      // Fallback single character (skip braces)
      const ch = expr[i];
      if (ch !== '{' && ch !== '}' && ch !== '\\') {
        out += mRun(ch);
      }
      i += 1;
    }
    return out || mRun(latexToReadableUnicode(rawLatex));
  }

  const inner = buildNodes(s);
  return display ? `<m:oMathPara><m:oMath>${inner}</m:oMath></m:oMathPara>` : `<m:oMath>${inner}</m:oMath>`;
}

interface wRunOpts {
  bold?: boolean;
  italic?: boolean;
  color?: string;
  sizePt?: number;
  fillHex?: string;
  mono?: boolean;
}

/** Builds ECMA-376 schema-ordered <w:r> XML element. */
function wRun(text: string, opts: wRunOpts = {}): string {
  if (!text) return '';
  const font = opts.mono ? 'Consolas' : 'Segoe UI';
  const rPrParts: string[] = [
    `<w:rFonts w:ascii="${font}" w:hAnsi="${font}" w:cs="${font}" w:eastAsia="${font}"/>`,
  ];
  if (opts.bold) rPrParts.push('<w:b/><w:bCs/>');
  if (opts.italic) rPrParts.push('<w:i/><w:iCs/>');
  if (opts.color) rPrParts.push(`<w:color w:val="${opts.color}"/>`);
  if (opts.sizePt) {
    const halfPts = Math.round(opts.sizePt * 2);
    rPrParts.push(`<w:sz w:val="${halfPts}"/><w:szCs w:val="${halfPts}"/>`);
  }
  if (opts.fillHex) {
    rPrParts.push(`<w:shd w:val="clear" w:color="auto" w:fill="${opts.fillHex}"/>`);
  }
  return `<w:r><w:rPr>${rPrParts.join('')}</w:rPr><w:t xml:space="preserve">${xmlEscape(text)}</w:t></w:r>`;
}

/** Parses inline text (**bold**, `code`, and $math$) into Word XML runs + <m:oMath>. */
function renderInlineXml(line: string, baseOpts: wRunOpts = {}): string {
  if (!line) return '';
  const tokenRe = /(\$\$[^$]+\$\$|\$[^$\n]+\$|`[^`\n]+`|\*\*[^*]+\*\*)/g;
  let out = '';
  let last = 0;
  let m: RegExpExecArray | null;
  while ((m = tokenRe.exec(line)) !== null) {
    if (m.index > last) {
      out += wRun(line.slice(last, m.index), baseOpts);
    }
    const tok = m[0];
    if (tok.startsWith('$$') && tok.endsWith('$$')) {
      out += latexToOmmlXml(tok.slice(2, -2), false);
    } else if (tok.startsWith('$') && tok.endsWith('$')) {
      const inner = tok.slice(1, -1);
      if (/^[0-9]+([.,][0-9]+)*$/.test(inner.trim())) {
        out += wRun(tok, baseOpts);
      } else {
        out += latexToOmmlXml(inner, false);
      }
    } else if (tok.startsWith('`') && tok.endsWith('`')) {
      out += wRun(` ${tok.slice(1, -1)} `, {
        ...baseOpts,
        mono: true,
        bold: true,
        color: '2A1188',
        fillHex: 'F0EEF7',
      });
    } else if (tok.startsWith('**') && tok.endsWith('**')) {
      out += wRun(tok.slice(2, -2), { ...baseOpts, bold: true });
    }
    last = m.index + tok.length;
  }
  if (last < line.length) {
    out += wRun(line.slice(last), baseOpts);
  }
  return out;
}

type DocBlock =
  | { kind: 'p'; text: string }
  | { kind: 'math'; latex: string }
  | { kind: 'table'; headers: string[]; rows: string[][] };

function parseContentBlocks(raw: string): DocBlock[] {
  if (!raw) return [];
  const normalized = raw
    .replace(/\r\n/g, '\n')
    .replace(/\\\[([\s\S]*?)\\\]/g, (_, m: string) => `\n$$\n${m.trim()}\n$$\n`)
    .replace(/\\\(([\s\S]*?)\\\)/g, (_, m: string) => `$${m.trim()}$`);

  const lines = normalized.split('\n');
  const blocks: DocBlock[] = [];
  const delimRe = /^\s*\|?\s*:?-+:?(?:\s*\|\s*:?-+:?)+\s*\|?\s*$/;
  const rowRe = /^\s*\|.*\|\s*$/;
  const splitCells = (l: string) =>
    l
      .trim()
      .replace(/^\||\|$/g, '')
      .split('|')
      .map((c) => c.trim());

  let i = 0;
  while (i < lines.length) {
    const line = lines[i].trim();
    if (!line) {
      i++;
      continue;
    }

    if (line.startsWith('$$')) {
      if (line.endsWith('$$') && line.length > 4) {
        blocks.push({ kind: 'math', latex: line.slice(2, -2).trim() });
        i++;
        continue;
      }
      const acc: string[] = [];
      const first = line.slice(2).trim();
      if (first) acc.push(first);
      i++;
      while (i < lines.length) {
        const cur = lines[i].trim();
        if (cur.endsWith('$$')) {
          const b = cur.slice(0, -2).trim();
          if (b) acc.push(b);
          i++;
          break;
        }
        acc.push(lines[i]);
        i++;
      }
      if (acc.length > 0) blocks.push({ kind: 'math', latex: acc.join(' ').trim() });
      continue;
    }

    if (rowRe.test(lines[i]) && i + 1 < lines.length && delimRe.test(lines[i + 1])) {
      const headers = splitCells(lines[i]);
      const cols = Math.max(1, headers.length);
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && rowRe.test(lines[i])) {
        const cells = splitCells(lines[i]);
        while (cells.length < cols) cells.push('');
        rows.push(cells.slice(0, cols));
        i++;
      }
      blocks.push({ kind: 'table', headers, rows });
      continue;
    }

    blocks.push({ kind: 'p', text: line });
    i++;
  }
  return blocks;
}

function renderDataTableXml(headers: string[], rows: string[][], customColWidthsDxa?: number[]): string {
  const colCount = Math.max(1, headers.length);
  const colWidths =
    customColWidthsDxa && customColWidthsDxa.length === colCount
      ? customColWidthsDxa
      : Array.from({ length: colCount }, (_, idx) =>
          idx === colCount - 1
            ? PAGE_CONTENT_DXA - Math.floor(PAGE_CONTENT_DXA / colCount) * (colCount - 1)
            : Math.floor(PAGE_CONTENT_DXA / colCount),
        );

  const gridXml = colWidths.map((w) => `<w:gridCol w:w="${w}"/>`).join('');
  const headerCellsXml = headers
    .map(
      (h, ci) => `<w:tc>
        <w:tcPr>
          <w:tcW w:w="${colWidths[ci]}" w:type="dxa"/>
          <w:shd w:val="clear" w:color="auto" w:fill="EDE8FD"/>
          <w:tcMar><w:top w:w="90" w:type="dxa"/><w:bottom w:w="90" w:type="dxa"/><w:left w:w="130" w:type="dxa"/><w:right w:w="130" w:type="dxa"/></w:tcMar>
        </w:tcPr>
        <w:p><w:pPr><w:spacing w:before="0" w:after="0"/></w:pPr>${renderInlineXml(h, { bold: true, sizePt: 9.5, color: '2A1188' })}</w:p>
      </w:tc>`,
    )
    .join('');

  const bodyRowsXml = rows
    .map((r, ri) => {
      const fill = ri % 2 === 1 ? '<w:shd w:val="clear" w:color="auto" w:fill="F9F8FD"/>' : '';
      const cells = r
        .map(
          (cellText, ci) => `<w:tc>
            <w:tcPr>
              <w:tcW w:w="${colWidths[ci]}" w:type="dxa"/>
              ${fill}
              <w:tcMar><w:top w:w="85" w:type="dxa"/><w:bottom w:w="85" w:type="dxa"/><w:left w:w="130" w:type="dxa"/><w:right w:w="130" w:type="dxa"/></w:tcMar>
            </w:tcPr>
            <w:p><w:pPr><w:spacing w:before="0" w:after="0"/></w:pPr>${renderInlineXml(cellText, { bold: ci === 0, sizePt: 9.5, color: '0F0E17' })}</w:p>
          </w:tc>`,
        )
        .join('');
      return `<w:tr>${cells}</w:tr>`;
    })
    .join('');

  return `<w:tbl>
    <w:tblPr>
      <w:tblW w:w="${PAGE_CONTENT_DXA}" w:type="dxa"/>
      <w:tblBorders>
        <w:top w:val="single" w:sz="6" w:space="0" w:color="D6CDFF"/>
        <w:left w:val="single" w:sz="6" w:space="0" w:color="D6CDFF"/>
        <w:bottom w:val="single" w:sz="6" w:space="0" w:color="D6CDFF"/>
        <w:right w:val="single" w:sz="6" w:space="0" w:color="D6CDFF"/>
        <w:insideH w:val="single" w:sz="4" w:space="0" w:color="E5E2F0"/>
        <w:insideV w:val="single" w:sz="4" w:space="0" w:color="E5E2F0"/>
      </w:tblBorders>
      <w:tblLayout w:type="fixed"/>
    </w:tblPr>
    <w:tblGrid>${gridXml}</w:tblGrid>
    <w:tr><w:trPr><w:tblHeader/></w:trPr>${headerCellsXml}</w:tr>
    ${bodyRowsXml}
  </w:tbl>`;
}

/** Renders a left-accented callout box matching the Plan review preview (`border-l-4`). */
function renderCalloutBoxXml(
  paragraphsXml: string[],
  accentHex: string,
  fillHex: string,
  borderHex = 'E5E2F0',
): string {
  if (paragraphsXml.length === 0) return '';
  return `<w:tbl>
    <w:tblPr>
      <w:tblW w:w="${PAGE_CONTENT_DXA}" w:type="dxa"/>
      <w:tblLayout w:type="fixed"/>
    </w:tblPr>
    <w:tblGrid><w:gridCol w:w="${PAGE_CONTENT_DXA}"/></w:tblGrid>
    <w:tr>
      <w:tc>
        <w:tcPr>
          <w:tcW w:w="${PAGE_CONTENT_DXA}" w:type="dxa"/>
          <w:tcBorders>
            <w:top w:val="single" w:sz="4" w:space="0" w:color="${borderHex}"/>
            <w:left w:val="single" w:sz="24" w:space="0" w:color="${accentHex}"/>
            <w:bottom w:val="single" w:sz="4" w:space="0" w:color="${borderHex}"/>
            <w:right w:val="single" w:sz="4" w:space="0" w:color="${borderHex}"/>
          </w:tcBorders>
          <w:shd w:val="clear" w:color="auto" w:fill="${fillHex}"/>
          <w:tcMar><w:top w:w="100" w:type="dxa"/><w:bottom w:w="100" w:type="dxa"/><w:left w:w="160" w:type="dxa"/><w:right w:w="140" w:type="dxa"/></w:tcMar>
        </w:tcPr>
        ${paragraphsXml.join('')}
      </w:tc>
    </w:tr>
  </w:tbl>`;
}

function isOptionMatched(optText: string, idx: number, target: string | null | undefined): boolean {
  if (!target || !target.trim()) return false;
  const letter = String.fromCharCode(65 + idx).toLowerCase();
  const normTarget = target.trim().toLowerCase();
  const normOpt = optText.trim().toLowerCase();
  if (normTarget === letter || normTarget === `${letter}.` || normTarget === `${letter})`) return true;
  if (normTarget === normOpt) return true;
  const strip = (s: string) => s.replace(/^[a-d][.):-]\s*/i, '').trim();
  return Boolean(strip(normOpt) && strip(normOpt) === strip(normTarget));
}

function formatOptionLabel(optText: string, idx: number): string {
  const trimmed = optText.trim();
  if (/^[A-Da-d][.):-]\s+/.test(trimmed)) return trimmed;
  return `${String.fromCharCode(65 + idx)}. ${trimmed}`;
}

function formatQuestionTypeVi(qType: string): string {
  if (qType === 'multiple_choice') return 'Trắc nghiệm';
  if (qType === 'short_answer') return 'Câu hỏi ngắn';
  if (qType === 'essay') return 'Tự luận';
  return qType;
}

function formatDifficultyVi(diff?: string | null): string {
  const low = (diff || '').toLowerCase();
  if (low === 'easy') return 'Dễ';
  if (low === 'hard') return 'Khó';
  return 'Trung bình';
}

function formatTaxonomyVi(tax?: string | null): string | null {
  const low = (tax || '').toLowerCase();
  const map: Record<string, string> = {
    recognition: 'Nhận biết',
    comprehension: 'Thông hiểu',
    understand: 'Thông hiểu',
    application: 'Vận dụng',
    analysis: 'Phân tích',
    advanced_application: 'Vận dụng cao',
  };
  return map[low] || null;
}

function resolveQuestionCloCodes(
  q: PracticeQuestionDTO,
  course: CourseData | undefined,
  idx: number,
): string[] {
  const meta = (q.metadata ?? q.citation ?? q.source_metadata) as Record<string, unknown> | null | undefined;
  if (meta && Array.isArray(meta.clo_codes)) {
    const list = meta.clo_codes.map((c) => String(c).trim().toUpperCase()).filter(Boolean);
    if (list.length > 0) return list;
  }
  if (course && Array.isArray(course.syllabus_clos) && course.syllabus_clos.length > 0) {
    const raw = course.syllabus_clos[idx % course.syllabus_clos.length];
    const m = String(raw).match(/\bCLO\s*\d+\b/i);
    return [m ? m[0].replace(/\s+/g, '').toUpperCase() : `CLO${idx + 1}`];
  }
  return [`CLO${(idx % 3) + 1}`];
}

// ---------------------------------------------------------------------------
// 3. Build Complete OpenXML (.docx) Bytes Matching Approved Plan Preview
// ---------------------------------------------------------------------------

function buildDocxBytes(doc: NormalizedExportDoc): Uint8Array {
  const encoder = new TextEncoder();
  const showClos = doc.mode === 'with_answers' || doc.exportKind === 'attempt';

  const pillText =
    doc.exportKind === 'attempt'
      ? `Tổng điểm: ${(doc.totalScore10 ?? 0).toFixed(1)} / 10`
      : doc.mode === 'with_answers'
        ? 'KÈM ĐÁP ÁN & [CLO]'
        : 'CHỈ ĐỀ BÀI (IN TỰ LÀM)';
  const pillFill = doc.mode === 'with_answers' && doc.exportKind === 'bank' ? 'E8F6F2' : 'EDE8FD';
  const pillBorder =
    doc.exportKind === 'attempt' ? '5B34E6' : doc.mode === 'with_answers' ? 'B7E3D8' : 'D6CDFF';
  const pillColor = doc.mode === 'with_answers' && doc.exportKind === 'bank' ? '065F4B' : '2A1188';

  const metaItems: string[] = [];
  if (doc.courseLabel) metaItems.push(`Học phần: ${doc.courseLabel}`);
  metaItems.push(`Số câu: ${String(doc.questions.length).padStart(2, '0')} câu`);
  if (doc.exportKind === 'bank') {
    metaItems.push(`Thời lượng gợi ý: ${doc.suggestedMinutes} phút`);
  }
  if (doc.studentName && doc.exportKind === 'attempt') {
    metaItems.push(`Sinh viên: ${doc.studentName}`);
  }
  if (doc.submittedAtLabel && doc.exportKind === 'attempt') {
    metaItems.push(`Nộp lúc: ${doc.submittedAtLabel}`);
  }
  if (showClos && doc.allCloCodes.length > 0) {
    metaItems.push(`Chuẩn đầu ra: ${doc.allCloCodes.map((c) => `[${c}]`).join(', ')}`);
  }

  const leftW = 7220;
  const rightW = PAGE_CONTENT_DXA - leftW;

  // 1. 2-Column Top Academic Banner with 2pt #5B34E6 bottom rule
  const headerBannerXml = `<w:tbl>
    <w:tblPr>
      <w:tblW w:w="${PAGE_CONTENT_DXA}" w:type="dxa"/>
      <w:tblBorders>
        <w:top w:val="none" w:sz="0" w:space="0" w:color="auto"/>
        <w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/>
        <w:bottom w:val="single" w:sz="16" w:space="0" w:color="5B34E6"/>
        <w:right w:val="none" w:sz="0" w:space="0" w:color="auto"/>
        <w:insideH w:val="none" w:sz="0" w:space="0" w:color="auto"/>
        <w:insideV w:val="none" w:sz="0" w:space="0" w:color="auto"/>
      </w:tblBorders>
      <w:tblLayout w:type="fixed"/>
    </w:tblPr>
    <w:tblGrid><w:gridCol w:w="${leftW}"/><w:gridCol w:w="${rightW}"/></w:tblGrid>
    <w:tr>
      <w:tc>
        <w:tcPr>
          <w:tcW w:w="${leftW}" w:type="dxa"/>
          <w:tcMar><w:top w:w="0" w:type="dxa"/><w:bottom w:w="140" w:type="dxa"/><w:left w:w="0" w:type="dxa"/><w:right w:w="120" w:type="dxa"/></w:tcMar>
        </w:tcPr>
        <w:p><w:pPr><w:spacing w:before="0" w:after="40"/></w:pPr>${wRun(`EDUSENSE ACADEMIC AI  •  ${doc.categoryBadge.toUpperCase()}`, { bold: true, sizePt: 8.5, color: '5B34E6' })}</w:p>
        <w:p><w:pPr><w:spacing w:before="0" w:after="50"/></w:pPr>${wRun(doc.title, { bold: true, sizePt: 14.5, color: '0F0E17' })}</w:p>
        <w:p><w:pPr><w:spacing w:before="0" w:after="0"/></w:pPr>${wRun(metaItems.join('  •  '), { sizePt: 9, color: '484554' })}</w:p>
      </w:tc>
      <w:tc>
        <w:tcPr>
          <w:tcW w:w="${rightW}" w:type="dxa"/>
          <w:tcMar><w:top w:w="20" w:type="dxa"/><w:bottom w:w="140" w:type="dxa"/><w:left w:w="80" w:type="dxa"/><w:right w:w="0" w:type="dxa"/></w:tcMar>
          <w:vAlign w:val="top"/>
        </w:tcPr>
        <w:p>
          <w:pPr>
            <w:pBdr>
              <w:top w:val="single" w:sz="6" w:space="4" w:color="${pillBorder}"/>
              <w:left w:val="single" w:sz="6" w:space="6" w:color="${pillBorder}"/>
              <w:bottom w:val="single" w:sz="6" w:space="4" w:color="${pillBorder}"/>
              <w:right w:val="single" w:sz="6" w:space="6" w:color="${pillBorder}"/>
            </w:pBdr>
            <w:shd w:val="clear" w:color="auto" w:fill="${pillFill}"/>
            <w:spacing w:before="0" w:after="0"/>
            <w:jc w:val="center"/>
          </w:pPr>
          ${wRun(pillText, { bold: true, sizePt: 9, color: pillColor })}
        </w:p>
      </w:tc>
    </w:tr>
  </w:tbl>
  <w:p><w:pPr><w:spacing w:before="0" w:after="80"/></w:pPr></w:p>`;

  // 2. Sub-header: Student Fill-in Box (questions_only) or 3-Column Score Banner (attempt)
  let subBannerXml = '';
  if (doc.exportKind === 'bank' && doc.mode === 'questions_only') {
    const half = Math.floor(PAGE_CONTENT_DXA / 2);
    subBannerXml = `<w:tbl>
      <w:tblPr>
        <w:tblW w:w="${PAGE_CONTENT_DXA}" w:type="dxa"/>
        <w:tblBorders>
          <w:top w:val="single" w:sz="6" w:space="0" w:color="E5E2F0"/>
          <w:left w:val="single" w:sz="6" w:space="0" w:color="E5E2F0"/>
          <w:bottom w:val="single" w:sz="6" w:space="0" w:color="E5E2F0"/>
          <w:right w:val="single" w:sz="6" w:space="0" w:color="E5E2F0"/>
          <w:insideH w:val="single" w:sz="4" w:space="0" w:color="E5E2F0"/>
          <w:insideV w:val="single" w:sz="4" w:space="0" w:color="E5E2F0"/>
        </w:tblBorders>
        <w:tblLayout w:type="fixed"/>
      </w:tblPr>
      <w:tblGrid><w:gridCol w:w="${half}"/><w:gridCol w:w="${PAGE_CONTENT_DXA - half}"/></w:tblGrid>
      <w:tr>
        <w:tc><w:tcPr><w:tcW w:w="${half}" w:type="dxa"/><w:shd w:val="clear" w:color="auto" w:fill="F9F8FD"/><w:tcMar><w:top w:w="90" w:type="dxa"/><w:bottom w:w="90" w:type="dxa"/><w:left w:w="140" w:type="dxa"/><w:right w:w="140" w:type="dxa"/></w:tcMar></w:tcPr><w:p><w:pPr><w:spacing w:before="0" w:after="0"/></w:pPr>${wRun('Họ và tên SV: ', { bold: true, sizePt: 9.5 })}${wRun('..................................................', { sizePt: 9.5, color: '6E6A80' })}</w:p></w:tc>
        <w:tc><w:tcPr><w:tcW w:w="${PAGE_CONTENT_DXA - half}" w:type="dxa"/><w:shd w:val="clear" w:color="auto" w:fill="F9F8FD"/><w:tcMar><w:top w:w="90" w:type="dxa"/><w:bottom w:w="90" w:type="dxa"/><w:left w:w="140" w:type="dxa"/><w:right w:w="140" w:type="dxa"/></w:tcMar></w:tcPr><w:p><w:pPr><w:spacing w:before="0" w:after="0"/></w:pPr>${wRun('Mã số SV: ', { bold: true, sizePt: 9.5 })}${wRun('..........................................', { sizePt: 9.5, color: '6E6A80' })}</w:p></w:tc>
      </w:tr>
      <w:tr>
        <w:tc><w:tcPr><w:tcW w:w="${half}" w:type="dxa"/><w:shd w:val="clear" w:color="auto" w:fill="F9F8FD"/><w:tcMar><w:top w:w="90" w:type="dxa"/><w:bottom w:w="90" w:type="dxa"/><w:left w:w="140" w:type="dxa"/><w:right w:w="140" w:type="dxa"/></w:tcMar></w:tcPr><w:p><w:pPr><w:spacing w:before="0" w:after="0"/></w:pPr>${wRun('Ngày tự luyện: ', { bold: true, sizePt: 9.5 })}${wRun('........ / ........ / 2026', { sizePt: 9.5, color: '6E6A80' })}</w:p></w:tc>
        <w:tc><w:tcPr><w:tcW w:w="${PAGE_CONTENT_DXA - half}" w:type="dxa"/><w:shd w:val="clear" w:color="auto" w:fill="F9F8FD"/><w:tcMar><w:top w:w="90" w:type="dxa"/><w:bottom w:w="90" w:type="dxa"/><w:left w:w="140" w:type="dxa"/><w:right w:w="140" w:type="dxa"/></w:tcMar></w:tcPr><w:p><w:pPr><w:spacing w:before="0" w:after="0"/></w:pPr>${wRun('Điểm tự chấm: ', { bold: true, sizePt: 9.5 })}${wRun('.............. / 10.0 điểm', { sizePt: 9.5, color: '6E6A80' })}</w:p></w:tc>
      </w:tr>
    </w:tbl>
    <w:p><w:pPr><w:spacing w:before="0" w:after="80"/></w:pPr></w:p>`;
  } else if (doc.exportKind === 'attempt') {
    const c1 = 3300;
    const c2 = 3200;
    const c3 = PAGE_CONTENT_DXA - c1 - c2;
    const cloStr =
      doc.allCloCodes.length > 0
        ? doc.allCloCodes.map((c) => `[${c}] Đạt`).join(' • ')
        : 'Đối chiếu tài liệu học phần';
    subBannerXml = `<w:tbl>
      <w:tblPr>
        <w:tblW w:w="${PAGE_CONTENT_DXA}" w:type="dxa"/>
        <w:tblBorders>
          <w:top w:val="single" w:sz="6" w:space="0" w:color="D6CDFF"/>
          <w:left w:val="single" w:sz="6" w:space="0" w:color="D6CDFF"/>
          <w:bottom w:val="single" w:sz="6" w:space="0" w:color="D6CDFF"/>
          <w:right w:val="single" w:sz="6" w:space="0" w:color="D6CDFF"/>
          <w:insideV w:val="single" w:sz="4" w:space="0" w:color="D6CDFF"/>
        </w:tblBorders>
        <w:tblLayout w:type="fixed"/>
      </w:tblPr>
      <w:tblGrid><w:gridCol w:w="${c1}"/><w:gridCol w:w="${c2}"/><w:gridCol w:w="${c3}"/></w:tblGrid>
      <w:tr>
        <w:tc><w:tcPr><w:tcW w:w="${c1}" w:type="dxa"/><w:shd w:val="clear" w:color="auto" w:fill="EDE8FD"/><w:tcMar><w:top w:w="100" w:type="dxa"/><w:bottom w:w="100" w:type="dxa"/><w:left w:w="140" w:type="dxa"/><w:right w:w="140" w:type="dxa"/></w:tcMar></w:tcPr>
          <w:p><w:pPr><w:spacing w:before="0" w:after="20"/></w:pPr>${wRun('TỔNG ĐIỂM ĐẠT ĐƯỢC', { bold: true, sizePt: 8, color: '5B34E6' })}</w:p>
          <w:p><w:pPr><w:spacing w:before="0" w:after="0"/></w:pPr>${wRun(`${(doc.totalScore10 ?? 0).toFixed(1)} / 10.0${doc.percentageLabel ? ` (${doc.percentageLabel})` : ''}`, { bold: true, sizePt: 11.5, color: '2A1188' })}</w:p>
        </w:tc>
        <w:tc><w:tcPr><w:tcW w:w="${c2}" w:type="dxa"/><w:shd w:val="clear" w:color="auto" w:fill="F9F8FD"/><w:tcMar><w:top w:w="100" w:type="dxa"/><w:bottom w:w="100" w:type="dxa"/><w:left w:w="140" w:type="dxa"/><w:right w:w="140" w:type="dxa"/></w:tcMar></w:tcPr>
          <w:p><w:pPr><w:spacing w:before="0" w:after="20"/></w:pPr>${wRun('TỶ LỆ CÂU ĐẠT TỐI ĐA', { bold: true, sizePt: 8, color: '484554' })}</w:p>
          <w:p><w:pPr><w:spacing w:before="0" w:after="0"/></w:pPr>${wRun(doc.maxScoreQuestionsCount || `${doc.questions.length} câu`, { bold: true, sizePt: 11, color: '0F0E17' })}</w:p>
        </w:tc>
        <w:tc><w:tcPr><w:tcW w:w="${c3}" w:type="dxa"/><w:shd w:val="clear" w:color="auto" w:fill="F9F8FD"/><w:tcMar><w:top w:w="100" w:type="dxa"/><w:bottom w:w="100" w:type="dxa"/><w:left w:w="140" w:type="dxa"/><w:right w:w="140" w:type="dxa"/></w:tcMar></w:tcPr>
          <w:p><w:pPr><w:spacing w:before="0" w:after="20"/></w:pPr>${wRun('ĐÁNH GIÁ CHUẨN ĐẦU RA', { bold: true, sizePt: 8, color: '484554' })}</w:p>
          <w:p><w:pPr><w:spacing w:before="0" w:after="0"/></w:pPr>${wRun(cloStr, { bold: true, sizePt: 9.5, color: '2A1188' })}</w:p>
        </w:tc>
      </w:tr>
    </w:tbl>
    <w:p><w:pPr><w:spacing w:before="0" w:after="80"/></w:pPr></w:p>`;
  }

  // 3. Questions Body
  const questionsXml = doc.questions
    .map((q) => {
      const headRuns: string[] = [
        wRun(`Câu ${String(q.index).padStart(2, '0')}  `, { bold: true, sizePt: 10.5, color: '5B34E6' }),
      ];

      if (showClos && q.cloCodes.length > 0) {
        for (const clo of q.cloCodes) {
          headRuns.push(
            wRun(` [${clo}] `, { bold: true, sizePt: 9, color: '2A1188', fillHex: 'EDE8FD' }),
            wRun('  ', { sizePt: 9 }),
          );
        }
      }

      const typeParts = [formatQuestionTypeVi(q.questionType), formatDifficultyVi(q.difficulty)];
      const taxVi = formatTaxonomyVi(q.taxonomyLevel);
      if (showClos && taxVi) typeParts.push(taxVi);
      headRuns.push(
        wRun(` ${typeParts.join(' • ')} `, { bold: true, sizePt: 8.5, color: '484554', fillHex: 'F0EEF7' }),
      );

      if (doc.exportKind === 'attempt' && q.awardedScore !== null && q.maxScore !== null) {
        const isFull = q.awardedScore >= q.maxScore && q.maxScore > 0;
        headRuns.push(
          wRun('  ', { sizePt: 8.5 }),
          wRun(
            ` Điểm: ${q.awardedScore} / ${q.maxScore}${isFull ? ' • Chính xác' : ''} `,
            {
              bold: true,
              sizePt: 8.5,
              color: isFull ? '065F4B' : '7C3A07',
              fillHex: isFull ? 'E8F6F2' : 'FBF3E6',
            },
          ),
        );
      }

      let qXml = `<w:p><w:pPr><w:keepNext/><w:spacing w:before="140" w:after="60"/></w:pPr>${headRuns.join('')}</w:p>`;

      // Content blocks
      const cBlocks = parseContentBlocks(q.content);
      for (const blk of cBlocks) {
        if (blk.kind === 'p') {
          qXml += `<w:p><w:pPr><w:spacing w:before="0" w:after="60"/></w:pPr>${renderInlineXml(blk.text, { sizePt: 10, color: '0F0E17' })}</w:p>`;
        } else if (blk.kind === 'math') {
          qXml += `<w:p><w:pPr><w:spacing w:before="60" w:after="80"/><w:jc w:val="center"/></w:pPr>${latexToOmmlXml(blk.latex, true)}</w:p>`;
        } else if (blk.kind === 'table') {
          qXml += renderDataTableXml(blk.headers, blk.rows);
          qXml += `<w:p><w:pPr><w:spacing w:before="0" w:after="40"/></w:pPr></w:p>`;
        }
      }

      // Multiple-choice options (2-column grid when concise, else 1-column)
      if (q.questionType === 'multiple_choice' && q.options.length > 0) {
        const canUseTwoCols = q.options.every((o) => o.length <= 44) && q.options.length % 2 === 0;
        if (canUseTwoCols) {
          const half = Math.floor(PAGE_CONTENT_DXA / 2);
          const optRows: string[] = [];
          for (let oi = 0; oi < q.options.length; oi += 2) {
            const pair = [oi, oi + 1];
            const cells = pair
              .map((idx, ci) => {
                const opt = q.options[idx];
                const label = formatOptionLabel(opt, idx);
                const isCorr = isOptionMatched(opt, idx, q.correctAnswer);
                const isStu = isOptionMatched(opt, idx, q.studentAnswer);
                let prefix = doc.exportKind === 'bank' && doc.mode === 'questions_only' ? '☐  ' : '';
                let suffix = '';
                let fill = '';
                let color = '0F0E17';
                let bold = false;
                if (doc.exportKind === 'bank' && doc.mode === 'with_answers' && isCorr) {
                  prefix = '✓  ';
                  suffix = '  (Đáp án chuẩn)';
                  fill = '<w:shd w:val="clear" w:color="auto" w:fill="E8F6F2"/>';
                  color = '065F4B';
                  bold = true;
                } else if (doc.exportKind === 'attempt') {
                  if (isCorr) {
                    prefix = '✓  ';
                    suffix = isStu ? '  [Bài chọn • Đúng]' : '  [Đáp án đúng]';
                    fill = '<w:shd w:val="clear" w:color="auto" w:fill="E8F6F2"/>';
                    color = '065F4B';
                    bold = true;
                  } else if (isStu) {
                    prefix = '✗  ';
                    suffix = '  [Bài chọn của SV]';
                    fill = '<w:shd w:val="clear" w:color="auto" w:fill="FBF3E6"/>';
                    color = '7C3A07';
                    bold = true;
                  }
                }
                const cw = ci === 0 ? half : PAGE_CONTENT_DXA - half;
                return `<w:tc><w:tcPr><w:tcW w:w="${cw}" w:type="dxa"/>${fill}<w:tcMar><w:top w:w="60" w:type="dxa"/><w:bottom w:w="60" w:type="dxa"/><w:left w:w="120" w:type="dxa"/><w:right w:w="120" w:type="dxa"/></w:tcMar></w:tcPr><w:p><w:pPr><w:spacing w:before="0" w:after="0"/></w:pPr>${renderInlineXml(`${prefix}${label}${suffix}`, { bold, sizePt: 9.5, color })}</w:p></w:tc>`;
              })
              .join('');
            optRows.push(`<w:tr>${cells}</w:tr>`);
          }
          qXml += `<w:tbl><w:tblPr><w:tblW w:w="${PAGE_CONTENT_DXA}" w:type="dxa"/><w:tblBorders><w:top w:val="none" w:sz="0" w:space="0" w:color="auto"/><w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/><w:bottom w:val="none" w:sz="0" w:space="0" w:color="auto"/><w:right w:val="none" w:sz="0" w:space="0" w:color="auto"/><w:insideH w:val="none" w:sz="0" w:space="0" w:color="auto"/><w:insideV w:val="none" w:sz="0" w:space="0" w:color="auto"/></w:tblBorders><w:tblLayout w:type="fixed"/></w:tblPr><w:tblGrid><w:gridCol w:w="${half}"/><w:gridCol w:w="${PAGE_CONTENT_DXA - half}"/></w:tblGrid>${optRows.join('')}</w:tbl>`;
        } else {
          q.options.forEach((opt, idx) => {
            const label = formatOptionLabel(opt, idx);
            const isCorr = isOptionMatched(opt, idx, q.correctAnswer);
            const isStu = isOptionMatched(opt, idx, q.studentAnswer);
            const prefix =
              doc.exportKind === 'bank' && doc.mode === 'questions_only'
                ? '☐  '
                : (doc.mode === 'with_answers' || doc.exportKind === 'attempt') && isCorr
                  ? '✓  '
                  : doc.exportKind === 'attempt' && isStu
                    ? '✗  '
                    : '    ';
            const suffix =
              doc.exportKind === 'bank' && doc.mode === 'with_answers' && isCorr
                ? '  (Đáp án chuẩn)'
                : '';
            const bold = (doc.mode === 'with_answers' || doc.exportKind === 'attempt') && (isCorr || isStu);
            const color = isCorr && doc.mode !== 'questions_only' ? '065F4B' : '0F0E17';
            qXml += `<w:p><w:pPr><w:spacing w:before="20" w:after="30"/><w:ind w:left="240"/></w:pPr>${renderInlineXml(`${prefix}${label}${suffix}`, { bold, sizePt: 9.5, color })}</w:p>`;
          });
        }
      }

      // Mode-specific answer / blank lines / attempt review
      if (doc.exportKind === 'bank') {
        if (doc.mode === 'questions_only') {
          if (q.questionType !== 'multiple_choice') {
            const lineCount = q.questionType === 'short_answer' ? 2 : 5;
            qXml += `<w:p><w:pPr><w:spacing w:before="40" w:after="20"/></w:pPr>${wRun('Bài làm:', { bold: true, italic: true, sizePt: 9, color: '484554' })}</w:p>`;
            for (let li = 0; li < lineCount; li++) {
              qXml += `<w:p><w:pPr><w:pBdr><w:bottom w:val="dotted" w:sz="6" w:space="1" w:color="8A84A3"/></w:pBdr><w:spacing w:before="140" w:after="40"/></w:pPr>${wRun(' ', { sizePt: 9 })}</w:p>`;
            }
          }
        } else {
          const calloutParas: string[] = [];
          const cloLabel = q.cloCodes.length > 0 ? ` (${q.cloCodes.map((c) => `[${c}]`).join(', ')})` : '';
          if (q.correctAnswer) {
            calloutParas.push(
              `<w:p><w:pPr><w:spacing w:before="0" w:after="40"/></w:pPr>${wRun(`Đáp án chuẩn${cloLabel}: `, { bold: true, sizePt: 9.5, color: '2A1188' })}${renderInlineXml(q.correctAnswer, { bold: q.questionType !== 'essay', sizePt: 9.5, color: '0F0E17' })}</w:p>`,
            );
          }
          if (q.explanation) {
            calloutParas.push(
              `<w:p><w:pPr><w:spacing w:before="0" w:after="40"/></w:pPr>${wRun('Lời giải thích chi tiết: ', { bold: true, sizePt: 9.5, color: '2A1188' })}${renderInlineXml(q.explanation, { sizePt: 9.5, color: '0F0E17' })}</w:p>`,
            );
          }
          if (q.documentName || q.pageNumber !== null) {
            const cite = [
              q.documentName ? `Giáo trình: ${q.documentName}` : '',
              q.pageNumber !== null ? `Trang ${q.pageNumber}` : '',
            ]
              .filter(Boolean)
              .join(' — ');
            calloutParas.push(
              `<w:p><w:pPr><w:spacing w:before="0" w:after="0"/></w:pPr>${wRun(`Nguồn trích dẫn: ${cite}`, { italic: true, sizePt: 9, color: '484554' })}</w:p>`,
            );
          }
          qXml += `<w:p><w:pPr><w:spacing w:before="0" w:after="30"/></w:pPr></w:p>`;
          qXml += renderCalloutBoxXml(calloutParas, '5B34E6', 'F6F3FF', 'D6CDFF');
        }
      } else {
        // Attempt Review
        const studentAns = (q.studentAnswer || '').trim() || '(Sinh viên chưa nhập câu trả lời)';
        qXml += `<w:p><w:pPr><w:spacing w:before="0" w:after="30"/></w:pPr></w:p>`;
        qXml += renderCalloutBoxXml(
          [
            `<w:p><w:pPr><w:spacing w:before="0" w:after="0"/></w:pPr>${wRun('Bài làm của sinh viên: ', { bold: true, sizePt: 9.5, color: '0F0E17' })}${renderInlineXml(studentAns, { sizePt: 9.5, color: '0F0E17' })}</w:p>`,
          ],
          '484554',
          'F8FAFC',
          'CBD5E1',
        );

        const fbParas: string[] = [];
        if (q.aiFeedback) {
          fbParas.push(
            `<w:p><w:pPr><w:spacing w:before="0" w:after="40"/></w:pPr>${wRun('Nhận xét chấm bài AI: ', { bold: true, sizePt: 9.5, color: '065F4B' })}${renderInlineXml(q.aiFeedback, { sizePt: 9.5, color: '065F4B' })}</w:p>`,
          );
        }
        const refAns = q.referenceAnswer || q.correctAnswer;
        if (refAns) {
          fbParas.push(
            `<w:p><w:pPr><w:spacing w:before="0" w:after="40"/></w:pPr>${wRun('Đáp án chuẩn tham khảo: ', { bold: true, sizePt: 9.5, color: '2A1188' })}${renderInlineXml(refAns, { sizePt: 9.5, color: '0F0E17' })}</w:p>`,
          );
        }
        const rat = q.aiRationale || q.explanation;
        if (rat) {
          fbParas.push(
            `<w:p><w:pPr><w:spacing w:before="0" w:after="0"/></w:pPr>${wRun('Căn cứ lý thuyết: ', { bold: true, sizePt: 9.5, color: '484554' })}${renderInlineXml(rat, { sizePt: 9.5, color: '484554' })}</w:p>`,
          );
        }
        if (fbParas.length > 0) {
          qXml += `<w:p><w:pPr><w:spacing w:before="0" w:after="30"/></w:pPr></w:p>`;
          qXml += renderCalloutBoxXml(fbParas, '0B7A68', 'E8F6F2', 'B7E3D8');
        }

        if (q.rubricRows.length > 0) {
          qXml += `<w:p><w:pPr><w:spacing w:before="60" w:after="30"/></w:pPr>${wRun('Bảng chấm điểm chi tiết theo Tiêu chí Rubric:', { bold: true, sizePt: 9, color: '2A1188' })}</w:p>`;
          qXml += renderDataTableXml(
            ['Tiêu chí Rubric', 'Điểm đạt', 'Nhận xét chi tiết'],
            q.rubricRows.map((rb) => [
              rb.criterionName,
              `${rb.awardedPoints} / ${rb.maxPoints}`,
              rb.comment,
            ]),
            [3100, 1500, PAGE_CONTENT_DXA - 4600],
          );
        }
      }

      return qXml;
    })
    .join('\n');

  const contentTypesXml = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
  <Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>
</Types>`;

  const rootRelsXml = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>`;

  const docRelsXml = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rIdStyles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
  <Relationship Id="rIdFooter1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/>
</Relationships>`;

  const stylesXml = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="${W_NS}">
  <w:docDefaults>
    <w:rPrDefault>
      <w:rPr>
        <w:rFonts w:ascii="Segoe UI" w:hAnsi="Segoe UI" w:cs="Segoe UI" w:eastAsia="Segoe UI"/>
        <w:color w:val="0F0E17"/>
        <w:sz w:val="20"/>
        <w:szCs w:val="20"/>
        <w:lang w:val="vi-VN" w:eastAsia="vi-VN" w:bidi="ar-SA"/>
      </w:rPr>
    </w:rPrDefault>
    <w:pPrDefault>
      <w:pPr>
        <w:spacing w:after="80" w:line="276" w:lineRule="auto"/>
      </w:pPr>
    </w:pPrDefault>
  </w:docDefaults>
  <w:style w:type="paragraph" w:default="1" w:styleId="Normal">
    <w:name w:val="Normal"/>
    <w:qFormat/>
  </w:style>
</w:styles>`;

  const footerModeNote =
    doc.exportKind === 'attempt'
      ? 'Xuất từ hệ thống EduSense Academic AI • Bản xem lại bài đã làm'
      : `Xuất từ hệ thống EduSense Academic AI • Chế độ: ${doc.mode}`;

  const footer1Xml = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:ftr xmlns:w="${W_NS}">
  <w:p>
    <w:pPr>
      <w:pBdr><w:top w:val="single" w:sz="4" w:space="4" w:color="E5E2F0"/></w:pBdr>
      <w:tabs><w:tab w:val="right" w:pos="${PAGE_CONTENT_DXA}"/></w:tabs>
      <w:spacing w:before="60" w:after="0"/>
    </w:pPr>
    ${wRun(`${footerModeNote}\tTrang `, { sizePt: 8.5, color: '6E6A80' })}
    <w:fldSimple w:instr="PAGE">${wRun('1', { sizePt: 8.5, color: '6E6A80' })}</w:fldSimple>
    ${wRun(' / ', { sizePt: 8.5, color: '6E6A80' })}
    <w:fldSimple w:instr="NUMPAGES">${wRun('1', { sizePt: 8.5, color: '6E6A80' })}</w:fldSimple>
  </w:p>
</w:ftr>`;

  const documentXml = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="${W_NS}" xmlns:m="${M_NS}" xmlns:r="${R_NS}">
  <w:body>
    ${headerBannerXml}
    ${subBannerXml}
    ${questionsXml}
    <w:sectPr>
      <w:footerReference w:type="default" r:id="rIdFooter1"/>
      <w:pgSz w:w="11906" w:h="16838"/>
      <w:pgMar w:top="936" w:right="1008" w:bottom="936" w:left="1008" w:header="560" w:footer="560" w:gutter="0"/>
    </w:sectPr>
  </w:body>
</w:document>`;

  return buildZipArchive([
    { name: '[Content_Types].xml', data: encoder.encode(contentTypesXml) },
    { name: '_rels/.rels', data: encoder.encode(rootRelsXml) },
    { name: 'word/_rels/document.xml.rels', data: encoder.encode(docRelsXml) },
    { name: 'word/styles.xml', data: encoder.encode(stylesXml) },
    { name: 'word/footer1.xml', data: encoder.encode(footer1Xml) },
    { name: 'word/document.xml', data: encoder.encode(documentXml) },
  ]);
}

// ---------------------------------------------------------------------------
// 4. Multi-Page A4 PDF 1.4 Builder (Browser Canvas 150-DPI JPEG + Node Fallback)
// ---------------------------------------------------------------------------

function dataUrlToBytes(dataUrl: string): Uint8Array {
  const base64 = dataUrl.split(',')[1] || '';
  const bin = atob(base64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

function wrapCanvasText(
  ctx: CanvasRenderingContext2D,
  text: string,
  maxWidth: number,
): string[] {
  const words = text.split(/\s+/).filter(Boolean);
  if (words.length === 0) return [''];
  const lines: string[] = [];
  let current = words[0];
  for (let i = 1; i < words.length; i++) {
    const candidate = `${current} ${words[i]}`;
    if (ctx.measureText(candidate).width <= maxWidth) {
      current = candidate;
    } else {
      lines.push(current);
      current = words[i];
    }
  }
  lines.push(current);
  return lines;
}

function packJpegPagesIntoPdf(pages: ReadonlyArray<{ jpeg: Uint8Array; w: number; h: number }>): Uint8Array {
  const enc = new TextEncoder();
  const chunks: Uint8Array[] = [];
  const offsets: number[] = [0]; // index 0 unused
  let pos = 0;

  const pushStr = (s: string) => {
    const b = enc.encode(s);
    chunks.push(b);
    pos += b.length;
  };
  const pushBytes = (b: Uint8Array) => {
    chunks.push(b);
    pos += b.length;
  };

  pushStr('%PDF-1.4\n%\xFF\xFF\xFF\xFF\n');

  // Object 1: Catalog, Object 2: Pages
  // Each page i uses 3 objects: pageObj (3 + i*3), contentObj (4 + i*3), imgObj (5 + i*3)
  const pageObjIds = pages.map((_, i) => 3 + i * 3);

  offsets[1] = pos;
  pushStr('1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n');

  offsets[2] = pos;
  pushStr(
    `2 0 obj\n<< /Type /Pages /Kids [${pageObjIds.map((id) => `${id} 0 R`).join(' ')}] /Count ${pages.length} >>\nendobj\n`,
  );

  pages.forEach((pg, i) => {
    const pageId = 3 + i * 3;
    const contentId = 4 + i * 3;
    const imgId = 5 + i * 3;
    const streamCmd = `q 595.28 0 0 841.89 0 0 cm /Im${i} Do Q\n`;

    offsets[pageId] = pos;
    pushStr(
      `${pageId} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595.28 841.89] /Resources << /XObject << /Im${i} ${imgId} 0 R >> >> /Contents ${contentId} 0 R >>\nendobj\n`,
    );

    offsets[contentId] = pos;
    pushStr(
      `${contentId} 0 obj\n<< /Length ${streamCmd.length} >>\nstream\n${streamCmd}endstream\nendobj\n`,
    );

    offsets[imgId] = pos;
    pushStr(
      `${imgId} 0 obj\n<< /Type /XObject /Subtype /Image /Width ${pg.w} /Height ${pg.h} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${pg.jpeg.length} >>\nstream\n`,
    );
    pushBytes(pg.jpeg);
    pushStr('\nendstream\nendobj\n');
  });

  const totalObjs = 2 + pages.length * 3;
  const xrefOffset = pos;
  pushStr(`xref\n0 ${totalObjs + 1}\n0000000000 65535 f \n`);
  for (let id = 1; id <= totalObjs; id++) {
    pushStr(`${String(offsets[id]).padStart(10, '0')} 00000 n \n`);
  }
  pushStr(`trailer\n<< /Size ${totalObjs + 1} /Root 1 0 R >>\nstartxref\n${xrefOffset}\n%%EOF\n`);

  const out = new Uint8Array(pos);
  let cur = 0;
  for (const c of chunks) {
    out.set(c, cur);
    cur += c.length;
  }
  return out;
}

function buildHeadlessFallbackPdfBytes(doc: NormalizedExportDoc): Uint8Array {
  const enc = new TextEncoder();
  const safeAscii = sanitizeFileSlug(doc.title).replace(/[^\x20-\x7E]/g, '');
  const stream = `BT /F1 12 Tf 50 780 Td (EduSense Export: ${safeAscii}) Tj ET\n`;
  const objs = [
    '1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n',
    '2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n',
    '3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595.28 841.89] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n',
    '4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n',
    `5 0 obj\n<< /Length ${stream.length} >>\nstream\n${stream}endstream\nendobj\n`,
  ];
  let body = '%PDF-1.4\n';
  const offsets: number[] = [0];
  for (const o of objs) {
    offsets.push(body.length);
    body += o;
  }
  const xrefPos = body.length;
  body += `xref\n0 ${objs.length + 1}\n0000000000 65535 f \n`;
  for (let i = 1; i <= objs.length; i++) {
    body += `${String(offsets[i]).padStart(10, '0')} 00000 n \n`;
  }
  body += `trailer\n<< /Size ${objs.length + 1} /Root 1 0 R >>\nstartxref\n${xrefPos}\n%%EOF\n`;
  return enc.encode(body);
}

function buildPdfBytes(doc: NormalizedExportDoc): Uint8Array {
  if (typeof document === 'undefined') {
    return buildHeadlessFallbackPdfBytes(doc);
  }

  const W = 1240;
  const H = 1754;
  const ML = 84;
  const MR = 84;
  const CONTENT_W = W - ML - MR;
  const BOTTOM_LIMIT = H - 110;
  const showClos = doc.mode === 'with_answers' || doc.exportKind === 'attempt';

  const canvases: HTMLCanvasElement[] = [];
  let canvas = document.createElement('canvas');
  let ctx = canvas.getContext('2d');
  if (!ctx) return buildHeadlessFallbackPdfBytes(doc);

  const startNewPage = () => {
    canvas = document.createElement('canvas');
    canvas.width = W;
    canvas.height = H;
    const c = canvas.getContext('2d')!;
    c.fillStyle = '#FFFFFF';
    c.fillRect(0, 0, W, H);
    canvases.push(canvas);
    ctx = c;
    return 84;
  };

  let y = startNewPage();
  const ensureSpace = (needed: number) => {
    if (y + needed > BOTTOM_LIMIT) {
      y = startNewPage();
    }
  };

  const cleanInline = (s: string) =>
    s
      .replace(/\*\*([^*]+)\*\*/g, '$1')
      .replace(/`([^`]+)`/g, '$1')
      .replace(/\$\$([\s\S]*?)\$\$/g, (_, m: string) => latexToReadableUnicode(m))
      .replace(/\$([^$\n]+)\$/g, (_, m: string) => latexToReadableUnicode(m));

  // Header Banner
  ctx.fillStyle = '#5B34E6';
  ctx.font = 'bold 17px "Segoe UI", Arial, sans-serif';
  ctx.fillText(`EDUSENSE ACADEMIC AI  •  ${doc.categoryBadge.toUpperCase()}`, ML, y + 18);

  const badgeLabel =
    doc.exportKind === 'attempt'
      ? `Tổng điểm: ${(doc.totalScore10 ?? 0).toFixed(1)} / 10`
      : doc.mode === 'with_answers'
        ? 'KÈM ĐÁP ÁN & [CLO]'
        : 'CHỈ ĐỀ BÀI';
  ctx.font = 'bold 16px "Segoe UI", Arial, sans-serif';
  const bw = ctx.measureText(badgeLabel).width + 32;
  ctx.fillStyle = doc.mode === 'with_answers' && doc.exportKind === 'bank' ? '#E8F6F2' : '#EDE8FD';
  ctx.fillRect(W - MR - bw, y - 4, bw, 34);
  ctx.strokeStyle = '#5B34E6';
  ctx.lineWidth = 1.5;
  ctx.strokeRect(W - MR - bw, y - 4, bw, 34);
  ctx.fillStyle = doc.mode === 'with_answers' && doc.exportKind === 'bank' ? '#065F4B' : '#2A1188';
  ctx.fillText(badgeLabel, W - MR - bw + 16, y + 19);

  y += 46;
  ctx.fillStyle = '#0F0E17';
  ctx.font = 'bold 27px "Segoe UI", Arial, sans-serif';
  for (const tl of wrapCanvasText(ctx, doc.title, CONTENT_W)) {
    ctx.fillText(tl, ML, y);
    y += 34;
  }

  ctx.fillStyle = '#484554';
  ctx.font = '18px "Segoe UI", Arial, sans-serif';
  const metaLine = [
    doc.courseLabel ? `Học phần: ${doc.courseLabel}` : '',
    `Số câu: ${doc.questions.length} câu`,
    doc.studentName && doc.exportKind === 'attempt' ? `SV: ${doc.studentName}` : '',
    showClos && doc.allCloCodes.length > 0
      ? `Chuẩn đầu ra: ${doc.allCloCodes.map((c) => `[${c}]`).join(', ')}`
      : '',
  ]
    .filter(Boolean)
    .join('  •  ');
  for (const ml of wrapCanvasText(ctx, metaLine, CONTENT_W)) {
    ctx.fillText(ml, ML, y);
    y += 25;
  }

  y += 6;
  ctx.strokeStyle = '#5B34E6';
  ctx.lineWidth = 3;
  ctx.beginPath();
  ctx.moveTo(ML, y);
  ctx.lineTo(W - MR, y);
  ctx.stroke();
  y += 24;

  if (doc.exportKind === 'bank' && doc.mode === 'questions_only') {
    ctx.fillStyle = '#F9F8FD';
    ctx.strokeStyle = '#E5E2F0';
    ctx.lineWidth = 1.5;
    ctx.fillRect(ML, y, CONTENT_W, 76);
    ctx.strokeRect(ML, y, CONTENT_W, 76);
    ctx.fillStyle = '#0F0E17';
    ctx.font = '18px "Segoe UI", Arial, sans-serif';
    ctx.fillText('Họ và tên SV: ....................................................', ML + 20, y + 30);
    ctx.fillText('Mã số SV: ............................................', ML + CONTENT_W / 2 + 10, y + 30);
    ctx.fillText('Ngày tự luyện: ........ / ........ / 2026', ML + 20, y + 60);
    ctx.fillText('Điểm tự chấm: ............ / 10.0 điểm', ML + CONTENT_W / 2 + 10, y + 60);
    y += 98;
  }

  for (const q of doc.questions) {
    ensureSpace(140);
    ctx.fillStyle = '#5B34E6';
    ctx.font = 'bold 20px "Segoe UI", Arial, sans-serif';
    const cloPrefix = showClos && q.cloCodes.length > 0 ? ` [${q.cloCodes.join(', ')}] ` : ' ';
    const scoreSuffix =
      doc.exportKind === 'attempt' && q.awardedScore !== null
        ? `  •  Điểm: ${q.awardedScore}/${q.maxScore}`
        : '';
    ctx.fillText(
      `Câu ${String(q.index).padStart(2, '0')}${cloPrefix}(${formatQuestionTypeVi(q.questionType)} • ${formatDifficultyVi(q.difficulty)}${scoreSuffix})`,
      ML,
      y,
    );
    y += 28;

    const blocks = parseContentBlocks(q.content);
    for (const blk of blocks) {
      if (blk.kind === 'p' || blk.kind === 'math') {
        const txt = blk.kind === 'math' ? latexToReadableUnicode(blk.latex) : cleanInline(blk.text);
        ctx.font = blk.kind === 'math' ? 'italic 20px "Cambria Math", Georgia, serif' : '19px "Segoe UI", Arial, sans-serif';
        ctx.fillStyle = blk.kind === 'math' ? '#2A1188' : '#0F0E17';
        const lines = wrapCanvasText(ctx, txt, CONTENT_W);
        ensureSpace(lines.length * 26 + 10);
        for (const l of lines) {
          ctx.fillText(l, blk.kind === 'math' ? ML + 28 : ML, y);
          y += 26;
        }
      } else if (blk.kind === 'table') {
        const cols = Math.max(1, blk.headers.length);
        const cw = CONTENT_W / cols;
        const rowH = 36;
        ensureSpace((blk.rows.length + 1) * rowH + 16);
        ctx.fillStyle = '#EDE8FD';
        ctx.fillRect(ML, y - 22, CONTENT_W, rowH);
        ctx.strokeStyle = '#D6CDFF';
        ctx.lineWidth = 1.2;
        ctx.strokeRect(ML, y - 22, CONTENT_W, rowH);
        ctx.fillStyle = '#2A1188';
        ctx.font = 'bold 17px "Segoe UI", Arial, sans-serif';
        blk.headers.forEach((h, ci) => ctx.fillText(cleanInline(h), ML + ci * cw + 12, y + 2));
        y += rowH;
        blk.rows.forEach((r, ri) => {
          if (ri % 2 === 1) {
            ctx.fillStyle = '#F9F8FD';
            ctx.fillRect(ML, y - 22, CONTENT_W, rowH);
          }
          ctx.strokeRect(ML, y - 22, CONTENT_W, rowH);
          ctx.fillStyle = '#0F0E17';
          ctx.font = '17px "Segoe UI", Arial, sans-serif';
          r.forEach((cell, ci) => ctx.fillText(cleanInline(cell), ML + ci * cw + 12, y + 2));
          y += rowH;
        });
        y += 8;
      }
    }

    if (q.questionType === 'multiple_choice' && q.options.length > 0) {
      q.options.forEach((opt, idx) => {
        ensureSpace(30);
        const isCorr = isOptionMatched(opt, idx, q.correctAnswer);
        const prefix =
          doc.exportKind === 'bank' && doc.mode === 'questions_only'
            ? '☐  '
            : (showClos && isCorr)
              ? '✓  '
              : '    ';
        ctx.font = showClos && isCorr ? 'bold 18px "Segoe UI", Arial, sans-serif' : '18px "Segoe UI", Arial, sans-serif';
        ctx.fillStyle = showClos && isCorr ? '#065F4B' : '#0F0E17';
        ctx.fillText(`${prefix}${cleanInline(formatOptionLabel(opt, idx))}`, ML + 18, y);
        y += 26;
      });
    }

    if (doc.exportKind === 'bank' && doc.mode === 'questions_only' && q.questionType !== 'multiple_choice') {
      const cnt = q.questionType === 'short_answer' ? 2 : 4;
      ensureSpace(cnt * 32 + 12);
      ctx.strokeStyle = '#8A84A3';
      ctx.setLineDash([4, 4]);
      for (let li = 0; li < cnt; li++) {
        y += 28;
        ctx.beginPath();
        ctx.moveTo(ML + 8, y);
        ctx.lineTo(W - MR, y);
        ctx.stroke();
      }
      ctx.setLineDash([]);
      y += 14;
    } else if (showClos) {
      const boxLines: string[] = [];
      if (doc.exportKind === 'attempt' && q.studentAnswer) {
        boxLines.push(`Bài làm SV: ${cleanInline(q.studentAnswer)}`);
      }
      if (doc.exportKind === 'attempt' && q.aiFeedback) {
        boxLines.push(`Nhận xét AI: ${cleanInline(q.aiFeedback)}`);
      }
      const ans = q.referenceAnswer || q.correctAnswer;
      if (ans) boxLines.push(`Đáp án chuẩn: ${cleanInline(ans)}`);
      const exp = q.aiRationale || q.explanation;
      if (exp) boxLines.push(`Giải thích: ${cleanInline(exp)}`);

      ctx.font = '17px "Segoe UI", Arial, sans-serif';
      const wrappedBox: string[] = [];
      for (const bl of boxLines) {
        wrappedBox.push(...wrapCanvasText(ctx, bl, CONTENT_W - 36));
      }
      if (wrappedBox.length > 0) {
        const boxH = wrappedBox.length * 24 + 20;
        ensureSpace(boxH + 16);
        ctx.fillStyle = doc.exportKind === 'attempt' ? '#E8F6F2' : '#F6F3FF';
        ctx.fillRect(ML, y - 14, CONTENT_W, boxH);
        ctx.fillStyle = doc.exportKind === 'attempt' ? '#0B7A68' : '#5B34E6';
        ctx.fillRect(ML, y - 14, 6, boxH);
        ctx.fillStyle = '#0F0E17';
        let by = y + 10;
        for (const wl of wrappedBox) {
          ctx.fillText(wl, ML + 20, by);
          by += 24;
        }
        y += boxH + 8;
      }
    }
    y += 18;
  }

  // Footers on every canvas page
  const totalPages = canvases.length;
  const pageData = canvases.map((cv, idx) => {
    const c = cv.getContext('2d')!;
    c.strokeStyle = '#E5E2F0';
    c.lineWidth = 1.5;
    c.beginPath();
    c.moveTo(ML, H - 72);
    c.lineTo(W - MR, H - 72);
    c.stroke();
    c.fillStyle = '#6E6A80';
    c.font = '15px "Segoe UI", Arial, sans-serif';
    c.fillText('Xuất từ hệ thống EduSense Academic AI', ML, H - 44);
    const pgLabel = `Trang ${idx + 1} / ${totalPages}`;
    c.fillText(pgLabel, W - MR - c.measureText(pgLabel).width, H - 44);
    return {
      jpeg: dataUrlToBytes(cv.toDataURL('image/jpeg', 0.92)),
      w: W,
      h: H,
    };
  });

  return packJpegPagesIntoPdf(pageData);
}

// ---------------------------------------------------------------------------
// 5. Public Entrypoints for QuestionBank & PracticeAttempt Mock Exports
// ---------------------------------------------------------------------------

function resolveBankCategoryBadge(bank: PracticeQuestionBankDTO): { badge: string; minutes: number } {
  const preset = (bank.preset_type || '').toLowerCase();
  const btype = (bank.bank_type || '').toLowerCase();
  const nameLow = (bank.name || '').toLowerCase();
  if (preset === 'midterm') return { badge: 'Bài thi thử Giữa kỳ', minutes: 45 };
  if (preset === 'final') return { badge: 'Bài thi thử Cuối kỳ', minutes: 60 };
  if (btype.includes('weak') || nameLow.includes('chương yếu') || nameLow.includes('cá nhân hóa')) {
    return { badge: 'Bộ đề cá nhân hóa chương yếu', minutes: 30 };
  }
  if (preset === 'chapter_review' || btype === 'chapter') {
    return { badge: 'Bài ôn tập theo chương', minutes: 25 };
  }
  return { badge: 'Bộ đề ôn tập cá nhân hóa', minutes: 30 };
}

const QUESTION_TYPE_ORDER: Record<string, number> = {
  multiple_choice: 0,
  short_answer: 1,
  essay: 2,
};

export function buildQuestionBankExportFile(params: {
  bank: PracticeQuestionBankDTO;
  course?: CourseData;
  format: ExportFileFormat;
  mode: QuestionBankExportMode;
}): { blob: Blob; filename: string } {
  const { bank, course, format, mode } = params;
  const rawQuestions = [...(bank.questions || [])].sort(
    (a, b) => (QUESTION_TYPE_ORDER[a.question_type] ?? 99) - (QUESTION_TYPE_ORDER[b.question_type] ?? 99),
  );

  const seenClos: string[] = [];
  const questions: NormalizedExportQuestion[] = rawQuestions.map((q, idx) => {
    const clos = mode === 'with_answers' ? resolveQuestionCloCodes(q, course, idx) : [];
    for (const c of clos) {
      if (!seenClos.includes(c)) seenClos.push(c);
    }
    const opts = Array.isArray(q.options) ? q.options.map((o) => String(o)) : [];
    return {
      index: idx + 1,
      questionType: q.question_type,
      content: q.content,
      options: opts,
      correctAnswer:
        mode === 'with_answers'
          ? (q.correct_answer ?? (opts[0] || 'Theo đáp án chuẩn của học phần.'))
          : null,
      explanation:
        mode === 'with_answers'
          ? (q.explanation ?? 'Đối chiếu trực tiếp kiến thức trọng tâm trong tài liệu bài giảng.')
          : null,
      difficulty: q.difficulty || 'medium',
      taxonomyLevel: q.taxonomy_level || null,
      cloCodes: clos,
      documentName: mode === 'with_answers' ? (q.document_name || null) : null,
      pageNumber: mode === 'with_answers' ? (q.page_number ?? null) : null,
      studentAnswer: null,
      awardedScore: null,
      maxScore: null,
      aiFeedback: null,
      aiRationale: null,
      referenceAnswer: null,
      rubricRows: [],
    };
  });

  const { badge, minutes } = resolveBankCategoryBadge(bank);
  const courseLabel = course
    ? `${course.course_code ? `${course.course_code} — ` : ''}${course.name}`
    : null;

  const docPayload: NormalizedExportDoc = {
    exportKind: 'bank',
    mode,
    categoryBadge: badge,
    title: bank.name,
    courseLabel,
    studentName: null,
    submittedAtLabel: null,
    totalScore10: null,
    percentageLabel: null,
    maxScoreQuestionsCount: null,
    allCloCodes: seenClos,
    suggestedMinutes: Math.max(minutes, questions.length * 2),
    questions,
  };

  const suffix = mode === 'with_answers' ? 'Kem-dap-an' : 'Chi-de-bai';
  const filename = `${sanitizeFileSlug(bank.name)}_${suffix}.${format}`;
  const bytes = format === 'docx' ? buildDocxBytes(docPayload) : buildPdfBytes(docPayload);
  const mime = format === 'docx' ? DOCX_MIME : PDF_MIME;
  return {
    blob: new Blob([bytes.buffer as ArrayBuffer], { type: mime }),
    filename,
  };
}

export function buildAttemptExportFile(params: {
  attempt: AttemptDetailDTO;
  bank?: PracticeQuestionBankDTO;
  course?: CourseData;
  studentName?: string;
  format: ExportFileFormat;
}): { blob: Blob; filename: string } {
  const { attempt, bank, course, studentName, format } = params;
  const rawQuestions = [...(attempt.questions || bank?.questions || [])].sort(
    (a, b) => (QUESTION_TYPE_ORDER[a.question_type] ?? 99) - (QUESTION_TYPE_ORDER[b.question_type] ?? 99),
  );
  const results = attempt.results || [];
  const seenClos: string[] = [];
  let fullScoreCount = 0;

  const questions: NormalizedExportQuestion[] = rawQuestions.map((q, idx) => {
    const r = results.find((item) => item.question_id === q.id);
    const clos = resolveQuestionCloCodes(q, course, idx);
    for (const c of clos) {
      if (!seenClos.includes(c)) seenClos.push(c);
    }
    const maxSc = r?.max_score ?? (q.question_type === 'essay' ? 5 : 2.5);
    const awdSc = r?.score ?? 0;
    if (awdSc >= maxSc && maxSc > 0) fullScoreCount += 1;

    const rubricRows: NormalizedRubricRow[] = Array.isArray(r?.rubric_breakdown)
      ? (r!.rubric_breakdown as RubricCriterionGrade[]).map((rb) => ({
          criterionName: String(rb.criterion_name || 'Tiêu chí đánh giá'),
          awardedPoints: Number(rb.awarded_points ?? 0),
          maxPoints: Number(rb.max_points ?? 0),
          comment: String(rb.comment || ''),
        }))
      : [];

    return {
      index: idx + 1,
      questionType: q.question_type,
      content: q.content,
      options: Array.isArray(q.options) ? q.options.map((o) => String(o)) : [],
      correctAnswer: q.correct_answer || r?.reference_answer || null,
      explanation: q.explanation || null,
      difficulty: q.difficulty || 'medium',
      taxonomyLevel: q.taxonomy_level || null,
      cloCodes: clos,
      documentName: q.document_name || null,
      pageNumber: q.page_number ?? null,
      studentAnswer: r?.answer_text || null,
      awardedScore: awdSc,
      maxScore: maxSc,
      aiFeedback: r?.feedback || null,
      aiRationale: r?.rationale || null,
      referenceAnswer: r?.reference_answer || q.correct_answer || null,
      rubricRows,
    };
  });

  const maxTotal = attempt.max_score || 10;
  const rawTotal = attempt.total_score ?? 0;
  const total10 = maxTotal > 0 ? (rawTotal / maxTotal) * 10 : rawTotal;
  const pct = maxTotal > 0 ? `${Math.round((rawTotal / maxTotal) * 100)}%` : null;
  const courseLabel = course
    ? `${course.course_code ? `${course.course_code} — ` : ''}${course.name}`
    : null;
  const submittedStr = attempt.submitted_at
    ? new Date(attempt.submitted_at).toLocaleString('vi-VN')
    : null;

  const docPayload: NormalizedExportDoc = {
    exportKind: 'attempt',
    mode: 'with_answers',
    categoryBadge: 'Bản xem lại bài đã làm',
    title: `Báo cáo kết quả: ${attempt.bank_name || bank?.name || 'Bài luyện tập'}`,
    courseLabel,
    studentName: studentName || 'Sinh viên EduSense',
    submittedAtLabel: submittedStr,
    totalScore10: total10,
    percentageLabel: pct,
    maxScoreQuestionsCount: `${fullScoreCount} / ${questions.length} câu`,
    allCloCodes: seenClos,
    suggestedMinutes: 30,
    questions,
  };

  const filename = `Xem_lai_${sanitizeFileSlug(attempt.bank_name || 'Bai_lam')}.${format}`;
  const bytes = format === 'docx' ? buildDocxBytes(docPayload) : buildPdfBytes(docPayload);
  const mime = format === 'docx' ? DOCX_MIME : PDF_MIME;
  return {
    blob: new Blob([bytes.buffer as ArrayBuffer], { type: mime }),
    filename,
  };
}
