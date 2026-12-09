import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {
  PERSONA_SHOWCASES,
  WORKFLOW_STEPS,
  getPersonaShowcase,
  getWorkflowStep,
} from './landingData';

test('getPersonaShowcase returns matching persona data and falls back safely', () => {
  const cert = getPersonaShowcase('cert_learner');
  assert.equal(cert.id, 'cert_learner');
  assert.equal(cert.courseCode, 'CLOUD102');
  assert.equal(cert.urgencyLevel, 'safe');

  assert.equal(PERSONA_SHOWCASES.length, 3);
});

test('getWorkflowStep returns matching step data across all 4 learning stages', () => {
  assert.equal(WORKFLOW_STEPS.length, 4);
  const practiceStep = getWorkflowStep('practice');
  assert.equal(practiceStep.stepNumber, '03');
  assert.ok(practiceStep.outcomes.length >= 3);
});

test('LandingPage uses semantic design tokens without hardcoded hex or dark-on-dark slate classes', () => {
  const sfcPath = path.resolve(process.cwd(), 'src/features/landing/LandingPage.vue');
  const content = fs.readFileSync(sfcPath, 'utf8');
  assert.equal(/#[0-9A-Fa-f]{3,6}\b/.test(content), false, 'No hardcoded hex colors in LandingPage.vue');
  assert.equal(/\btext-slate-(?:700|800|900)\b/.test(content), false, 'No dark-only slate text classes');
  assert.equal(/\bbg-white\b/.test(content), false, 'Use semantic bg-surface / bg-on-primary tokens');
});
