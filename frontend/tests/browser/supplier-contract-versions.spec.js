import { test, expect } from '@playwright/test';

test('supplier contract view exposes immutable version snapshots and provenance', async ({ page }) => {
  const supplierId = 'e2e-supplier-0039';
  const contractId = 'e2e-contract-0039';
  const supplier = {
    id: supplierId,
    code: 'SUP-E2E-0039',
    legal_name: 'Fournisseur de test contrat',
    trade_name: null,
    country: 'Tunisie',
    service_category: 'Maintenance',
    description: null,
    business_owner_id: null,
    direction: 'DI',
    criticality: 'Élevée',
    dependency_level: 'Moyenne',
    data_categories: null,
    hosting_location: null,
    uses_subprocessors: false,
    status: 'Approuvé',
    archived_at: null,
    created_at: '2026-11-28T10:00:00Z',
    updated_at: '2026-11-28T10:00:00Z',
  };
  const contract = {
    id: contractId,
    supplier_id: supplierId,
    reference: 'CTF-CTR-0039',
    title: 'Contrat de maintenance',
    contract_type: 'Maintenance',
    description: null,
    start_date: '2026-01-01',
    end_date: '2027-12-31',
    notice_period_days: 90,
    auto_renew: false,
    status: 'Actif',
    internal_owner_id: null,
    document_id: null,
    clause_confidentiality: true,
    clause_incident_notification: true,
    clause_audit_right: false,
    clause_business_continuity: false,
    clause_reversibility: false,
    clause_data_location: false,
    clause_subcontracting: false,
    clause_data_return_destruction: false,
    created_at: '2026-01-01T10:00:00Z',
    updated_at: '2026-11-28T10:00:00Z',
  };
  const versions = [
    {
      id: 'e2e-version-2',
      contract_id: contractId,
      version_number: 2,
      change_type: 'Modification',
      snapshot: {
        reference: 'CTF-CTR-0039',
        title: 'Contrat de maintenance - avenant',
        status: 'Actif',
        clause_confidentiality: true,
        clause_incident_notification: true,
        clause_audit_right: true,
      },
      change_reason: 'Ajout du droit d’audit SSI',
      source_kind: 'patch_api',
      changed_by_id: 'e2e-admin-id',
      changed_at: '2026-11-28T10:30:00Z',
    },
    {
      id: 'e2e-version-1',
      contract_id: contractId,
      version_number: 1,
      change_type: 'Création',
      snapshot: {
        reference: 'CTF-CTR-0039',
        title: 'Contrat de maintenance',
        status: 'Actif',
        clause_confidentiality: true,
        clause_incident_notification: true,
        clause_audit_right: false,
      },
      change_reason: 'Création initiale du contrat',
      source_kind: 'create_api',
      changed_by_id: 'e2e-admin-id',
      changed_at: '2026-01-01T10:00:00Z',
    },
  ];

  await page.route('**/api/v1/**', async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const method = request.method();
    let body;

    if (url.pathname === '/api/v1/auth/refresh' && method === 'POST') {
      body = {
        access_token: 'supplier-contract-e2e-access',
        user: {
          id: 'e2e-admin-id',
          email: 'supplier-contract-e2e@example.invalid',
          full_name: 'Admin E2E',
          role: 'admin',
        },
      };
    } else if (url.pathname === '/api/v1/me/permissions' && method === 'GET') {
      body = { permissions: { suppliers: ['read', 'read_contracts'] } };
    } else if (url.pathname === '/api/v1/suppliers/' && method === 'GET') {
      body = [supplier];
    } else if (url.pathname === `/api/v1/suppliers/${supplierId}/contracts` && method === 'GET') {
      body = [contract];
    } else if (url.pathname === `/api/v1/suppliers/${supplierId}/contracts/${contractId}/versions` && method === 'GET') {
      body = versions;
    } else {
      await route.fulfill({
        status: 404,
        contentType: 'application/json',
        body: JSON.stringify({ detail: 'Unexpected supplier contract E2E API request' }),
      });
      return;
    }

    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(body),
    });
  });

  await page.goto('/suppliers');
  await expect(page.getByText('SUP-E2E-0039')).toBeVisible();
  await page.getByRole('button', { name: 'Contrats' }).click();
  await expect(page.getByText('CTF-CTR-0039')).toBeVisible();
  await page.getByRole('button', { name: 'Versions' }).click();

  await expect(page.getByRole('heading', { name: 'Historique — CTF-CTR-0039' })).toBeVisible();
  await expect(page.getByText('Ajout du droit d’audit SSI')).toBeVisible();
  await expect(page.getByText('Modification avec motif')).toBeVisible();
  await expect(page.getByText('Création via l’application')).toBeVisible();
  await page.getByText('Consulter').first().click();
  // Two immutable snapshots are rendered in separate <pre> elements. Target
  // the selected version by its distinctive title instead of using a strict
  // locator that matches both snapshots in every browser engine.
  const selectedSnapshot = page.locator('pre').filter({ hasText: 'Contrat de maintenance - avenant' });
  await expect(selectedSnapshot).toHaveCount(1);
  await expect(selectedSnapshot).toContainText('clause_audit_right');
  await expect(selectedSnapshot).toContainText('true');
});
