import { describe, it } from 'node:test';
import assert from 'node:assert';
import { renderAIMarkdownHtml } from '../../lib/renderAIMarkdown';

describe('AIMarkdown Component Rendering Tests', () => {
  it('renders inline math with KaTeX', () => {
    const raw = 'Công thức: $x = 1$ và $$y = 2$$';
    const html = renderAIMarkdownHtml(raw);
    assert.ok(html.includes('katex'), 'Must contain katex in math html');
  });

  it('renders a full GFM table with KaTeX math formula (Real AVL Fixture)', () => {
    const fixture = [
      '**So sánh Cây AVL và Cây Đỏ-Đen**',
      '',
      '| Đặc điểm | Cây AVL | Cây Đỏ-Đen |',
      '| :--- | :--- | :--- |',
      '| **Chiều cao** | Thấp hơn (xấp xỉ $1.44 \\log n$). | Cao hơn (tối đa $2 \\log(n+1)$). |',
      '| **Tốc độ Tìm kiếm** | **Nhanh hơn** vì cây cân bằng. | Chậm hơn một chút. |',
    ].join('\n');

    const html = renderAIMarkdownHtml(fixture);

    const tableMatches = html.match(/<table\b/g);
    assert.strictEqual(tableMatches?.length, 1, 'Must render exactly 1 <table> tag');
    const thMatches = html.match(/<th\b/g);
    assert.strictEqual(thMatches?.length, 3, 'Must render exactly 3 <th> columns');
    assert.ok(html.includes('<thead'), 'Must contain <thead> tag');
    assert.ok(html.includes('<tbody'), 'Must contain <tbody> tag');
    assert.ok(html.includes('<td'), 'Must contain <td> cells');

    assert.ok(!html.includes('| :--- |'), 'Must not contain raw table delimiter pipes');

    assert.ok(html.includes('katex'), 'Must contain KaTeX rendered markup');
    assert.ok(html.includes('1.44'), 'Must contain 1.44 formula component');
    assert.ok(html.includes('log'), 'Must contain log formula component');
  });

  it('converts alternative delimiters \\( \\) and \\[ \\] to KaTeX math', () => {
    const raw = 'Nghiệm là \\(x = \\alpha + 1\\) và ma trận:\n\\[A = \\begin{pmatrix} 1 & 0 \\\\ 0 & 1 \\end{pmatrix}\\]';
    const html = renderAIMarkdownHtml(raw);

    assert.ok(html.includes('katex'), 'Must render KaTeX elements');
    assert.ok(!html.includes('\\('), 'Must not leave raw \\(');
    assert.ok(!html.includes('\\['), 'Must not leave raw \\[');
  });

  it('renders table even when preceding and trailing blank lines are missing', () => {
    const tightTable =
      'Đoạn văn trước\n' +
      '| Tên | Giá trị |\n' +
      '| :--- | :--- |\n' +
      '| Mục 1 | $O(1)$ |\n' +
      'Đoạn văn sau';

    const html = renderAIMarkdownHtml(tightTable);
    assert.ok(html.includes('<table'), 'Must render table even when missing blank lines');
    assert.ok(html.includes('katex'), 'Must render math inside table cell');
  });

  it('safely handles syntax errors in LaTeX without crashing (throwOnError: false)', () => {
    const brokenMath = 'Công thức hỏng: $\\frac{1}{2$ kết thúc.';
    assert.doesNotThrow(() => {
      const html = renderAIMarkdownHtml(brokenMath);
      assert.ok(html.length > 0, 'Must produce output without throwing');
    });
  });

  it('renders whole reply wrapped in ```markdown cleanly without raw backticks', () => {
    const wrapped = '```markdown\n# Tiêu đề lớn\n\nNội dung chính với $E = mc^2$\n```';
    const html = renderAIMarkdownHtml(wrapped);

    assert.ok(html.includes('<h1'), 'Must render as h1');
    assert.ok(!html.includes('```markdown'), 'Must not display ```markdown');
    assert.ok(html.includes('katex'), 'Must render formula inside wrapped markdown');
  });

  it('distinguishes currency signs ($100) from inline math ($x^2$)', () => {
    const mixed = 'Gói Pro giá $100 mỗi tháng. Công thức tính: $x^2 + y^2 = z^2$.';
    const html = renderAIMarkdownHtml(mixed);

    assert.ok(html.includes('$100'), 'Must preserve currency symbol $100');
    assert.ok(html.includes('katex'), 'Must render math formula with KaTeX');
  });

  it('renders code blocks with language indicator and copy button', () => {
    const codeSnippet = '```typescript\nconst add = (a: number, b: number) => a + b;\n```';
    const html = renderAIMarkdownHtml(codeSnippet);

    assert.ok(html.toLowerCase().includes('typescript'), 'Must show language badge');
    assert.ok(html.includes('Sao chép'), 'Must have copy button');
    assert.ok(html.includes('const add ='), 'Must contain code snippet');
  });

  it('renders a table inside a bulleted list', () => {
    const listWithTable = [
      '* Điểm cần lưu ý:',
      '',
      '  | Loại cây | Cân bằng |',
      '  | :--- | :--- |',
      '  | AVL | Khắt khe |',
      '  | Đỏ-Đen | Tương đối |',
    ].join('\n');

    const html = renderAIMarkdownHtml(listWithTable);
    assert.ok(html.includes('<table'), 'Must render table inside list');
    assert.ok(html.includes('AVL'), 'Must render AVL row');
  });

  it('safely handles null and empty string content without throwing', () => {
    const htmlNull = renderAIMarkdownHtml(null);
    const htmlEmpty = renderAIMarkdownHtml('');

    assert.strictEqual(htmlNull, '');
    assert.strictEqual(htmlEmpty, '');
  });

  it('does not render raw HTML tags when allowDangerousHtml is disabled', () => {
    const xss = 'An toàn <script>alert(1)</script> và <img src=x onerror=alert(1)>';
    const html = renderAIMarkdownHtml(xss);
    assert.ok(!html.includes('<script>'), 'Must not render raw <script> tag');
    assert.ok(!html.includes('<img '), 'Must not render raw <img> tag');
  });
});
