<template>
  <Teleport to="body">
    <div v-if="isOpen" class="risk-lifecycle-overlay" @click.self="$emit('close')">
      <section class="risk-lifecycle-panel" role="dialog" aria-modal="true" aria-labelledby="risk-lifecycle-title">
        <header class="lifecycle-header">
          <div>
            <h2 id="risk-lifecycle-title">Évaluations du risque — {{ risk?.ref }}</h2>
            <p>{{ risk?.title }}</p>
          </div>
          <button type="button" class="lifecycle-close" aria-label="Fermer" @click="$emit('close')">✕</button>
        </header>

        <div class="lifecycle-body">
          <p v-if="error" class="lifecycle-error" role="alert">{{ error }}</p>
          <p v-if="loading" class="lifecycle-muted" aria-live="polite">Chargement du cycle de vie…</p>

          <section class="lifecycle-section">
            <h3>Historique des statuts</h3>
            <div v-if="statusEvents.length" class="lifecycle-assessment-list">
              <article v-for="event in statusEvents" :key="event.id" class="lifecycle-assessment">
                <div class="assessment-topline">
                  <strong>{{ event.from_status }} → {{ event.to_status }}</strong>
                  <small>{{ formatDate(event.occurred_at) }}</small>
                </div>
                <p v-if="event.reason">{{ event.reason }}</p>
                <small>Origine : {{ statusSourceLabel(event.source_kind) }} · Acteur : {{ event.actor_id }}</small>
              </article>
            </div>
            <p v-else-if="!loading" class="lifecycle-muted">Aucun changement de statut historisé.</p>
            <form v-if="canTransitionStatus" class="lifecycle-form" @submit.prevent="createStatusTransition">
              <h4>Enregistrer une transition motivée</h4>
              <label>Nouveau statut
                <select v-model="statusForm.target_status" required>
                  <option v-for="target in statusTargets" :key="target" :value="target">{{ target }}</option>
                </select>
              </label>
              <label>Motif obligatoire
                <textarea v-model="statusForm.reason" required minlength="3" maxlength="2000" rows="2"></textarea>
              </label>
              <p class="lifecycle-note">« Accepté » n'est pas proposé ici : l'acceptation formelle exige une décision de gouvernance distincte. « En traitement » et « Traité » exigent un plan documenté.</p>
              <button type="submit" class="lifecycle-primary" :disabled="savingStatus || !statusForm.reason.trim()">
                {{ savingStatus ? 'Enregistrement…' : 'Enregistrer la transition' }}
              </button>
            </form>
          </section>

          <section class="lifecycle-section">
            <h3>Méthodologies de cotation</h3>
            <p class="lifecycle-note">
              Les méthodes créées ici restent en brouillon. Leur activation nécessite une décision de gouvernance documentée.
            </p>
            <div v-if="methodologies.length" class="lifecycle-method-list">
              <article v-for="method in methodologies" :key="method.id" class="lifecycle-method">
                <div>
                  <strong>{{ method.name }}</strong>
                  <small>{{ method.code }} · v{{ method.version }}</small>
                </div>
                <span class="lifecycle-status" :class="'method-' + method.status">{{ method.status }}</span>
              </article>
            </div>
            <p v-else class="lifecycle-muted">Aucune méthodologie enregistrée.</p>

            <form v-if="canManageMethodologies" class="lifecycle-form" @submit.prevent="createMethodology">
              <h4>Créer une méthodologie (brouillon)</h4>
              <div class="lifecycle-form-grid">
                <label>Code
                  <input v-model="methodForm.code" required minlength="2" maxlength="50" pattern="[A-Za-z0-9][A-Za-z0-9._-]*" />
                </label>
                <label>Version
                  <input v-model="methodForm.version" required maxlength="30" />
                </label>
              </div>
              <label>Nom
                <input v-model="methodForm.name" required minlength="3" maxlength="255" />
              </label>
              <label>Description
                <textarea v-model="methodForm.description" rows="2" maxlength="5000"></textarea>
              </label>
              <p class="lifecycle-note">Échelle 1–5 et règle impact × vraisemblance. Le serveur contrôle le score ; la méthode reste inactive.</p>
              <button type="submit" class="lifecycle-primary" :disabled="savingMethodology">
                {{ savingMethodology ? 'Enregistrement…' : 'Enregistrer le brouillon' }}
              </button>
            </form>
          </section>

          <section class="lifecycle-section">
            <h3>Demandes d'acceptation du risque résiduel</h3>
            <p class="lifecycle-note">Les demandes restent au statut « proposée ». Aucune autorité, approbation ou acceptation formelle n'est présumée par l'application.</p>
            <div v-if="acceptanceProposals.length" class="lifecycle-assessment-list">
              <article v-for="proposal in acceptanceProposals" :key="proposal.id" class="lifecycle-assessment">
                <div class="assessment-topline">
                  <strong>Demande d'acceptation</strong>
                  <span class="lifecycle-status">Proposée · en attente</span>
                </div>
                <p>{{ proposal.justification }}</p>
                <small>Évaluation résiduelle : {{ proposal.residual_assessment_id }} · {{ formatDate(proposal.proposed_at) }}</small>
                <small>Proposée par : {{ proposal.proposed_by_id }}</small>
              </article>
            </div>
            <p v-else-if="!loading" class="lifecycle-muted">Aucune demande d'acceptation enregistrée.</p>
            <form v-if="canProposeAcceptance && residualAssessments.length" class="lifecycle-form" @submit.prevent="createAcceptanceProposal">
              <h4>Soumettre une demande d'acceptation</h4>
              <label>Évaluation résiduelle de référence
                <select v-model="acceptanceForm.residual_assessment_id" required>
                  <option value="" disabled>Choisir une évaluation résiduelle</option>
                  <option v-for="item in residualAssessments" :key="item.id" :value="item.id">
                    {{ formatDate(item.assessed_at) }} · {{ item.score }}/25 · {{ item.rationale }}
                  </option>
                </select>
              </label>
              <label>Justification de la demande
                <textarea v-model="acceptanceForm.justification" required minlength="3" maxlength="5000" rows="3"></textarea>
              </label>
              <label>Référence documentaire (facultatif)
                <input v-model="acceptanceForm.source_reference" maxlength="255" />
              </label>
              <p class="lifecycle-note">Cette opération crée uniquement une demande en attente. La décision finale doit être prise hors de ce formulaire, selon les délégations et règles CTF approuvées.</p>
              <button type="submit" class="lifecycle-primary" :disabled="savingAcceptance || !acceptanceForm.justification.trim() || !acceptanceForm.residual_assessment_id">
                {{ savingAcceptance ? 'Enregistrement…' : 'Soumettre la demande d’acceptation' }}
              </button>
            </form>
            <p v-else-if="canProposeAcceptance && !residualAssessments.length" class="lifecycle-muted">
              Une évaluation résiduelle est nécessaire avant de soumettre une demande d'acceptation.
            </p>
          </section>

          <section class="lifecycle-section">
            <h3>Historique des évaluations</h3>
            <div v-if="assessments.length" class="lifecycle-assessment-list">
              <article v-for="item in assessments" :key="item.id" class="lifecycle-assessment">
                <div class="assessment-topline">
                  <strong>{{ item.assessment_kind === 'inherent' ? 'Inhérente' : 'Résiduelle' }}</strong>
                  <span class="assessment-score">{{ item.score }}/25</span>
                </div>
                <p>Impact {{ item.impact }} × vraisemblance {{ item.likelihood }} · {{ formatDate(item.assessed_at) }}</p>
                <p>{{ item.rationale }}</p>
                <small>Méthodologie : {{ methodologyLabel(item.methodology_id) }} · Source : {{ item.source_kind }}{{ item.source_reference ? ' — ' + item.source_reference : '' }}</small>
                <small v-if="item.supersedes_assessment_id">Remplace une évaluation antérieure</small>
              </article>
            </div>
            <p v-else-if="!loading" class="lifecycle-muted">Aucune évaluation enregistrée.</p>

            <form v-if="canAssess && activeMethodologies.length" class="lifecycle-form" @submit.prevent="createAssessment">
              <h4>Nouvelle évaluation</h4>
              <label>Méthodologie active
                <select v-model="assessmentForm.methodology_id" required>
                  <option value="" disabled>Choisir une méthode</option>
                  <option v-for="method in activeMethodologies" :key="method.id" :value="method.id">
                    {{ method.name }} · {{ method.code }} v{{ method.version }}
                  </option>
                </select>
              </label>
              <label>Type d'évaluation
                <select v-model="assessmentForm.assessment_kind">
                  <option value="inherent">Risque inhérent</option>
                  <option value="residual">Risque résiduel</option>
                </select>
              </label>
              <div class="lifecycle-form-grid">
                <label>Impact (1–5)
                  <select v-model.number="assessmentForm.impact">
                    <option v-for="value in 5" :key="'impact-' + value" :value="value">{{ value }}</option>
                  </select>
                </label>
                <label>Vraisemblance (1–5)
                  <select v-model.number="assessmentForm.likelihood">
                    <option v-for="value in 5" :key="'likelihood-' + value" :value="value">{{ value }}</option>
                  </select>
                </label>
              </div>
              <p class="lifecycle-score-preview">Score calculé côté serveur : {{ assessmentForm.impact * assessmentForm.likelihood }}/25</p>
              <label>Remplace une évaluation (facultatif)
                <select v-model="assessmentForm.supersedes_assessment_id">
                  <option value="">Nouvelle évaluation indépendante</option>
                  <option v-for="item in replaceableAssessments" :key="item.id" :value="item.id">
                    {{ item.assessment_kind === 'inherent' ? 'Inhérente' : 'Résiduelle' }} · {{ formatDate(item.assessed_at) }} · {{ item.score }}/25
                  </option>
                </select>
              </label>
              <label>Justification
                <textarea v-model="assessmentForm.rationale" required minlength="3" maxlength="5000" rows="3"></textarea>
              </label>
              <label>Type de source
                <select v-model="assessmentForm.source_kind">
                  <option value="direct">Évaluation directe</option>
                  <option value="evidence_reference">Référence de preuve</option>
                </select>
              </label>
              <label v-if="assessmentForm.source_kind === 'evidence_reference'">Référence de preuve
                <input v-model="assessmentForm.source_reference" required maxlength="255" />
              </label>
              <button type="submit" class="lifecycle-primary" :disabled="savingAssessment">
                {{ savingAssessment ? 'Enregistrement…' : 'Enregistrer l’évaluation' }}
              </button>
            </form>
            <p v-else-if="canAssess && !activeMethodologies.length" class="lifecycle-note">
              Aucune méthodologie active. L'enregistrement des évaluations reste désactivé jusqu'à l'approbation d'une méthode.
            </p>
          </section>

          <section class="lifecycle-section">
            <h3>Propositions de traitement</h3>
            <p class="lifecycle-note">
              Les enregistrements sont des propositions non approuvées. Leur validation formelle dépendra du processus de gouvernance CTF.
            </p>
            <div v-if="treatmentDecisions.length" class="lifecycle-assessment-list">
              <article v-for="decision in treatmentDecisions" :key="decision.id" class="lifecycle-assessment">
                <div class="assessment-topline">
                  <strong>{{ decision.strategy_label }} ({{ decision.strategy_code }})</strong>
                  <span class="lifecycle-status">Proposée</span>
                </div>
                <p>{{ decision.rationale }}</p>
                <small v-if="decision.scope">Périmètre : {{ decision.scope }}</small>
                <small>{{ decision.action_ids.length }} action(s) associée(s) · {{ formatDate(decision.proposed_at) }}</small>
                <small v-if="decision.supersedes_decision_id">Remplace une proposition antérieure</small>
              </article>
            </div>
            <p v-else-if="!loading" class="lifecycle-muted">Aucune proposition de traitement enregistrée.</p>

            <form v-if="canProposeTreatment" class="lifecycle-form" @submit.prevent="createTreatmentProposal">
              <h4>Enregistrer une proposition</h4>
              <div class="lifecycle-form-grid">
                <label>Code de stratégie
                  <input v-model="treatmentForm.strategy_code" required minlength="2" maxlength="50" pattern="[A-Za-z0-9][A-Za-z0-9._-]*" />
                </label>
                <label>Libellé
                  <input v-model="treatmentForm.strategy_label" required minlength="3" maxlength="255" />
                </label>
              </div>
              <label>Périmètre
                <textarea v-model="treatmentForm.scope" rows="2" maxlength="5000"></textarea>
              </label>
              <label>Justification
                <textarea v-model="treatmentForm.rationale" required minlength="3" maxlength="5000" rows="3"></textarea>
              </label>
              <fieldset v-if="availableActions.length" class="lifecycle-actions">
                <legend>Actions correctives associées</legend>
                <label v-for="action in availableActions" :key="action.id" class="lifecycle-action-option">
                  <input v-model="treatmentForm.action_ids" type="checkbox" :value="action.id" />
                  <span>{{ action.title }} · {{ action.status }}</span>
                </label>
              </fieldset>
              <p v-else class="lifecycle-muted">Aucune action corrective disponible pour ce risque.</p>
              <label>Référence documentaire (facultatif)
                <input v-model="treatmentForm.source_reference" maxlength="255" />
              </label>
              <p class="lifecycle-note">Cette opération crée une proposition immuable au statut « proposée ». Elle ne vaut pas approbation ni acceptation du risque.</p>
              <button type="submit" class="lifecycle-primary" :disabled="savingTreatment">
                {{ savingTreatment ? 'Enregistrement…' : 'Enregistrer la proposition' }}
              </button>
            </form>
          </section>
        </div>
      </section>
    </div>
  </Teleport>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue';
import apiClient from '@/services/api';
import {
  buildAssessmentPayload, buildMethodologyPayload, buildTreatmentProposalPayload,
  buildStatusTransitionPayload, buildAcceptanceProposalPayload,
} from '@/services/riskLifecycle';

const props = defineProps({
  isOpen: { type: Boolean, default: false },
  risk: { type: Object, default: null },
  canAssess: { type: Boolean, default: false },
  canManageMethodologies: { type: Boolean, default: false },
  canProposeTreatment: { type: Boolean, default: false },
  canTransitionStatus: { type: Boolean, default: false },
  canProposeAcceptance: { type: Boolean, default: false },
});
const emit = defineEmits(['close', 'status-updated']);

const loading = ref(false);
const savingMethodology = ref(false);
const savingAssessment = ref(false);
const savingTreatment = ref(false);
const savingStatus = ref(false);
const savingAcceptance = ref(false);
const error = ref('');
const methodologies = ref([]);
const statusEvents = ref([]);
const acceptanceProposals = ref([]);
const assessments = ref([]);
const treatmentDecisions = ref([]);
const availableActions = ref([]);
const methodForm = reactive({ code: '', version: '1.0', name: '', description: '' });
const statusForm = reactive({ target_status: 'En traitement', reason: '' });
const acceptanceForm = reactive({ residual_assessment_id: '', justification: '', source_reference: '' });
const residualAssessments = computed(() => assessments.value.filter(item => item.assessment_kind === 'residual'));
const currentStatus = ref('');
const statusTargets = computed(() => ['Ouvert', 'En traitement', 'Traité'].filter(value => value !== currentStatus.value));
const treatmentForm = reactive({
  strategy_code: '',
  strategy_label: '',
  scope: '',
  rationale: '',
  action_ids: [],
  source_reference: '',
});
const assessmentForm = reactive({
  methodology_id: '',
  assessment_kind: 'inherent',
  impact: 3,
  likelihood: 3,
  rationale: '',
  supersedes_assessment_id: '',
  source_kind: 'direct',
  source_reference: '',
});
const activeMethodologies = computed(() => methodologies.value.filter(item => item.status === 'active'));
const replaceableAssessments = computed(() =>
  assessments.value.filter(item => item.assessment_kind === assessmentForm.assessment_kind)
);

watch(() => [props.isOpen, props.risk?.id], ([open, riskId]) => {
  if (open && riskId) {
    currentStatus.value = props.risk.status || 'Ouvert';
    statusForm.target_status = ['Ouvert', 'En traitement', 'Traité'].find(value => value !== currentStatus.value) || 'Ouvert';
    statusForm.reason = '';
    loadData();
  }
}, { immediate: true });

async function loadData() {
  loading.value = true;
  error.value = '';
  try {
    const requests = [
      apiClient.get('/risks/methodologies'),
      apiClient.get(`/risks/${props.risk.id}/assessments`),
      apiClient.get(`/risks/${props.risk.id}/treatment-decisions`),
      apiClient.get('/risks/' + props.risk.id + '/status-history'),
      apiClient.get('/risks/' + props.risk.id + '/acceptances'),
    ];
    if (props.canProposeTreatment) {
      requests.push(apiClient.get('/actions/', { params: { risk_id: props.risk.id } }));
    }
    const [methodResponse, assessmentResponse, treatmentResponse, statusResponse, acceptanceResponse, actionResponse] = await Promise.all(requests);
    methodologies.value = Array.isArray(methodResponse.data) ? methodResponse.data : [];
    assessments.value = Array.isArray(assessmentResponse.data) ? assessmentResponse.data : [];
    treatmentDecisions.value = Array.isArray(treatmentResponse.data) ? treatmentResponse.data : [];
    statusEvents.value = Array.isArray(statusResponse.data) ? statusResponse.data : [];
    acceptanceProposals.value = Array.isArray(acceptanceResponse.data) ? acceptanceResponse.data : [];
    availableActions.value = Array.isArray(actionResponse?.data) ? actionResponse.data : [];
  } catch (err) {
    error.value = err.response?.data?.detail || 'Impossible de charger le cycle de vie du risque.';
  } finally {
    loading.value = false;
  }
}

function statusSourceLabel(source) {
  if (source === 'transition_api') return 'workflow de transition';
  if (source === 'legacy_api') return 'ancienne API (compatibilité)';
  return 'source non précisée';
}

function methodologyLabel(id) {
  const method = methodologies.value.find(item => item.id === id);
  return method ? `${method.code} v${method.version}` : 'Méthodologie inconnue';
}

function formatDate(value) {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? '—' : date.toLocaleString('fr-FR');
}

async function createAcceptanceProposal() {
  savingAcceptance.value = true;
  error.value = '';
  try {
    await apiClient.post(
      '/risks/' + props.risk.id + '/acceptances',
      buildAcceptanceProposalPayload(acceptanceForm),
    );
    Object.assign(acceptanceForm, { residual_assessment_id: '', justification: '', source_reference: '' });
    await loadData();
  } catch (err) {
    error.value = err.response?.data?.detail || 'Impossible de soumettre la demande d’acceptation.';
  } finally {
    savingAcceptance.value = false;
  }
}

async function createStatusTransition() {
  savingStatus.value = true;
  error.value = '';
  try {
    const { data } = await apiClient.post(
      '/risks/' + props.risk.id + '/transitions',
      buildStatusTransitionPayload(statusForm),
    );
    currentStatus.value = data.status;
    statusForm.reason = '';
    emit('status-updated', data);
    await loadData();
    statusForm.target_status = statusTargets.value[0] || 'Ouvert';
  } catch (err) {
    error.value = err.response?.data?.detail || 'Impossible d’enregistrer la transition.';
  } finally {
    savingStatus.value = false;
  }
}

async function createMethodology() {
  savingMethodology.value = true;
  error.value = '';
  try {
    await apiClient.post('/risks/methodologies', buildMethodologyPayload(methodForm));
    Object.assign(methodForm, { code: '', version: '1.0', name: '', description: '' });
    await loadData();
  } catch (err) {
    error.value = err.response?.data?.detail || 'Impossible de créer la méthodologie.';
  } finally {
    savingMethodology.value = false;
  }
}

async function createTreatmentProposal() {
  savingTreatment.value = true;
  error.value = '';
  try {
    await apiClient.post(
      `/risks/${props.risk.id}/treatment-decisions`,
      buildTreatmentProposalPayload(treatmentForm),
    );
    Object.assign(treatmentForm, {
      strategy_code: '', strategy_label: '', scope: '',
      rationale: '', action_ids: [], source_reference: '',
    });
    await loadData();
  } catch (err) {
    error.value = err.response?.data?.detail || 'Impossible d’enregistrer la proposition de traitement.';
  } finally {
    savingTreatment.value = false;
  }
}

async function createAssessment() {
  savingAssessment.value = true;
  error.value = '';
  try {
    await apiClient.post(
      `/risks/${props.risk.id}/assessments`,
      buildAssessmentPayload(assessmentForm),
    );
    Object.assign(assessmentForm, {
      rationale: '', supersedes_assessment_id: '',
      source_kind: 'direct', source_reference: '',
    });
    await loadData();
  } catch (err) {
    error.value = err.response?.data?.detail || 'Impossible d’enregistrer l’évaluation.';
  } finally {
    savingAssessment.value = false;
  }
}
</script>

<style scoped>
.risk-lifecycle-overlay { position:fixed; inset:0; z-index:2100; display:flex; justify-content:center; align-items:center; padding:1rem; background:rgba(15,23,42,.62); }
.risk-lifecycle-panel { width:min(900px,100%); max-height:92vh; display:flex; flex-direction:column; overflow:hidden; background:#fff; border-radius:14px; box-shadow:0 24px 60px rgba(15,23,42,.25); }
.lifecycle-header { display:flex; justify-content:space-between; align-items:flex-start; gap:1rem; padding:1.25rem 1.5rem; border-bottom:1px solid #e2e8f0; }
.lifecycle-header h2 { margin:0; color:#0f172a; font-size:1.2rem; }
.lifecycle-header p { margin:.35rem 0 0; color:#64748b; }
.lifecycle-close { border:0; background:transparent; color:#64748b; font-size:1.35rem; cursor:pointer; }
.lifecycle-body { overflow-y:auto; padding:1.25rem 1.5rem; }
.lifecycle-section { margin-bottom:1.5rem; }
.lifecycle-section h3 { margin:0 0 .75rem; color:#0f172a; font-size:1.05rem; }
.lifecycle-section h4 { margin:0; color:#334155; font-size:.95rem; }
.lifecycle-note,.lifecycle-muted { color:#64748b; font-size:.85rem; }
.lifecycle-note { padding:.65rem .8rem; background:#f8fafc; border-left:3px solid #94a3b8; }
.lifecycle-error { padding:.65rem .8rem; color:#991b1b; background:#fef2f2; border-radius:6px; }
.lifecycle-method-list,.lifecycle-assessment-list { display:grid; gap:.65rem; }
.lifecycle-method,.lifecycle-assessment { padding:.8rem 1rem; border:1px solid #e2e8f0; border-radius:8px; background:#fff; }
.lifecycle-method { display:flex; justify-content:space-between; align-items:center; gap:1rem; }
.lifecycle-method strong,.lifecycle-method small { display:block; }
.lifecycle-method small,.lifecycle-assessment small { color:#64748b; font-size:.78rem; }
.lifecycle-status { padding:.2rem .55rem; border-radius:999px; background:#f1f5f9; color:#475569; font-size:.75rem; }
.method-active { background:#dcfce7; color:#166534; }
.method-retired { background:#e2e8f0; color:#475569; }
.lifecycle-form { display:grid; gap:.7rem; margin-top:1rem; padding:1rem; border:1px dashed #cbd5e1; border-radius:9px; background:#f8fafc; }
.lifecycle-form label { display:grid; gap:.3rem; color:#475569; font-size:.82rem; font-weight:600; }
.lifecycle-form input,.lifecycle-form textarea,.lifecycle-form select { width:100%; min-height:38px; padding:.5rem .6rem; border:1px solid #cbd5e1; border-radius:6px; background:white; color:#0f172a; font:inherit; }
.lifecycle-form-grid { display:grid; grid-template-columns:1fr 1fr; gap:.7rem; }
.lifecycle-primary { width:100%; padding:.65rem .9rem; border:0; border-radius:7px; background:#0f172a; color:white; font-weight:600; cursor:pointer; }
.lifecycle-primary:disabled { opacity:.55; cursor:not-allowed; }
.lifecycle-score-preview { margin:0; color:#334155; font-size:.85rem; font-weight:600; }
.lifecycle-actions { display:grid; gap:.45rem; padding:.65rem; border:1px solid #cbd5e1; border-radius:6px; }
.lifecycle-actions legend { padding:0 .3rem; color:#475569; font-size:.82rem; font-weight:600; }
.lifecycle-action-option { display:flex !important; grid-template-columns:auto 1fr; align-items:center; gap:.5rem !important; font-weight:400 !important; }
.lifecycle-action-option input { width:auto; min-height:auto; }
.assessment-topline { display:flex; justify-content:space-between; align-items:center; }
.assessment-score { padding:.2rem .55rem; border-radius:999px; background:#e0f2fe; color:#075985; font-weight:700; }
.lifecycle-assessment p { margin:.45rem 0; color:#334155; font-size:.86rem; white-space:pre-wrap; }
.lifecycle-assessment small { display:block; margin-top:.25rem; }
@media (max-width:600px) { .lifecycle-form-grid { grid-template-columns:1fr; } .risk-lifecycle-overlay { padding:.35rem; } .risk-lifecycle-panel { max-height:96vh; } }
</style>
