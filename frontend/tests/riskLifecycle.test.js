import test from 'node:test';
import assert from 'node:assert/strict';

import {
  buildAssessmentPayload,
  buildMethodologyPayload,
  buildTreatmentProposalPayload,
  buildStatusTransitionPayload,
  buildAcceptanceProposalPayload,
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


test('treatment proposal payload keeps the status server-controlled and de-duplicates action links', () => {
  const payload = buildTreatmentProposalPayload({
    strategy_code: ' MITIGATE ',
    strategy_label: ' Réduction du risque ',
    scope: ' Périmètre SI ',
    rationale: ' Plan documenté ',
    action_ids: ['action-1', 'action-1', 'action-2'],
    source_reference: ' DOC-CTF-01 ',
  });
  assert.deepEqual(payload, {
    strategy_code: 'MITIGATE',
    strategy_label: 'Réduction du risque',
    scope: 'Périmètre SI',
    rationale: 'Plan documenté',
    action_ids: ['action-1', 'action-2'],
    supersedes_decision_id: null,
    source_reference: 'DOC-CTF-01',
  });
  assert.equal('decision_status' in payload, false);
});

test('status transition payload trims the required reason and sends only the target status', () => {
  assert.deepEqual(buildStatusTransitionPayload({ target_status: 'En traitement', reason: '  Plan documenté  ' }), { target_status: 'En traitement', reason: 'Plan documenté' });
});

test('acceptance proposal payload references a residual assessment without implying approval', () => {
  assert.deepEqual(buildAcceptanceProposalPayload({
    residual_assessment_id: 'assessment-1',
    justification: '  Demande motivée  ',
    source_reference: ' DOC-01 ',
  }), {
    residual_assessment_id: 'assessment-1',
    justification: 'Demande motivée',
    source_reference: 'DOC-01',
  });
});
