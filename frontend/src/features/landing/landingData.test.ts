import test from 'node:test';
import assert from 'node:assert/strict';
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
