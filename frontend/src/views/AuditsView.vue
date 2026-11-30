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
        <span class="count">{{ scopeItems.length }}</span>
      </div>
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
const programs = ref([]);
const engagements = ref([]);
const scopeItems = ref([]);
const findings = ref([]);
const findingEvents = ref({});
const findingDecisions = ref({});
const responseDrafts = reactive({});
const responseTypes = reactive({});
const decisionDrafts = reactive({});
const decisionTypes = reactive({});
const selectedEngagement = ref(null);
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
    await Promise.all(data.map((finding) => loadFindingEvents(finding.id)));
  } finally {
    findingsLoading.value = false;
  }
}
async function reload() {
  clearMessages();
  loading.value = true;
  try {
    await Promise.all([loadPrograms(), loadEngagements()]);
    if (selectedEngagement.value) await Promise.all([loadScope(selectedEngagement.value.id), loadFindings(selectedEngagement.value.id)]);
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
async function selectEngagement(engagement) {
  selectedEngagement.value = engagement;
  scopeItems.value = [];
  findings.value = [];
  findingEvents.value = {};
  findingDecisions.value = {};
  clearMessages();
  try {
    await Promise.all([loadScope(engagement.id), loadFindings(engagement.id)]);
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
.finding-section { border-top: 1px solid #e2e8f0; margin-top: 1.3rem; padding-top: 1.2rem; }
.finding-item { align-items: flex-start !important; }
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
