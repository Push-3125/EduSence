import { describe, it } from 'node:test';
import assert from 'node:assert';
import {
  normalizeAIMarkdown,
  ensureTableBlankLines,
  protectCurrencySymbols,
  normalizeLineBreaksAndLists,
} from './normalizeAIMarkdown';

describe('normalizeAIMarkdown utility tests', () => {
  it('converts \\( ... \\) into $ ... $ and \\[ ... \\] into $$ ... $$', () => {
    const raw = 'Phương trình: \\(ax^2 + bx + c = 0\\) và nghiệm là:\n\\[x = \\frac{-b \\pm \\sqrt{\\Delta}}{2a}\\]';
    const normalized = normalizeAIMarkdown(raw);

    assert.ok(normalized.includes('$ax^2 + bx + c = 0$'), 'Inline math delimiter converted');
    assert.ok(normalized.includes('$$'), 'Display math delimiter converted to $$');
    assert.ok(!normalized.includes('\\('));
    assert.ok(!normalized.includes('\\['));
  });

  it('ensures blank lines before and after tables when missing', () => {
    const inputWithoutBlankLines =
      'Đoạn văn giới thiệu về bảng:\n' +
      '| Cột A | Cột B |\n' +
      '| :--- | :--- |\n' +
      '| Dữ liệu 1 | Dữ liệu 2 |\n' +
      'Đoạn văn kết luận ngay sau bảng.';

    const normalized = ensureTableBlankLines(inputWithoutBlankLines);
    assert.ok(
      normalized.includes('Đoạn văn giới thiệu về bảng:\n\n| Cột A | Cột B |'),
      'Should insert blank line before table'
    );
    assert.ok(
      normalized.includes('| Dữ liệu 1 | Dữ liệu 2 |\n\nĐoạn văn kết luận ngay sau bảng.'),
      'Should insert blank line after table'
    );
  });

  it('strips whole-response code fences (```markdown or ```md)', () => {
    const wrapped = '```markdown\n# Tiêu đề bài học\n\nNội dung bài viết ở đây.\n```';
    const normalized = normalizeAIMarkdown(wrapped);

    assert.strictEqual(normalized, '# Tiêu đề bài học\n\nNội dung bài viết ở đây.');
    assert.ok(!normalized.startsWith('```markdown'));
    assert.ok(!normalized.endsWith('```'));
  });

  it('protects standalone currency signs without altering valid math formulas', () => {
    const textWithCurrency = 'Gói Pro có giá $100 hoặc $200 mỗi năm.';
    const protectedText = protectCurrencySymbols(textWithCurrency);

    assert.ok(protectedText.includes('\\$100'), 'Currency $100 should be escaped');
    assert.ok(protectedText.includes('\\$200'), 'Currency $200 should be escaped');
  });

  it('preserves code blocks intact without modifying LaTeX or pipes inside', () => {
    const rawWithCode =
      'Đoạn mã ví dụ:\n' +
      '```python\n' +
      '# Code block contains pipes and LaTeX-like syntax\n' +
      'a = [1 | 2]\n' +
      'print("\\[not_math\\] and \\(also_not_math\\)")\n' +
      '```\n' +
      'Bên ngoài là công thức: \\(E = mc^2\\)';

    const normalized = normalizeAIMarkdown(rawWithCode);

    assert.ok(normalized.includes('print("\\[not_math\\] and \\(also_not_math\\)")'), 'Code block contents must be preserved exactly');
    assert.ok(normalized.includes('a = [1 | 2]'), 'Pipes in code block must be preserved');
    assert.ok(normalized.includes('$E = mc^2$'), 'Outer math must be converted');
  });

  it('preserves inline code intact without modifying LaTeX delimiters inside', () => {
    const raw = 'Sử dụng lệnh `git checkout -b fix/test` và `\\(inline_code\\)` sau đó tính \\(x + 1\\).';
    const normalized = normalizeAIMarkdown(raw);

    assert.ok(normalized.includes('`\\(inline_code\\)`'), 'Inline code must remain intact');
    assert.ok(normalized.includes('$x + 1$'), 'Outer inline formula converted');
  });

  it('normalizes \\r\\n line breaks into \\n', () => {
    const crlfText = 'Dòng 1\r\nDòng 2\r\nDòng 3';
    const normalized = normalizeAIMarkdown(crlfText);

    assert.strictEqual(normalized, 'Dòng 1\nDòng 2\nDòng 3');
    assert.ok(!normalized.includes('\r'));
  });

  it('handles active streaming by gracefully closing unclosed display math', () => {
    const streamingText = 'Phương trình đang được sinh ra:\n$$\nx = \\frac{1}{2}';
    const normalized = normalizeAIMarkdown(streamingText, { isStreaming: true });

    assert.ok(normalized.endsWith('$$\n'), 'Should close unclosed $$ during streaming');
  });

  it('correctly handles the real AVL and Red-Black tree fixture', () => {
    const avlFixture =
      '**So sánh Cây AVL và Cây Đỏ-Đen**\n\n' +
      '| Đặc điểm | Cây AVL | Cây Đỏ-Đen |\n' +
      '| :--- | :--- | :--- |\n' +
      '| **Chiều cao** | Thấp hơn (xấp xỉ $1.44 \\log n$). | Cao hơn (tối đa $2 \\log(n+1)$). |\n' +
      '| **Tốc độ Tìm kiếm** | **Nhanh hơn** vì cây cân bằng. | Chậm hơn một chút. |';

    const normalized = normalizeAIMarkdown(avlFixture);

    // Bảng và công thức phải được bảo toàn nguyên vẹn với định dạng chuẩn
    assert.ok(normalized.includes('| Đặc điểm | Cây AVL | Cây Đỏ-Đen |'));
    assert.ok(normalized.includes('$1.44 \\log n$'));
    assert.ok(normalized.includes('$2 \\log(n+1)$'));
  });

  it('splits inline bullets inside blockquotes into distinct list items', () => {
    const rawQuote =
      '> Change Advocate • To sell senior management, you need to appeal to their reason. • Typically you have to build an economic case for process improvement. • How much have similar process improvement efforts cost in similar organizations?';
    const normalized = normalizeAIMarkdown(rawQuote);

    assert.ok(normalized.includes('> Change Advocate\n>\n> - To sell senior management'));
    assert.ok(normalized.includes('> - Typically you have to build'));
    assert.ok(normalized.includes('> - How much have similar process'));
    assert.ok(!normalized.includes('•'));
  });

  it('converts non-standard bullet glyphs (•, ▪, ) and strips copyright footers in citations', () => {
    const rawSlideCitation =
      '> Key Points\n' +
      '> • First point of interest\n' +
      '> ▪ Second point of interest\n' +
      '> © 2014 CMU-ISR\n' +
      '> 11';
    const normalized = normalizeLineBreaksAndLists(rawSlideCitation);

    assert.ok(normalized.includes('> - First point of interest'));
    assert.ok(normalized.includes('> - Second point of interest'));
    assert.ok(!normalized.includes('© 2014 CMU-ISR'));
    assert.ok(!normalized.includes('11'));
  });

  it('splits inline numbered lists into distinct numbered lines', () => {
    const rawNumbered = 'Các bước: 1. Đọc tài liệu 2. Viết mã nguồn 3. Kiểm thử';
    const normalized = normalizeAIMarkdown(rawNumbered);

    assert.ok(normalized.includes('1. Đọc tài liệu'));
    assert.ok(normalized.includes('\n2. Viết mã nguồn'));
    assert.ok(normalized.includes('\n3. Kiểm thử'));
  });
});
