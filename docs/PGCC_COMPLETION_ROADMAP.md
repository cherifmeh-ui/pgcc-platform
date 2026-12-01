# PGCC — Roadmap de finalisation complète

**Version :** 1.0  
**Date de référence :** 01 décembre 2026  
**Branche de travail :** `chore/phase0-stabilization`  
**PR de référence :** #1 (Draft, non fusionnée)  
**Règle de protection :** ne jamais modifier `main` directement ; ne pas fusionner la PR #1 avant revue et critères d'acceptation.

Ce document constitue le plan directeur de fin de développement. Il distingue les fonctionnalités présentes, les travaux techniques restant à livrer et les validations qui ne peuvent être obtenues qu'avec les décisions ou l'environnement réel de la CTF. Les statuts sont fondés sur le code et les preuves consignées dans le dépôt ; ils ne constituent pas une recette métier ou une autorisation de mise en production.

## 1. Définition de « PGCC terminé »

PGCC sera considéré comme **terminé côté développement** lorsque :

1. tous les domaines fonctionnels prévus disposent d'un parcours complet UI/API/DB, avec RBAC et audit ;
2. les données, relations, historiques et migrations sont cohérents et préservent les données existantes ;
3. les parcours critiques disposent de tests unitaires, HTTP/JWT, PostgreSQL, concurrence, migrations et E2E navigateur ;
4. les KPI et rapports sont calculés à partir de définitions versionnées, sourcées et autorisées ;
5. les fonctions IA restent assistives, traçables et soumises aux ACL, sans fabriquer de décision ou de preuve ;
6. les tests de non-régression intermodules sont verts sur le SHA candidat final ;
7. les procédures d'installation, configuration, exploitation, sauvegarde, restauration, supervision et reprise sont documentées.

La **mise en service CTF** est une acceptation distincte : recette utilisateur, topologie réseau, DNS/TLS/proxy, secrets réels, sauvegardes hors site, RPO/RTO, supervision, formation et acceptation des risques résiduels. Aucun test CI ne sera présenté comme une preuve de ces opérations réelles.

## 2. État exécutif

| Domaine | État de développement | Reste principal |
|---|---|---|
| Phase 0 — socle technique et sécurité | CI 5/5 verte sur le HEAD `e0b2fab35dbf42140984dbdc9e5245ab83baf95e` (Push `46669953324`, PR `46669971281`) | revue humaine exhaustive, pentest indépendant et validations opérationnelles CTF |
| Cartographie des actifs et dépendances | Avancé | règles métier CTF, référentiel des responsables, benchmark représentatif, parcours et reporting final |
| Risques GRC | Partiel, fondations versionnées livrées | décisions de traitement, workflow d'approbation configurable, concurrence/rollback, matrice RBAC, KPI |
| Fournisseurs / TPRM | Partiel avancé | alertes, échéances, RBAC exhaustif, KPI/rapports DG, performance, validation questionnaire et règles métier CTF |
| Actions et plans de traitement | Présent, maturité à confirmer | cycle de vie complet, liens preuves/risques/audits, échéances, vérification indépendante, relances |
| Conformité ISO | Partiel | catalogue et provenance des 93 contrôles, applicabilité, évaluations, preuves, SoA, workflow et exports |
| Documents / GED / RAG | Partiel | recherche vectorielle exploitable, rétention, chiffrement au repos, cycle de vie, tests ACL de bout en bout et gouvernance des modèles |
| Audits | Programmes/missions/périmètres, constats, réponses, décisions indépendantes, recommandations, rapports versionnés, approbation, PDF contrôlé et preuves GED liées ; CI 5/5 verte sur HEAD `b64da930` | clôture formelle, délégations, enrichissement du contradictoire et recette métier |
| Gouvernance | Partiel / domaine dédié à construire | directions/entités, propriétaires, politiques, objectifs, décisions, délégations et approbations |
| Notifications et workflows transverses | Partiel | moteur d'échéances, notifications in-app/email, retries, préférences, anti-doublon et audit |
| Pilotage et reporting DG/PDG | Partiel | dictionnaire KPI, tableaux consolidés, filtres/périodes, exports PDF/CSV/XLSX, traçabilité et contrôle d'accès |
| Administration | Partiel | gestion des périmètres organisationnels, paramètres, rétention, clés, modèles IA et journalisation |
| IA et automatisation | Présent, à encadrer | citations/provenance, évaluation qualité, tests d'injection, configuration locale et séparation faits/suggestions |
| Intégration et mise en service | À finaliser | tests système, performance, sécurité indépendante, installation, sauvegarde/restauration et recette CTF |

## 3. Lots de livraison et critères de sortie

### Lot 0 — Socle, sécurité et stabilité

**Déjà en place (preuves à rattacher au SHA exact) :**
- authentification MFA, refresh cookie HttpOnly, rotation persistée, détection de rejeu et révocation ;
- gestion administrative des comptes et invalidation des sessions ;
- RBAC centralisé et audit outbox transactionnel ;
- rate limiting partagé PostgreSQL avec contrôle du proxy de confiance et comportement fail-closed ;
- migrations Alembic, tests PostgreSQL, dump/restore CI ;
- profil Compose durci, parser isolé et ClamAV testés en CI ;
- ACL documentaire/RAG et tests de fuite de contexte.

**Reste à faire :**
- La CI est entièrement verte sur le HEAD `e0b2fab35dbf42140984dbdc9e5245ab83baf95e` : Push `46669953324` et Pull Request `46669971281`, 5/5 jobs chacun. Résultats : backend 841 passés / 90 ignorés ; PostgreSQL 88 passés ; Playwright 36 réussis sur Chromium, Firefox et WebKit ; `npm audit` 0 vulnérabilité ; Compose et runtime de production réussis. Les contrôles de migration comprennent l'upgrade propre, l'upgrade d'une base historique simulée depuis `0024_audit_outbox`, deux contrôles `alembic check` sur la base historique et un cycle downgrade `0025_user_auth_version` / upgrade head. Toute modification ultérieure doit repasser les deux workflows ;
- vérifier les chemins de révocation pour chaque mutation administrative et les scénarios de concurrence restants ;
- compléter la matrice RBAC route × rôle × opération, avec tests négatifs et absence de mutation ;
- terminer la revue indépendante du diff PR #1 et corriger tout constat bloquant/majeur ;
- finaliser les runbooks techniques et séparer les critères de clôture technique des critères de mise en service.

**État au 30/11/2026 :** le HEAD code `dab14279bff84f4d00d5f0bcc91dfd6f792b156f` a obtenu 5/5 jobs verts (workflow `46452122320`), avec 737 tests backend réussis (89 ignorés) et 87 tests PostgreSQL réussis. La couverture comprend les contrôles RBAC route × rôle, les tests HTTP des rôles Audit/Reporting, la non-divulgation des erreurs IA, la concurrence refresh/logout et la visibilité conditionnelle des données fournisseurs dans l'analyse d'impact des actifs. La Phase 0 n'est toutefois pas clôturée : la revue humaine indépendante du diff reste à consigner et les preuves opérationnelles CTF (configuration réseau/secrets, sauvegarde/restauration, RPO/RTO, supervision) restent ouvertes.

**Critère de sortie :** tous les jobs CI verts sur le HEAD exact, migrations et restauration CI démontrées, matrice d'autorisation approfondie et non-régression réussies, revue indépendante consignée. Les gates réseau/secrets/backup réels restent explicitement « à valider en recette CTF ».

### Lot 1 — Cartographie des actifs et dépendances

**Déjà en place :** inventaire, pagination, filtres, import/export CSV, relations actifs-applications-actifs, liens risques et fournisseurs, analyse d'impact, protections d'intégrité et tests HTTP/PostgreSQL/E2E.

**Reste à faire :**
- figer une matrice de cycle de vie des actifs et relations (création, validation, modification, retrait, réactivation) ;
- définir les référentiels structurés owner, custodian, direction, localisation et criticité, sans convertir arbitrairement les champs historiques ;
- confirmer les règles d'unicité (référence, hostname, numéro de série) avec les règles métier ;
- compléter les états vides/erreurs/conflits dans l'interface et les parcours de masse ;
- exécuter un benchmark reproductible sur un volume représentatif et documenter latence, mémoire, pagination et export ;
- vérifier la cohérence de l'analyse d'impact et des agrégats lorsque les actifs ou relations sont retirés.

**Critère de sortie :** matrice métier approuvée ou configurable, tests d'intégrité/concurrence, benchmark et non-régression risques/fournisseurs/applications.

### Lot 2 — Registre et cycle de vie des risques

**Déjà en place :** scoring serveur legacy, méthodologies brouillon, évaluations inhérentes/résiduelles versionnées, historique append-only des statuts, transitions motivées, demandes d'acceptation proposées, audit atomique et panneau UI.

**Reste à faire :**
- livrer les décisions de traitement structurées (éviter, réduire, transférer, accepter, selon vocabulaire validé) et leur lien avec les plans d'action ;
- compléter les règles de réévaluation et le cycle de vie de bout en bout ;
- définir le workflow d'approbation de méthodologie et d'acceptation, mais ne l'activer qu'après validation des autorités, seuils, délégations et échéances CTF ;
- compléter les tests de concurrence, rollback, idempotence et RBAC HTTP ;
- intégrer les évaluations et décisions dans les KPI sans mélanger score legacy, inhérent et résiduel ;
- préserver l'historique et rendre explicite la provenance des données historiques.

**Critère de sortie :** cycle risque complet, auditable, non destructif, avec approbations configurées à partir de règles formellement approuvées et tests de bout en bout.

### Lot 3 — Fournisseurs et TPRM

**Déjà en place :** référentiel, contacts, contrats/clauses SSI, évaluations versionnées et gelées à soumission, séparation évaluateur/validateur, accès tiers, revues, expiration/révocation, liens actifs/risques, concentration, tendances, snapshots append-only et historique contractuel versionné.

**Reste à faire :**
- corriger et valider les tests E2E de consultation des versions contractuelles ;
- construire les alertes et échéances : fin de contrat, préavis, réévaluation fournisseur, revue d'accès, accès expirant et clauses manquantes ;
- mettre en place les notifications avec retry, anti-doublon, journal et preuve de remise ;
- terminer la matrice RBAC HTTP et les tests de refus sans mutation ;
- ajouter les KPI TPRM au reporting consolidé sans créer de score fournisseur arbitraire ;
- benchmarker les listes et agrégations ;
- faire confirmer par la CTF le questionnaire, les pondérations, les niveaux de criticité, les décisions et les autorités ;
- prévoir un workflow d'avenant juridique si requis ; l'historique de snapshots ne vaut pas signature.

**Critère de sortie :** cycle fournisseur/contrat/accès complet, alertes fiables, reporting traçable et règles métier approuvées.

### Lot 4 — Conformité ISO et référentiels

**Reste à faire :**
- vérifier le catalogue de 93 contrôles, sa source, sa licence, sa version et sa provenance ;
- structurer l'applicabilité par périmètre, exclusions et justification ;
- implémenter l'évaluation des contrôles, responsables, échéances, maturité et historique ;
- gérer les preuves : lien documentaire, classification, version, validité, propriétaire et revue ;
- construire la Statement of Applicability (SoA) et les plans de traitement des écarts ;
- relier contrôles, risques, actifs, fournisseurs, audits et actions ;
- distinguer clairement « déclaré », « évalué », « vérifié » et « prouvé » ;
- produire les exports et rapports de conformité avec traçabilité.

**Critère de sortie :** référentiel sourcé et versionné, SoA explicable, évaluations et preuves auditées, tests RBAC et exports cohérents.

### Lot 5 — Documents, GED, preuves et RAG

**Déjà en place :** upload borné PDF/DOCX, validation de format, extraction isolée, ClamAV, classification, ACL owner/département/rôle, intégrité SHA-256, chunks et protections de contexte IA.

**Reste à faire :**
- implémenter une recherche vectorielle top-k réellement exposée, avec filtres ACL appliqués avant sélection et revalidation avant restitution ;
- assurer l'isolation tenant/périmètre et tester les tentatives de récupération indirecte ;
- définir le versioning documentaire, le remplacement, l'archivage, la rétention et la suppression contrôlée ;
- formaliser le chiffrement au repos, la gestion/rotation des clés et les sauvegardes ;
- gérer l'état d'indexation, les reprises, les suppressions de chunks et les réindexations ;
- contrôler les citations et la provenance ; l'IA ne doit jamais transformer une suggestion en preuve ou décision ;
- tester prompt injection, documents malveillants, fuite inter-rôles et indisponibilité des modèles.

**Critère de sortie :** cycle documentaire complet et RAG autorisé par ACL à chaque étape, test de fuite négatif, provenance vérifiable et politique de conservation approuvée.

### Lot 6 — Actions, audits et gouvernance

**Actions :**
- confirmer les états, transitions, responsables, contributeurs, dates, dépendances et preuves ;
- relier les actions aux risques, contrôles ISO, constats d'audit, fournisseurs et actifs ;
- gérer retards, reports motivés, vérification indépendante et clôture ;
- protéger les vérifications d'efficacité par un historique append-only en base PostgreSQL (migration 0045 et test d'intégration ajoutés) ; sérialiser les transitions, vérifications et suppressions par verrouillage de ligne ;
- séparer la permission de vérification d'efficacité de la permission générale de mise à jour et interdire l'auto-vérification par le responsable assigné ; tests unitaires ajoutés, validation CI en cours ;
- compléter la séparation des rôles pour la vérification, la traçabilité des changements de statut et le cycle de vie sans suppression destructive.

**Audits :**
- créer le domaine dédié : programme annuel, périmètre, mission, équipe, critères, constats, niveau de gravité, preuves, recommandations, réponses, actions et clôture ;
- relier les constats aux risques, contrôles, documents, fournisseurs et actifs ;
- gérer le contradictoire, les validations et le suivi des recommandations ;
- produire un rapport d'audit exportable avec traçabilité.

**Gouvernance :**
- structurer directions, services, propriétaires d'actifs/processus et délégations ;
- gérer politiques, objectifs, décisions, comités, approbations et dérogations ;
- versionner les règles et conserver l'auteur, la date, le motif et la preuve d'approbation ;
- ne pas inventer l'organigramme ou les autorités CTF : fournir un paramétrage initial à compléter/valider.

**Critère de sortie :** actions et audits exploitables de bout en bout, gouvernance traçable et workflow sans privilèges implicites.

### Lot 7 — Notifications et orchestration transverse

- moteur d'événements et règles de déclenchement versionnées ;
- notifications in-app et email configurables ;
- rappels avant échéance, relances, escalades et résumés périodiques ;
- retries avec backoff, idempotence, déduplication et file d'échec ;
- préférences utilisateur, modèles de notification et désabonnement conforme aux règles ;
- audit des événements, envois et erreurs ;
- tests de panne, concurrence, retard et reprise.

**Critère de sortie :** aucun workflow critique ne dépend d'une relance manuelle non tracée ; les notifications sont idempotentes et supervisées.

### Lot 8 — Pilotage, KPI et rapports DG/PDG

- dictionnaire KPI centralisé : définition, formule, périmètre, source, fréquence, propriétaire et date de calcul ;
- tableaux de bord par rôle et périmètre, sans fuite d'information ;
- synthèse consolidée actifs, risques, actions, fournisseurs, conformité, audits et incidents ;
- tendances temporelles et comparaison des périodes, avec distinction données courantes/instantanés ;
- rapports périodiques DG/PDG avec synthèse exécutive, risques majeurs, décisions attendues, retards et recommandations ;
- exports PDF/CSV/XLSX et génération imprimable ;
- séparation stricte entre faits calculés et commentaire IA ; toute narration IA doit citer ses données sources ;
- tests de calcul, droits, filtres, période, pagination et export.

**Critère de sortie :** KPI reproductibles et expliqués, rapports traçables et cohérents avec les données métier.

### Lot 9 — IA, administration et industrialisation

- catalogue des modèles IA locaux, versions, paramètres, disponibilité et coûts de ressources ;
- contrôles de sécurité des prompts, sorties JSON, citations, refus et journaux ;
- séparation entre suggestion IA et décision humaine ;
- administration des utilisateurs, rôles, périmètres, paramètres, référentiels et rétention ;
- supervision applicative, métriques, traces, alertes et corrélation ;
- configuration des secrets et certificats, rotation et procédure de secours ;
- images conteneurs immuables, versions/digests épinglés, moindre privilège et réseau segmenté ;
- runbooks d'exploitation et procédures de mise à jour/rollback.

**Critère de sortie :** système administrable et observable, IA gouvernée, déploiement reproductible et retour arrière documenté.

### Lot 10 — Intégration globale, recette et mise en service CTF

- tests de parcours intermodules complets et tests de non-régression sur un dataset cohérent ;
- tests de charge/volume, résilience, concurrence et restauration ;
- revue de sécurité indépendante et test d'intrusion adapté au périmètre ;
- installation sur environnement cible, configuration DNS/TLS/proxy/CORS/SameSite et vérification des flux ;
- migration des données réelles avec sauvegarde préalable, plan de rollback et contrôles post-migration ;
- sauvegarde chiffrée hors hôte, récupération des clés, restauration réelle et exercice WAL/PITR si nécessaire ;
- mesure et approbation RPO/RTO, supervision, alertes et astreinte ;
- recette fonctionnelle par les propriétaires métier, formation, documentation utilisateur et transfert à l'exploitation ;
- registre des risques résiduels et acceptations par les autorités habilitées ;
- décision formelle de mise en service.

**Critère de sortie :** procès-verbal de recette, preuves d'exploitation, restauration testée, risques résiduels acceptés et autorisation de mise en service.

## 4. Ordre d'exécution retenu

Les travaux doivent avancer sans attendre les validations métier ou infrastructure qui ne conditionnent pas le code réversible. Ordre de priorité :

1. conserver la CI verte sur le HEAD `b64da930` et relancer les cinq jobs après chaque correction ;
2. poursuivre la revue RBAC/API, les scénarios de concurrence et les contrôles techniques du socle sans fusionner prématurément ;
3. terminer les tranches Cartographie et TPRM qui sont proches d'une maturité fonctionnelle supérieure ;
4. compléter le cycle GRC des risques et les plans d'action ;
5. terminer ISO/SoA et GED/RAG ;
6. construire le domaine Audit et les fondations Gouvernance ;
7. industrialiser les notifications et workflows transverses ;
8. consolider KPI et rapports DG/PDG ;
9. achever administration, IA gouvernée, observabilité et runbooks ;
10. conduire l'intégration, la recette et le déploiement final CTF.

Les travaux transverses (RBAC, audit, migrations, tests, performance et documentation) accompagnent chaque lot ; ils ne sont pas repoussés à la fin.

## 5. Règles de qualité et de non-régression

- Une fonctionnalité n'est « terminée » que si son API, ses règles serveur, ses permissions, son audit, son interface et ses tests sont cohérents.
- Toute migration doit être additive lorsque possible, testée en base neuve et en upgrade depuis une révision représentative ; downgrade/rollback documenté.
- Aucun score, seuil, approbation, propriétaire ou événement historique ne doit être inventé.
- Les contrôles d'accès doivent être appliqués côté serveur, avant lecture, agrégation, export ou appel IA.
- Les opérations métier et leurs événements d'audit doivent partager une transaction lorsque leur atomicité est requise.
- Les historiques réglementaires et preuves doivent être immuables ou corrigés par événement compensatoire, jamais réécrits silencieusement.
- Tout correctif doit être testé sur le SHA exact et ne doit pas modifier `main`.
- Une CI verte n'est pas une preuve de recette métier, de sécurité indépendante ou d'exploitation réelle.

## 6. Registre de suivi

Les issues de travail existantes restent les registres de détail :
- #2 — clôture Phase 0 et gates finaux ;
- #3, #4, #5, #7 — sécurité, documents, sessions, administration, rate limiting et récupération ;
- #8 — cycle de vie GRC des risques ;
- #9 — TPRM, alertes, reporting et recette des tiers.

Les issues complémentaires seront créées par lot lorsque le périmètre technique est suffisamment découpé. Ce document est le plan directeur ; les issues restent les unités de livraison et de preuve.

## 7. Statut actuel et prochaine action

Au 29 novembre 2026 :
- Le SHA `d451b7cba7b9fae80ef4030af3271ddbb7b11382` a été validé par les workflows Push et Pull Request : 5/5 jobs réussis.
- La conception Audit & Gouvernance est enregistrée dans `docs/architecture/AUDIT_GOVERNANCE_DOMAIN.md`.
- Le premier socle métier Audit est maintenant implémenté sur la branche de travail : modèles Programme/Mission/Périmètre, migration Alembic `0040_audit_core`, schémas Pydantic, API FastAPI, RBAC restrictif, intégration transactionnelle à `audit_outbox`, route et écran Vue.
- Les éléments de périmètre sont protégés contre UPDATE/DELETE au niveau PostgreSQL. Une correction se fait par une nouvelle entrée qui référence l'élément remplacé ; un index unique partiel empêche plusieurs remplacements directs du même élément.
- Tests ajoutés : validations Pydantic et RBAC, garde-fous de migration/API, test PostgreSQL d'immutabilité/supersession, tests navigateur de création du parcours et de consultation en lecture seule.
- Le workflow CI a été adapté pour reconnaître `0040_audit_core` comme nouvelle tête Alembic et exécuter le test PostgreSQL Audit.
- Le HEAD actuel au moment de cette mise à jour est `817e6a773f4ee07fa9e2b015d0e44525238ec59f`. Les workflows du nouveau socle restent en attente d'exécution GitHub Actions ; aucun résultat de validation n'est revendiqué à ce stade.

La CI verte sur `d451b7c` ne valide pas les nouveaux changements du domaine Audit. Le SHA courant devra passer l'ensemble des jobs backend, PostgreSQL, frontend/Playwright, Compose et runtime avant que cette tranche soit considérée comme validée.

**État global : développement en cours ; PGCC n'est pas terminé et n'est pas déclaré prêt pour production.**


## Mise à jour — 29 novembre 2026 (cycle de réponse des constats)

Le domaine Audit a progressé au-delà du registre initial :
- Migration additive `0042_audit_finding_events` après `0041_audit_findings`.
- Nouveau modèle `AuditFindingEvent` lié à un constat, avec deux types explicites : réponse de la direction et réponse contradictoire.
- Les événements sont append-only au niveau PostgreSQL (UPDATE/DELETE interdits), avec auteur et horodatage.
- API de consultation et d'ajout des réponses, protégée par les permissions serveur `audits.read` et `audits.submit_response`, et journalisée dans l'outbox transactionnelle.
- Interface : historique visible par constat et formulaire de réponse/contradictoire. La sélection d'une mission charge désormais les constats et leur historique.
- Tests ajoutés : validation de schéma, RBAC négatif, garde-fous migration/API, test PostgreSQL d'immutabilité et parcours navigateur de réponse contradictoire.
- Le workflow Alembic attend désormais `0042_audit_finding_events`.

HEAD de travail : `0b32fd5a7db0b35484310ed1351a6f2b82ff68dc`. Les exécutions GitHub Actions de ce HEAD sont encore en file d'attente ; aucune validation CI n'est revendiquée. La PR #1 demeure en Draft et `main` n'a pas été modifiée.

Limites fonctionnelles assumées à ce stade : ces événements enregistrent les réponses et contestations, mais ne constituent pas encore une validation indépendante, une décision de clôture, une preuve documentaire ou une recommandation. Ces capacités seront livrées dans des tranches séparées, avec permissions et règles d'approbation explicitement testées.

## Correctif de non-régression — 29 novembre 2026 (après exécution CI)

Le workflow du commit `8b102d3e8403d93af2f277d25f324874bafb9f21` a confirmé :
- Backend : réussi.
- Intégration PostgreSQL : réussie, y compris migrations, cohérence ORM/schéma, downgrade, sauvegarde/restauration et tests d'intégration.
- Compose smoke et production runtime smoke : réussis.
- Frontend : échec limité au scénario E2E du domaine Audit, sur les trois moteurs navigateur.

Analyse de l'échec : le mock Playwright du scénario Audit renvoyait systématiquement une liste vide lors du GET des constats, même après un POST de création réussi. L'interface rechargeant le registre après création, le constat ne pouvait donc pas apparaître dans le test. Il s'agissait d'une incohérence du jeu de test, et non d'un défaut démontré de l'API ou de la persistance métier.

Correctif commité sur la branche de travail : `39f7c91221d32148e718ee73659c7d2ba358c508`. Le mock conserve désormais le constat créé et le restitue lors des GET ultérieurs. La CI de ce nouveau commit doit encore être exécutée et réussir avant de considérer la tranche Audit comme validée.

Aucun merge effectué. La branche `main` reste inchangée. La Phase 0 n'est pas déclarée clôturée et le domaine Audit n'est pas déclaré prêt pour production.

## Mise à jour — 29 novembre 2026 (validation CI et décisions indépendantes des constats)

### Validation du socle précédent
Le workflow GitHub Actions du commit `23d4a267443f3034268883be263a9ca1dfe04851` est terminé avec succès : les cinq jobs (backend, frontend/Playwright, intégration PostgreSQL, Compose smoke et production runtime smoke) sont verts. Cette validation couvre le correctif du mock Playwright du domaine Audit, ainsi que le socle présent à ce SHA.

### Nouvelle tranche en cours — décision indépendante
Sur la branche de travail, une migration additive `0043_audit_finding_decisions` et les composants associés ont été ajoutés :
- modèle `AuditFindingDecision`, lié au constat et à une réponse précise ;
- décisions contrôlées : `accepted`, `rejected`, `revision_requested`, avec motif obligatoire ;
- contrainte d'unicité : une seule décision par événement de réponse ; toute nouvelle réponse reçoit son propre événement et peut être examinée à nouveau ;
- API de lecture et de création protégée par `audits.read` et `audits.validate_decision` ;
- séparation des tâches côté serveur : l'auteur du constat et l'auteur de la réponse ne peuvent pas décider sur cette réponse ;
- verrouillage PostgreSQL du constat lors de la soumission d'une réponse et lors de sa décision, afin de sérialiser ces deux opérations ;
- la décision porte obligatoirement sur le dernier événement du constat au moment de l'examen ;
- événements de décision append-only, avec trigger PostgreSQL et garde équivalente pour le schéma de développement ;
- journalisation transactionnelle via `audit_outbox` ;
- UI d'historique et de décision indépendante ; parcours Playwright étendu ;
- tests de schéma, RBAC restrictif, garde migration/API et immutabilité PostgreSQL.

La permission `validate_decision` reste réservée au rôle administrateur dans la matrice actuelle. C'est un choix conservateur de développement, pas une décision d'organisation CTF : les rôles réels de validation, délégations et séparation auditeur/audité devront être formellement confirmés avant la recette.

**État de validation de cette nouvelle tranche :** Le premier passage CI du SHA `c078104` a révélé deux défauts techniques : un identifiant Alembic trop long pour `alembic_version.version_num` (32 caractères) et un import Python contenant un `\\n` littéral. Correctifs appliqués sur la branche ; une nouvelle CI doit confirmer leur résolution. La revue du workflow a également révélé une assertion de restauration de sauvegarde encore figée sur l'ancienne tête `0042` ; elle a été alignée sur `0044_finding_event_seq`. Le test statique conserve le chemin réel du fichier de migration tout en vérifiant le nouvel identifiant court. La réussite du SHA `23d4a26` ne vaut pas validation des commits `0043` et suivants. Aucun merge, aucun changement de `main`, aucune déclaration de préparation production.

### Renforcement de la concurrence — séquencement des réponses
Une revue complémentaire a identifié une limite des horodatages PostgreSQL `now()` : ils reflètent le début de transaction et ne garantissent pas à eux seuls l'ordre réel d'insertion lorsque des transactions attendent un verrou. Pour ne pas faire dépendre la décision indépendante d'un ordre temporel ambigu, une migration additive `0044_finding_event_seq` ajoute un numéro séquentiel strictement positif par constat :
- backfill déterministe des événements historiques avec `ROW_NUMBER()` partitionné par constat ;
- unicité PostgreSQL sur `(finding_id, sequence_number)` ;
- verrouillage de la ligne du constat partagé entre ajout de réponse et décision ;
- attribution de `MAX(sequence_number) + 1` sous verrou lors d'une nouvelle réponse ;
- sélection de la dernière réponse par séquence, et non par horodatage ;
- schéma de réponse API et fixtures de tests alignés.

Cette correction est préventive : elle évite qu'une réponse créée après une attente de verrou soit considérée à tort comme antérieure à une réponse déjà enregistrée.

### Tests d'autorisation au niveau API
En complément des contrôles statiques et du test PostgreSQL d'immutabilité, des tests asynchrones appellent directement le point d'entrée de décision avec une session simulée : ils vérifient le parcours autorisé d'un réviseur indépendant, le refus HTTP 403 de l'auteur du constat, le refus HTTP 403 de l'auteur de la réponse et l'absence de mutation en cas de refus. Ces tests sont inclus dans le prochain passage CI.


## Nouvelle tranche métier — recommandations d'audit et suivi (30 novembre 2026)

Une migration additive `0046_audit_recommendations` introduit le suivi des recommandations issues des constats :

- recommandation immuable rattachée à un constat, avec référence unique par constat, priorité, responsable nominatif, échéance et description ;
- rattachement facultatif à un risque existant et à une action corrective existante ; lorsqu'une action est liée, l'API vérifie qu'elle dépend du même risque que la recommandation ;
- historique de suivi append-only avec séquence monotone par recommandation, protégée par verrouillage de la ligne parent ;
- transitions contrôlées : `open → accepted/rejected/in_progress`, puis transitions encadrées jusqu'à `implemented`, `verified` et `closed`, avec possibilité de réouverture explicite ;
- contraintes SQL, clés étrangères `RESTRICT`, index de recherche et triggers PostgreSQL interdisant la modification/suppression des recommandations et de leur historique ;
- permissions `audits.manage_recommendations` réservées à l'administrateur dans la matrice actuelle ; cette restriction reste à valider dans la gouvernance CTF ;
- journalisation transactionnelle de la création et des transitions via l'outbox ;
- tests de contrats Pydantic, RBAC, API et immutabilité PostgreSQL ajoutés.

**État : implémentation backend committée, validation CI en attente.** L'interface utilisateur de gestion des recommandations, le rapport d'audit consolidé et les exports formels restent à réaliser. Le rattachement à un risque et à une action est facultatif ; aucune création automatique de risque ou d'action n'est effectuée afin d'éviter les doublons et les effets métier implicites.

La migration attendue par le workflow est désormais `0046_audit_recommendations`. La branche reste isolée ; aucun merge vers `main` n'est autorisé à ce stade.


### Interface métier — recommandations d'audit
L'espace Audit intègre désormais la gestion des recommandations : sélection explicite du constat source, priorité, échéance, responsable actif, risque associé et action corrective existante. Les listes de risques, actions et responsables sont alimentées par les API existantes ; l'interface filtre les actions sur le risque sélectionné. L'historique des transitions est consultable et les choix d'état proposés dans l'interface respectent le graphe de transitions serveur. Le scénario Playwright couvre la création d'une recommandation liée à un constat, à un responsable, à un risque et à une action, puis l'enregistrement de son acceptation. La validation E2E reste en attente du workflow sur le HEAD courant.


### Rapport consolidé de mission d'audit
Une API en lecture seule `GET /audits/engagements/{id}/report` assemble la mission, son périmètre, les constats, les réponses, les décisions indépendantes, les recommandations et leurs événements de suivi. Elle calcule les volumes par gravité et par statut ainsi que les recommandations en retard (hors recommandations clôturées), sans modifier les données métier. L'accès est soumis à `audits.read`. L'espace Audit présente une prévisualisation synthétique du rapport et les recommandations par constat. Des tests backend couvrent une mission vide, l'agrégation des historiques et le calcul des recommandations en retard ; le scénario navigateur couvre la génération d'un rapport avec recommandation acceptée. Le rapport est une vue consolidée de travail ; la mise en page PDF, la validation formelle, la signature et l'archivage contrôlé restent à développer.




### Rattachement des preuves documentaires aux missions d'audit (migration 0048)

La GED existante est réutilisée ; aucun second stockage documentaire n'est créé.

- lien immuable entre un document GED et une mission, avec rattachement facultatif à un constat ou à une recommandation ;
- validation serveur de l'appartenance du constat/de la recommandation à la mission ;
- contrôle des droits de lecture documentaire et vérification du SHA-256 binaire avant rattachement ; le digest source est copié dans le lien immuable pour détecter tout remplacement ultérieur ;
- réactivation d'un lien révoqué uniquement si le document source correspond toujours au digest capturé ;
- historique append-only des états `linked` / `revoked` / `linked`, avec commentaire obligatoire ;
- unicité des rattachements actifs par document et cible, contraintes PostgreSQL et trigger de cohérence ;
- suppression d'un document bloquée dès qu'il est référencé par un dossier d'audit, même si le rattachement a été révoqué ;
- export consolidé et PDF enrichis des preuves, de leur empreinte, de leur état et de leur historique ; le gel d'un rapport est refusé si une preuve active est altérée, et le PDF recontrôle les fichiers sources avant émission.

API : `GET/POST /audits/engagements/{id}/evidence`, `GET/POST /audits/evidence/{id}/events`.

La gestion des preuves est réservée à l'administration dans la matrice RBAC initiale ; la délégation à l'équipe d'audit devra être décidée et testée avec la gouvernance CTF. Les preuves restent soumises aux classifications et droits GED existants.

### Versionnement formel et circuit de revue du rapport d'audit (30 novembre 2026)

Une première brique de formalisation est ajoutée avec la migration additive `0047_audit_report_versions` :

- création d'un instantané JSONB du rapport consolidé, validé contre le schéma API avant persistance ;
- numérotation séquentielle par mission, protégée par verrouillage de la mission pour éviter les collisions concurrentes ;
- empreinte SHA-256 calculée sur une sérialisation JSON canonique, conservée avec l'instantané pour permettre les contrôles ultérieurs d'intégrité ;
- version du rapport immuable au niveau PostgreSQL ; toute correction doit produire une nouvelle version ;
- historique append-only des étapes `submitted_for_review`, `changes_requested`, `approved`, `rejected` et `archived` ;
- approbation interdite à l'auteur de la version : un compte distinct doit approuver ; archivage autorisé uniquement après approbation ; une demande de corrections clôt le cycle de cette version, et les corrections doivent être figées dans une nouvelle version plutôt que de resoumettre un instantané inchangé ;
- événements de création et de changement d'état consignés dans l'outbox d'audit ;
- tests PostgreSQL d'intégration ajoutés pour vérifier le refus réel des UPDATE/DELETE sur les versions et les événements, en complément des tests de contrats, du hash canonique et de l'indépendance de l'approbateur ;
- permissions distinctes de création de version et de revue, actuellement réservées au rôle administrateur en attendant validation de la matrice de délégation CTF ;
- triggers d'immutabilité alignés entre migrations Alembic et schéma de développement.

API ajoutées : `POST/GET /audits/engagements/{id}/report-versions`, `GET /audits/report-versions/{id}` (recalcul et contrôle SHA-256), `GET /audits/report-versions/{id}/events` et `POST /audits/report-versions/{id}/events`.

**Interface de revue ajoutée :** l'espace Audit liste les versions d'une mission, permet d'ouvrir une version et son historique, affiche le résultat du contrôle d'intégrité, crée une version à partir du rapport courant et propose les transitions autorisées. L'interface bloque l'approbation si l'empreinte est invalide ou si l'utilisateur connecté est l'auteur de la version. Un test Playwright couvre la création, la demande de corrections et la resoumission ; l'approbation indépendante reste imposée côté serveur et doit être validée avec deux identités distinctes en test d'intégration.

**Export PDF contrôlé ajouté :** le backend produit un PDF structuré à partir de l'instantané immuable (mission, synthèse, périmètre, constats, réponses, décisions et recommandations), accompagné de l'historique de revue, des commentaires et de l'identité du compte approbateur. Le téléchargement est refusé tant que la dernière étape n'est pas `approved` ou `archived`, et l'empreinte SHA-256 est recalculée avant génération. Chaque export est consigné dans l'outbox d'audit ; si la journalisation échoue, le téléchargement est bloqué. Le PDF porte explicitement la limite de la génération : il ne constitue pas une signature électronique ni un scellement qualifié. L'interface ne présente le téléchargement qu'après approbation/archivage et contrôle d'intégrité. Dépendance runtime épinglée : `reportlab==5.1.2`.

**Limites explicites :** le PDF généré n'est pas une signature électronique et ne bénéficie pas d'un scellement/horodatage de confiance. La signature électronique, le scellement qualifié, les règles d'archivage légal et le rattachement des pièces justificatives restent à traiter séparément. L'empreinte SHA-256 détecte une altération du contenu stocké si elle est recalculée et comparée ; elle ne constitue pas à elle seule une signature électronique ni une preuve de non-répudiation.

**État :** code, migration, RBAC et tests ajoutés sur la branche de travail ; validation CI complète en attente. Ne pas fusionner avant réussite des contrôles et revue métier RSSI/Direction.


## Mise à jour Phase 0 — 30 novembre 2026

- Le commit `aaa52813` ajoute une matrice de tests dynamique route × permission × rôle : chaque dépendance `require_permission` déclarée dans les endpoints est exercée contre les quatre rôles connus, avec vérification des refus HTTP 403.
- Deux exécutions CI indépendantes sur `aaa52813` ont réussi avec 5/5 jobs chacune (`46402354277`, `46402363054`).
- Le service RAG vérifie désormais l'empreinte SHA-256 du fichier source avant toute génération d'embeddings. Une source sans binaire, sans empreinte ou dont le binaire a changé est refusée en mode fail-closed. Les documents historiques sans empreinte devront faire l'objet d'une procédure de réconciliation contrôlée ; aucun hash ne doit être inventé ni calculé rétroactivement comme preuve de l'intégrité d'origine.
- Tests ajoutés pour les documents sans empreinte, altérés et sans binaire ; fixtures PostgreSQL ajustées avec les empreintes attendues.
- Le HEAD de cette mise à jour doit encore obtenir ses propres résultats CI complets. Ne pas réutiliser les résultats verts de `aaa52813` comme preuve pour les commits RAG ultérieurs.


### Revue ACL Audit et Fournisseurs — 30 novembre 2026

- Les endpoints de consultation d'une version de rapport et de téléchargement PDF réappliquent désormais les ACL des documents référencés dans l'instantané immuable. Un snapshot de rapport ne constitue pas un mécanisme de contournement des permissions GED.
- L'historique des événements d'un rattachement de preuve vérifie également les droits de lecture du document source avant de retourner les événements.
- Les identifiants documentaires mal formés dans un snapshot sont refusés ; un document absent ou non lisible est masqué par une réponse 404.
- Trois tests de non-régression couvrent la consultation du snapshot, le téléchargement PDF et l'historique d'une preuve avec document restreint.
- Le répertoire des propriétaires de risques est minimisé pour les rôles non administrateurs : seules les identités déjà propriétaires d'un risque sont retournées. L'administrateur conserve la liste active nécessaire à l'affectation.
- La liaison de documents aux contrats et évaluations fournisseurs contrôle l'ACL et l'intégrité SHA-256 du document source.

Preuve CI du HEAD 966b248d47559fd69b24b5cf8f15fdde677346fd : workflow 46409590956, 5/5 jobs réussis (backend, frontend, PostgreSQL integration, Compose smoke, production runtime smoke). Deux exécutions précédentes sur les commits intermédiaires 8365f0f2 et 9490050e ont également réussi 5/5 (46409494098, 46409573367). Ces résultats couvrent le code testé, mais ne remplacent pas la revue humaine indépendante ni la recette CTF.

État : ces contrôles de sécurité sont implémentés et couverts par CI ; Phase 0 reste ouverte jusqu'à la clôture des gates opérationnels et de revue humaine décrits dans les sections de risques.


### Revue complémentaire Actions et RBAC — 30 novembre 2026

- Les preuves documentaires associées aux vérifications d'efficacité des actions sont désormais soumises à l'ACL GED du document. Un utilisateur ne peut ni rattacher un document restreint ni consulter l'historique d'une vérification qui révélerait un lien documentaire auquel il n'a pas accès.
- Le rattachement d'une preuve exige un binaire présent et une empreinte SHA-256 valide ; les documents absents, sans empreinte ou altérés sont refusés en mode fail-closed.
- Les UUID générés pour les actions et leurs vérifications sont matérialisés par flush avant l'écriture de l'événement d'audit, afin de garantir une référence de ressource exploitable dans l'outbox.
- Le répertoire des responsables d'actions est maintenant protégé par la permission dédiée `actions.manage_assignees`, réservée à l'administrateur. La matrice de tests route × permission × rôle contrôle automatiquement ce droit.
- Quatre tests couvrent le refus d'un document restreint, l'absence ou l'altération du SHA-256, l'acceptation d'une preuve valide et la protection de l'historique.

Preuve CI du HEAD `ace9f0a8afd8e697f50e8dc8c571585b5802e62e` : workflow `46412966728`, 5/5 jobs réussis. Le backend compte 710 tests réussis et 77 ignorés ; l'intégration PostgreSQL compte 75 tests réussis. Le frontend, les tests navigateur réels de rotation inter-onglets, Compose (dont les verdicts ClamAV clean/EICAR) et le runtime de production sont également verts.

État : correctifs de ce lot implémentés et couverts par CI. La Phase 0 reste ouverte jusqu'aux validations sur infrastructure CTF, à la revue humaine indépendante, à la revue IDOR exhaustive et à la recette métier RSSI/DI.


### Revue de sécurité ciblée des routes imbriquées — 30 novembre 2026

Une revue statique ciblée a vérifié le cloisonnement parent/enfant des opérations de demandes d'accès, revues, contacts et évaluations fournisseurs, ainsi que les règles de séparation des tâches (demandeur/approbateur, évaluateur/validateur). Les routes de relations d'actifs vérifient l'appartenance de la relation à l'actif parent et sérialisent la création des dépendances avant contrôle des cycles. Les tests PostgreSQL dédiés existants couvrent la portée fournisseur/actif, les cycles d'accès et la concurrence. Aucun défaut exploitable n'a été confirmé dans cet échantillon ; la revue exhaustive IDOR et la matrice des champs exposés restent ouvertes.

Preuve du HEAD documentaire `b2bc46dcd793857baba68fe738d2a8ff0c3daf47` : workflow `46413571133`, 5/5 jobs réussis. Le travail continue sur les tests négatifs parent/enfant des autres ressources, la revue des schémas de réponse et des exports, puis les gates opérationnels CTF.


### GED — intégrité des preuves d'évaluations fournisseurs (30 novembre 2026)

Le chemin de suppression documentaire protège maintenant les références `evidence_document_id` stockées dans `SupplierAssessment.answers` (JSONB) : suppression refusée en HTTP 409 tant que la preuve est référencée. Le rattachement des preuves verrouille les lignes documentaires pour éviter la course avec une suppression concurrente. Deux tests de non-régression couvrent le refus de suppression et le verrouillage au rattachement.

Validation du HEAD `c5bb5e00e2495ed83e1bf19d25faf946bdd3fc58` : workflows `46415150399` et `46415161765`, chacun 5/5 jobs réussis. À moyen terme, étudier la migration du champ JSONB vers une table d'association avec FK, après analyse de compatibilité et des données historiques. Ce correctif ne clôt pas la Phase 0.


## Follow-up GED — rétention des documents dans les versions contractuelles fournisseurs (30/11/2026)

La revue des références documentaires a identifié une référence historique supplémentaire : `SupplierContractVersion.snapshot.document_id` conserve l'identifiant du document attaché à chaque version contractuelle, même après remplacement du document sur le contrat courant.

**Correction livrée sur la branche de stabilisation :**
- blocage HTTP 409 de la suppression GED si un instantané de version contractuelle référence le document ;
- verrouillage ordonné du document historique et du document de remplacement avant le verrouillage du contrat ;
- relecture du contrat sous verrou et rejet HTTP 409 si le document courant a changé concurremment ;
- tests unitaires de conservation, de verrouillage ordonné et de conflit concurrent ; test PostgreSQL qui exécute le vrai PATCH de remplacement puis vérifie la conservation de l'ancien document dans l'historique.

**État :** implémentation et tests ajoutés ; validation CI sur le HEAD final encore attendue. La Phase 0 reste ouverte. La normalisation des références JSONB en relations SQL demeure une évolution séparée, à planifier avec migration et réconciliation des données historiques.

- La suppression GED est également bloquée si un `EntityLink` générique référence le document comme source ou cible ; cette table historique ne porte pas de FK directe vers `documents`. Les deux orientations sont couvertes par un test PostgreSQL.


## Stabilisation — preuve documentaire fournisseur et couverture RBAC (30/11/2026)

- Correction d'un défaut de type découvert par le test PostgreSQL réel : les identifiants UUID d'évidence sont sérialisés en chaînes dans les réponses d'évaluation ; le helper GED convertit désormais les deux formats avant contrôle d'accès, d'intégrité et verrouillage.
- Le pipeline PostgreSQL inclut explicitement les trois scénarios de rétention : preuves d'évaluation fournisseur, versions contractuelles historiques et relations génériques `EntityLink`.
- Résultat sur le HEAD code `c2f0dabc9d1d32dfd41b6ca28b0ca8c72b350bba` : 78 tests PostgreSQL réussis ; CI complète 5/5 jobs réussis (workflow `46423804939`).
- La matrice RBAC détecte désormais les routes API qui ne déclarent aucune permission explicite, en plus du contrôle des droits de chaque rôle.
- **État Phase 0 :** validation CI automatisée renforcée ; clôture toujours conditionnée à la revue indépendante, au pentest, à la validation de migration sur infrastructure CTF, à la recette métier RSSI/DI et aux essais de restauration et de reprise.


### Contrôles IDOR inter-fournisseurs — ressources enfants (30/11/2026)

Le test PostgreSQL `test_supplier_nested_resource_scope_postgres.py` vérifie désormais quatre opérations sur des enfants du fournisseur B appelées sous l'URL du fournisseur A : contact, contrat, versions contractuelles et réponses d'évaluation. Les quatre retours attendus sont 404 ; les lignes du fournisseur B sont relues pour confirmer l'absence de mutation. Le workflow inclut explicitement ce test.

**Validation sur HEAD code `dfb6a15c798c65ddf49375065b591e8e61b76bc5` :** workflow `46425024282`, 5/5 jobs réussis ; 79 tests PostgreSQL passés. Les contrôles route × rôle × ressource restent à étendre aux autres domaines et aux fuites de champs.


### IDOR inter-domain — actifs et audits (30/11/2026)

- Test PostgreSQL actif : une relation entre B et C et un lien risque-actif de B ne peuvent pas être supprimés sous l'URL de l'actif A ; les liens restent présents après les retours 404.
- Test PostgreSQL audit : une preuve GED ne peut pas être rattachée à un constat appartenant à une autre mission.
- HEAD code `7259be43a74750c34dd1e953170dec5a38b3599d` : workflow `46426894157`, 5/5 jobs verts et 81 tests PostgreSQL passés.
- Ces contrôles augmentent la couverture IDOR ; ils ne remplacent pas encore une matrice exhaustive de toutes les ressources et tous les domaines.


### Revue des projections API
- Tests de non-régression ajoutés pour les réponses GED, administration utilisateurs, authentification et profil courant afin de limiter l'exposition accidentelle de données sensibles.
- Le périmètre de ces tests est ciblé : la revue exhaustive des réponses imbriquées et des exports reste un contrôle Phase 0 à poursuivre.


### Contrats de réponse et prévention des fuites de champs (30/11/2026)

Les tests `test_response_schema_security.py` vérifient que le schéma GED n'expose pas le contenu binaire, que la réponse d'administration ne révèle pas les secrets d'authentification, que le refresh token reste hors du corps JSON et que `/me/profile` ne retourne qu'une projection de profil explicite.

**Validation sur HEAD code `85fc24fb50496d5ee9645f313f8092f4e64fc9b5` :** workflow `46428307271`, 5/5 jobs verts ; 719 tests backend passés (83 ignorés), 81 tests PostgreSQL passés.

- Revue statique des 140 routes API et vérification du périmètre du test AST RBAC route × rôle ; la preuve RBAC reste distincte des contrôles IDOR par ressource.


### Mise à jour — cycle de vie des risques et validation CI (30 novembre 2026)

- La création d'un risque est désormais limitée au statut initial `Ouvert`. Un risque ne peut pas être créé directement comme `En traitement`, `Traité` ou `Accepté` : les états ultérieurs doivent suivre le workflow de transition audité.
- L'endpoint CRUD historique refuse maintenant toute modification directe du champ `status` (HTTP 409) et renvoie vers l'endpoint de transition motivée. L'acceptation formelle reste distincte et doit être liée à une décision de gouvernance.
- L'interface Risques ne propose plus de sélecteur de statut dans le formulaire CRUD ; elle oriente l'utilisateur vers l'historique et les transitions motivées.
- Tests ajoutés/ajustés : refus de modification directe sans mutation ni événement d'audit, statut initial obligatoire, refus de création dans un statut terminal ou intermédiaire.
- HEAD code `f9c2f7c0e10fc612c61410c9359255a9dfb5fce9` : workflows push `46435516702` et pull request `46435530440`, chacun **5/5 jobs réussis**. Backend, frontend/Playwright (y compris tests navigateur de rotation multi-onglets contre le backend), intégration PostgreSQL, Compose smoke et runtime production smoke sont verts. Les jobs PostgreSQL ont également validé les migrations, le contrôle de dérive, le parcours upgrade/downgrade et le backup/restore CI.
- Ces résultats valident le SHA indiqué uniquement. Ils ne remplacent pas la revue humaine indépendante, le pentest, la recette métier ni les exercices opérationnels sur l'infrastructure CTF.

**État Phase 0 :** toujours ouverte. Les principaux travaux restants sont la revue exhaustive des autorisations objet par objet et des champs exposés, la revue indépendante du diff, puis les gates CTF réels (topologie, secrets/clés, sauvegardes chiffrées, restauration mesurée, RPO/RTO et supervision). La PR #1 demeure en Draft et `main` n'est pas modifiée.


### Validation complémentaire — concurrence des transitions de risque (30 novembre 2026)

Le test PostgreSQL `test_concurrent_status_transitions_are_serialized_by_postgres_row_lock` exécute deux transitions identiques simultanées sur le même risque via l'endpoint applicatif réel. Il vérifie qu'une seule requête réussit, que l'autre reçoit HTTP 409, que le statut final est cohérent et qu'un seul événement append-only est enregistré.

Validation du commit `3f28d6d405462115670cca22c22a7ccd28a0edf7` : workflows push `46436979291` et pull request `46436991024`, chacun 5/5 jobs réussis (backend, frontend/Playwright, PostgreSQL, Compose et runtime production). Cette preuve porte sur ce SHA ; les gates opérationnelles CTF et la revue humaine indépendante restent ouvertes.


### Suite de stabilisation — authentification et conformité ISO (30 novembre 2026)

- Les workflows du commit `d5a52b3df5fe3a3d4cddc94ebf600759e566f11c` ont réussi intégralement : push `46441207957` et pull request `46441218143`, 5/5 jobs chacun. Backend : 726 tests passés, 87 ignorés ; PostgreSQL : 85 tests passés.
- Le logout traite désormais explicitement le cookie de refresh remplacé par une rotation et conserve l'idempotence du logout répété.
- Les preuves ISO 27002 sont soumises aux ACL documentaires et aux contrôles d'intégrité SHA-256 ; les mutations de preuves et la création d'évaluations sont journalisées dans l'outbox au sein de la transaction métier.
- Les tests des nouveaux scénarios ISO sont ajoutés ; les commits `86f916b` et `ede5043` sont en cours de validation CI au moment de cette mise à jour.

**Prochaine revue :** terminer l'analyse des schémas de réponse et des associations entre missions d'audit, constats, recommandations, rapports et documents ; traiter uniquement les défauts démontrés et ajouter un test ciblé à chaque correction. La Phase 0 reste ouverte, la PR #1 reste en Draft et `main` demeure inchangée.


### Dernier contrôle — ACL des versions de rapports d'audit (30 novembre 2026)

- Correction de l'ACL sur les listes de versions de rapports et sur les endpoints de consultation et de transition des événements de revue : les documents confidentiels référencés dans un instantané ne doivent pas être révélés indirectement par ces routes.
- Les contrôles ACL des instantanés sont mutualisés, mis en cache pour une liste et limités aux métadonnées documentaires nécessaires ; les binaires ne sont pas chargés pour cette vérification.
- Tests PostgreSQL dédiés ajoutés. Sur le commit code `b2c64253c81a17814e0aa5578eb3ff0fa2c48d0b`, le push `46443861594` a réussi 5/5 jobs : backend 728 passés, 88 ignorés ; PostgreSQL 86 passés. La PR de ce commit attendait encore le frontend au dernier relevé.
- Le commit documentation courant `fb9f4ab1f9608a1feb344d0b74772e22ea8826b8` a obtenu 5/5 jobs sur la PR `46444398764`.

**État Phase 0 :** ouverte. La revue des schémas de réponse et du diff complet reste à terminer ; la recette métier et les exercices opérationnels CTF restent distincts des validations CI. PR #1 toujours Draft ; `main` inchangée.

## Mise à jour de validation — 30/11/2026 — commit 94c00d6

Le commit `94c00d6c0b2a08d6424e8c7f8fe2cb6556976342` ajoute un test PostgreSQL d'intégration qui met en concurrence les endpoints réels de refresh et de logout, au moyen de deux sessions SQLAlchemy indépendantes. Le test vérifie l'absence de session active après le logout, les événements d'audit attendus et l'absence de blocage (timeout).

Le workflow GitHub Actions `46447246590` est terminé avec **5/5 jobs réussis** sur ce SHA :
- backend (compilation et tests unitaires) ;
- PostgreSQL (migrations, contrôle de dérive, upgrade/downgrade historique, sauvegarde/restauration et tests d'intégration) ;
- frontend ;
- smoke Compose ;
- smoke runtime de production.

Cette réussite valide le test dans l'environnement PostgreSQL CI et les contrôles exécutés par ce workflow. Elle ne vaut ni pentest indépendant, ni validation de la configuration de production CTF, ni recette métier.

**Phase 0 reste ouverte.** Les prochaines actions sont la revue ciblée des autorisations objet/IDOR et des champs retournés par les API, l'analyse exhaustive du diff PR #1, puis la mise à jour des preuves et des runbooks. Les validations d'exploitation réelles (secrets, réseau, sauvegarde restaurée, RPO/RTO et supervision) restent à réaliser dans l'environnement CTF.

## Validation complémentaire — HEAD e199fb4 (30/11/2026)

Le HEAD code e199fb4f615a1f6773ea5f12f50b680f20c7834d a obtenu **5/5 jobs réussis** dans le workflow GitHub Actions 46449880252 :
- backend : **735 tests passés, 89 ignorés** ;
- PostgreSQL : migrations, contrôle de dérive, upgrade/downgrade, backup/restore et tests d'intégration réussis ;
- frontend : tests unitaires, tests navigateur Playwright (Chromium, Firefox, WebKit) et build réussis ;
- Compose smoke et runtime de production réussis.

Éléments inclus dans ce HEAD :
- test PostgreSQL concurrent refresh/logout avec deux sessions indépendantes ;
- garde-fou AST exigeant une permission explicite sur les routes métier, avec contrôle distinct de l'authentification des routes /me ;
- tests HTTP de séparation des rôles sur les programmes d'audit et les rapports DG ;
- suppression de la divulgation des exceptions du fournisseur IA dans les réponses de l'API, avec tests de non-régression ;
- synchronisation explicite du test navigateur de pagination des actifs sur les métadonnées serveur et l'état activé du bouton « Suivant ».

Cette preuve valide le pipeline automatisé sur ce SHA. Elle ne clôt pas la revue indépendante du diff, le pentest, la recette métier CTF ni les validations d'exploitation sur l'infrastructure réelle. **La Phase 0 reste ouverte.**

### Validation — synchronisation des parcours navigateur Cartographie (30/11/2026)

- Un scénario Playwright Firefox révélait une course entre la mutation d'une relation/association risque et les requêtes GET déclenchées pour rafraîchir le panneau Relations.
- Le test attend désormais les réponses des mutations et des quatre rechargements (relations, risques, liste des risques et fournisseurs) avant de fermer la fenêtre modale et d'ouvrir l'analyse d'impact.
- HEAD code dab14279bff84f4d00d5f0bcc91dfd6f792b156f : workflow 46452122320, **5/5 jobs réussis** ; backend 737 passés / 89 ignorés ; PostgreSQL 87 passés ; Playwright et build frontend réussis.
- Ce correctif stabilise le test E2E ; il ne modifie pas les règles métier de la Cartographie.



## Validation complémentaire — HEAD f4abedb (01/12/2026)

Le HEAD code `f4abedbc83a057b30ddfd362ceda114cd6c8661e` a obtenu **5/5 jobs réussis** dans le workflow Push GitHub Actions `46615526888` :

- Backend : **755 tests passés, 90 ignorés**.
- PostgreSQL : **88 tests passés**, dont le test de relecture d'une session refresh après rotation concurrente.
- Frontend : **36 tests navigateur passés** sur Chromium, Firefox et WebKit, puis build réussi.
- Compose smoke et runtime de production réussis.

### Corrections incluses dans ce HEAD

- Aperçu GED : si un binaire original ou une empreinte est présent, l'aperçu du texte extrait est refusé (HTTP 409) lorsque le contrôle SHA-256 échoue. Les enregistrements historiques purement textuels, sans binaire ni empreinte, restent consultables selon leur ACL.
- Rapports d'audit : aucune transition de revue (approbation, rejet ou demande de modification) n'est enregistrée si l'instantané canonique ne correspond plus à son SHA-256.
- Plans d'action et risques : les mises à jour rejettent les valeurs nulles explicites sur les champs requis et les titres blancs ; les champs réellement facultatifs restent effaçables.
- Authentification : le logout force le rafraîchissement de l'objet ORM relu sous verrou (`populate_existing=True`) afin de ne pas prendre une décision sur un état périmé chargé avant l'attente du verrou. Un test PostgreSQL dédié reproduit le scénario d'identité en mémoire périmée après une rotation concurrente.

La preuve du workflow Push valide ce SHA. Le workflow Pull Request distinct doit également terminer son contrôle frontend avant d'être considéré vert. La PR #1 reste Draft et non fusionnée.

**Phase 0 reste ouverte.** La revue humaine exhaustive du diff, le pentest indépendant, la recette RSSI/DI et les validations sur l'infrastructure CTF (secrets, réseau, restauration réelle, RPO/RTO et supervision) restent des gates distincts.


## Validation HEAD `5df3e51` — 01/12/2026

Le HEAD `5df3e51317bd82bb1044eab79784bd84d2453089` a obtenu **5/5 jobs réussis** sur les deux workflows GitHub Actions :
- Push : `46626171922`.
- Pull Request : `46626181742`.

Résultats vérifiés :
- Backend : **795 passés / 90 ignorés**.
- PostgreSQL : **88 passés** ; migrations jusqu'à `0048_audit_evidence_links`, contrôles de schéma, upgrade/downgrade et backup/restore CI réussis.
- Restauration CI : 3 secondes ; version Alembic restaurée `0048_audit_evidence_links`.
- Frontend : **36 tests Playwright réussis** (Chromium, Firefox, WebKit).
- Compose smoke, runtime production smoke et contrôle `npm audit` (0 vulnérabilité) réussis.

La revue ciblée complémentaire a couvert l'outbox d'audit, les accès GED/RAG, les transactions des liens Cartographie et les mutations administratives de comptes. Aucun défaut confirmé supplémentaire n'a justifié une modification de code dans ce périmètre.

**Phase 0 reste ouverte.** Les preuves CI ne remplacent pas la restauration réelle sur infrastructure CTF, la validation des secrets et de la topologie réseau, le pentest indépendant, la revue humaine exhaustive du diff de 299 fichiers et la recette métier RSSI/DI.


### Revue IDOR étendue — conformité, risques et actions (1er décembre 2026)

- Revue complémentaire des contrôles d'accès aux preuves ISO, au contexte documentaire IA, aux propositions de traitement/acceptation des risques, aux actions et aux rapports DG.
- Vérifications observées : correspondance parent-enfant des identifiants, contrôle ACL GED, intégrité SHA-256, cohérence contrôle/évaluation ISO, appartenance des actions au risque parent et permissions reports.generate.
- Le test RBAC statique vérifie l'existence d'une permission explicite sur chaque route métier et exerce la matrice des rôles connus.
- Aucun défaut IDOR confirmé dans ce périmètre ; aucun changement de code n'a été nécessaire à la suite de cette revue.
- Limite : les contrôles ciblés ne constituent ni un pentest ni une revue exhaustive de toutes les combinaisons rôle × ressource × concurrence.

La Phase 0 reste ouverte jusqu'aux validations indépendantes et opérationnelles CTF.


## Validation HEAD `e0b2fab` — 01/12/2026

Le HEAD `e0b2fab35dbf42140984dbdc9e5245ab83baf95e` a obtenu **5/5 jobs réussis** sur les deux workflows GitHub Actions : Push `46669953324` et Pull Request `46669971281`.

- Backend : **841 tests passés / 90 ignorés**.
- PostgreSQL 16 : **88 tests passés**.
- Migrations : upgrade propre jusqu'à `0048_audit_evidence_links`, upgrade d'une base historique simulée depuis `0024_audit_outbox`, vérification `alembic check` sans dérive sur la base historique, downgrade jusqu'à `0025_user_auth_version`, réapplication jusqu'à head et second `alembic check` sans dérive.
- Données témoins historiques et règles de clés étrangères vérifiées après migration ; sauvegarde/restauration PostgreSQL CI réussie.
- Frontend : **36 tests Playwright réussis** sur Chromium, Firefox et WebKit ; build de production réussi.
- `npm audit` : **0 vulnérabilité** ; Compose smoke et runtime de production réussis.

Cette preuve couvre l'environnement CI et le scénario historique simulé. Elle ne valide pas automatiquement une base de données CTF existante, son schéma réel, ses extensions, ses données, ses sauvegardes ou sa capacité de restauration. La migration de production reste interdite avant inventaire, sauvegarde vérifiée, répétition sur clone et validation RSSI/DI.

**Phase 0 reste ouverte** : revue exhaustive indépendante du diff, pentest, recette métier, configuration des secrets/réseau CTF, restauration réelle, RPO/RTO, supervision et acceptation des risques résiduels restent des critères distincts.
