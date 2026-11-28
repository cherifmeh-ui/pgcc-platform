# PGCC — Conception cible du cycle de vie GRC des risques

**Statut :** conception et première tranche technique/API implémentées ; décisions métier CTF encore non activées  
**Date :** 28 novembre 2026  
**Branche :** `chore/phase0-stabilization`  
**Périmètre :** Phase 2 — évaluations, traitement, acceptation et historique des risques

Ce document formalise une cible additive à partir du modèle legacy actuel. Il ne vaut pas approbation de la méthodologie de risque ni des délégations de pouvoir de la CTF.

## 1. État de départ

Le modèle `Risk` conserve aujourd'hui un seul couple impact/vraisemblance, un score courant, un statut et un champ texte `treatment_plan`. Le score est calculé par le service selon la formule initiale impact × vraisemblance (échelle 1–5). Les migrations `0030` et `0031` protègent les invariants du score, l'unicité de référence et la conservation des actions.

Ces éléments restent compatibles avec les usages existants mais ne constituent pas un historique GRC complet. En particulier, le statut « Accepté » n'est pas une décision d'acceptation formelle.

## 2. Principes non négociables

1. **Migration additive :** conserver les colonnes legacy et les contrats API actuels pendant la transition.
2. **Aucune réécriture historique :** ne pas inventer une évaluation résiduelle, une justification ou une approbation qui n'existe pas dans les données.
3. **Historique append-only :** les événements métier ne sont ni modifiés ni supprimés par les opérations ordinaires.
4. **Calcul serveur :** les scores sont calculés à partir d'une méthodologie versionnée ; le client ne fournit jamais le score de référence.
5. **Traçabilité :** auteur, horodatage UTC, méthode, valeurs, justification et lien vers l'évaluation précédente sont conservés.
6. **Autorisation explicite :** les permissions d'évaluation, de traitement et d'acceptation sont distinctes ; les rôles et délégations sont configurables et testés côté API.
7. **Pas de seuil inventé :** les seuils, niveaux d'autorité, délais de revue et règles de séparation des tâches CTF ne sont pas codés en dur sans source organisationnelle approuvée.
8. **Compatibilité :** les anciens champs restent disponibles pour les écrans et intégrations jusqu'à migration complète des consommateurs.

## 3. Modèle cible proposé

### 3.1 RiskMethodology

Référentiel versionné d'une méthode de cotation.

Champs proposés :
- `id` UUID ;
- `code` et `version` uniques ;
- `name`, `description` ;
- `scale_definition` JSONB décrivant les échelles et leurs libellés ;
- `scoring_rule` JSONB ou identifiant de stratégie calculable côté serveur ;
- `status` (draft/active/retired) ;
- `created_at`, `created_by`, et métadonnées de publication.

Une méthodologie publiée est immuable. Toute évolution crée une nouvelle version. Aucune méthodologie ne devient active par défaut à partir de cette proposition ; le déploiement doit conserver la formule legacy tant qu'aucune méthode n'a été formellement choisie.

### 3.2 RiskAssessment

Évaluation ponctuelle, immuable, inhérente ou résiduelle.

Champs proposés :
- `id` UUID, `risk_id` FK RESTRICT ;
- `assessment_kind` (inherent/residual) ;
- `methodology_id` FK RESTRICT ;
- valeurs d'impact/vraisemblance et score calculé côté serveur ;
- `rationale`, `assessed_at`, `assessed_by` ;
- `supersedes_assessment_id` nullable pour chaîner les réévaluations ;
- `source_kind` et `source_reference` pour documenter une reprise legacy sans la présenter comme une nouvelle évaluation ;
- `created_at`.

Contraintes : plages validées par la méthodologie ; score cohérent ; référence de méthode obligatoire ; type d'évaluation explicite. Une évaluation résiduelle doit pouvoir référencer le traitement auquel elle se rapporte lorsque le workflow est en place.

### 3.3 RiskTreatmentDecision

Décision de traitement associée à un risque.

Champs proposés :
- `id`, `risk_id` FK RESTRICT ;
- `strategy_code` et `strategy_label` ;
- `decision`, `rationale`, `scope` ;
- `decided_by`, `decided_at`, `status` ;
- lien facultatif vers les actions correctives existantes ;
- dates de début/fin et historique de révision.

Les stratégies sont des valeurs référentielles/configurables. Les valeurs exactes et la terminologie CTF restent à valider avant activation.

### 3.4 RiskAcceptance

Enregistrement distinct d'acceptation d'un risque résiduel.

Champs proposés :
- `id`, `risk_id` FK RESTRICT ;
- `residual_assessment_id` FK RESTRICT obligatoire ;
- `justification` non vide ;
- `authority_user_id` FK vers l'autorité identifiée ;
- `effective_at`, `review_due_at`, `expires_at` ;
- `status` (proposed/approved/rejected/revoked/expired) ;
- `approved_by`, `approved_at`, et motif de décision.

Invariants : date de revue/expiration postérieure à la date d'effet ; aucune acceptation approuvée sans évaluation résiduelle, justification et autorité ; approbateur et initiateur distincts seulement si la règle de séparation des tâches CTF le requiert et après configuration. La durée maximale et les seuils d'autorité ne sont pas codés en dur.

### 3.5 RiskStatusEvent

Journal append-only des transitions du statut courant.

Champs proposés :
- `id`, `risk_id` FK RESTRICT ;
- `from_status`, `to_status`, `reason` ;
- `actor_id`, `occurred_at` ;
- `correlation_id`, `source` (API, import, migration contrôlée).

L'événement et la mise à jour du statut courant sont enregistrés dans la même transaction. Les événements de migration historique doivent être explicitement étiquetés comme importés et ne doivent pas fabriquer un ancien statut ou un acteur.

## 4. Transactions et règles de service

- Verrouiller la ligne Risk avec `SELECT FOR UPDATE` avant une mutation de cycle de vie.
- Vérifier les permissions, la validité des relations et les préconditions avant écriture.
- Insérer l'évaluation/décision/acceptation et l'événement d'audit dans une transaction atomique.
- En cas d'échec d'audit, rollback de l'ensemble.
- Ne pas supprimer les évaluations, décisions, acceptations ni événements ; corriger par nouvel enregistrement compensatoire.
- Le champ legacy `Risk.risk_level` reste synchronisé avec le score de référence affiché tant que les anciens consommateurs existent ; la règle de sélection de l'évaluation courante doit être explicite et testée.
- Les actions restent liées au risque et leurs FK restrictives sont conservées.

## 5. API cible (proposition)

- `GET /risks/{id}/assessments`
- `POST /risks/{id}/assessments`
- `GET /risks/{id}/treatment-decisions`
- `POST /risks/{id}/treatment-decisions`
- `POST /risks/{id}/acceptances` (création d'une proposition)
- `POST /risks/{id}/acceptances/{acceptance_id}/approve`
- `POST /risks/{id}/acceptances/{acceptance_id}/reject`
- `GET /risks/{id}/history`

Les opérations de lecture appliquent les permissions risques et les filtres de portée pertinents. Les mutations ont des permissions spécifiques et ne reposent pas uniquement sur le masquage UI.

## 6. Plan de migration et de livraison

1. Ajouter les tables et contraintes sans modifier/supprimer les champs legacy.
2. Ajouter des tests migration fresh install, upgrade depuis `0031`, downgrade sûr et round-trip.
3. Créer une méthodologie legacy identifiée comme telle, uniquement si les règles de migration sont déterministes ; ne pas marquer une méthode comme « approuvée CTF ».
4. Ne convertir les données legacy qu'en snapshots de provenance, sans générer artificiellement d'évaluations inhérentes/résiduelles ni d'acceptations.
5. Implémenter services transactionnels et tests concurrence/rollback/audit.
6. Exposer API et RBAC avant l'intégration UI.
7. Ajouter UI pour historique, évaluations, décisions et acceptations.
8. Ajouter Playwright pour les parcours positifs et négatifs.
9. Revalider KPI, rapports, actifs, fournisseurs, actions et documents.

## 7. Tests de sortie requis

- score calculé serveur, méthode/version persistée et méthode immuable ;
- évaluation inhérente et résiduelle distinctes, historisées et reliées ;
- impossibilité de modifier/supprimer un enregistrement historique par les routes ordinaires ;
- transitions concurrentes sérialisées et événements cohérents ;
- acceptation impossible sans évaluation résiduelle, justification, autorité et dates valides ;
- permissions testées sur chaque route et rôle ;
- rollback atomique si audit ou persistance échoue ;
- migrations fresh/upgrade/downgrade et non-régression des champs legacy ;
- rapports et tableaux de bord qui distinguent clairement scores legacy, inhérents et résiduels.

## 8. Décisions restant dépendantes d'une source CTF

Ces points ne bloquent pas la préparation du code générique, mais doivent rester configurables et inactifs tant qu'ils ne sont pas documentés :
- matrice de cotation officielle et libellés des échelles ;
- seuils de criticité et niveaux d'escalade ;
- autorités d'acceptation et délégations ;
- séparation des tâches et éventuels seuils d'approbation ;
- fréquence maximale de revue et durée de validité des acceptations ;
- stratégies de traitement autorisées et responsabilités organisationnelles.

**Conclusion :** cette conception permet de développer un workflow GRC traçable sans casser les modules existants ni figer arbitrairement des règles métier propres à la CTF. Elle constitue la base de réalisation de l'issue #8, sous réserve de garder les paramètres organisationnels non approuvés inactifs.


## 9. État d'implémentation — fondation 0032 (28 novembre 2026)

La première tranche technique est livrée sur `chore/phase0-stabilization` :
- tables `risk_methodologies` et `risk_assessments`, avec FK restrictives, contraintes de plage/cohérence et index de consultation ;
- méthodologies en brouillon par défaut ; aucune méthode legacy/CTF n'est créée ni déclarée active ;
- évaluations immuables en base (UPDATE/DELETE refusés) ; une réévaluation doit créer un nouvel enregistrement chaîné ;
- méthodologies publiées (`active` ou `retired`) protégées contre modification/suppression ;
- migration additive `0032_risk_assessment_foundation`, sans conversion ni fabrication de données historiques ;
- modèles enregistrés pour Alembic et le schéma de développement.

La première tranche applicative est maintenant ajoutée :
- création de méthodologies via API, exclusivement en statut `draft` ; lecture de la liste selon RBAC ;
- contrat de calcul validé côté serveur pour la seule règle actuellement supportée (`impact_x_likelihood`, échelles 1–5) ; le score n'est jamais accepté depuis le client ;
- création et consultation d'évaluations inhérentes/résiduelles, avec auteur, méthode, justification, source et chaîne de remplacement ;
- évaluation refusée si la méthode n'est pas `active` ; aucun endpoint ne publie une méthode, car l'autorité et le processus d'approbation CTF ne sont pas définis ;
- permission `risks:assess` réservée au rôle admin et `risks:manage_methodologies` réservée au rôle admin ; lecture héritée de `risks:read` ;
- audit outbox écrit dans la même transaction que la mutation métier ; rollback si l'audit ne peut pas être persisté ;
- index unique partiel empêchant deux évaluations de remplacer la même évaluation, y compris en concurrence ;
- tests API, contrat de schéma et intégration PostgreSQL prévus dans les workflows.

**Toujours non implémentés :** décisions de traitement, acceptations formelles, événements de statut, UI/historique visuel et rapports. Les décisions d'autorité d'approbation, seuils et stratégies CTF restent des prérequis de gouvernance ; aucun contournement technique n'est ajouté.


## 10. Intégration UI — panneau de cycle de vie (28 novembre 2026)

Le registre `RisksView.vue` expose maintenant un panneau dédié `RiskLifecyclePanel.vue` :
- consultation des méthodologies et de leur statut ;
- création d'une méthodologie en brouillon pour les utilisateurs autorisés ;
- consultation chronologique des évaluations inhérentes/résiduelles ;
- formulaire de nouvelle évaluation affiché uniquement lorsqu'une méthode active existe et que l'utilisateur possède `risks:assess` ;
- aperçu du produit impact × vraisemblance, sans envoyer de score client ;
- sélection facultative d'une évaluation précédente à remplacer et traçabilité d'une référence de preuve.

En l'absence de méthodologie active, l'interface explique explicitement que la création d'évaluations est désactivée. Elle ne permet ni activation, ni acceptation, ni changement de statut par contournement de la gouvernance.

Validation UI :
- tests unitaires des constructeurs de payload : le statut de publication et le score ne sont jamais fournis par le navigateur ;
- Playwright `risk-lifecycle-panel.spec.js` : création d'une méthode en brouillon, absence d'activation implicite et absence de formulaire d'évaluation sans méthode active ;
- workflow push `46182682540` et workflow PR `46182686915` : **5/5 jobs réussis chacun** ;
- Playwright global : **27/27 tests réussis** sur Chromium, Firefox et WebKit.


## 11. Historique des statuts et transitions — migration 0034 (28 novembre 2026)

La tranche API de statut est maintenant implémentée de manière additive :

- table `risk_status_events` liée aux risques et aux utilisateurs par FK `RESTRICT`, indexée par risque et date ;
- trigger PostgreSQL append-only qui interdit UPDATE et DELETE des événements ;
- `GET /risks/{id}/status-history` restitue les événements du plus récent au plus ancien ;
- `POST /risks/{id}/transitions` applique une transition motivée, verrouille la ligne du risque (`SELECT FOR UPDATE`), met à jour le statut et ajoute l'événement dans la même transaction que l'audit outbox ;
- les cibles autorisées par cette API sont `Ouvert`, `En traitement` et `Traité`. Le statut `Accepté` est volontairement exclu : aucune acceptation formelle ne peut être inférée d'un changement de statut ;
- l'ancienne route `PUT /risks/{id}` reste compatible. Lorsqu'elle modifie le statut, elle produit un événement `source_kind=legacy_api` ; le motif est facultatif pour les anciens clients et reste nullable dans l'historique ;
- la nouvelle route de transition exige un motif non vide. Les statuts `En traitement` et `Traité` conservent l'exigence existante d'un plan documenté ;
- la suppression d'un risque ayant un historique de statut est refusée afin de préserver la traçabilité ;
- aucune transition historique n'est fabriquée lors de la migration : la table commence vide et ne prétend pas reconstituer les statuts passés.

### Preuves CI sur le HEAD 716b083e

- Push workflow `46184875263` : **5/5 jobs réussis**.
- Pull Request workflow `46184880748` : **5/5 jobs réussis**.
- Backend : **617 passed / 66 skipped / 1 warning**.
- PostgreSQL Integration : **65 passed / 1 warning**, dont le test d'immutabilité de l'historique de statut.
- Frontend : **27/27 tests Playwright réussis** sur Chromium, Firefox et WebKit ; build frontend réussi.
- Les migrations fresh/upgrade/downgrade, le contrôle Alembic, le backup/restore CI, Compose Smoke et Production Runtime Smoke sont réussis.

### Limites restantes

La transition est maintenant disponible dans l'API mais le panneau Vue ne présente pas encore l'historique des statuts ni le formulaire de transition. Les règles métier CTF (matrice de transitions, rôle approbateur, acceptation formelle, seuils et fréquence de revue) restent non définies et ne sont pas simulées par cette tranche.


## 12. Interface de l'historique des statuts — commit 44849d42 (28 novembre 2026)

Le panneau `RiskLifecyclePanel.vue` intègre maintenant :

- lecture de `GET /risks/{id}/status-history` ;
- affichage chronologique des changements, motif, origine et identifiant de l'acteur ;
- formulaire de transition réservé aux utilisateurs disposant de `risks:update` ;
- motif obligatoire, borné à 2 000 caractères ;
- choix limité à `Ouvert`, `En traitement` et `Traité` ; « Accepté » n'est jamais proposé ;
- actualisation du registre des risques après transition.

Le test Playwright du panneau vérifie maintenant la création d'une proposition de traitement et l'exécution d'une transition `Ouvert → En traitement`, avec le motif envoyé et sans possibilité d'envoyer le statut « Accepté ». Les tests unitaires vérifient le nettoyage du motif et le contenu exact du payload.

**Validation CI du commit `44849d42e08d3fe3c025d1d2b55499f57e3f6347` :**
- Push workflow `46185375709` : **5/5 jobs réussis**.
- Pull Request workflow `46185382621` : **5/5 jobs réussis**.
- Backend : **617 passed / 66 skipped**.
- PostgreSQL Integration : **65 passed**.
- Tests frontend Node : **8/8 réussis**.
- Playwright : **27/27 réussis** sur Chromium, Firefox et WebKit.
- Build Vite, Compose Smoke et Production Runtime Smoke réussis.

**Limites :** l'interface expose les statuts et leur historique, mais ne crée pas d'acceptation formelle. Les règles CTF de délégation, approbation, séparation des tâches et revue restent à définir. La matrice RBAC exhaustive et les tests de concurrence/rollback spécifiques à la route de transition restent à compléter.


## 13. Tests API des transitions — commit 0e6eb32c (28 novembre 2026)

La couverture API ciblée complète maintenant la tranche 0034 :

- test de transition motivée : statut courant, nouvel état, motif, acteur, provenance, audit outbox et commit atomique ;
- refus d'une transition vers le statut déjà courant (HTTP 409) ;
- refus de `En traitement` sans plan documenté (HTTP 422) ;
- test de compatibilité de `PUT /risks/{id}` : le changement de statut legacy crée un événement `legacy_api` et conserve le motif transmis ;
- contrat de schéma interdisant `Accepté` dans les transitions dédiées.

**Validation CI du HEAD `0e6eb32c574dff7be710ad6b8b1e7e41b1b88716` :** push `46185726956` et PR `46185732018`, **5/5 jobs réussis chacun** ; Backend **620 passed / 66 skipped** ; PostgreSQL **65 passed** ; tests Node **8/8** ; Playwright **27/27** ; build, Compose Smoke et Production Runtime Smoke réussis.

Les tests unitaires API vérifient le comportement des fonctions de route et l'audit simulé ; la persistance réelle des contraintes append-only est vérifiée séparément dans PostgreSQL. Les scénarios de concurrence/rollback spécifiques à la route et la matrice RBAC complète restent à ajouter.


## 14. Demande d'acceptation du risque résiduel — migration 0035 (28 novembre 2026)

Une étape de proposition est maintenant implémentée sans simuler une décision d'autorité :

- table `risk_acceptances` avec FK restrictives vers le risque, l'évaluation résiduelle et le proposant ;
- statut de base et contrainte PostgreSQL limités à `proposed` ; aucun statut `approved`, `rejected` ou `revoked` n'est accepté par cette tranche ;
- trigger PostgreSQL append-only ; les demandes ne peuvent pas être modifiées ou supprimées ;
- `POST /risks/{id}/acceptances` crée une demande uniquement si l'évaluation fournie est de type `residual` et appartient au même risque ;
- `GET /risks/{id}/acceptances` consulte les demandes ;
- permission distincte `risks:propose_acceptance`, réservée à l'admin dans la matrice actuelle ;
- justification obligatoire, auteur, horodatage et référence facultative ; audit outbox dans la même transaction ;
- UI : sélection d'une évaluation résiduelle, justification et affichage « proposée / en attente » ; aucun champ d'approbateur, aucune date d'effet et aucun endpoint de validation.

Cette entité est une **demande de décision**, pas une acceptation formelle. Le droit `risks:accept` existant n'est pas utilisé par cette tranche. L'autorité, les délégations, la séparation des tâches, les seuils, les dates de validité et le processus d'approbation restent à définir par la CTF avant d'implémenter une approbation.

### Validation CI sur HEAD `a59d85d5b1fb6ff7f10b8d19e30c0c6e28dda305`

- Push workflow `46186607341` : **5/5 jobs réussis**.
- Pull Request workflow `46186611564` : **5/5 jobs réussis**.
- Backend : **624 passed / 66 skipped / 1 warning**.
- PostgreSQL Integration : **65 passed / 1 warning**, y compris l'immutabilité des demandes d'acceptation.
- Tests frontend Node : **9/9 réussis**.
- Playwright : **27/27 réussis** sur Chromium, Firefox et WebKit ; build frontend, Compose Smoke et Production Runtime Smoke réussis.

### Limites

Aucune demande n'est automatiquement approuvée et le statut courant du risque n'est pas modifié par la création d'une demande. Les tests de concurrence/rollback de l'API d'acceptation, la matrice RBAC HTTP exhaustive et le workflow d'approbation formelle restent à réaliser après définition de la gouvernance CTF.


## 15. Revue RBAC HTTP des demandes d'acceptation — commit 95158d2d (28 novembre 2026)

Une vérification HTTP confirme que seuls les administrateurs peuvent créer une demande d'acceptation résiduelle : les rôles executive, auditor et viewer reçoivent HTTP 403 avant toute requête métier ou écriture en base. Le test couvre explicitement l'absence de SELECT, FLUSH et COMMIT pour les rôles non autorisés.

**CI du HEAD `95158d2da25d3da1ddace8346f40fe71533447b2` :** push `46186935681` et PR `46186939051`, **5/5 jobs réussis chacun** ; Backend **627 passed / 66 skipped** ; PostgreSQL **65 passed** ; Node **9/9** ; Playwright **27/27** sur Chromium, Firefox et WebKit ; build, Compose Smoke et Production Runtime Smoke réussis.

La permission `risks:propose_acceptance` est ainsi couverte à la fois au niveau de la matrice unitaire et de la route HTTP. La décision finale d'acceptation reste hors périmètre tant que les délégations CTF ne sont pas définies.


## 16. Renforcement des transitions de statut — HEAD 82116e4 (28 novembre 2026)

La revue complémentaire a fermé plusieurs ambiguïtés techniques autour des transitions :

- le motif est validé côté schéma et une valeur composée uniquement d'espaces est rejetée avant d'atteindre le service ;
- la route prend un verrou de ligne PostgreSQL `SELECT FOR UPDATE`, vérifié par un test ciblé sur le SQL compilé ;
- un risque portant le statut historique `Accepté` ne peut pas être modifié par la transition générique. Un réexamen ou une révocation devra relever d'une procédure dédiée, définie par la gouvernance CTF ;
- l'API d'historique a un test de restitution, et les permissions de mise à jour/transition sont vérifiées : seul le rôle admin dispose actuellement de `risks:update` ;
- l'interface maintient son état de statut localement sans muter l'objet `risk` reçu en propriété ; l'origine `transition_api` / `legacy_api` est rendue en libellé français.

### Preuves CI exactes

- HEAD : `82116e484a620b6155253e9dd2fc325f541f7757`.
- Push workflow `46190137636` : **5/5 jobs réussis**.
- Pull Request workflow `46190142056` : **5/5 jobs réussis**.
- Backend : **631 passed / 66 skipped / 1 warning**.
- PostgreSQL Integration : **65 passed / 1 warning**.
- Playwright : **27/27 réussis** sur Chromium, Firefox et WebKit, dont le test du panneau cycle de vie des risques et les parcours Cartographie.
- Build frontend, Compose Smoke et Production Runtime Smoke réussis.

Les tests vérifient le verrouillage et les contrats API/UI ; ils ne constituent pas un benchmark de contention multi-utilisateur sur une base CTF de production.

**Maturité : Partiel.** La gestion technique des demandes et de l'historique est présente, mais l'acceptation formelle, les autorités, les délégations, les délais de revue et les règles de transition CTF ne sont pas définis. Aucune approbation n'est simulée.


## 17. Atomicité de la transition et de l'audit — HEAD 37ce9e6 (28 novembre 2026)

La route de transition encapsule désormais le flush de l'événement de statut, l'ajout à l'audit outbox et le commit dans un bloc transactionnel. Toute erreur de persistance ou d'enqueue d'audit provoque un rollback explicite puis la propagation de l'erreur ; la transition ne peut donc pas être considérée comme réussie si sa trace d'audit ne peut pas être enregistrée.

Un test de régression simule l'indisponibilité de l'audit outbox après le flush et vérifie : flush exécuté, audit appelé, rollback exécuté et absence de commit.

**CI du HEAD `37ce9e6f66b59af52e5e1b304e825952f8b46986` :** Push `46191216024` et PR `46191219881`, **5/5 jobs réussis chacun** ; Backend **634 passed / 66 skipped / 1 warning** ; PostgreSQL **65 passed / 1 warning** ; Playwright **27/27** ; build, Compose Smoke et Production Runtime Smoke réussis.

Les tests vérifient l'atomicité du chemin d'erreur avec session mockée ; les tests PostgreSQL séparés valident la durabilité de l'outbox et sa frontière transactionnelle. La maturité du cycle de vie des risques reste **Partielle** jusqu'à définition de la gouvernance CTF et intégration KPI/reporting.
