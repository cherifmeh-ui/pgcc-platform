<template>
  <section class="audits-page">
    <header class="page-heading">
      <div>
        <p class="eyebrow">GOUVERNANCE · ASSURANCE</p>
        <h1>Audit & missions</h1>
        <p class="subtitle">Programmes, missions et périmètres d'audit — registre métier.</p>
      </div>
      <button class="secondary-button" type="button" :disabled="loading" @click="reload">Actualiser</button>
    </header>

    <p v-if="error" class="alert error" role="alert">{{ error }}</p>
    <p v-if="success" class="alert success" role="status">{{ success }}</p>

    <div class="audit-grid">
      <section class="panel">
        <div class="panel-heading">
          <div><h2>Programmes</h2><p>Cadre de planification des missions</p></div>
          <span class="count">{{ programs.length }}</span>
        </div>
        <form v-if="canCreate" class="entry-form" @submit.prevent="createProgram">
          <div class="form-grid">
            <label>Code <input v-model.trim="programForm.code" required minlength="2" maxlength="50" pattern="[A-Za-z0-9][A-Za-z0-9._-]*" /></label>
            <label>Intitulé <input v-model.trim="programForm.title" required minlength="3" maxlength="255" /></label>
            <label>Période du <input v-model="programForm.period_start" type="date" /></label>
            <label>Au <input v-model="programForm.period_end" type="date" /></label>
          </div>
          <button class="primary-button" type="submit" :disabled="saving || !programForm.code || !programForm.title">
            {{ saving ? 'Enregistrement…' : 'Créer le programme' }}
          </button>
        </form>
        <div v-if="loading && !programs.length" class="empty-state">Chargement des programmes…</div>
        <div v-else-if="!programs.length" class="empty-state">Aucun programme enregistré.</div>
        <ul v-else class="record-list">
          <li v-for="program in programs" :key="program.id">
            <div><strong>{{ program.title }}</strong><small>{{ program.code }} · {{ formatPeriod(program.period_start, program.period_end) }}</small></div>
            <span class="status">{{ statusLabel(program.status) }}</span>
          </li>
        </ul>
      </section>

      <section class="panel">
        <div class="panel-heading">
          <div><h2>Missions d'audit</h2><p>Objectifs, critères et responsable</p></div>
          <span class="count">{{ engagements.length }}</span>
        </div>
        <form v-if="canCreate" class="entry-form" @submit.prevent="createEngagement">
          <label>Programme (facultatif)
            <select v-model="engagementForm.program_id">
              <option value="">Sans programme associé</option>
              <option v-for="program in programs" :key="program.id" :value="program.id">{{ program.code }} — {{ program.title }}</option>
            </select>
          </label>
          <div class="form-grid">
            <label>Référence <input v-model.trim="engagementForm.reference" required minlength="2" maxlength="50" /></label>
            <label>Intitulé <input v-model.trim="engagementForm.title" required minlength="3" maxlength="255" /></label>
            <label>Type d'audit <input v-model.trim="engagementForm.audit_type" maxlength="80" placeholder="À définir" /></label>
            <label>Début prévisionnel <input v-model="engagementForm.planned_start" type="date" /></label>
            <label>Fin prévisionnelle <input v-model="engagementForm.planned_end" type="date" /></label>
          </div>
          <label>Objectifs <textarea v-model.trim="engagementForm.objectives" rows="2" maxlength="10000"></textarea></label>
          <label>Critères / référentiels <textarea v-model.trim="engagementForm.criteria" rows="2" maxlength="10000"></textarea></label>
          <label>Méthodologie <textarea v-model.trim="engagementForm.methodology" rows="2" maxlength="10000"></textarea></label>
          <button class="primary-button" type="submit" :disabled="saving || !engagementForm.reference || !engagementForm.title">
            {{ saving ? 'Enregistrement…' : 'Créer la mission' }}
          </button>
        </form>
        <div v-if="loading && !engagements.length" class="empty-state">Chargement des missions…</div>
        <div v-else-if="!engagements.length" class="empty-state">Aucune mission enregistrée.</div>
        <ul v-else class="record-list">
          <li v-for="engagement in engagements" :key="engagement.id" :class="{ selected: selectedEngagementId === engagement.id }">
            <button class="record-select" type="button" @click="selectEngagement(engagement)">
              <span><strong>{{ engagement.title }}</strong><small>{{ engagement.reference }} · {{ engagement.audit_type || 'Type non défini' }}</small></span>
              <span class="status">{{ statusLabel(engagement.status) }}</span>
            </button>
          </li>
        </ul>
      </section>
    </div>

    <section v-if="selectedEngagement" class="panel scope-panel">
      <div class="panel-heading">
        <div><h2>Périmètre — {{ selectedEngagement.reference }}</h2><p>{{ selectedEngagement.title }}</p></div>
        <div class="panel-actions">
          <span class="count">{{ scopeItems.length }}</span>
          <button class="secondary-button" type="button" :disabled="reportLoading" @click="loadEngagementReport">
            {{ reportLoading ? 'Génération…' : 'Générer le rapport consolidé' }}
          </button>
        </div>
      </div>
      <section v-if="reportData" class="report-preview" aria-live="polite">
        <div class="panel-heading">
          <div><h3>Rapport consolidé — {{ reportData.engagement.reference }}</h3><p>Généré le {{ new Date(reportData.generated_at).toLocaleString('fr-FR') }}</p></div>
          <button class="secondary-button" type="button" @click="reportData = null">Fermer</button>
        </div>
        <div class="report-summary">
          <div><strong>{{ reportData.summary.findings_total }}</strong><small>Constats</small></div>
          <div><strong>{{ reportData.summary.findings_by_severity.critical }}</strong><small>Critiques</small></div>
          <div><strong>{{ reportData.summary.recommendations_total }}</strong><small>Recommandations</small></div>
          <div><strong>{{ reportData.summary.overdue_recommendations }}</strong><small>En retard</small></div>
          <div><strong>{{ reportData.summary.evidence_links_total || 0 }}</strong><small>Preuves documentaires</small></div>
        </div>
        <section v-if="reportData.evidence_links?.length" class="report-findings">
          <h4>Pièces justificatives</h4>
          <article v-for="evidence in reportData.evidence_links" :key="evidence.id" class="report-finding">
            <strong>{{ evidence.document_title }} — {{ evidence.filename }}</strong>
            <small>{{ evidence.doc_type }} · {{ evidence.current_status === 'linked' ? 'Rattachement actif' : 'Rattachement révoqué' }}</small>
            <small :class="evidence.document_integrity_valid ? 'integrity-ok' : 'integrity-error'">
              {{ evidence.document_integrity_valid ? 'Intégrité vérifiée' : 'Intégrité invalide' }}
            </small>
          </article>
        </section>
        <div v-if="reportData.findings.length" class="report-findings">
          <article v-for="finding in reportData.findings" :key="finding.id" class="report-finding">
            <strong>{{ finding.reference }} — {{ finding.title }}</strong>
            <small>{{ severityLabel(finding.severity) }} · {{ finding.recommendations.length }} recommandation(s)</small>
            <ul v-if="finding.recommendations.length">
              <li v-for="recommendation in finding.recommendations" :key="recommendation.id">
                {{ recommendation.reference }} — {{ recommendation.title }} · {{ recommendationStatusLabel(recommendation.events.length ? recommendation.events[recommendation.events.length - 1].status : 'open') }}
              </li>
            </ul>
          </article>
        </div>
        <p v-else class="empty-state">Aucun constat n'est encore rattaché à cette mission.</p>
        <p class="immutability-note">Cette vue rassemble les données historisées de la mission. Elle ne remplace pas la revue et l'approbation formelles du rapport d'audit.</p>
      </section>
      <section class="report-version-workspace" aria-label="Versionnement et approbation du rapport">
        <div class="panel-heading">
          <div><h3>Versions officielles du rapport</h3><p>Instantanés figés, revue indépendante et archivage contrôlé</p></div>
          <button v-if="canManageReportVersions" class="primary-button" type="button" :disabled="reportVersionLoading || reportLoading" @click="createReportVersion">
            Créer une version à partir du rapport courant
          </button>
        </div>
        <p class="immutability-note">Une version figée ne peut plus être modifiée. Toute correction nécessite la création d'une nouvelle version.</p>
        <div v-if="!reportVersions.length" class="empty-state">Aucune version officielle créée pour cette mission.</div>
        <ul v-else class="record-list">
          <li v-for="version in reportVersions" :key="version.id">
            <button class="record-select" type="button" :disabled="reportVersionLoading" @click="selectReportVersion(version)">
              <span><strong>Version {{ version.version_number }}</strong><small>SHA-256 : {{ version.snapshot_sha256 }}</small></span>
              <span class="status">Consulter</span>
            </button>
          </li>
        </ul>
        <section v-if="selectedReportVersion" class="report-version-detail">
          <div class="panel-heading">
            <div><h4>Version {{ selectedReportVersion.version_number }}</h4><p>Créée le {{ new Date(selectedReportVersion.created_at).toLocaleString('fr-FR') }}</p></div>
            <span class="status" :class="selectedReportVersion.integrity_valid ? 'included' : 'excluded'">
              {{ selectedReportVersion.integrity_valid ? 'Intégrité vérifiée' : 'ÉCHEC — empreinte différente' }}
            </span>
          </div>
          <p class="hash-value">Empreinte SHA-256 : {{ selectedReportVersion.snapshot_sha256 }}</p>
          <p v-if="!selectedReportVersion.integrity_valid" class="alert error" role="alert">L'empreinte ne correspond plus au contenu de l'instantané. Ne pas approuver ni archiver cette version.</p>
          <p v-if="auth.user?.id === selectedReportVersion.created_by_id" class="immutability-note">Vous êtes l’auteur de cette version : vous ne pouvez pas l’approuver. Un autre approbateur habilité doit intervenir.</p>
          <p v-if="reportVersionEvents[reportVersionEvents.length - 1]?.status === 'changes_requested'" class="immutability-note">Des corrections ont été demandées. Cette version reste figée : corrigez le rapport courant puis créez une nouvelle version pour une nouvelle revue.</p>
          <button
            v-if="selectedReportVersion.integrity_valid && ['approved', 'archived'].includes(reportVersionEvents[reportVersionEvents.length - 1]?.status)"
            class="primary-button"
            type="button"
            :disabled="reportPdfLoading"
            @click="downloadReportVersionPdf"
          >{{ reportPdfLoading ? 'Préparation du PDF…' : 'Télécharger le PDF approuvé' }}</button>
          <h5>Historique de revue</h5>
          <ol class="report-version-events">
            <li v-for="event in reportVersionEvents" :key="event.id">
              <strong>{{ reportVersionStatusLabel(event.status) }}</strong>
              <small>{{ new Date(event.created_at).toLocaleString('fr-FR') }}</small>
              <p>{{ event.comment }}</p>
            </li>
          </ol>
          <div v-if="reportVersionEvents.length && canReviewReportVersions" class="report-version-actions">
            <label>Commentaire de revue <textarea v-model.trim="reportVersionComment" rows="2" maxlength="20000" minlength="3" required></textarea></label>
            <div class="panel-actions">
              <button
                v-for="transition in reportVersionTransitions(reportVersionEvents[reportVersionEvents.length - 1].status)"
                :key="transition"
                class="secondary-button"
                type="button"
                :disabled="reportVersionLoading || !reportVersionComment.trim() || (transition === 'approved' && (!selectedReportVersion.integrity_valid || auth.user?.id === selectedReportVersion.created_by_id))"
                @click="addReportVersionEvent(transition)"
              >{{ reportVersionStatusLabel(transition) }}</button>
            </div>
          </div>
        </section>
      </section>
      <section class="evidence-workspace">
        <div class="panel-heading">
          <div><h3>Pièces justificatives</h3><p>Documents contrôlés rattachés à la mission, aux constats ou aux recommandations</p></div>
          <span class="count">{{ auditEvidence.length }}</span>
        </div>
        <form v-if="canManageEvidence" class="entry-form" @submit.prevent="createEvidenceLink">
          <label>Document contrôlé
            <select v-model="evidenceForm.document_id" required>
              <option value="">Sélectionner un document de la GED</option>
              <option v-for="document in evidenceDocuments" :key="document.id" :value="document.id">
                {{ document.title }} — {{ document.filename }} ({{ document.doc_type }})
              </option>
            </select>
          </label>
          <div class="form-grid">
            <label>Constat (facultatif)
              <select v-model="evidenceForm.finding_id" @change="evidenceForm.recommendation_id = ''">
                <option value="">Niveau mission</option>
                <option v-for="finding in findings" :key="finding.id" :value="finding.id">{{ finding.reference }} — {{ finding.title }}</option>
              </select>
            </label>
            <label>Recommandation (facultatif)
              <select v-model="evidenceForm.recommendation_id" @change="evidenceForm.finding_id = ''">
                <option value="">Aucune recommandation</option>
                <option v-for="recommendation in Object.values(findingRecommendations).flat()" :key="recommendation.id" :value="recommendation.id">
                  {{ recommendation.reference }} — {{ recommendation.title }}
                </option>
              </select>
            </label>
          </div>
          <label>Justification du rattachement
            <textarea v-model.trim="evidenceForm.rationale" required minlength="3" maxlength="10000" rows="2"></textarea>
          </label>
          <button class="primary-button" type="submit" :disabled="saving || evidenceLoading || !evidenceForm.document_id || !evidenceForm.rationale.trim()">Rattacher la preuve</button>
        </form>
        <div v-if="evidenceLoading" class="empty-state">Chargement des pièces justificatives…</div>
        <div v-else-if="!auditEvidence.length" class="empty-state">Aucune pièce justificative rattachée à cette mission.</div>
        <ul v-else class="record-list">
          <li v-for="link in auditEvidence" :key="link.id" class="evidence-item">
            <div>
              <strong>{{ link.document_title }} — {{ link.filename }}</strong>
              <small>{{ link.doc_type }} · {{ link.finding_id ? 'Rattaché à un constat' : link.recommendation_id ? 'Rattaché à une recommandation' : 'Rattaché à la mission' }}</small>
              <small>{{ link.rationale }}</small>
              <small>SHA-256 : {{ link.file_sha256 }}</small>
              <small :class="link.document_integrity_valid ? 'integrity-ok' : 'integrity-error'">
                {{ link.document_integrity_valid ? 'Intégrité binaire vérifiée' : 'ALERTE : intégrité binaire invalide' }}
              </small>
              <div v-for="event in evidenceEvents[link.id] || []" :key="event.id" class="finding-event">
                <small>{{ event.status === 'revoked' ? 'Rattachement révoqué' : 'Rattachement actif' }} · {{ new Date(event.created_at).toLocaleString('fr-FR') }}</small>
                <p>{{ event.comment }}</p>
              </div>
            </div>
            <div class="evidence-actions">
              <span class="status" :class="link.current_status === 'linked' ? 'included' : 'excluded'">{{ link.current_status === 'linked' ? 'Active' : link.current_status === 'revoked' ? 'Révoquée' : 'État inconnu' }}</span>
              <button v-if="canManageEvidence && link.current_status === 'linked'" class="secondary-button" type="button" :disabled="evidenceLoading" @click="updateEvidenceLink(link, 'revoked')">Révoquer</button>
              <button v-else-if="canManageEvidence && link.current_status === 'revoked'" class="secondary-button" type="button" :disabled="evidenceLoading" @click="updateEvidenceLink(link, 'linked')">Rétablir</button>
            </div>
          </li>
        </ul>
        <p class="immutability-note">Le lien et son historique ne sont jamais supprimés. Le retrait est tracé ; le document source reste conservé dans la GED tant qu'il est référencé par un dossier d'audit.</p>
      </section>
      <form v-if="canManageScope" class="entry-form" @submit.prevent="addScopeItem">
        <div class="form-grid">
          <label>Type d'objet <input v-model.trim="scopeForm.item_type" required minlength="2" maxlength="80" placeholder="Ex. application, processus, site…" /></label>
          <label>Référence (facultative) <input v-model.trim="scopeForm.target_reference" maxlength="255" /></label>
        </div>
        <label>Description <textarea v-model.trim="scopeForm.description" required minlength="3" maxlength="10000" rows="2"></textarea></label>
        <label>Justification <textarea v-model.trim="scopeForm.justification" maxlength="5000" rows="2"></textarea></label>
        <label class="checkbox-label"><input v-model="scopeForm.is_included" type="checkbox" /> Élément inclus dans le périmètre</label>
        <button class="primary-button" type="submit" :disabled="saving || !scopeForm.item_type || !scopeForm.description">
          {{ saving ? 'Enregistrement…' : 'Ajouter au périmètre' }}
        </button>
      </form>
      <div v-if="scopeLoading" class="empty-state">Chargement du périmètre…</div>
      <div v-else-if="!scopeItems.length" class="empty-state">Aucun élément de périmètre enregistré.</div>
      <ul v-else class="record-list">
        <li v-for="item in scopeItems" :key="item.id">
          <div><strong>{{ item.description }}</strong><small>{{ item.item_type }}{{ item.target_reference ? ' · ' + item.target_reference : '' }}</small><small v-if="item.justification">{{ item.justification }}</small></div>
          <span class="status" :class="item.is_included ? 'included' : 'excluded'">{{ item.is_included ? 'Inclus' : 'Exclu' }}</span>
        </li>
      </ul>
      <p class="immutability-note">Les éléments de périmètre sont historisés et non modifiables directement. Une correction sera enregistrée comme une nouvelle version liée à l'élément remplacé.</p>

      <div class="finding-section">
        <div class="panel-heading">
          <div><h2>Constats d'audit</h2><p>Registre des écarts et observations — enregistrement immuable</p></div>
          <span class="count">{{ findings.length }}</span>
        </div>
        <form v-if="canManageFindings" class="entry-form" @submit.prevent="createFinding">
          <div class="form-grid">
            <label>Référence <input v-model.trim="findingForm.reference" required minlength="2" maxlength="50" pattern="[A-Za-z0-9][A-Za-z0-9._-]*" placeholder="CTF-AUD-F-001" /></label>
            <label>Intitulé <input v-model.trim="findingForm.title" required minlength="3" maxlength="255" /></label>
            <label>Gravité
              <select v-model="findingForm.severity" required>
                <option value="low">Faible</option>
                <option value="moderate">Modérée</option>
                <option value="high">Élevée</option>
                <option value="critical">Critique</option>
              </select>
            </label>
          </div>
          <label>Critère / exigence <textarea v-model.trim="findingForm.criteria" rows="2" maxlength="10000"></textarea></label>
          <label>Condition constatée <textarea v-model.trim="findingForm.condition" required minlength="3" maxlength="20000"></textarea></label>
          <label>Cause identifiée (facultatif) <textarea v-model.trim="findingForm.cause" rows="2" maxlength="10000"></textarea></label>
          <label>Conséquence / risque (facultatif) <textarea v-model.trim="findingForm.consequence" rows="2" maxlength="10000"></textarea></label>
          <button class="primary-button" type="submit" :disabled="saving || !findingForm.reference || !findingForm.title || !findingForm.condition">
            {{ saving ? 'Enregistrement…' : 'Enregistrer le constat' }}
          </button>
        </form>
        <div v-if="findingsLoading" class="empty-state">Chargement des constats…</div>
        <div v-else-if="!findings.length" class="empty-state">Aucun constat enregistré pour cette mission.</div>
        <ul v-else class="record-list">
          <li v-for="finding in findings" :key="finding.id" class="finding-item">
            <div>
              <strong>{{ finding.reference }} — {{ finding.title }}</strong>
              <small>{{ severityLabel(finding.severity) }} · {{ new Date(finding.created_at).toLocaleDateString('fr-FR') }}</small>
              <small>{{ finding.condition }}</small>
              <small v-if="finding.criteria">Critère : {{ finding.criteria }}</small>
              <small v-if="finding.cause">Cause : {{ finding.cause }}</small>
              <small v-if="finding.consequence">Conséquence : {{ finding.consequence }}</small>
              <div v-if="findingEvents[finding.id]?.length" class="finding-events">
                <strong>Historique des réponses</strong>
                <div v-for="event in findingEvents[finding.id]" :key="event.id" class="finding-event">
                  <small>{{ event.event_type === 'contradictory_response' ? 'Réponse contradictoire' : 'Réponse de la direction' }} · {{ new Date(event.created_at).toLocaleString('fr-FR') }}</small>
                  <p>{{ event.content }}</p>
                </div>
              </div>
              <div v-if="findingDecisions[finding.id]?.length" class="finding-decisions">
                <strong>Décisions indépendantes</strong>
                <div v-for="decision in findingDecisions[finding.id]" :key="decision.id" class="finding-event">
                  <small>{{ decisionLabel(decision.decision) }} · {{ new Date(decision.created_at).toLocaleString('fr-FR') }}</small>
                  <p>{{ decision.rationale }}</p>
                </div>
              </div>
              <form v-if="canValidateDecision && latestFindingEvent(finding.id) && !hasDecisionForLatest(finding.id)" class="response-form" @submit.prevent="decideFinding(finding)">
                <strong>Validation indépendante de la dernière réponse</strong>
                <label>Décision
                  <select v-model="decisionTypes[finding.id]">
                    <option value="accepted">Réponse acceptée</option>
                    <option value="rejected">Réponse rejetée</option>
                    <option value="revision_requested">Révision demandée</option>
                  </select>
                </label>
                <label>Motif de décision
                  <textarea v-model="decisionDrafts[finding.id]" required minlength="3" maxlength="20000" rows="2"></textarea>
                </label>
                <button class="secondary-button" type="submit" :disabled="saving || !decisionDrafts[finding.id]?.trim()">Enregistrer la décision</button>
              </form>
              <form v-if="canSubmitResponse" class="response-form" @submit.prevent="addFindingEvent(finding)">
                <label>Type de réponse
                  <select v-model="responseTypes[finding.id]">
                    <option value="management_response">Réponse de la direction</option>
                    <option value="contradictory_response">Réponse contradictoire</option>
                  </select>
                </label>
                <label>Réponse / observations
                  <textarea v-model="responseDrafts[finding.id]" required minlength="3" maxlength="20000" rows="2"></textarea>
                </label>
                <button class="secondary-button" type="submit" :disabled="saving || !responseDrafts[finding.id]?.trim()">Ajouter à l'historique</button>
              </form>
            </div>
            <span class="status" :class="'severity-' + finding.severity">{{ severityLabel(finding.severity) }}</span>
          </li>
        </ul>
        <p class="immutability-note">Un constat enregistré ne peut pas être réécrit ou supprimé. Les réponses, décisions et changements d'état seront conservés dans un historique distinct.</p>
        <section class="recommendation-section">
          <div class="panel-heading">
            <div><h2>Recommandations et plan de suivi</h2><p>Responsabilités, échéances et avancement des mesures issues des constats</p></div>
            <span class="count">{{ Object.values(findingRecommendations).flat().length }}</span>
          </div>
          <form v-if="canManageRecommendations && findings.length" class="entry-form" @submit.prevent="createRecommendation">
            <div class="form-grid">
              <label>Constat concerné
                <select v-model="recommendationForm.finding_id" required>
                  <option value="">Sélectionner un constat</option>
                  <option v-for="finding in findings" :key="finding.id" :value="finding.id">{{ finding.reference }} — {{ finding.title }}</option>
                </select>
              </label>
              <label>Référence <input v-model.trim="recommendationForm.reference" required minlength="2" maxlength="50" pattern="[A-Za-z0-9][A-Za-z0-9._-]*" placeholder="REC-001" /></label>
              <label>Intitulé <input v-model.trim="recommendationForm.title" required minlength="3" maxlength="255" /></label>
              <label>Priorité
                <select v-model="recommendationForm.priority">
                  <option value="low">Faible</option><option value="moderate">Modérée</option><option value="high">Élevée</option><option value="critical">Critique</option>
                </select>
              </label>
              <label>Échéance <input v-model="recommendationForm.due_date" type="date" /></label>
              <label>Responsable
                <select v-model="recommendationForm.owner_id">
                  <option value="">Non désigné</option>
                  <option v-for="owner in recommendationOwners" :key="owner.id" :value="owner.id">{{ owner.full_name }} — {{ owner.email }}</option>
                </select>
              </label>
              <label>Risque associé (facultatif)
                <select v-model="recommendationForm.risk_id" @change="recommendationForm.action_item_id = ''">
                  <option value="">Aucun risque associé</option>
                  <option v-for="risk in recommendationRisks" :key="risk.id" :value="risk.id">{{ risk.ref }} — {{ risk.title }}</option>
                </select>
              </label>
              <label v-if="recommendationForm.risk_id">Action corrective existante (facultatif)
                <select v-model="recommendationForm.action_item_id">
                  <option value="">Aucune action associée</option>
                  <option v-for="action in actionsForRisk(recommendationForm.risk_id)" :key="action.id" :value="action.id">{{ action.title }}</option>
                </select>
              </label>
            </div>
            <label>Description / mesure attendue <textarea v-model.trim="recommendationForm.description" required minlength="3" maxlength="20000" rows="3"></textarea></label>
            <button class="primary-button" type="submit" :disabled="saving || !recommendationForm.finding_id || !recommendationForm.reference || !recommendationForm.title || !recommendationForm.description">
              {{ saving ? 'Enregistrement…' : 'Créer la recommandation' }}
            </button>
          </form>
          <div v-if="recommendationsLoading" class="empty-state">Chargement des recommandations…</div>
          <div v-else-if="!Object.values(findingRecommendations).flat().length" class="empty-state">Aucune recommandation enregistrée pour les constats de cette mission.</div>
          <ul v-else class="record-list">
            <li v-for="recommendation in Object.values(findingRecommendations).flat()" :key="recommendation.id" class="recommendation-item">
              <div>
                <strong>{{ recommendation.reference }} — {{ recommendation.title }}</strong>
                <small>{{ recommendationPriorityLabel(recommendation.priority) }} · Échéance : {{ recommendation.due_date || 'Non définie' }} · {{ recommendationOwnerLabel(recommendation.owner_id) }}</small>
                <small>{{ recommendation.description }}</small>
                <small v-if="recommendation.risk_id">Risque : {{ recommendationRiskLabel(recommendation.risk_id) }}</small>
                <small v-if="recommendation.action_item_id">Action corrective liée : {{ recommendationActionLabel(recommendation.action_item_id) }}</small>
                <div class="finding-events">
                  <strong>État : {{ recommendationStatusLabel(latestRecommendationEvent(recommendation.id)?.status || 'open') }}</strong>
                  <div v-for="event in recommendationEvents[recommendation.id] || []" :key="event.id" class="finding-event">
                    <small>{{ recommendationStatusLabel(event.status) }} · {{ new Date(event.created_at).toLocaleString('fr-FR') }}</small>
                    <p>{{ event.comment }}</p>
                  </div>
                </div>
                <form v-if="canManageRecommendations && recommendationStatusOptions(recommendation.id).length" class="response-form" @submit.prevent="addRecommendationEvent(recommendation)">
                  <label>Nouvel état
                    <select v-model="recommendationStatusDrafts[recommendation.id]">
                      <option v-for="state in recommendationStatusOptions(recommendation.id)" :key="state" :value="state">{{ recommendationStatusLabel(state) }}</option>
                    </select>
                  </label>
                  <label>Commentaire de suivi <textarea v-model="recommendationCommentDrafts[recommendation.id]" required minlength="3" maxlength="20000" rows="2"></textarea></label>
                  <button class="secondary-button" type="submit" :disabled="saving || !recommendationCommentDrafts[recommendation.id]?.trim()">Enregistrer le suivi</button>
                </form>
              </div>
              <span class="status" :class="'severity-' + recommendation.priority">{{ recommendationPriorityLabel(recommendation.priority) }}</span>
            </li>
          </ul>
          <p class="immutability-note">Les recommandations et leurs événements sont conservés sans modification rétroactive. Une réouverture doit être explicitement motivée.</p>
        </section>
      </div>
    </section>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue';
import apiClient from '@/services/api';
import { useAuthStore } from '@/stores/auth';

const auth = useAuthStore();
const canCreate = computed(() => auth.canAccessModule('audits', 'create'));
const canManageScope = computed(() => auth.canAccessModule('audits', 'manage_scope'));
const canManageFindings = computed(() => auth.canAccessModule('audits', 'manage_findings'));
const canSubmitResponse = computed(() => auth.canAccessModule('audits', 'submit_response'));
const canValidateDecision = computed(() => auth.canAccessModule('audits', 'validate_decision'));
const canManageRecommendations = computed(() => auth.canAccessModule('audits', 'manage_recommendations'));
const canManageReportVersions = computed(() => auth.canAccessModule('audits', 'manage_report_versions'));
const canReviewReportVersions = computed(() => auth.canAccessModule('audits', 'review_report_versions'));
const canManageEvidence = computed(() => auth.canAccessModule('audits', 'manage_evidence'));
const auditEvidence = ref([]);
const evidenceDocuments = ref([]);
const evidenceEvents = ref({});
const evidenceLoading = ref(false);
const reportVersions = ref([]);
const selectedReportVersion = ref(null);
const reportVersionEvents = ref([]);
const reportVersionLoading = ref(false);
const reportPdfLoading = ref(false);
const reportVersionComment = ref('');
const evidenceForm = reactive({ document_id: '', finding_id: '', recommendation_id: '', rationale: '' });
const programs = ref([]);
const engagements = ref([]);
const scopeItems = ref([]);
const findings = ref([]);
const findingEvents = ref({});
const findingDecisions = ref({});
const findingRecommendations = ref({});
const recommendationEvents = ref({});
const recommendationOwners = ref([]);
const recommendationRisks = ref([]);
const recommendationActions = ref([]);
const recommendationsLoading = ref(false);
const recommendationStatusDrafts = reactive({});
const recommendationCommentDrafts = reactive({});
const responseDrafts = reactive({});
const responseTypes = reactive({});
const decisionDrafts = reactive({});
const decisionTypes = reactive({});
const selectedEngagement = ref(null);
const reportData = ref(null);
const reportLoading = ref(false);
const selectedEngagementId = computed(() => selectedEngagement.value?.id || null);
const loading = ref(false);
const scopeLoading = ref(false);
const findingsLoading = ref(false);
const saving = ref(false);
const error = ref('');
const success = ref('');

const programForm = reactive({ code: '', title: '', period_start: '', period_end: '' });
const engagementForm = reactive({ program_id: '', reference: '', title: '', audit_type: '', objectives: '', criteria: '', methodology: '', planned_start: '', planned_end: '' });
const scopeForm = reactive({ item_type: '', target_reference: '', description: '', justification: '', is_included: true });
const findingForm = reactive({ reference: '', title: '', severity: 'moderate', criteria: '', condition: '', cause: '', consequence: '' });
const recommendationForm = reactive({ finding_id: '', reference: '', title: '', description: '', priority: 'moderate', owner_id: '', due_date: '', risk_id: '', action_item_id: '' });

function cleanOptional(value) { return value?.trim() ? value.trim() : null; }
function formatPeriod(start, end) {
  if (!start && !end) return 'Période non définie';
  return [start || 'Début non défini', end || 'Fin non définie'].join(' → ');
}
function statusLabel(value) {
  return ({ draft: 'Brouillon', active: 'Actif', closed: 'Clôturé', planned: 'Planifiée', in_progress: 'En cours', suspended: 'Suspendue', cancelled: 'Annulée' })[value] || value;
}
function clearMessages() { error.value = ''; success.value = ''; }
function severityLabel(value) { return ({ low: 'Faible', moderate: 'Modérée', high: 'Élevée', critical: 'Critique' })[value] || value; }
function decisionLabel(value) { return ({ accepted: 'Réponse acceptée', rejected: 'Réponse rejetée', revision_requested: 'Révision demandée' })[value] || value; }
function recommendationPriorityLabel(value) { return ({ low: 'Faible', moderate: 'Modérée', high: 'Élevée', critical: 'Critique' })[value] || value; }
function recommendationStatusLabel(value) { return ({ open: 'Ouverte', accepted: 'Acceptée', rejected: 'Rejetée', in_progress: 'En cours', implemented: 'Mise en œuvre', verified: 'Vérifiée', closed: 'Clôturée', reopened: 'Réouverte' })[value] || value; }
function recommendationOwnerLabel(id) { return recommendationOwners.value.find((item) => item.id === id)?.full_name || 'Responsable non désigné'; }
function recommendationRiskLabel(id) { const risk = recommendationRisks.value.find((item) => item.id === id); return risk ? risk.ref + ' — ' + risk.title : 'Risque associé'; }
function recommendationActionLabel(id) { return recommendationActions.value.find((item) => item.id === id)?.title || 'Action associée'; }
function actionsForRisk(riskId) { return recommendationActions.value.filter((item) => item.risk_id === riskId); }
function latestRecommendationEvent(id) { const events = recommendationEvents.value[id] || []; return events.length ? events[events.length - 1] : null; }
function recommendationStatusOptions(id) { const current = latestRecommendationEvent(id)?.status || 'open'; return ({ open: ['accepted', 'rejected', 'in_progress'], accepted: ['rejected', 'in_progress'], rejected: ['reopened'], in_progress: ['rejected', 'implemented'], implemented: ['in_progress', 'verified'], verified: ['reopened', 'closed'], closed: ['reopened'], reopened: ['accepted', 'rejected', 'in_progress'] })[current] || []; }
function latestFindingEvent(findingId) {
  const events = findingEvents.value[findingId] || [];
  return events.length ? events[events.length - 1] : null;
}
function hasDecisionForLatest(findingId) {
  const latest = latestFindingEvent(findingId);
  return Boolean(latest && (findingDecisions.value[findingId] || []).some((item) => item.response_event_id === latest.id));
}

async function loadPrograms() {
  const { data } = await apiClient.get('/audits/programs');
  programs.value = data;
}
async function loadEngagements() {
  const { data } = await apiClient.get('/audits/engagements');
  engagements.value = data;
}
async function loadScope(id) {
  scopeLoading.value = true;
  try {
    const { data } = await apiClient.get(`/audits/engagements/${id}/scope`);
    scopeItems.value = data;
  } finally {
    scopeLoading.value = false;
  }
}
async function loadEvidenceDocuments() {
  if (!canManageEvidence.value) return;
  const { data } = await apiClient.get('/documents/');
  evidenceDocuments.value = data;
}
async function loadEvidenceEvents(linkId) {
  const { data } = await apiClient.get('/audits/evidence/' + linkId + '/events');
  evidenceEvents.value = { ...evidenceEvents.value, [linkId]: data };
}
async function loadEngagementEvidence(engagementId = selectedEngagement.value?.id) {
  if (!engagementId) return;
  evidenceLoading.value = true;
  try {
    const { data } = await apiClient.get('/audits/engagements/' + engagementId + '/evidence');
    auditEvidence.value = data;
    await Promise.all(data.map((item) => loadEvidenceEvents(item.id)));
  } finally { evidenceLoading.value = false; }
}
async function createEvidenceLink() {
  if (!selectedEngagement.value || !evidenceForm.document_id || !evidenceForm.rationale.trim()) return;
  clearMessages();
  evidenceLoading.value = true;
  saving.value = true;
  try {
    await apiClient.post('/audits/engagements/' + selectedEngagement.value.id + '/evidence', {
      document_id: evidenceForm.document_id,
      finding_id: cleanOptional(evidenceForm.finding_id),
      recommendation_id: cleanOptional(evidenceForm.recommendation_id),
      rationale: evidenceForm.rationale.trim(),
    });
    Object.assign(evidenceForm, { document_id: '', finding_id: '', recommendation_id: '', rationale: '' });
    success.value = 'Pièce justificative rattachée et historisée.';
    await loadEngagementEvidence();
  } catch (err) {
    error.value = err.response?.data?.detail || 'Impossible de rattacher cette pièce justificative.';
  } finally {
    saving.value = false;
    evidenceLoading.value = false;
  }
}
async function updateEvidenceLink(link, status) {
  const comment = window.prompt(status === 'revoked' ? 'Motif du retrait de cette preuve :' : 'Motif du rétablissement de cette preuve :');
  if (!comment?.trim()) return;
  clearMessages();
  evidenceLoading.value = true;
  try {
    const { data } = await apiClient.post('/audits/evidence/' + link.id + '/events', {
      status,
      comment: comment.trim(),
    });
    evidenceEvents.value = { ...evidenceEvents.value, [link.id]: [...(evidenceEvents.value[link.id] || []), data] };
    auditEvidence.value = auditEvidence.value.map((item) => item.id === link.id ? { ...item, current_status: data.status } : item);
    success.value = status === 'revoked' ? 'Rattachement révoqué ; historique conservé.' : 'Rattachement réactivé ; historique conservé.';
  } catch (err) {
    error.value = err.response?.data?.detail || 'Impossible de modifier l’état du rattachement.';
  } finally { evidenceLoading.value = false; }
}
async function loadRecommendationOptions() {
  if (!canManageRecommendations.value) return;
  const results = await Promise.allSettled([apiClient.get('/actions/assignees'), apiClient.get('/risks/'), apiClient.get('/actions/')]);
  if (results[0].status === 'fulfilled') recommendationOwners.value = results[0].value.data;
  if (results[1].status === 'fulfilled') recommendationRisks.value = results[1].value.data;
  if (results[2].status === 'fulfilled') recommendationActions.value = results[2].value.data;
}
async function loadRecommendationEvents(recommendationId) {
  const { data } = await apiClient.get('/audits/recommendations/' + recommendationId + '/events');
  recommendationEvents.value = { ...recommendationEvents.value, [recommendationId]: data };
}
async function loadFindingRecommendations(findingId) {
  recommendationsLoading.value = true;
  try {
    const { data } = await apiClient.get('/audits/findings/' + findingId + '/recommendations');
    findingRecommendations.value = { ...findingRecommendations.value, [findingId]: data };
    await Promise.all(data.map((recommendation) => loadRecommendationEvents(recommendation.id)));
  } finally { recommendationsLoading.value = false; }
}
async function loadFindingEvents(findingId) {
  const [eventsResponse, decisionsResponse] = await Promise.all([
    apiClient.get(`/audits/findings/${findingId}/events`),
    apiClient.get(`/audits/findings/${findingId}/decisions`),
  ]);
  findingEvents.value = { ...findingEvents.value, [findingId]: eventsResponse.data };
  findingDecisions.value = { ...findingDecisions.value, [findingId]: decisionsResponse.data };
}
async function loadFindings(id) {
  findingsLoading.value = true;
  try {
    const { data } = await apiClient.get(`/audits/engagements/${id}/findings`);
    findings.value = data;
    await Promise.all(data.flatMap((finding) => [loadFindingEvents(finding.id), loadFindingRecommendations(finding.id)]));
  } finally {
    findingsLoading.value = false;
  }
}
async function reload() {
  clearMessages();
  loading.value = true;
  try {
    await Promise.all([loadPrograms(), loadEngagements(), loadRecommendationOptions(), loadEvidenceDocuments()]);
    if (selectedEngagement.value) await Promise.all([loadScope(selectedEngagement.value.id), loadFindings(selectedEngagement.value.id), loadEngagementEvidence(selectedEngagement.value.id)]);
  } catch (err) {
    error.value = err.response?.data?.detail || 'Impossible de charger les données du domaine Audit.';
  } finally {
    loading.value = false;
  }
}
async function createProgram() {
  clearMessages();
  saving.value = true;
  try {
    await apiClient.post('/audits/programs', {
      ...programForm,
      description: null,
      period_start: cleanOptional(programForm.period_start),
      period_end: cleanOptional(programForm.period_end),
    });
    Object.assign(programForm, { code: '', title: '', period_start: '', period_end: '' });
    success.value = 'Programme créé.';
    await loadPrograms();
  } catch (err) {
    error.value = err.response?.data?.detail || 'La création du programme a échoué.';
  } finally {
    saving.value = false;
  }
}
async function createEngagement() {
  clearMessages();
  saving.value = true;
  try {
    await apiClient.post('/audits/engagements', {
      ...engagementForm,
      program_id: cleanOptional(engagementForm.program_id),
      audit_type: cleanOptional(engagementForm.audit_type),
      objectives: cleanOptional(engagementForm.objectives),
      criteria: cleanOptional(engagementForm.criteria),
      methodology: cleanOptional(engagementForm.methodology),
      planned_start: cleanOptional(engagementForm.planned_start),
      planned_end: cleanOptional(engagementForm.planned_end),
    });
    Object.assign(engagementForm, { program_id: '', reference: '', title: '', audit_type: '', objectives: '', criteria: '', methodology: '', planned_start: '', planned_end: '' });
    success.value = 'Mission créée.';
    await loadEngagements();
  } catch (err) {
    error.value = err.response?.data?.detail || 'La création de la mission a échoué.';
  } finally {
    saving.value = false;
  }
}
async function loadReportVersions(engagementId = selectedEngagement.value?.id) {
  if (!engagementId) return;
  const { data } = await apiClient.get('/audits/engagements/' + engagementId + '/report-versions');
  reportVersions.value = data;
  if (selectedReportVersion.value && !data.some((item) => item.id === selectedReportVersion.value.id)) {
    selectedReportVersion.value = null;
    reportVersionEvents.value = [];
  }
}
async function selectReportVersion(version) {
  reportVersionLoading.value = true;
  clearMessages();
  try {
    const [detail, events] = await Promise.all([
      apiClient.get('/audits/report-versions/' + version.id),
      apiClient.get('/audits/report-versions/' + version.id + '/events'),
    ]);
    selectedReportVersion.value = detail.data;
    reportVersionEvents.value = events.data;
    reportVersionComment.value = '';
  } catch (err) {
    error.value = err.response?.data?.detail || 'Impossible de charger cette version du rapport.';
  } finally { reportVersionLoading.value = false; }
}
async function createReportVersion() {
  if (!selectedEngagement.value) return;
  reportVersionLoading.value = true;
  clearMessages();
  try {
    const { data } = await apiClient.post('/audits/engagements/' + selectedEngagement.value.id + '/report-versions');
    await loadReportVersions();
    await selectReportVersion(data);
    success.value = 'Version figée créée et soumise à revue.';
  } catch (err) {
    error.value = err.response?.data?.detail || 'Impossible de figer une nouvelle version du rapport.';
  } finally { reportVersionLoading.value = false; }
}
function reportVersionTransitions(status) {
  return ({
    submitted_for_review: ['changes_requested', 'approved', 'rejected'],
    changes_requested: [],
    approved: ['archived'],
    rejected: [],
    archived: [],
  })[status] || [];
}
function reportVersionStatusLabel(status) {
  return ({
    submitted_for_review: 'Soumise à revue',
    changes_requested: 'Corrections demandées',
    approved: 'Approuvée',
    rejected: 'Rejetée',
    archived: 'Archivée',
  })[status] || status;
}
async function downloadReportVersionPdf() {
  if (!selectedReportVersion.value?.integrity_valid) return;
  const latestStatus = reportVersionEvents.value[reportVersionEvents.value.length - 1]?.status;
  if (!['approved', 'archived'].includes(latestStatus)) return;
  reportPdfLoading.value = true;
  clearMessages();
  try {
    const { data } = await apiClient.get(
      '/audits/report-versions/' + selectedReportVersion.value.id + '/pdf',
      { responseType: 'blob' },
    );
    const objectUrl = URL.createObjectURL(data);
    const anchor = document.createElement('a');
    anchor.href = objectUrl;
    anchor.download = 'audit-report-' + selectedEngagement.value.reference + '-v' + selectedReportVersion.value.version_number + '.pdf';
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    URL.revokeObjectURL(objectUrl);
    success.value = 'Téléchargement du rapport PDF approuvé lancé.';
  } catch (err) {
    error.value = err.response?.data?.detail || 'Impossible de télécharger le PDF du rapport.';
  } finally { reportPdfLoading.value = false; }
}
async function addReportVersionEvent(status) {
  if (!selectedReportVersion.value || !reportVersionComment.value.trim()) return;
  reportVersionLoading.value = true;
  clearMessages();
  try {
    const { data } = await apiClient.post(
      '/audits/report-versions/' + selectedReportVersion.value.id + '/events',
      { status, comment: reportVersionComment.value.trim() },
    );
    reportVersionEvents.value = [...reportVersionEvents.value, data];
    reportVersionComment.value = '';
    success.value = 'État de revue enregistré dans l’historique immuable.';
    await loadReportVersions();
    await selectReportVersion(selectedReportVersion.value);
  } catch (err) {
    error.value = err.response?.data?.detail || 'Impossible d’enregistrer cette étape de revue.';
  } finally { reportVersionLoading.value = false; }
}
async function loadEngagementReport() {
  if (!selectedEngagement.value) return;
  reportLoading.value = true;
  clearMessages();
  try {
    const { data } = await apiClient.get('/audits/engagements/' + selectedEngagement.value.id + '/report');
    reportData.value = data;
    success.value = 'Rapport consolidé généré.';
  } catch (err) {
    error.value = err.response?.data?.detail || 'Impossible de générer le rapport consolidé.';
  } finally { reportLoading.value = false; }
}
async function selectEngagement(engagement) {
  selectedEngagement.value = engagement;
  reportData.value = null;
  scopeItems.value = [];
  findings.value = [];
  findingEvents.value = {};
  findingDecisions.value = {};
  findingRecommendations.value = {};
  recommendationEvents.value = {};
  clearMessages();
  try {
    await Promise.all([loadScope(engagement.id), loadFindings(engagement.id), loadReportVersions(engagement.id), loadEngagementEvidence(engagement.id)]);
  } catch (err) {
    error.value = err.response?.data?.detail || 'Impossible de charger le périmètre ou les constats de cette mission.';
  }
}
async function createFinding() {
  if (!selectedEngagement.value) return;
  clearMessages();
  saving.value = true;
  try {
    await apiClient.post(`/audits/engagements/${selectedEngagement.value.id}/findings`, {
      ...findingForm,
      criteria: cleanOptional(findingForm.criteria),
      cause: cleanOptional(findingForm.cause),
      consequence: cleanOptional(findingForm.consequence),
    });
    Object.assign(findingForm, { reference: '', title: '', severity: 'moderate', criteria: '', condition: '', cause: '', consequence: '' });
    success.value = 'Constat enregistré et historisé.';
    await loadFindings(selectedEngagement.value.id);
  } catch (err) {
    error.value = err.response?.data?.detail || 'L’enregistrement du constat a échoué.';
  } finally {
    saving.value = false;
  }
}
async function addFindingEvent(finding) {
  const content = responseDrafts[finding.id]?.trim();
  if (!content) return;
  clearMessages();
  saving.value = true;
  try {
    await apiClient.post(`/audits/findings/${finding.id}/events`, {
      event_type: responseTypes[finding.id] || 'management_response',
      content,
    });
    responseDrafts[finding.id] = '';
    success.value = 'Réponse ajoutée à l’historique du constat.';
    await loadFindingEvents(finding.id);
  } catch (err) {
    error.value = err.response?.data?.detail || 'Impossible d’ajouter cette réponse.';
  } finally {
    saving.value = false;
  }
}
async function decideFinding(finding) {
  const responseEvent = latestFindingEvent(finding.id);
  const rationale = decisionDrafts[finding.id]?.trim();
  if (!responseEvent || !rationale || hasDecisionForLatest(finding.id)) return;
  clearMessages();
  saving.value = true;
  try {
    const { data: createdDecision } = await apiClient.post(`/audits/findings/${finding.id}/decisions`, {
      response_event_id: responseEvent.id,
      decision: decisionTypes[finding.id] || 'accepted',
      rationale,
    });
    // The POST response is the authoritative persisted record. Reflect it
    // immediately instead of relying on a second GET to refresh the panel.
    findingDecisions.value = {
      ...findingDecisions.value,
      [finding.id]: [...(findingDecisions.value[finding.id] || []), createdDecision],
    };
    decisionDrafts[finding.id] = '';
    success.value = 'Décision indépendante enregistrée et historisée.';
  } catch (err) {
    error.value = err.response?.data?.detail || 'Impossible d’enregistrer cette décision.';
  } finally {
    saving.value = false;
  }
}
async function createRecommendation() {
  if (!findings.value.length) return;
  clearMessages();
  saving.value = true;
  try {
    const payload = {
      reference: recommendationForm.reference,
      title: recommendationForm.title,
      description: recommendationForm.description,
      priority: recommendationForm.priority,
      owner_id: cleanOptional(recommendationForm.owner_id),
      due_date: cleanOptional(recommendationForm.due_date),
      risk_id: cleanOptional(recommendationForm.risk_id),
      action_item_id: cleanOptional(recommendationForm.action_item_id),
    };
    await apiClient.post('/audits/findings/' + recommendationForm.finding_id + '/recommendations', payload);
    Object.assign(recommendationForm, { finding_id: '', reference: '', title: '', description: '', priority: 'moderate', owner_id: '', due_date: '', risk_id: '', action_item_id: '' });
    success.value = 'Recommandation créée et historisée.';
    await loadFindings(selectedEngagement.value.id);
  } catch (err) {
    error.value = err.response?.data?.detail || 'La création de la recommandation a échoué.';
  } finally { saving.value = false; }
}
async function addRecommendationEvent(recommendation) {
  const comment = recommendationCommentDrafts[recommendation.id]?.trim();
  const status = recommendationStatusDrafts[recommendation.id] || recommendationStatusOptions(recommendation.id)[0];
  if (!comment || !status) return;
  clearMessages();
  saving.value = true;
  try {
    const { data } = await apiClient.post('/audits/recommendations/' + recommendation.id + '/events', { status, comment });
    recommendationEvents.value = { ...recommendationEvents.value, [recommendation.id]: [...(recommendationEvents.value[recommendation.id] || []), data] };
    recommendationCommentDrafts[recommendation.id] = '';
    recommendationStatusDrafts[recommendation.id] = '';
    success.value = 'Suivi de la recommandation enregistré.';
  } catch (err) {
    error.value = err.response?.data?.detail || 'Impossible d’enregistrer le suivi de la recommandation.';
  } finally { saving.value = false; }
}
async function addScopeItem() {
  if (!selectedEngagement.value) return;
  clearMessages();
  saving.value = true;
  try {
    await apiClient.post(`/audits/engagements/${selectedEngagement.value.id}/scope`, {
      ...scopeForm,
      target_reference: cleanOptional(scopeForm.target_reference),
      justification: cleanOptional(scopeForm.justification),
    });
    Object.assign(scopeForm, { item_type: '', target_reference: '', description: '', justification: '', is_included: true });
    success.value = 'Élément ajouté au périmètre.';
    await loadScope(selectedEngagement.value.id);
  } catch (err) {
    error.value = err.response?.data?.detail || 'L’ajout au périmètre a échoué.';
  } finally {
    saving.value = false;
  }
}
onMounted(reload);
</script>

<style scoped>
.audits-page { max-width: 1440px; margin: 0 auto; color: #172033; }
.page-heading, .panel-heading { display: flex; align-items: center; justify-content: space-between; gap: 1rem; }
.page-heading { margin-bottom: 1.5rem; }
.eyebrow { color: #64748b; font-size: .72rem; font-weight: 700; letter-spacing: .12em; margin-bottom: .35rem; }
h1 { font-size: 1.8rem; margin-bottom: .35rem; }
.subtitle, .panel-heading p { color: #64748b; font-size: .9rem; }
.audit-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1rem; align-items: start; }
.panel { background: #fff; border: 1px solid #e2e8f0; border-radius: 12px; padding: 1.2rem; box-shadow: 0 1px 2px rgba(15,23,42,.04); }
.panel-heading { margin-bottom: 1rem; }
.panel-heading h2 { font-size: 1.1rem; margin-bottom: .2rem; }
.count { background: #f1f5f9; border-radius: 999px; color: #334155; font-size: .8rem; font-weight: 700; padding: .25rem .6rem; }
.entry-form { border-top: 1px solid #e2e8f0; border-bottom: 1px solid #e2e8f0; display: grid; gap: .8rem; padding: 1rem 0; margin-bottom: .8rem; }
.form-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .7rem; }
label { display: grid; gap: .35rem; color: #475569; font-size: .82rem; font-weight: 600; }
input, select, textarea { width: 100%; border: 1px solid #cbd5e1; border-radius: 7px; padding: .6rem .65rem; color: #172033; background: #fff; font: inherit; font-weight: 400; min-width: 0; }
textarea { resize: vertical; }
input:focus, select:focus, textarea:focus { outline: 2px solid #c4b5fd; border-color: #8b5cf6; }
.primary-button, .secondary-button { border: 0; border-radius: 7px; padding: .65rem .9rem; font-weight: 700; cursor: pointer; }
.primary-button { justify-self: start; background: #6d4acb; color: #fff; }
.secondary-button { background: #eef2ff; color: #4338ca; }
button:disabled { opacity: .55; cursor: not-allowed; }
.record-list { list-style: none; display: grid; }
.record-list li { display: flex; align-items: center; justify-content: space-between; gap: .8rem; border-bottom: 1px solid #edf1f5; padding: .8rem .25rem; }
.record-list li:last-child { border-bottom: 0; }
.record-list strong { display: block; font-size: .9rem; }
.record-list small { display: block; color: #64748b; font-size: .75rem; margin-top: .2rem; overflow-wrap: anywhere; }
.status { white-space: nowrap; border-radius: 999px; background: #f1f5f9; color: #475569; padding: .25rem .55rem; font-size: .7rem; font-weight: 700; }
.status.included { background: #dcfce7; color: #166534; }
.status.excluded { background: #fee2e2; color: #991b1b; }
.record-select { display: flex; width: 100%; align-items: center; justify-content: space-between; gap: .7rem; border: 0; background: transparent; color: inherit; text-align: left; cursor: pointer; padding: 0; }
.record-list li.selected { background: #f5f3ff; border-radius: 7px; padding-inline: .6rem; }
.scope-panel { margin-top: 1rem; }
.report-version-workspace { border-top: 1px solid #e2e8f0; margin: 1.2rem 0; padding-top: 1.2rem; }\n.report-version-detail { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 1rem; margin-top: .8rem; }\n.hash-value { color: #64748b; font-size: .72rem; overflow-wrap: anywhere; }\n.report-version-events { display: grid; gap: .6rem; padding-left: 1.2rem; }\n.report-version-events li { padding: .5rem 0; border-bottom: 1px solid #e2e8f0; }\n.report-version-events small { display: block; color: #64748b; }\n.report-version-events p { margin: .2rem 0; font-size: .84rem; }\n.report-version-actions { display: grid; gap: .7rem; margin-top: .8rem; }\n.panel-actions { display: flex; flex-wrap: wrap; gap: .5rem; }\n.evidence-workspace { border-top: 1px solid #e2e8f0; margin: 1.2rem 0; padding-top: 1.2rem; }\n.evidence-item { align-items: flex-start !important; }\n.evidence-actions { display: grid; gap: .45rem; justify-items: end; }\n.integrity-ok { color: #166534 !important; }\n.integrity-error { color: #991b1b !important; font-weight: 700; }\n.finding-section { border-top: 1px solid #e2e8f0; margin-top: 1.3rem; padding-top: 1.2rem; }
.finding-item { align-items: flex-start !important; }
.recommendation-section { border-top: 1px solid #e2e8f0; margin-top: 1.2rem; padding-top: 1.2rem; }
.recommendation-item { align-items: flex-start !important; }
.finding-events { margin-top: .7rem; border-left: 2px solid #c4b5fd; padding-left: .7rem; }
.finding-event { margin-top: .45rem; }
.finding-event p { margin: .2rem 0; white-space: pre-wrap; overflow-wrap: anywhere; font-size: .82rem; }
.response-form { display: grid; gap: .55rem; margin-top: .7rem; padding-top: .7rem; border-top: 1px dashed #cbd5e1; }
.status.severity-low { background: #dcfce7; color: #166534; }
.status.severity-moderate { background: #fef3c7; color: #92400e; }
.status.severity-high { background: #ffedd5; color: #9a3412; }
.status.severity-critical { background: #fee2e2; color: #991b1b; }
.checkbox-label { display: flex; align-items: center; gap: .55rem; }
.checkbox-label input { width: auto; }
.empty-state { color: #64748b; padding: 1rem .3rem; font-size: .88rem; }
.immutability-note { color: #64748b; font-size: .76rem; margin-top: 1rem; }
.alert { border-radius: 8px; padding: .75rem 1rem; margin-bottom: 1rem; font-size: .88rem; }
.alert.error { background: #fee2e2; color: #991b1b; }
.alert.success { background: #dcfce7; color: #166534; }
@media (max-width: 900px) { .audit-grid { grid-template-columns: 1fr; } }
@media (max-width: 560px) { .page-heading { align-items: flex-start; } .form-grid { grid-template-columns: 1fr; } .panel { padding: .9rem; } }
</style>
