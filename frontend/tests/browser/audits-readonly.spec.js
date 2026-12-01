import { test, expect } from '@playwright/test';

test('audit workspace is read-only when the backend grants only audit read permission', async ({ page }) => {
  let mutationRequests = 0;

  await page.route('**/api/v1/**', async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const method = request.method();
    let body = {};

    if (url.pathname === '/api/v1/auth/refresh' && method === 'POST') {
      body = {
        access_token: 'audit-readonly-e2e-access',
        user: {
          id: 'audit-e2e-auditor',
          email: 'auditor-e2e@example.invalid',
          full_name: 'Auditeur E2E',
          role: 'auditor',
        },
      };
    } else if (url.pathname === '/api/v1/me/permissions' && method === 'GET') {
      body = { permissions: { audits: ['read'], dashboard: ['read'] } };
    } else if (url.pathname === '/api/v1/audits/programs' && method === 'GET') {
      body = [{
        id: 'readonly-program',
        code: 'AUD-READ-01',
        title: 'Programme consultable',
        description: null,
        period_start: null,
        period_end: null,
        status: 'draft',
        created_by_id: 'audit-e2e-admin',
        created_at: '2026-11-29T09:00:00Z',
        updated_at: '2026-11-29T09:00:00Z',
      }];
    } else if (url.pathname === '/api/v1/audits/engagements' && method === 'GET') {
      body = [];
    } else if (method !== 'GET') {
      mutationRequests += 1;
      await route.fulfill({
        status: 403,
        contentType: 'application/json',
        body: JSON.stringify({ detail: 'Permission insuffisante' }),
      });
      return;
    } else {
      await route.fulfill({
        status: 404,
        contentType: 'application/json',
        body: JSON.stringify({ detail: 'Unexpected read-only E2E API request' }),
      });
      return;
    }

    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
  });

  await page.goto('/audits');
  await expect(page.getByRole('heading', { name: 'Audit & missions' })).toBeVisible();
  await expect(page.getByText('Programme consultable')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Créer le programme' })).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Créer la mission' })).toHaveCount(0);
  expect(mutationRequests).toBe(0);
});
