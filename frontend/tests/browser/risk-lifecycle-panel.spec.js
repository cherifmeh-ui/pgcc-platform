import { test, expect } from '@playwright/test';

test('risk lifecycle panel records draft methodologies without inventing approval', async ({ page }) => {
  const riskId = '7f9a1b0d-4a2e-4b76-9d31-4c4c6b5e8f10';
  const risk = {
    id: riskId,
    ref: 'RISK-E2E-001',
    title: 'Risque de test du cycle GRC',
    description: 'Fixture navigateur',
    threat: 'Menace de test',
    impact: 3,
    likelihood: 2,
    risk_level: 6,
    site: 'Tunis',
    owner_id: null,
    status: 'Ouvert',
    treatment_plan: 'Plan de traitement E2E documenté',
    created_at: '2026-11-28T10:00:00Z',
    updated_at: '2026-11-28T10:00:00Z',
  };
  let methodologies = [{
    id: 'e2e-retired-methodology',
    code: 'LEGACY',
    version: '1.0',
    name: 'Ancienne méthode',
    status: 'retired',
  }];
  let assessments = [{
    id: 'e2e-residual-assessment',
    methodology_id: 'e2e-retired-methodology',
    assessment_kind: 'residual',
    impact: 2,
    likelihood: 2,
    score: 4,
    rationale: 'Évaluation résiduelle existante',
    assessed_at: '2026-11-28T09:00:00Z',
  }];
  let treatmentDecisions = [];
  let acceptanceProposals = [];
  let acceptancePayload = null;
  let statusEvents = [];
  let transitionPayload = null;
  let createdPayload = null;

  await page.route('**/api/v1/**', async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const method = request.method();
    let body = {};

    if (url.pathname === '/api/v1/auth/refresh' && method === 'POST') {
      body = {
        access_token: 'risk-lifecycle-e2e-access',
        user: {
          id: 'e2e-admin',
          email: 'risk-lifecycle-e2e@example.invalid',
          full_name: 'Admin E2E',
          role: 'admin',
        },
      };
    } else if (url.pathname === '/api/v1/me/permissions' && method === 'GET') {
      body = {
        permissions: {
          risks: ['read', 'create', 'update', 'delete', 'assess', 'manage_methodologies', 'propose_treatment', 'propose_acceptance'],
          assets: ['read'],
          actions: ['read'],
          dashboard: ['read'],
        },
      };
    } else if (url.pathname === '/api/v1/risks/' && method === 'GET') {
      body = [risk];
    } else if (url.pathname === '/api/v1/risks/owners' && method === 'GET') {
      body = [];
    } else if (url.pathname === '/api/v1/risks/methodologies' && method === 'GET') {
      body = methodologies;
    } else if (url.pathname === `/api/v1/risks/${riskId}/assessments` && method === 'GET') {
      body = assessments;
    } else if (url.pathname === `/api/v1/risks/${riskId}/acceptances` && method === 'GET') {
      body = acceptanceProposals;
    } else if (url.pathname === `/api/v1/risks/${riskId}/acceptances` && method === 'POST') {
      acceptancePayload = request.postDataJSON();
      const createdAcceptance = {
        id: 'e2e-acceptance-proposal',
        risk_id: riskId,
        ...acceptancePayload,
        acceptance_status: 'proposed',
        proposed_by_id: 'e2e-admin',
        proposed_at: '2026-11-28T10:30:00Z',
      };
      acceptanceProposals = [createdAcceptance];
      body = createdAcceptance;
      await route.fulfill({ status: 201, contentType: 'application/json', body: JSON.stringify(body) });
      return;
    } else if (url.pathname === `/api/v1/risks/${riskId}/treatment-decisions` && method === 'GET') {
      body = treatmentDecisions;
    } else if (url.pathname === `/api/v1/risks/${riskId}/status-history` && method === 'GET') {
      body = statusEvents;
    } else if (url.pathname === `/api/v1/risks/${riskId}/transitions` && method === 'POST') {
      transitionPayload = request.postDataJSON();
      const previous = risk.status;
      risk.status = transitionPayload.target_status;
      const event = {
        id: 'e2e-status-event', risk_id: riskId, from_status: previous,
        to_status: risk.status, reason: transitionPayload.reason,
        actor_id: 'e2e-admin', source_kind: 'transition_api',
        occurred_at: '2026-11-28T10:20:00Z',
      };
      statusEvents = [event, ...statusEvents];
      body = risk;
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
      return;
    } else if (url.pathname === '/api/v1/actions/' && method === 'GET') {
      body = [{ id: 'e2e-action-id', risk_id: riskId, title: 'Action corrective E2E', status: 'À faire', priority: 'Moyenne' }];
    } else if (url.pathname === `/api/v1/risks/${riskId}/treatment-decisions` && method === 'POST') {
      createdPayload = request.postDataJSON();
      const createdTreatment = {
        id: 'e2e-treatment-id',
        risk_id: riskId,
        ...createdPayload,
        decision_status: 'proposed',
        proposed_by_id: 'e2e-admin',
        proposed_at: '2026-11-28T10:10:00Z',
      };
      treatmentDecisions = [createdTreatment];
      body = createdTreatment;
      await route.fulfill({
        status: 201,
        contentType: 'application/json',
        body: JSON.stringify(body),
      });
      return;
    } else if (url.pathname === '/api/v1/risks/methodologies' && method === 'POST') {
      createdPayload = request.postDataJSON();
      const created = {
        id: 'e2e-methodology-id',
        ...createdPayload,
        status: 'draft',
        created_by_id: 'e2e-admin',
        created_at: '2026-11-28T10:05:00Z',
      };
      methodologies = [...methodologies, created];
      body = created;
      await route.fulfill({
        status: 201,
        contentType: 'application/json',
        body: JSON.stringify(body),
      });
      return;
    } else {
      await route.fulfill({
        status: 404,
        contentType: 'application/json',
        body: JSON.stringify({ detail: 'Unexpected E2E API request' }),
      });
      return;
    }

    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(body),
    });
  });

  await page.goto('/risks');
  await expect(page.getByText('RISK-E2E-001')).toBeVisible();
  await page.getByTitle('Évaluations et historique').click();

  const panel = page.getByRole('dialog');
  await expect(panel.getByText('LEGACY · v1.0')).toBeVisible();
  await panel.getByLabel('Code', { exact: true }).fill('CTF-E2E');
  await panel.getByLabel('Version').fill('1.0');
  await panel.getByLabel('Nom').fill('Méthodologie E2E');
  await panel.getByRole('button', { name: 'Enregistrer le brouillon' }).click();

  await expect(panel.getByText('CTF-E2E · v1.0')).toBeVisible();
  await expect(panel.getByText(/Aucune méthodologie active/)).toBeVisible();
  await expect(panel.getByRole('heading', { name: 'Nouvelle évaluation' })).toHaveCount(0);

  expect(createdPayload).toEqual({
    code: 'CTF-E2E',
    version: '1.0',
    name: 'Méthodologie E2E',
    description: null,
    scale_definition: {
      impact: { min: 1, max: 5 },
      likelihood: { min: 1, max: 5 },
    },
    scoring_rule: { type: 'impact_x_likelihood' },
  });
  expect(createdPayload).not.toHaveProperty('status');

  await panel.getByLabel('Code de stratégie').fill('MITIGATE');
  await panel.getByLabel('Libellé').fill('Réduction du risque');
  await panel.getByLabel('Justification').last().fill('Proposition documentée pour le test');
  await panel.getByLabel('Action corrective E2E · À faire').check();
  await panel.getByRole('button', { name: 'Enregistrer la proposition' }).click();
  await expect(panel.getByText('Réduction du risque (MITIGATE)')).toBeVisible();
  expect(createdPayload).toMatchObject({
    strategy_code: 'MITIGATE',
    strategy_label: 'Réduction du risque',
    rationale: 'Proposition documentée pour le test',
    action_ids: ['e2e-action-id'],
    supersedes_decision_id: null,
  });
  expect(createdPayload).not.toHaveProperty('decision_status');

  await panel.getByLabel('Nouveau statut').selectOption('En traitement');
  await panel.getByLabel('Motif obligatoire').fill('Plan documenté mis en œuvre');
  await panel.getByRole('button', { name: 'Enregistrer la transition' }).click();
  await expect(panel.getByText('Ouvert → En traitement')).toBeVisible();
  await expect(panel.getByText(/Origine : workflow de transition/)).toBeVisible();
  await expect(panel.getByLabel('Nouveau statut').locator('option[value="En traitement"]')).toHaveCount(0);
  expect(transitionPayload).toEqual({ target_status: 'En traitement', reason: 'Plan documenté mis en œuvre' });
  expect(transitionPayload.target_status).not.toBe('Accepté');

  await panel.getByLabel('Évaluation résiduelle de référence').selectOption('e2e-residual-assessment');
  await panel.getByLabel('Justification de la demande').fill('Le risque résiduel est soumis à décision de l’autorité compétente.');
  await panel.getByRole('button', { name: 'Soumettre la demande d’acceptation' }).click();
  await expect(panel.getByText('Proposée · en attente')).toBeVisible();
  expect(acceptancePayload).toEqual({
    residual_assessment_id: 'e2e-residual-assessment',
    justification: 'Le risque résiduel est soumis à décision de l’autorité compétente.',
    source_reference: null,
  });
  expect(acceptancePayload).not.toHaveProperty('acceptance_status');
  expect(acceptancePayload).not.toHaveProperty('approved_by_id');
});
