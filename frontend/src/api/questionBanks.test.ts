import test from 'node:test';
import assert from 'node:assert/strict';
import { extractBankIdFromJob } from './questionBanks';

test('extractBankIdFromJob reads bank_id from backend JobDTO.result_payload', () => {
  const bankId = extractBankIdFromJob({
    result_payload: { bank_id: 'bank-456' },
  });
  assert.equal(bankId, 'bank-456');
});

test('extractBankIdFromJob falls back to legacy result.bank_id when result_payload is absent', () => {
  const bankId = extractBankIdFromJob({
    result: { bank_id: 'bank-legacy' },
  });
  assert.equal(bankId, 'bank-legacy');
});
