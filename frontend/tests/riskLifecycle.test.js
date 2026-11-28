import test from 'node:test';
import assert from 'node:assert/strict';

import {
  buildAssessmentPayload,
  buildMethodologyPayload,
} from '../src/services/riskLifecycle.js';

test('methodology payload is draft-only and fixes the validated scoring contract', async () => {
  const payload = buildMethodologyPayload({
    code: ' CTF-RISK ',
    version: ' 1.0 ',
    name: ' Matrice CTF ',
    description: '  Version de travail  ',
  });
  assert.deepEqual(payload, {
    code: 'CTF-RISK',
    version: '1.0',
    name: 'Matrice CTF',
    description: 'Version de travail',
    scale_definition: {
      impact: { min: 1, max: 5 },
      likelihood: { min: 1, max: 5 },
    },
    scoring_rule: { type: 'impact_x_likelihood' },
  });
  assert.equal('status' in payload, false);
});

test('assessment payload omits client score and normalizes optional fields', () => {
  const payload = buildAssessmentPayload({
    methodology_id: 'method-1',
    assessment_kind: 'residual',
    impact: '4',
    likelihood: 2,
    rationale: '  Analyse après mesures  ',
    supersedes_assessment_id: '',
    source_kind: 'direct',
    source_reference: '',
  });
  assert.deepEqual(payload, {
    methodology_id: 'method-1',
    assessment_kind: 'residual',
    impact: 4,
    likelihood: 2,
    rationale: 'Analyse après mesures',
    supersedes_assessment_id: null,
    source_kind: 'direct',
    source_reference: null,
  });
  assert.equal('score' in payload, false);
});

test('evidence references are carried without inventing an identifier', () => {
  const payload = buildAssessmentPayload({
    methodology_id: 'method-2',
    assessment_kind: 'inherent',
    impact: 2,
    likelihood: 3,
    rationale: 'Évaluation sur pièce justificative',
    source_kind: 'evidence_reference',
    source_reference: 'DOC-2026-04',
  });
  assert.equal(payload.source_kind, 'evidence_reference');
  assert.equal(payload.source_reference, 'DOC-2026-04');
});
