import { describe, it } from 'node:test';
import assert from 'node:assert';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { AIMarkdown } from '../../components/ui/AIMarkdown';

describe('AIMarkdown Component Rendering Tests', () => {
  it('renders inline math with KaTeX', () => {
    const raw = 'Công thức: $x = 1$ và $$y = 2$$';
    const html = renderToStaticMarkup(React.createElement(AIMarkdown, { content: raw }));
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

    const html = renderToStaticMarkup(React.createElement(AIMarkdown, { content: fixture }));

    // 1. Must render a real HTML table with exactly 3 columns
    const tableMatches = html.match(/<table\b/g);
    assert.strictEqual(tableMatches?.length, 1, 'Must render exactly 1 <table> tag');
    const thMatches = html.match(/<th\b/g);
    assert.strictEqual(thMatches?.length, 3, 'Must render exactly 3 <th> columns');
    assert.ok(html.includes('<thead'), 'Must contain <thead> tag');
    assert.ok(html.includes('<tbody'), 'Must contain <tbody> tag');
    assert.ok(html.includes('<td'), 'Must contain <td> cells');

    // 2. Must not contain raw unparsed table pipes like "| :--- |"
    assert.ok(!html.includes('| :--- |'), 'Must not contain raw table delimiter pipes');

    // 3. Must render KaTeX elements (.katex) for both formulas
    assert.ok(html.includes('katex'), 'Must contain KaTeX rendered markup');
    assert.ok(html.includes('1.44'), 'Must contain 1.44 formula component');
    assert.ok(html.includes('log'), 'Must contain log formula component');
  });

  it('converts alternative delimiters \\( \\) and \\[ \\] to KaTeX math', () => {
    const raw = 'Nghiệm là \\(x = \\alpha + 1\\) và ma trận:\n\\[A = \\begin{pmatrix} 1 & 0 \\\\ 0 & 1 \\end{pmatrix}\\]';
    const html = renderToStaticMarkup(React.createElement(AIMarkdown, { content: raw }));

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

    const html = renderToStaticMarkup(React.createElement(AIMarkdown, { content: tightTable }));
    assert.ok(html.includes('<table'), 'Must render table even when missing blank lines');
    assert.ok(html.includes('katex'), 'Must render math inside table cell');
  });

  it('safely handles syntax errors in LaTeX without crashing (throwOnError: false)', () => {
    // \invalidMacroIsNotDefinedInKatex with mismatched braces
    const brokenMath = 'Công thức hỏng: $\\frac{1}{2$ kết thúc.';
    assert.doesNotThrow(() => {
      const html = renderToStaticMarkup(React.createElement(AIMarkdown, { content: brokenMath }));
      assert.ok(html.length > 0, 'Must produce output without throwing');
    });
  });

  it('renders whole reply wrapped in ```markdown cleanly without raw backticks', () => {
    const wrapped = '```markdown\n# Tiêu đề lớn\n\nNội dung chính với $E = mc^2$\n```';
    const html = renderToStaticMarkup(React.createElement(AIMarkdown, { content: wrapped }));

    assert.ok(html.includes('<h1'), 'Must render as h1');
    assert.ok(!html.includes('```markdown'), 'Must not display ```markdown');
    assert.ok(html.includes('katex'), 'Must render formula inside wrapped markdown');
  });

  it('distinguishes currency signs ($100) from inline math ($x^2$)', () => {
    const mixed = 'Gói Pro giá $100 mỗi tháng. Công thức tính: $x^2 + y^2 = z^2$.';
    const html = renderToStaticMarkup(React.createElement(AIMarkdown, { content: mixed }));

    assert.ok(html.includes('$100'), 'Must preserve currency symbol $100');
    assert.ok(html.includes('katex'), 'Must render math formula with KaTeX');
  });

  it('renders code blocks with language indicator and copy button', () => {
    const codeSnippet = '```typescript\nconst add = (a: number, b: number) => a + b;\n```';
    const html = renderToStaticMarkup(React.createElement(AIMarkdown, { content: codeSnippet }));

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

    const html = renderToStaticMarkup(React.createElement(AIMarkdown, { content: listWithTable }));
    assert.ok(html.includes('<table'), 'Must render table inside list');
    assert.ok(html.includes('AVL'), 'Must render AVL row');
  });

  it('safely handles null and empty string content without throwing', () => {
    const htmlNull = renderToStaticMarkup(React.createElement(AIMarkdown, { content: null }));
    const htmlEmpty = renderToStaticMarkup(React.createElement(AIMarkdown, { content: '' }));

    assert.strictEqual(htmlNull, '');
    assert.strictEqual(htmlEmpty, '');
  });
});
