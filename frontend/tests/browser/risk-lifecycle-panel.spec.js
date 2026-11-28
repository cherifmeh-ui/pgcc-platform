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
    treatment_plan: null,
    created_at: '2026-11-28T10:00:00Z',
    updated_at: '2026-11-28T10:00:00Z',
  };
  let methodologies = [];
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
          risks: ['read', 'create', 'update', 'delete', 'assess', 'manage_methodologies'],
          assets: ['read'],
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
      body = [];
    } else if (url.pathname === '/api/v1/risks/methodologies' && method === 'POST') {
      createdPayload = request.postDataJSON();
      const created = {
        id: 'e2e-methodology-id',
        ...createdPayload,
        status: 'draft',
        created_by_id: 'e2e-admin',
        created_at: '2026-11-28T10:05:00Z',
      };
      methodologies = [created];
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
  await expect(panel.getByText('Aucune méthodologie enregistrée.')).toBeVisible();
  await panel.getByLabel('Code').fill('CTF-E2E');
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
});
