import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { renderAIMarkdownHtml } from './renderAIMarkdown';

describe('renderAIMarkdownHtml XSS link sanitization', () => {
  it('strips javascript:, data:, and obfuscated protocols from AI links', () => {
    const html = renderAIMarkdownHtml(
      '[Click](javascript:alert(1)) [Data](data:text/html,<script>alert(1)</script>) [Obf](  JaVaScRiPt:alert(2))',
    );
    assert.ok(!html.toLowerCase().includes('javascript:'), `Unexpected javascript: URI in ${html}`);
    assert.ok(!html.toLowerCase().includes('data:text/html'), `Unexpected data: URI in ${html}`);
    assert.ok(!html.includes('href="javascript'), `Unexpected href in ${html}`);
  });

  it('strips javascript: links in user messages too', () => {
    const html = renderAIMarkdownHtml('[Bad](javascript:alert(1))', { isUser: true });
    assert.ok(!html.toLowerCase().includes('javascript:'), `Unexpected javascript: URI in ${html}`);
  });

  it('preserves safe https, mailto, and relative links', () => {
    const html = renderAIMarkdownHtml(
      '[Docs](https://example.com/guide) [Mail](mailto:hi@example.com) [Anchor](#sec-1)',
    );
    assert.ok(html.includes('href="https://example.com/guide"'));
    assert.ok(html.includes('href="mailto:hi@example.com"'));
    assert.ok(html.includes('href="#sec-1"'));
    assert.ok(html.includes('rel="noopener noreferrer"'));
  });
});
