/** Pure payload helpers for the risk lifecycle UI. */
export function buildMethodologyPayload({ code, version, name, description = '' }) {
  // Publication status is server-controlled; the UI can only create drafts.
  return {
    code: String(code || '').trim(),
    version: String(version || '').trim(),
    name: String(name || '').trim(),
    description: String(description || '').trim() || null,
    scale_definition: {
      impact: { min: 1, max: 5 },
      likelihood: { min: 1, max: 5 },
    },
    scoring_rule: { type: 'impact_x_likelihood' },
  };
}

export function buildAssessmentPayload(form) {
  // Never accept or send a client-calculated score.
  return {
    methodology_id: form.methodology_id,
    assessment_kind: form.assessment_kind,
    impact: Number(form.impact),
    likelihood: Number(form.likelihood),
    rationale: String(form.rationale || '').trim(),
    supersedes_assessment_id: form.supersedes_assessment_id || null,
    source_kind: form.source_kind || 'direct',
    source_reference: String(form.source_reference || '').trim() || null,
  };
}


export function buildTreatmentProposalPayload(form) {
  return {
    strategy_code: String(form.strategy_code || '').trim(),
    strategy_label: String(form.strategy_label || '').trim(),
    scope: String(form.scope || '').trim() || null,
    rationale: String(form.rationale || '').trim(),
    action_ids: Array.isArray(form.action_ids) ? [...new Set(form.action_ids)] : [],
    supersedes_decision_id: null,
    source_reference: String(form.source_reference || '').trim() || null,
  };
}


export function buildStatusTransitionPayload({ target_status, reason }) {
  return { target_status, reason: String(reason || '').trim() };
}


export function buildAcceptanceProposalPayload({ residual_assessment_id, justification, source_reference = '' }) {
  return {
    residual_assessment_id,
    justification: String(justification || '').trim(),
    source_reference: String(source_reference || '').trim() || null,
  };
}
