import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {
  buildDraftStorageKey,
  clearPracticeDraft,
  loadPracticeDraft,
  pruneExpiredDrafts,
  savePracticeDraft,
  type StorageLike,
} from './draftStorage';
import { parseContentDispositionFilename } from '../../api/downloadBlob';

class MemoryStorage implements StorageLike {
  private map = new Map<string, string>();

  get length(): number {
    return this.map.size;
  }

  key(index: number): string | null {
    return Array.from(this.map.keys())[index] ?? null;
  }

  getItem(key: string): string | null {
    return this.map.get(key) ?? null;
  }

  setItem(key: string, value: string): void {
    this.map.set(key, value);
  }

  removeItem(key: string): void {
    this.map.delete(key);
  }
}

describe('T-M02: Practice draft storage & export Content-Disposition parser', () => {
  it('saves, loads, isolates per user_id + attemptId, and clears drafts without anonymous key', () => {
    const storage = new MemoryStorage();
    const now = 1_700_000_000_000;

    // Missing userId or attemptId must be rejected cleanly
    assert.equal(savePracticeDraft('', 'att-1', { q1: 'A' }, now, storage), false);
    assert.equal(savePracticeDraft(null, 'att-1', { q1: 'A' }, now, storage), false);
    assert.equal(savePracticeDraft('user-1', '', { q1: 'A' }, now, storage), false);
    assert.equal(storage.length, 0);

    // Save drafts for two different users on the same attempt id
    assert.equal(savePracticeDraft('user-1', 'att-1', { q1: 'A', q2: 'text' }, now, storage), true);
    assert.equal(savePracticeDraft('user-2', 'att-1', { q1: 'B' }, now, storage), true);

    assert.equal(buildDraftStorageKey('user-1', 'att-1'), 'edusense:practice_draft:user-1:att-1');
    assert.deepEqual(loadPracticeDraft('user-1', 'att-1', now + 1000, storage), {
      q1: 'A',
      q2: 'text',
    });
    assert.deepEqual(loadPracticeDraft('user-2', 'att-1', now + 1000, storage), { q1: 'B' });

    // Clearing user-1 draft must not touch user-2 draft
    clearPracticeDraft('user-1', 'att-1', storage);
    assert.equal(loadPracticeDraft('user-1', 'att-1', now + 2000, storage), null);
    assert.deepEqual(loadPracticeDraft('user-2', 'att-1', now + 2000, storage), { q1: 'B' });
  });

  it('prunes drafts older than 7 days and corrupted entries while preserving fresh and unrelated keys', () => {
    const storage = new MemoryStorage();
    const dayMs = 24 * 60 * 60 * 1000;
    const base = 1_700_000_000_000;

    storage.setItem('other:key', 'keep-me');
    savePracticeDraft('user-1', 'old-att', { q1: 'A' }, base, storage);
    savePracticeDraft('user-1', 'fresh-att', { q1: 'C' }, base + 5 * dayMs, storage);
    storage.setItem(buildDraftStorageKey('user-1', 'corrupt-att'), '{not-json');

    const pruned = pruneExpiredDrafts(base + 8 * dayMs, storage);
    assert.equal(pruned, 2);
    assert.equal(storage.getItem('other:key'), 'keep-me');
    assert.equal(loadPracticeDraft('user-1', 'old-att', base + 8 * dayMs, storage), null);
    assert.deepEqual(loadPracticeDraft('user-1', 'fresh-att', base + 8 * dayMs, storage), {
      q1: 'C',
    });
  });

  it('parses RFC 5987 UTF-8 Vietnamese filenames and falls back to ASCII / default', () => {
    const headerUtf8 =
      "attachment; filename=\"de-thi.pdf\"; filename*=UTF-8''%C4%90%E1%BB%81%20%C3%B4n%20t%E1%BA%ADp%20Ch%C6%B0%C6%A1ng%201.pdf";
    assert.equal(
      parseContentDispositionFilename(headerUtf8, 'fallback.pdf'),
      'Đề ôn tập Chương 1.pdf',
    );

    const headerAscii = 'attachment; filename="attempt-report.docx"';
    assert.equal(
      parseContentDispositionFilename(headerAscii, 'fallback.docx'),
      'attempt-report.docx',
    );

    assert.equal(parseContentDispositionFilename(null, 'fallback.pdf'), 'fallback.pdf');
    assert.equal(parseContentDispositionFilename('', 'fallback.pdf'), 'fallback.pdf');
  });

  it('verifies T-M02 PracticeAttemptPage and PracticePage upgrade markers', () => {
    const attemptSrc = fs.readFileSync(
      path.resolve(process.cwd(), 'src/features/practice/PracticeAttemptPage.vue'),
      'utf8',
    );
    assert.ok(attemptSrc.includes("status === 'pending_regrade'"));
    assert.ok(attemptSrc.includes('Chấm lại câu tự luận'));
    assert.ok(attemptSrc.includes('ExportButtons'));
    assert.ok(attemptSrc.includes('WeaknessRemediationCard'));
    assert.ok(attemptSrc.includes('savePracticeDraft'));
    assert.ok(attemptSrc.includes("padStart(2, '0')"));

    const practiceSrc = fs.readFileSync(
      path.resolve(process.cwd(), 'src/features/practice/PracticePage.vue'),
      'utf8',
    );
    assert.ok(practiceSrc.includes('weakness_70_30'));
    assert.ok(practiceSrc.includes('ExportButtons'));
    assert.ok(practiceSrc.includes('Math.floor'));
    assert.ok(practiceSrc.includes('startingBankId'));
  });
});
