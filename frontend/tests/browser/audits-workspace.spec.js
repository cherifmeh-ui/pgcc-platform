import { test, expect } from '@playwright/test';

test('audit workspace creates a program, an engagement and an immutable scope entry', async ({ page }) => {
  const programId = 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0001';
  const engagementId = 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0002';
  let programs = [];
  let engagements = [];
  let scopeItems = [];
  let findings = [];
  let programPayload = null;
  let engagementPayload = null;
  let scopePayload = null;
  let findingEvents = [];
  let findingDecisions = [];
  let recommendations = [];
  let recommendationEvents = [];
  let recommendationPayload = null;
  let reportVersions = [];
  let reportVersionEvents = [];
  let reportVersionPayload = null;
  let auditEvidence = [];
  let evidenceEvents = [];
  let evidencePayload = null;

  await page.route('**/api/v1/**', async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const method = request.method();
    let body = {};

    if (url.pathname === '/api/v1/auth/refresh' && method === 'POST') {
      body = {
        access_token: 'audit-workspace-e2e-access',
        user: {
          id: 'audit-e2e-admin',
          email: 'audit-e2e@example.invalid',
          full_name: 'Admin E2E',
          role: 'admin',
        },
      };
    } else if (url.pathname === '/api/v1/me/permissions' && method === 'GET') {
      body = { permissions: { audits: ['read', 'create', 'manage_scope', 'manage_findings', 'submit_response', 'validate_decision', 'manage_recommendations', 'manage_report_versions', 'review_report_versions', 'manage_evidence'], dashboard: ['read'] } };
    } else if (url.pathname === '/api/v1/documents/' && method === 'GET') {
      body = [{
        id: 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0030',
        title: 'PSSI CTF',
        doc_type: 'PSSI',
        filename: 'pssi-ctf.pdf',
        classification: 'INTERNAL',
      }];
    } else if (url.pathname === '/api/v1/actions/assignees' && method === 'GET') {
      body = [{ id: 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0010', email: 'owner@example.invalid', full_name: 'Responsable métier', department: 'DI' }];
    } else if (url.pathname === '/api/v1/risks/' && method === 'GET') {
      body = [{ id: 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0011', ref: 'RISK-001', title: 'Défaut de revue des accès', risk_level: 12 }];
    } else if (url.pathname === '/api/v1/actions/' && method === 'GET') {
      body = [{ id: 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0012', risk_id: 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0011', title: 'Mettre en place la revue trimestrielle' }];
    } else if (url.pathname === '/api/v1/audits/programs' && method === 'GET') {
      body = programs;
    } else if (url.pathname === '/api/v1/audits/programs' && method === 'POST') {
      programPayload = request.postDataJSON();
      const created = {
        id: programId,
        ...programPayload,
        status: 'draft',
        created_by_id: 'audit-e2e-admin',
        created_at: '2026-11-29T09:00:00Z',
        updated_at: '2026-11-29T09:00:00Z',
      };
      programs = [created];
      body = created;
      await route.fulfill({ status: 201, contentType: 'application/json', body: JSON.stringify(body) });
      return;
    } else if (url.pathname === '/api/v1/audits/engagements' && method === 'GET') {
      body = engagements;
    } else if (url.pathname === '/api/v1/audits/engagements' && method === 'POST') {
      engagementPayload = request.postDataJSON();
      const created = {
        id: engagementId,
        ...engagementPayload,
        status: 'draft',
        created_by_id: 'audit-e2e-admin',
        created_at: '2026-11-29T09:05:00Z',
        updated_at: '2026-11-29T09:05:00Z',
      };
      engagements = [created];
      body = created;
      await route.fulfill({ status: 201, contentType: 'application/json', body: JSON.stringify(body) });
      return;
    } else if (url.pathname === `/api/v1/audits/engagements/${engagementId}/findings` && method === 'GET') {
      body = findings;
    } else if (url.pathname === `/api/v1/audits/engagements/${engagementId}/findings` && method === 'POST') {
      const payload = request.postDataJSON();
      body = {
        id: 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0004',
        engagement_id: engagementId,
        ...payload,
        created_by_id: 'audit-e2e-finding-author',
        created_at: '2026-11-29T09:15:00Z',
      };
      findings = [body];
      await route.fulfill({ status: 201, contentType: 'application/json', body: JSON.stringify(body) });
      return;
    } else if (url.pathname === '/api/v1/audits/findings/f3a50b48-0a17-4c4b-93d2-7f1b0a0a0004/recommendations' && method === 'GET') {
      body = recommendations;
    } else if (url.pathname === '/api/v1/audits/findings/f3a50b48-0a17-4c4b-93d2-7f1b0a0a0004/recommendations' && method === 'POST') {
      recommendationPayload = request.postDataJSON();
      const created = {
        id: 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0013',
        finding_id: 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0004',
        ...recommendationPayload,
        created_by_id: 'audit-e2e-admin',
        created_at: '2026-11-30T09:30:00Z',
      };
      recommendations = [created];
      body = created;
      await route.fulfill({ status: 201, contentType: 'application/json', body: JSON.stringify(body) });
      return;
    } else if (url.pathname === '/api/v1/audits/recommendations/f3a50b48-0a17-4c4b-93d2-7f1b0a0a0013/events' && method === 'GET') {
      body = recommendationEvents;
    } else if (url.pathname === '/api/v1/audits/recommendations/f3a50b48-0a17-4c4b-93d2-7f1b0a0a0013/events' && method === 'POST') {
      const payload = request.postDataJSON();
      const created = {
        id: 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0014',
        recommendation_id: 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0013',
        sequence_number: 1,
        ...payload,
        created_by_id: 'audit-e2e-admin',
        created_at: '2026-11-30T09:35:00Z',
      };
      recommendationEvents = [created];
      body = created;
      await route.fulfill({ status: 201, contentType: 'application/json', body: JSON.stringify(body) });
      return;
    } else if (url.pathname === '/api/v1/audits/findings/f3a50b48-0a17-4c4b-93d2-7f1b0a0a0004/events' && method === 'GET') {
      body = findingEvents;
    } else if (url.pathname === '/api/v1/audits/findings/f3a50b48-0a17-4c4b-93d2-7f1b0a0a0004/decisions' && method === 'GET') {
      body = findingDecisions;
    } else if (url.pathname === '/api/v1/audits/findings/f3a50b48-0a17-4c4b-93d2-7f1b0a0a0004/decisions' && method === 'POST') {
      const payload = request.postDataJSON();
      const created = {
        id: 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0006',
        finding_id: 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0004',
        ...payload,
        created_by_id: 'audit-e2e-admin',
        created_at: '2026-11-29T09:25:00Z',
      };
      findingDecisions = [created];
      body = created;
      await route.fulfill({ status: 201, contentType: 'application/json', body: JSON.stringify(body) });
      return;
    } else if (url.pathname === '/api/v1/audits/findings/f3a50b48-0a17-4c4b-93d2-7f1b0a0a0004/events' && method === 'POST') {
      const payload = request.postDataJSON();
      const created = {
        id: 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0005',
        finding_id: 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0004',
        ...payload,
        sequence_number: 1,
        created_by_id: 'audit-e2e-management',
        created_at: '2026-11-29T09:20:00Z',
      };
      findingEvents = [created];
      body = created;
      await route.fulfill({ status: 201, contentType: 'application/json', body: JSON.stringify(body) });
      return;
    } else if (url.pathname === `/api/v1/audits/engagements/${engagementId}/scope` && method === 'GET') {
      body = scopeItems;
    } else if (url.pathname === `/api/v1/audits/engagements/${engagementId}/scope` && method === 'POST') {
      scopePayload = request.postDataJSON();
      const created = {
        id: 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0003',
        engagement_id: engagementId,
        ...scopePayload,
        supersedes_scope_item_id: null,
        created_by_id: 'audit-e2e-admin',
        created_at: '2026-11-29T09:10:00Z',
      };
      scopeItems = [created];
      body = created;
      await route.fulfill({ status: 201, contentType: 'application/json', body: JSON.stringify(body) });
      return;
    } else if (url.pathname === `/api/v1/audits/engagements/${engagementId}/evidence` && method === 'GET') {
      body = auditEvidence;
    } else if (url.pathname === `/api/v1/audits/engagements/${engagementId}/evidence` && method === 'POST') {
      evidencePayload = request.postDataJSON();
      const created = {
        id: 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0031',
        engagement_id: engagementId,
        document_id: evidencePayload.document_id,
        finding_id: evidencePayload.finding_id,
        recommendation_id: evidencePayload.recommendation_id,
        rationale: evidencePayload.rationale,
        created_by_id: 'audit-e2e-admin',
        created_at: '2026-11-30T10:15:00Z',
        document_title: 'PSSI CTF',
        filename: 'pssi-ctf.pdf',
        doc_type: 'PSSI',
        file_sha256: 'b'.repeat(64),
        document_integrity_valid: true,
        current_status: 'linked',
      };
      auditEvidence = [created];
      evidenceEvents = [{
        id: 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0032',
        evidence_link_id: created.id,
        sequence_number: 1,
        status: 'linked',
        comment: 'Preuve rattachée à la mission.',
        created_by_id: 'audit-e2e-admin',
        created_at: '2026-11-30T10:15:00Z',
      }];
      body = created;
      await route.fulfill({ status: 201, contentType: 'application/json', body: JSON.stringify(body) });
      return;
    } else if (url.pathname === '/api/v1/audits/evidence/f3a50b48-0a17-4c4b-93d2-7f1b0a0a0031/events' && method === 'GET') {
      body = evidenceEvents;
    } else if (url.pathname === '/api/v1/audits/evidence/f3a50b48-0a17-4c4b-93d2-7f1b0a0a0031/events' && method === 'POST') {
      const payload = request.postDataJSON();
      const created = {
        id: 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0033',
        evidence_link_id: 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0031',
        sequence_number: evidenceEvents.length + 1,
        ...payload,
        created_by_id: 'audit-e2e-admin',
        created_at: '2026-11-30T10:20:00Z',
      };
      evidenceEvents = [...evidenceEvents, created];
      auditEvidence = auditEvidence.map((item) => ({ ...item, current_status: created.status }));
      body = created;
      await route.fulfill({ status: 201, contentType: 'application/json', body: JSON.stringify(body) });
      return;
    } else if (url.pathname === `/api/v1/audits/engagements/${engagementId}/report-versions` && method === 'GET') {
      body = reportVersions;
    } else if (url.pathname === `/api/v1/audits/engagements/${engagementId}/report-versions` && method === 'POST') {
      reportVersionPayload = request.postDataJSON() || {};
      const versionNumber = reportVersions.length + 1;
      const created = {
        id: versionNumber === 1 ? 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0020' : 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0023',
        engagement_id: engagementId,
        version_number: versionNumber,
        snapshot: { engagement: { reference: 'CTF-AUD-M-001' }, findings: [] },
        snapshot_sha256: 'a'.repeat(64),
        created_by_id: 'audit-e2e-admin',
        created_at: '2026-11-30T10:30:00Z',
      };
      reportVersions = [...reportVersions, created];
      reportVersionEvents = [{
        id: versionNumber === 1 ? 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0021' : 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0024',
        report_version_id: created.id,
        sequence_number: 1,
        status: 'submitted_for_review',
        comment: 'Version figée et soumise à revue indépendante.',
        created_by_id: 'audit-e2e-admin',
        created_at: '2026-11-30T10:30:00Z',
      }];
      body = created;
      await route.fulfill({ status: 201, contentType: 'application/json', body: JSON.stringify(body) });
      return;
    } else if (url.pathname.startsWith('/api/v1/audits/report-versions/') && url.pathname.endsWith('/events') && method === 'GET') {
      body = reportVersionEvents;
    } else if (url.pathname.startsWith('/api/v1/audits/report-versions/') && method === 'GET') {
      const versionId = url.pathname.split('/').pop();
      const version = reportVersions.find((item) => item.id === versionId);
      body = { ...version, integrity_valid: true };
    } else if (url.pathname.startsWith('/api/v1/audits/report-versions/') && url.pathname.endsWith('/events') && method === 'POST') {
      const payload = request.postDataJSON();
      const created = {
        id: 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0022',
        report_version_id: url.pathname.split('/')[5],
        sequence_number: reportVersionEvents.length + 1,
        ...payload,
        created_by_id: 'audit-e2e-admin',
        created_at: '2026-11-30T10:35:00Z',
      };
      reportVersionEvents = [...reportVersionEvents, created];
      body = created;
      await route.fulfill({ status: 201, contentType: 'application/json', body: JSON.stringify(body) });
      return;
    } else if (url.pathname === `/api/v1/audits/engagements/${engagementId}/report` && method === 'GET') {
      const currentRecommendationStatus = recommendationEvents.length ? recommendationEvents[recommendationEvents.length - 1].status : 'open';
      body = {
        generated_at: '2026-11-30T10:00:00Z',
        engagement: engagements[0],
        scope_items: scopeItems,
        evidence_links: auditEvidence.map((item) => ({ ...item, events: evidenceEvents })),
        findings: findings.map((finding) => ({
          ...finding,
          events: findingEvents,
          decisions: findingDecisions,
          recommendations: recommendations.map((recommendation) => ({ ...recommendation, events: recommendationEvents })),
        })),
        summary: {
          findings_total: findings.length,
          findings_by_severity: { low: 0, moderate: 0, high: findings.length, critical: 0 },
          recommendations_total: recommendations.length,
          recommendations_by_status: { open: 0, accepted: currentRecommendationStatus === 'accepted' ? recommendations.length : 0, rejected: 0, in_progress: 0, implemented: 0, verified: 0, closed: 0, reopened: 0 },
          overdue_recommendations: 0,
          evidence_links_total: auditEvidence.length,
        },
      };
    } else {
      await route.fulfill({
        status: 404,
        contentType: 'application/json',
        body: JSON.stringify({ detail: 'Unexpected audit E2E API request' }),
      });
      return;
    }

    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
  });

  await page.goto('/audits');
  await expect(page.getByRole('heading', { name: 'Audit & missions' })).toBeVisible();

  const programPanel = page.locator('.panel').nth(0);
  await programPanel.getByLabel('Code').fill('CTF-AUD-2026');
  await programPanel.getByLabel('Intitulé').fill('Programme de contrôle 2026');
  await programPanel.getByRole('button', { name: 'Créer le programme' }).click();
  await expect(programPanel.getByText('CTF-AUD-2026')).toBeVisible();
  expect(programPayload).toMatchObject({
    code: 'CTF-AUD-2026',
    title: 'Programme de contrôle 2026',
    period_start: null,
    period_end: null,
  });

  const engagementPanel = page.locator('.panel').nth(1);
  await engagementPanel.getByLabel('Programme (facultatif)').selectOption(programId);
  await engagementPanel.getByLabel('Référence').fill('CTF-AUD-M-001');
  await engagementPanel.getByLabel('Intitulé').fill('Revue du périmètre SI');
  await engagementPanel.getByLabel("Type d'audit").fill('Interne');
  await engagementPanel.getByRole('button', { name: 'Créer la mission' }).click();
  await expect(engagementPanel.getByText('CTF-AUD-M-001')).toBeVisible();
  expect(engagementPayload).toMatchObject({
    program_id: programId,
    reference: 'CTF-AUD-M-001',
    title: 'Revue du périmètre SI',
    audit_type: 'Interne',
    methodology: null,
  });
  expect(engagementPayload).not.toHaveProperty('status');

  await engagementPanel.getByRole('button', { name: /Revue du périmètre SI/ }).click();
  const scopePanel = page.locator('.scope-panel');
  await expect(scopePanel.getByRole('heading', { name: /Périmètre/ })).toBeVisible();
  await scopePanel.getByLabel("Type d'objet").fill('application');
  await scopePanel.getByLabel('Référence (facultative)').fill('APP-ERP');
  await scopePanel.getByLabel('Description').fill('Application ERP');
  await scopePanel.getByRole('textbox', { name: 'Justification', exact: true }).fill('Application incluse dans le périmètre');
  await scopePanel.getByRole('button', { name: 'Ajouter au périmètre' }).click();
  await expect(scopePanel.getByText('Application ERP')).toBeVisible();
  await expect(scopePanel.getByText('Inclus', { exact: true })).toBeVisible();
  expect(scopePayload).toMatchObject({
    item_type: 'application',
    target_reference: 'APP-ERP',
    description: 'Application ERP',
    is_included: true,
  });
  // The optional supersession field is intentionally omitted for a first entry.
  expect(scopePayload).not.toHaveProperty('supersedes_scope_item_id');

  const findingPanel = page.locator('.finding-section');
  await findingPanel.getByLabel('Référence').fill('CTF-AUD-F-001');
  await findingPanel.getByLabel('Intitulé').fill('Revue des accès privilégiés');
  await findingPanel.getByLabel('Gravité').selectOption('high');
  await findingPanel.getByLabel('Critère / exigence').fill('Politique de contrôle des accès');
  await findingPanel.getByLabel('Condition constatée').fill('Les revues périodiques ne sont pas tracées');
  await findingPanel.getByLabel('Cause identifiée (facultatif)').fill('Absence de procédure formalisée');
  await findingPanel.getByLabel('Conséquence / risque (facultatif)').fill('Maintien possible de droits excessifs');
  await findingPanel.getByRole('button', { name: 'Enregistrer le constat' }).click();
  await expect(findingPanel.locator('strong').filter({ hasText: 'CTF-AUD-F-001 — Revue des accès privilégiés' })).toBeVisible();
  await findingPanel.getByLabel('Type de réponse').selectOption('contradictory_response');
  await findingPanel.getByLabel('Réponse / observations').fill('Le périmètre de contrôle doit être précisé.');
  await findingPanel.getByRole('button', { name: "Ajouter à l'historique" }).click();
  await expect(findingPanel.getByText('Le périmètre de contrôle doit être précisé.')).toBeVisible();
  await findingPanel.getByRole('combobox', { name: 'Décision' }).selectOption('accepted');
  await findingPanel.getByLabel('Motif de décision').fill('La réponse est documentée et vérifiable.');
  const decisionCreated = page.waitForResponse((response) =>
    response.request().method() === 'POST' &&
    new URL(response.url()).pathname === '/api/v1/audits/findings/f3a50b48-0a17-4c4b-93d2-7f1b0a0a0004/decisions'
  );
  await findingPanel.getByRole('button', { name: 'Enregistrer la décision' }).click();
  const decisionResponse = await decisionCreated;
  expect(decisionResponse.status()).toBe(201);
  expect(await decisionResponse.json()).toEqual(expect.objectContaining({
    decision: 'accepted',
    response_event_id: 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0005',
    rationale: 'La réponse est documentée et vérifiable.',
  }));
  await expect(findingPanel.getByText('La réponse est documentée et vérifiable.')).toBeVisible();
  await expect(findingPanel.locator('.finding-decisions').getByText(/Réponse acceptée/)).toBeVisible();
  await expect(findingPanel.getByRole('button', { name: 'Enregistrer la décision' })).toHaveCount(0);

  await findingPanel.getByLabel('Constat concerné').selectOption('f3a50b48-0a17-4c4b-93d2-7f1b0a0a0004');
  await findingPanel.getByLabel('Référence', { exact: true }).last().fill('CTF-REC-001');
  await findingPanel.getByLabel('Intitulé', { exact: true }).last().fill('Formaliser la revue trimestrielle');
  await findingPanel.getByLabel('Priorité').selectOption('high');
  await findingPanel.getByLabel('Échéance').fill('2027-03-31');
  await findingPanel.getByLabel('Responsable').selectOption('f3a50b48-0a17-4c4b-93d2-7f1b0a0a0010');
  await findingPanel.getByLabel('Risque associé (facultatif)').selectOption('f3a50b48-0a17-4c4b-93d2-7f1b0a0a0011');
  await findingPanel.getByLabel('Action corrective existante (facultatif)').selectOption('f3a50b48-0a17-4c4b-93d2-7f1b0a0a0012');
  await findingPanel.getByLabel('Description / mesure attendue').fill('Formaliser et exécuter une revue trimestrielle des comptes privilégiés.');
  await findingPanel.getByRole('button', { name: 'Créer la recommandation' }).click();
  await expect(findingPanel.getByText('CTF-REC-001 — Formaliser la revue trimestrielle')).toBeVisible();
  expect(recommendationPayload).toMatchObject({
    reference: 'CTF-REC-001',
    priority: 'high',
    owner_id: 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0010',
    risk_id: 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0011',
    action_item_id: 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0012',
  });
  const evidencePanel = page.locator('.evidence-workspace');
  await evidencePanel.getByLabel('Document contrôlé').selectOption('f3a50b48-0a17-4c4b-93d2-7f1b0a0a0030');
  await evidencePanel.getByLabel('Constat (facultatif)').selectOption('f3a50b48-0a17-4c4b-93d2-7f1b0a0a0004');
  await evidencePanel.getByLabel('Justification du rattachement').fill('La PSSI définit les règles de contrôle des accès.');
  await evidencePanel.getByRole('button', { name: 'Rattacher la preuve' }).click();
  await expect(evidencePanel.getByText('PSSI CTF — pssi-ctf.pdf', { exact: true })).toBeVisible();
  await expect(evidencePanel.getByText('Intégrité binaire vérifiée')).toBeVisible();
  expect(evidencePayload).toMatchObject({
    document_id: 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0030',
    finding_id: 'f3a50b48-0a17-4c4b-93d2-7f1b0a0a0004',
    rationale: 'La PSSI définit les règles de contrôle des accès.',
  });
  page.once('dialog', (dialog) => dialog.accept('Document remplacé par une version contrôlée.'));
  await evidencePanel.getByRole('button', { name: 'Révoquer' }).click();
  await expect(evidencePanel.getByText('Révoquée', { exact: true })).toBeVisible();
  await expect(evidencePanel.getByText('Document remplacé par une version contrôlée.')).toBeVisible();

  await findingPanel.getByLabel('Nouvel état').selectOption('accepted');
  await findingPanel.getByLabel('Commentaire de suivi').fill('Le plan de traitement est accepté par la direction.');
  await findingPanel.getByRole('button', { name: 'Enregistrer le suivi' }).click();
  await expect(findingPanel.getByText('État : Acceptée')).toBeVisible();
  await expect(findingPanel.getByText('Le plan de traitement est accepté par la direction.')).toBeVisible();

  const reportPanel = page.locator('.scope-panel');
  await reportPanel.getByRole('button', { name: 'Générer le rapport consolidé' }).click();
  await expect(reportPanel.getByRole('heading', { name: /Rapport consolidé — CTF-AUD-M-001/ })).toBeVisible();
  await expect(reportPanel.getByText('1', { exact: true }).first()).toBeVisible();
  await expect(reportPanel.locator('.recommendation-item strong').filter({ hasText: 'CTF-REC-001 — Formaliser la revue trimestrielle' })).toBeVisible();
  await expect(reportPanel.getByText(/Acceptée/).last()).toBeVisible();

  const versionPanel = reportPanel.locator('.report-version-workspace');
  await versionPanel.getByRole('button', { name: 'Créer une version à partir du rapport courant' }).click();
  await expect(versionPanel.locator('.report-version-detail').getByRole('heading', { name: 'Version 1' })).toBeVisible();
  await expect(versionPanel.getByText('Intégrité vérifiée')).toBeVisible();
  await expect(versionPanel.locator('.report-version-events').getByText('Soumise à revue', { exact: true })).toBeVisible();
  await expect(versionPanel.getByRole('button', { name: 'Approuvée' })).toBeDisabled();
  await expect(versionPanel.getByRole('button', { name: 'Télécharger le PDF approuvé' })).toHaveCount(0);
  await versionPanel.getByLabel('Commentaire de revue').fill('Préciser les preuves avant approbation.');
  await versionPanel.getByRole('button', { name: 'Corrections demandées' }).click();
  await expect(versionPanel.locator('.report-version-events').getByText('Corrections demandées', { exact: true })).toBeVisible();
  await expect(versionPanel.getByRole('button', { name: 'Soumise à revue' })).toHaveCount(0);
  await expect(versionPanel.getByText(/Cette version reste figée/)).toBeVisible();
  await versionPanel.getByRole('button', { name: 'Créer une version à partir du rapport courant' }).click();
  await expect(versionPanel.locator('.report-version-detail').getByRole('heading', { name: 'Version 2' })).toBeVisible();
  await expect(versionPanel.locator('.report-version-events').getByText('Soumise à revue', { exact: true })).toBeVisible();
  await expect(versionPanel.getByRole('button', { name: 'Approuvée' })).toBeDisabled();
});
