import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {
  budgetBarTone,
  computeBudgetPercent,
  formatFeatureLabel,
  formatTokenCount,
  formatUsdCost,
} from './usageFormat';

function readSrc(rel: string): string {
  return fs.readFileSync(path.resolve(process.cwd(), 'src', rel), 'utf8');
}

describe('T-M07 Token usage panel (YC 3, Audit #45)', () => {
  it('computes budget percent safely (clamped, invalid budget -> 0)', () => {
    assert.equal(computeBudgetPercent(50_000, 100_000), 50);
    assert.equal(computeBudgetPercent(99_809, 100_000), 100);
    assert.equal(computeBudgetPercent(500_000, 100_000), 100);
    assert.equal(computeBudgetPercent(10, 0), 0);
    assert.equal(computeBudgetPercent(Number.NaN, 100), 0);
    assert.equal(computeBudgetPercent(-5, 100), 0);
  });

  it('picks bar tone by thresholds', () => {
    assert.equal(budgetBarTone(10), 'success');
    assert.equal(budgetBarTone(70), 'warning');
    assert.equal(budgetBarTone(90), 'error');
  });

  it('formats cost, tokens, and labels', () => {
    assert.equal(formatUsdCost(0), '$0.00');
    assert.equal(formatUsdCost(0.0004), '$0.0004');
    assert.equal(formatUsdCost(1.234), '$1.23');
    assert.equal(formatUsdCost(Number.NaN), '$0.00');
    assert.equal(formatTokenCount(-3), '0');
    assert.equal(formatFeatureLabel('rag'), 'Hỏi đáp giáo trình (RAG)');
    assert.equal(formatFeatureLabel('some_new_feature'), 'some new feature');
  });

  it('lazy-mounts TokenUsagePanel only on the usage tab and keeps the default tab API-free', () => {
    const page = readSrc('features/settings/SettingsPage.vue');
    assert.ok(page.includes("v-if=\"activeSection === 'usage'\""));
    assert.ok(page.includes('<TokenUsagePanel'));
    assert.ok(page.includes(": 'security'"), 'default tab stays security');
    assert.ok(!page.includes('getUsageSummary'), 'SettingsPage itself must not fetch usage');

    const panel = readSrc('features/settings/components/TokenUsagePanel.vue');
    assert.ok(panel.includes('getUsageSummary'));
    assert.ok(panel.includes('refetch()'), 'error state must offer retry');
    assert.ok(panel.includes('data.total_tokens'), 'shows 30-day total tokens');
    assert.ok(!panel.includes('Token vào'), 'no separate prompt token card');
    assert.ok(!panel.includes('Token ra'), 'no separate completion token card');
    assert.ok(!panel.includes('Theo nhà cung cấp'), 'no provider breakdown table');
    assert.ok(!panel.includes('Ollama'), 'no helper caption under daily budget');
    assert.ok(!/#[0-9a-fA-F]{3,8}\b/.test(panel), 'no hard-coded hex colors');
  });
});
