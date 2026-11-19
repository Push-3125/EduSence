import { describe, it } from 'node:test';
import assert from 'node:assert';

// Kiểm tra logic bóc tách và làm sạch markdown thô
describe('FormattedMessage clean & formatting logic', () => {
  it('correctly matches and identifies **bold** blocks without leaving raw asterisks', () => {
    const raw = 'Chào bạn, môn học **Tư tưởng Hồ Chí Minh (Mã môn: POS 361)** bao gồm:';
    const parts = raw.split(/(\*\*[\s\S]*?\*\*|`[^`]+`|\*[^*]+?\*)/g);

    assert.strictEqual(parts.length, 3);
    assert.strictEqual(parts[0], 'Chào bạn, môn học ');
    assert.strictEqual(parts[1], '**Tư tưởng Hồ Chí Minh (Mã môn: POS 361)**');
    assert.strictEqual(parts[2], ' bao gồm:');

    // Bold extract
    const inner = parts[1].slice(2, -2).trim();
    assert.strictEqual(inner, 'Tư tưởng Hồ Chí Minh (Mã môn: POS 361)');
  });

  it('strips leftover raw asterisks safely from plain text parts', () => {
    const corrupted = 'Đây là đoạn text có ** dấu sao đơn độc';
    const cleaned = corrupted.replace(/\*\*/g, '');
    assert.strictEqual(cleaned, 'Đây là đoạn text có  dấu sao đơn độc');
    assert.ok(!cleaned.includes('**'));
  });

  it('parses numbered list prefixes correctly', () => {
    const line = '1. **Chương 1:** Khái niệm, đối tượng, phương pháp';
    const match = line.match(/^(\d+)\.\s+([\s\S]+)$/);
    assert.ok(match);
    assert.strictEqual(match[1], '1');
    assert.strictEqual(match[2], '**Chương 1:** Khái niệm, đối tượng, phương pháp');
  });

  it('parses bullet points correctly', () => {
    const line = '* **Chương 2:** Cơ sở hình thành tư tưởng';
    const match = line.match(/^[\*\-]\s+([\s\S]+)$/);
    assert.ok(match);
    assert.strictEqual(match[1], '**Chương 2:** Cơ sở hình thành tư tưởng');
  });
});
