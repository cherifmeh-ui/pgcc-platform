# Phase 0 — Security review findings (2026-11-21)

This review is based on source inspection of the stabilization branch. It is not a penetration test or runtime validation.

## Refresh-token rotation and concurrency

### Implemented
- Persisted refresh sessions keyed by SHA-256 of JWT `jti`; raw JWT is not stored.
- Refresh flow locks the user row, then the refresh-session row, validates eligibility and expiry, creates the replacement session, revokes the previous session, and commits.
- Reuse of a revoked refresh token revokes the user's active refresh sessions.
- Logout revokes the presented session.
- Password-change flow revokes active refresh sessions.

### Remaining validation / risks
- PostgreSQL integration tests are required to prove locking behavior and atomicity.
- Two legitimate clients (e.g. tabs) refreshing the same token concurrently can cause the second request to be treated as replay and revoke the newly-created session. Client-side single-flight coordination and cross-tab coordination should be implemented or documented before auth gate closure.
- Review whether MFA-confirmation and forced-password-change flows persist session rows consistently and whether audit events are emitted after the transaction without misleading success records.
- A failed refresh should not accidentally leave partial session state; verify with DB tests.

## PostgreSQL migrations

- Revision 0021 creates refresh_token_sessions with FK cascade, unique JTI hash, expiry and user indexes.
- Static revision-graph checks exist.
- **Not verified:** full upgrade on a clean PostgreSQL database, upgrade from an existing supported deployment, downgrade behavior, SQL generated/executed against the target PostgreSQL version, and post-upgrade schema drift.

## Documents and RAG

### Positive controls observed
- Upload reads at most 10 MiB plus one byte.
- Filename is normalized and bounded; PDF/DOCX extensions and signatures are checked.
- Extraction is bounded and parser exceptions are not exposed.
- RAG chunk count is capped; embeddings are generated before replacing chunks; DB rollback preserves prior chunks on failure.
- Document routes use explicit permission dependencies.
- Deletion refuses documents referenced as ISO evidence and explicitly removes chunks.

### Risks requiring closure
- File parsing is not sandboxed and antivirus scanning is not integrated.
- Signature checks are shallow (PDF magic prefix and ZIP prefix for DOCX); deeper structural validation and archive-bomb protection need tests/controls.
- Document model has no classification/ACL fields. AI context endpoint checks the global `documents:read` permission, then queries PSSI documents and control-reference matches. This means authorization is role-level only; document-level classification/access policy is not implemented. Define a classification model and enforce it in list, preview, download, AI context retrieval, and vector search before production use.
- Indexing is synchronous and may block API workers; production should use a bounded worker/job mechanism.
- AI context query logs only successful responses; denial, provider failures, and query metadata should be considered for security/audit event coverage without logging full prompts or sensitive content.
- RAG/index failure paths and concurrent re-index/delete need integration tests.

## Audit logging

- Security log values are bounded; forwarded client IP is not trusted by default.
- Logger uses a separate session and is best-effort; failures are logged but do not fail the business action.
- This is not tamper-resistant audit storage. Production requires retention policy, restricted write/delete access, integrity protection or external sink, monitoring/alerting for logging failures, and coverage of high-risk events.

## API authorization

- RBAC matrix normalizes role/module/action and denies unknown values; unit tests cover normalization and default deny.
- AST coverage test verifies that non-auth endpoints declare a dependency, but it does not prove correct permission, object-level authorization, tenant/scope enforcement, or authorization inside service functions.
- Asset-risk linking performs additional cross-module permission checks, with API tests for unauthorized linking and unlinking.
- Required: broad role matrix tests for read/write/delete/export, object-level access tests, document/RAG classification tests, and checks for IDOR.
- Source review found the assets impact endpoint selectively omits linked risks/supplier access details based on module permissions; continue testing response field-level authorization to avoid leakage.

## Phase 0 exit gates

Do not close Phase 0 until evidence is attached for:
1. Current-head CI (backend and frontend).
2. PostgreSQL clean install + migration upgrade from supported baseline.
3. Refresh rotation/replay/logout/password-change concurrency tests on PostgreSQL.
4. Docker compose fresh stack health.
5. Endpoint permission and object-level authorization tests.
6. Document upload/download/delete and RAG retrieval authorization tests.
7. Audit event coverage and operational integrity decisions.
8. Full PR diff review and human approval.



## RBAC source review — additional evidence

- `role_has_permission` normalizes role/module/action and denies unknown roles/modules/actions.
- Unit tests cover normalization and default-deny behavior.
- Asset-risk endpoints perform explicit cross-module permission checks and API tests verify denial before DB access.
- The endpoint dependency AST test is structural only; it is not a substitute for route-level permission and object-authorization tests.


## Docker deployment review — source inspection

- Compose waits for PostgreSQL health before backend start, which is good.
- PostgreSQL image uses the floating `ankane/pgvector:latest` tag; pin a tested version/digest for reproducibility.
- Backend and frontend are development-oriented: hot-reload mounts, `ENVIRONMENT: development`, frontend `npm install` on startup, and direct published ports. A production profile should use immutable builds, lockfile-driven install, non-root runtime, secrets management, reverse proxy/TLS, restrictive network exposure, and health checks for backend/frontend.
- No Docker Compose runtime test has been executed in this review.


## Refresh session schema alignment

- Migration 0021 defines a database-side default for `created_at` (`now()`). The ORM model previously only had a Python-side default; it has now been aligned with `server_default=func.now()` so direct SQL inserts and ORM metadata agree.
- Added a model test asserting the server default exists. PostgreSQL integration migration/test is pending CI.


## Migration review — revision 0020 downgrade index mismatch

- Found a mismatch in revision `0020`: upgrade creates a unique index on `lower(btrim(reference))`, while downgrade recreated the earlier index on `lower(reference)`. This would leave schema behavior different from the prior revision after downgrade.
- Corrected downgrade to restore the exact pre-0020 index expression `lower(reference)`, preserving upgrade/downgrade symmetry.
- Added a static regression test asserting both index expressions and the guarded downgrade for cloud_resource values.
- Runtime PostgreSQL migration/downgrade validation is still required.


## PostgreSQL migration CI failure — baseline dependency

- The first PostgreSQL clean-upgrade CI run failed in revision `0001_initial`: SQLAlchemy metadata creation could not resolve `action_items.iso_assessment_id` to `iso_control_assessments.id` because the baseline did not import the assessment model.
- Corrected baseline imports to register `iso_control_assessment` before metadata `create_all`.
- Revision `0002_iso_assessments` now checks whether the table already exists and creates missing indexes, avoiding duplicate-table failure when the initial metadata baseline creates the table. This supports clean DB upgrade and previously migrated databases where 0002 originally created the table.
- CI must confirm this migration path. Downgrade semantics remain to be exercised against disposable PostgreSQL.


## Alembic baseline architecture caveat

- Revision `0001_initial` uses `Base.metadata.create_all()` and imports only a subset of models; later revisions create other tables and add columns/constraints.
- This hybrid baseline can overlap later revisions when models imported by the baseline already contain fields added in later migrations (notably ActionItem ISO links). Conditional checks are being added to make clean upgrades resilient.
- Downgrade symmetry is not fully guaranteed: because baseline metadata can include schema introduced by later revisions, downgrading a later revision may remove columns that were also created by baseline metadata. The baseline is intentionally non-downgradable, but the intermediate downgrade path still needs disposable-DB validation and a documented support policy.
- Long-term recommendation: replace metadata-driven baseline with explicit schema DDL or a carefully generated frozen baseline, and keep later revisions strictly additive/differential. Do not perform this redesign in the stabilization branch without a dedicated migration strategy.


## Root cause confirmed: baseline metadata is globally loaded

- `backend/migrations/env.py` imports every current model into `Base.metadata` before migrations run.
- Revision `0001_initial` calls `Base.metadata.create_all()` without an explicit historical table list. Therefore the baseline may create tables introduced by later revisions, producing duplicate-table/column/index/constraint failures when later revisions run.
- Conditional guards added to revisions 0002/0004/0006 mitigate specific overlaps but are not a complete migration-chain strategy.
- Recommended stabilization strategy: determine the exact legacy baseline schema and make revision 0001 create only that frozen schema (explicit table list or explicit DDL); then validate upgrade from 0001 through head and downgrade on a disposable PostgreSQL instance. Avoid broadly adding `IF NOT EXISTS` to all migrations because that can conceal schema drift and missing constraints.
- This is a blocking Phase 0 migration issue until clean upgrade and downgrade are demonstrated.

## Follow-up — transactional document/RAG and refresh-session audit — 2026-11-24

- Document upload and deletion now enqueue durable audit events in the same transaction as the document/chunk changes. RAG chunk replacement and the is_indexed flag now share the INDEX audit event transaction.
- Added PostgreSQL test coverage for index-vs-delete serialization, duplicate-upload uniqueness with a durable UPLOAD event, upload rollback on audit enqueue failure, and RAG chunk rollback on audit enqueue failure. These additions are committed but await fresh CI execution.
- Refresh rotation, replay detection, account-eligibility denial/session revocation and logout now enqueue audit-outbox events before the same transaction commits. The refresh endpoint uses the request context for actor metadata.
- Added PostgreSQL tests that exercise concurrent calls to the actual refresh endpoint with one old token, assert replay revocation and both audit events, and verify the old session remains active if audit enqueue fails. These tests are committed but await fresh CI execution.
- Residual: proactively revoke persisted sessions from account disable, role change, MFA reset and administrator security-reset workflows; add retention/cleanup for expired refresh sessions; monitor outbox delivery and test logout audit rollback.

## Migration head correction

- The current migration head is 0024_audit_outbox, not 0021_refresh_token_sessions. The database validation runbook now reflects revision 0024 and includes audit_outbox/security_logs checks.


## RBAC normalization hardening — 2026-11-24

- Access-token authentication now normalizes the persisted role before privileged-role MFA enforcement, matching the RBAC matrix's case/whitespace normalization.
- Access-token role claims are now required, must be non-empty strings, and must match the normalized database role. Missing, malformed or mismatched claims are rejected with 403.
- Added unit tests for uppercase/whitespace privileged-role MFA enforcement, missing/malformed/mismatched claims and normalized matching roles.
- Commits: 07c434f (implementation), 8149214 (tests). Fresh CI execution remains pending.


## Authentication transaction follow-up — 2026-11-25

- Password change now updates password state, revokes old refresh sessions, persists a replacement session and enqueues PASSWORD_CHANGED in one transaction with rollback on failure.
- MFA enrollment start now locks the user row and enqueues MFA_ENROLLMENT_STARTED in the same transaction as writing the pending enrollment secret.
- MFA completion events (initial enrollment/login and mandatory-password-change path) are now enqueued before commit with rollback on audit failure.
- Added focused unit tests for password-change audit ordering/rollback and MFA enrollment audit ordering/rollback. Added separate MFA enrollment test module.
- Remaining: administrator lifecycle paths for account/role/MFA reset and session revocation; encrypted MFA secret storage; rate limiting; CI execution on latest head.

## Warning cleanup and browser token finding — 2026-11-25

- Confirmed CI warning sources: unawaited AsyncMock for synchronous session.add in MFA test, SQLAlchemy stale child-row count during document/chunk delete cascade, pytest-asyncio unset fixture loop scope.
- Corrected test mock semantics, changed document deletion to bulk-delete chunks before parent, and added pytest.ini with explicit asyncio fixture loop scope. These changes await CI verification.
- Browser auth review confirmed access and refresh tokens are both stored in localStorage. Open critical remediation tracked in issue #4: HttpOnly refresh cookie, CSRF/Origin controls, explicit credentialed CORS and frontend bootstrap without localStorage refresh token.

## Refresh cookie and Compose hardening — 2026-11-25

- Implemented HttpOnly refresh cookie issuance/rotation/clearing and Origin allowlist validation. Removed refresh token from response model; frontend no longer persists access or refresh bearer credentials in localStorage.
- Added cookie unit tests and PostgreSQL cookie rotation/replay test. Fresh CI still pending.
- Fixed Compose Vite proxy target to use the backend service hostname inside Docker; pinned pgvector major to pg16 and switched dev frontend install to npm ci.
- Added Compose CI smoke job for config validation, backend image build, full development stack startup, API health and frontend proxy.
- Remaining: verify new CI, production same-site topology, review remaining Pydantic deprecation warnings.

## CI cookie test correction — 2026-11-25

- Run 45569880462: frontend passed; backend 303 passed/13 skipped with one failed direct-call test; PostgreSQL 12 passed/one failed direct-call test. Both failed because direct calls inherited Cookie(...) marker instead of None.
- Fixed with Annotated Cookie injection and explicit None default in commit 12efce0. The next workflow must validate this correction and the new Compose smoke job.

## Dependency security remediation — 2026-11-25

- npm audit in workflow 45572713404 reported zero vulnerabilities after upgrading Vite 5.4.21 to 6.4.6, esbuild 0.21.5 to 0.25.12, and follow-redirects 1.16.1 to 1.16.2.
- The previous Vite version fell in published vulnerable ranges; Vite 6.4.6 includes the fix for the critical dev-server RCE advisory. follow-redirects 1.16.2 is the patched version for the cross-realm sensitiveHeaders advisory.
- The committed package-lock.json was regenerated from the pinned package manifest, and the workflow now validates it with npm ci plus a zero-vulnerability npm audit gate.
- The 4-job workflow 45572713404 passed, including Docker Compose stack/proxy smoke.

## Document classification / viewer ACL — 2026-11-25

- Confirmed the document library previously exposed all records to every role with documents.read, including supplier contracts and audit reports; preview/download did not enforce per-document access.
- Implemented fail-closed classification derived from existing doc_type values (no schema migration): PSSI, PROCEDURE and REGLEMENT_INTERIEUR are INTERNAL; CONTRAT, AUDIT_REPORT and unknown/legacy types are RESTRICTED.
- Viewer may list, preview and download INTERNAL documents only. Admin, executive and auditor may read all classifications. Restricted direct-ID requests return 404 to avoid disclosing document existence.
- Listing is filtered in SQL for viewer; classification is returned by API and shown in the UI.
- Added unit tests for mapping, role matrix, list filtering, preview/download denials and positive internal preview; added PostgreSQL integration test for real list/preview/download behavior.
- RAG index trigger remains admin-only and there is currently no user-facing semantic retrieval endpoint. Any future retrieval endpoint must apply the same document classification predicate before returning chunks.
- Fresh CI is pending for these changes.

## MFA secret encryption at rest — 2026-11-25

- New MFA enrollment secrets are encrypted with Fernet before persistence; TOTP verification decrypts only in memory. Legacy plaintext values are lazily encrypted on first MFA verification.
- `MFA_ENCRYPTION_KEYS` supports a comma-separated key ring (first key active, later keys for decryption/rotation). It is required and validated in staging/production; development derives a deterministic development-only key from JWT_SECRET.
- Non-development startup now refuses to serve if any non-null `users.mfa_secret` remains plaintext. Added `backend/scripts/encrypt_mfa_secrets.py` with dry-run and key-rotation behavior, plus `docs/MFA_SECRET_ENCRYPTION_RUNBOOK.md`.
- Added tests for encrypted-at-rest storage, legacy conversion, key rotation, invalid ciphertext, production key configuration and startup gate. Fresh CI validation pending.
- Dependency `cryptography==50.0.2` added (PyPI release 2026-09-30).

## MFA secret encryption validation status — 2026-11-25

- Implemented Fernet ciphertext storage for new enrollments and decryption only for TOTP verification. Legacy plaintext is encrypted on first use; the operator script supports bulk migration and key rotation.
- Non-development configuration requires a valid `MFA_ENCRYPTION_KEYS` key ring. Startup checks all non-null secrets: plaintext or undecryptable ciphertext prevents startup; previous-key ciphertext is rotated to the active key.
- Added unit tests for encryption, legacy migration, rotation, invalid ciphertext, config and startup gate; added PostgreSQL persistence/startup verification test. Workflow 45574715908 is running; no result claimed yet.
- Production rollout requires running the dry-run and migration script, safeguarding the key, and reviewing key custody/recovery.

## Latest security validation — workflow 45574537534

- Document classification ACL and Fernet MFA encryption passed all automated tests.
- Backend 341 passed / 14 skipped; PostgreSQL integration 14 passed; frontend build and npm audit zero findings passed; Docker Compose full stack smoke passed.
- Viewer access is restricted to PSSI/procedures/regulations; contracts, audit reports and unknown legacy types are hidden from viewer. MFA secrets are encrypted at rest, with a non-development startup gate for plaintext or undecryptable secrets.
- Production deployment still requires key generation/backup, dry-run and execution of the legacy secret migration script against the actual target database.

## Final automated evidence for MFA encryption and document ACL — workflow 45574715908

- Backend: 342 passed / 15 skipped; PostgreSQL: 15 passed; frontend npm audit: 0 vulnerabilities; Vite 6.4.6 build passed; Compose smoke passed.
- MFA ciphertext-at-rest, legacy conversion, key rotation, managed key validation, non-development startup gate and PostgreSQL persistence are validated in CI.
- Document INTERNAL/RESTRICTED viewer ACL is validated by unit and PostgreSQL tests.
- Production deployment remains conditional on key generation/backup, legacy MFA migration script execution, same-site cookie topology review and human security approval.

## Revue complémentaire — intégrité des fichiers et pipeline documentaire — 2026-11-25

- Revue statique de `documents.py`, `document.py`, `document_extractor.py` et `rag_service.py` sur le HEAD de la PR `a117d14`.
- Le fichier original est stocké en binaire dans `documents.file_data`, mais le modèle ne comporte actuellement ni empreinte cryptographique persistée ni mécanisme de vérification d'intégrité au téléchargement. L'ajout d'un SHA-256 doit être accompagné d'une migration Alembic, d'une stratégie pour les documents historiques et de tests PostgreSQL ; aucune modification de schéma n'est faite sans validation du dernier numéro de révision.
- L'extraction PDF/DOCX applique des limites de taille, de pages, d'entrées ZIP et de texte, mais elle s'exécute dans le processus API. Ces limites ne constituent pas une sandbox : un service isolé avec limites CPU/mémoire, système de fichiers temporaire non privilégié et délais stricts reste requis.
- Le DOCX est contrôlé comme archive ZIP et la présence de `word/document.xml` est vérifiée ; cela ne remplace ni une analyse antivirus ni une désinfection CDR.
- Le service RAG génère les embeddings avant de remplacer les chunks, puis commit les chunks, le drapeau `is_indexed` et l'événement d'audit ensemble. Cette atomicité est utile, mais ne fournit pas à elle seule un cloisonnement d'accès lors d'une future recherche sémantique.
- Le déclenchement d'indexation est protégé par la permission RBAC `documents:update`. Toute évolution de la matrice de rôles doit préserver une restriction aux opérateurs explicitement autorisés ; la recherche RAG devra filtrer les documents selon l'utilisateur et leur classification avant même de sélectionner les chunks.
- Validation CI observée sur le HEAD PR `a117d14`, workflow `45613134288` : jobs backend, PostgreSQL, frontend et Compose terminés avec succès. Cette preuve couvre les tests automatisés du workflow, pas une sandbox antivirus ni une restauration de production.
- Décision : ne pas déclarer l'intégrité SHA-256, l'antivirus, la sandbox ou les ACL RAG comme implémentés. Les conserver comme portes de sortie Phase 0.


## Intégrité des binaires documentaires — implémentation en validation — 2026-11-25

- Le modèle Document expose désormais `file_sha256`; la migration `0027_document_file_sha256` ajoute la colonne et calcule les empreintes des binaires historiques par lots bornés. Les lignes sans binaire restent sans empreinte.
- Les nouveaux uploads calculent SHA-256 avant persistance. Le téléchargement recalcule et compare l'empreinte en temps constant ; une absence ou altération bloque la livraison (HTTP 409).
- Tests unitaires couvrent digest valide, binaire modifié et métadonnées manquantes ; un test statique vérifie le chaînage de migration et le backfill.
- À confirmer par CI PostgreSQL : upgrade propre jusqu'à 0027, backfill d'une ligne historique, contrôle du digest, downgrade sur base jetable. Les contrôles antivirus et sandbox restent absents et distincts de SHA-256.

- Le job PostgreSQL CI crée maintenant un document historique sans empreinte avant la migration 0027, vérifie le SHA-256 backfillé par comparaison indépendante, puis répète le contrôle après downgrade/re-upgrade. Le test d'accès PostgreSQL modifie le binaire sans modifier son digest et vérifie le blocage HTTP 409. Ces contrôles attendent encore un workflow vert sur le HEAD courant.


## Cartographie — cohérence des relations fournisseur/actif — 2026-11-25

- La revue de concurrence a identifié une asymétrie : la création d'une relation fournisseur-actif verrouillait le fournisseur mais pas l'actif cible, tandis que le retrait d'un actif verrouille l'actif. La création verrouille maintenant aussi l'actif, ce qui sérialise les deux opérations sur la même ligne.
- Le retrait d'un actif est désormais refusé (HTTP 409) tant qu'une relation fournisseur-actif est au statut `Actif`. Les relations doivent être terminées explicitement avant le retrait, afin de préserver la traçabilité de la dépendance fournisseur.
- Un test PostgreSQL vérifie qu'un actif avec relation fournisseur active ne peut pas être retiré et que son état reste inchangé.
- Le workflow `45625707397` sur le HEAD précédent `6f1c4bb` a terminé avec succès sur les quatre jobs (backend, PostgreSQL, frontend, Compose). Les modifications de cohérence ci-dessus ont été ajoutées après ce workflow et attendent leur propre validation CI.


## Test de concurrence — création de relation fournisseur/actif et retrait — 2026-11-25

- Le retrait d'un actif verrouille sa ligne avant de vérifier les relations fournisseur-actif actives.
- La création d'une relation verrouille le fournisseur puis l'actif cible avant de vérifier son cycle de vie et d'insérer la relation.
- Le test PostgreSQL concurrent exécute les deux opérations avec des sessions distinctes. Deux résultats seulement sont acceptés : (1) le lien est créé et le retrait est refusé ; ou (2) le retrait est validé et la création du lien est refusée. L'état final ne doit jamais contenir un actif retiré avec une relation fournisseur active.
- Le contrôle attend une exécution CI PostgreSQL verte sur le HEAD courant.


## Antivirus avant extraction documentaire — 2026-11-25

- Le parcours d'upload PDF/DOCX appelle désormais un adaptateur ClamAV via le protocole clamd INSTREAM **avant** tout parsing, extraction, requête de persistance ou indexation.
- Verdict propre : le parcours peut continuer. Verdict malware : HTTP 422 et aucune extraction/persistance. Scanner non configuré, inaccessible, expiré ou réponse invalide : HTTP 503, refus par défaut.
- La configuration ajoute `CLAMAV_HOST`, `CLAMAV_PORT` et `CLAMAV_TIMEOUT_SECONDS`. Hors développement, `CLAMAV_HOST` est obligatoire. Compose expose ces variables pour un service ClamAV externe ; aucun moteur antivirus factice n'est embarqué.
- Tests ajoutés : protocole INSTREAM (verdict propre/détection/erreur), blocage de l'upload en cas d'indisponibilité, refus d'un fichier détecté avant extraction, adaptation des tests PostgreSQL.
- Limite explicite : l'isolation du parseur PDF/DOCX dans un processus/conteneur à privilèges réduits et l'exploitation du service ClamAV en production restent à déployer et à vérifier. Les tests du protocole simulé ne prouvent pas l'intégration à un daemon réel.


## Contrôle d'accès au contexte IA documentaire — 2026-11-25

- Le endpoint `/ai-advanced/query-context` vérifiait la permission globale `documents:read`, mais sa requête documentaire ne réappliquait pas la politique de classification utilisée par les endpoints de consultation/téléchargement.
- Le contexte envoyé au modèle applique maintenant la fonction canonique `can_read_document` avant toute construction du prompt. Les utilisateurs `viewer` ne reçoivent que les documents classés INTERNAL ; les rôles privilégiés conservent les accès prévus par la politique documentaire.
- La requête récupère un ensemble candidat borné puis filtre les documents autorisés et limite les sources injectées dans le prompt à trois.
- Tests unitaires ajoutés pour vérifier l'exclusion des contrats/rapports d'audit pour les viewers, l'accès auditeur et la limite de sources.
- La portée de la politique reste basée sur les classifications et rôles existants. Les ACL fines par propriétaire/département nécessitent encore un modèle d'appartenance documentaire, une migration et des tests PostgreSQL dédiés.


## ACL documentaire par propriétaire et département — 2026-11-25

- Le modèle `documents` porte désormais `owner_id` (FK restrictive vers `users.id`) et `department` (instantané du département à l'upload), avec index dédiés.
- La migration `0028_document_acl` ajoute ces colonnes de façon idempotente et conserve les lignes historiques sans propriétaire/département.
- À l'upload, le propriétaire et le département sont enregistrés dans la même transaction que le document et son événement d'audit.
- Politique de lecture : admin/executive/auditor conservent l'accès privilégié ; le propriétaire peut lire son document ; un viewer peut lire les documents INTERNAL de son département ; les documents INTERNAL historiques sans métadonnées restent lisibles selon la politique historique ; un viewer ne peut pas lire un document restreint appartenant à un autre utilisateur.
- La liste, l'aperçu, le téléchargement et le contexte IA utilisent la même fonction de décision d'accès. Une FK RESTRICT empêche la suppression d'un utilisateur propriétaire sans réaffectation préalable.
- Tests unitaires et PostgreSQL ajoutés pour les accès propriétaire, département, autre département et document restreint.
- La migration et les tests doivent encore être validés sur le HEAD final par CI ; aucun résultat n'est présumé.


## Résolutions confirmées et état courant — 26 novembre 2026

Les constats historiques ci-dessus décrivent l'état au moment de leur rédaction. Les contrôles suivants ont depuis été implémentés et validés sur la CI :

- Parseur PDF/DOCX isolé sur réseau interne dédié, authentification obligatoire, refus fermé en cas d'indisponibilité, extraction DOCX réelle et tests de séparation réseau.
- ClamAV exécuté en CI avec base de signatures à jour : un fichier sain est accepté et le fichier de test EICAR est détecté.
- ACL documentaire appliquée dans la requête SQL avant la limite de résultats ; vérification ACL et SHA-256 en défense en profondeur avant inclusion dans le contexte IA ; récupération limitée à trois documents.
- Cohérence propriétaire/département du document appliquée sur liste, aperçu, téléchargement et contexte IA.
- Cohérence des demandes d'accès fournisseur imposée par FK composite (migration 0029) ; les demandes incohérentes sont rejetées par PostgreSQL.
- Intégrité du score de risque imposée par contraintes (migration 0030) ; référence non vide et unicité insensible à la casse ; précontrôle bloquant des données historiques incohérentes.
- Conservation des actions correctives garantie par FK RESTRICT (migration 0031), sans cascade ORM. La CI simule l'ancien CASCADE et prouve sa conversion.
- Profil Compose de production distinct, frontend TLS testé, backend/parser/DB/ClamAV non publiés, réseaux internes séparés et configuration Nginx validée.
- Workflow 45885458640, HEAD daf4296aef817e7812d55e23cbc55d90547736eb : 4/4 jobs réussis ; 41 tests PostgreSQL réussis ; migration, schéma, downgrade/upgrade, sauvegarde/restauration CI et tests antivirus réels réussis.

Restent à réaliser hors CI : déploiement de recette avec secrets et certificats réels, revue pare-feu/DNS/proxy, supervision et alertes, calibration des seuils, sauvegarde chiffrée et archivage WAL, restauration mesurée RPO/RTO, tests de charge/épuisement de ressources et revue indépendante. Ces points bloquent toujours la clôture de Phase 0.


### Bornage et robustesse de l'import CSV des actifs — 26 novembre 2026

- Limites d'entrée : 1 Mio et 5 000 lignes de données, lecture bornée à la taille maximale + 1 octet.
- Rejet des en-têtes vides ou dupliqués, des colonnes inconnues et des lignes contenant plus de cellules que l'en-tête.
- Validation groupée des identifiants d'applications : une seule requête SQL pour l'ensemble du fichier, au lieu d'une requête par ligne.
- Tests Backend ajoutés pour les limites de taille/lignes, les en-têtes ambigus, les colonnes supplémentaires et le traitement groupé.
- Workflow 45886912425 sur le HEAD 4e61f518b20cc82f4a3e6a6b85f59afb0cba8076 : 4/4 jobs réussis ; les 41 tests PostgreSQL restent verts.


## Revue complémentaire — 28 novembre 2026 (HEAD 9194419)

### Résultats CI confirmés

- Workflow PR `46140116019` sur `9194419b8017d8b8154a7c29bc6322fbfc8e4d90` : 5/5 jobs réussis.
- Backend : 562 passed, 63 skipped, 1 warning ; PostgreSQL : 62 passed, 1 warning.
- Compose et Production Runtime : parseur isolé et ClamAV opérationnels dans les environnements éphémères ; fichier sain accepté, EICAR détecté.
- PostgreSQL : migrations jusqu'à `0031_risk_action_restrict`, vérification de dérive, tests d'intégration et dump/restore CI réussis.

### Point de sécurité encore ouvert — renouvellement concurrent entre onglets

La file d'attente `isRefreshing/failedQueue` de `frontend/src/services/api.js` empêche plusieurs refresh concurrents dans une même instance JavaScript, mais ne coordonne pas les onglets du navigateur. Comme le refresh token est porté par un cookie HttpOnly partagé, deux onglets peuvent présenter le même token à quelques millisecondes d'intervalle. Le verrouillage PostgreSQL sérialise les requêtes ; la seconde peut alors être traitée comme une réutilisation/rejeu et révoquer la session nouvellement créée par la première.

**Action requise avant fermeture du gate Auth :** coordination inter-onglets (par exemple Web Locks avec stratégie de relecture de session/attente robuste) et tests multi-onglets automatisés ; vérifier aussi le comportement si un onglet est suspendu, si le détenteur du verrou disparaît ou si la réponse réseau est perdue après rotation. Ne pas affaiblir le mécanisme serveur de détection de rejeu.

Cette observation est une revue statique de source, pas une reproduction runtime. Elle doit être transformée en test navigateur reproductible avant toute affirmation de correction.

### Rappels d'exploitation

Le fichier `docker-compose.production.yaml` exige les secrets et clés nécessaires, mais la recette doit encore confirmer les valeurs réelles, les CIDR de proxy, les certificats montés, les règles réseau, les alertes ClamAV/rate-limit et les seuils sur le trafic réel. Les tests CI utilisent des secrets et ressources éphémères.


### Suivi dédié — concurrence de refresh entre onglets

Le point de revue statique est désormais suivi dans l'issue [#7 — Coordination du renouvellement de session entre onglets navigateur](https://github.com/cherifmeh-ui/pgcc-platform/issues/7). Cette issue est un gate Auth Phase 0 : elle reste ouverte jusqu'à l'implémentation, aux tests navigateur multi-onglets et à la preuve que le rejeu réel reste détecté.

### 28 novembre 2026 — mesure corrective initiale Web Locks

Une première correction a été ajoutée dans `frontend/src/services/refreshLock.js` et branchée dans `frontend/src/services/api.js` : toutes les rotations de refresh passent sous un verrou Web Locks exclusif nommé `pgcc-auth-refresh`, partagé par les onglets de même origine. La réponse HTTP est attendue à l'intérieur du verrou, de sorte que le cookie rafraîchi soit traité par le navigateur avant que l'onglet suivant n'entre dans la section critique.

Le verrou est fail-closed si `navigator.locks` n'est pas disponible. Cette stratégie évite de prétendre qu'un fallback localStorage à bail/expiration serait sûr face à un onglet suspendu ou à un détenteur disparu. Une erreur réseau dans la section critique remonte au traitement d'échec existant et provoque la reconnexion ; aucun retry automatique du même cookie n'est ajouté. Si le serveur a commité la rotation mais que la réponse n'a pas été reçue, l'état du cookie doit être vérifié par un test navigateur dédié : la présente correction ne prétend pas résoudre ce cas de manière démontrée.

Trois tests Node couvrent le verrou (sérialisation, API absente, libération après erreur) et `npm test` est ajouté à la CI frontend. **Limite importante :** pas encore de preuve Playwright multi-pages, ni de reproduction navigateur avec le vrai endpoint et cookie HttpOnly. Le risque est réduit par la sérialisation mais le gate reste ouvert jusqu'aux tests d'intégration multi-onglets et à la validation de la politique navigateurs supportés.
### Complément — restauration initiale de session

La revue du store Pinia a révélé un second point d'entrée : `restoreSession()` appelait directement `/auth/refresh`, en dehors de l'intercepteur de renouvellement. Cet appel est maintenant lui aussi enveloppé dans le même verrou Web Locks. Ainsi, les rotations automatiques après 401 et la restauration au chargement de l'application partagent le même verrou inter-onglets. Cette correction est incluse dans le commit `af88df5` ; sa CI doit être vérifiée séparément.


### Complément — test navigateur Chromium (28 novembre 2026)

Un test Playwright multi-pages a été ajouté sur le module de verrou de production. Deux pages Chromium partagent le même contexte/cookie HttpOnly et tentent simultanément une rotation ; l'endpoint HTTP est intercepté et simulé. Le test contrôle que la deuxième rotation reçoit le cookie mis à jour après libération du verrou.

Cette preuve est plus forte que le test unitaire du gestionnaire, mais elle reste **un test navigateur avec endpoint simulé**. Elle ne démontre pas encore l'intégration bout-en-bout avec le backend FastAPI/PostgreSQL. Les tests PostgreSQL du backend couvrent indépendamment la rotation concurrente et le rejeu. La CI du nouveau test doit être observée avant de qualifier ce contrôle de validé. Les scénarios réseau après commit et cycle de vie d'onglet restent ouverts.


### Résultat du test Chromium et CI — 28 novembre 2026

Le workflow PR `46148021953` sur `48acdb2` est vert **5/5**. Le job Frontend rapporte 3 tests Node réussis, 1 test Playwright Chromium multi-onglets réussi, build Vite réussi et npm audit à 0 vulnérabilité. Le backend rapporte 562 tests réussis / 63 ignorés ; PostgreSQL 62 tests réussis. Compose et Production Runtime Smoke sont réussis.

Le test Chromium utilise deux pages du même contexte et un cookie HttpOnly partagé ; l'endpoint est simulé. Il valide la sérialisation navigateur et la transmission du cookie renouvelé, mais ne prouve pas le parcours navigateur contre le vrai backend. Les tests PostgreSQL serveur couvrent indépendamment rotation concurrente et détection de rejeu.

**Risque résiduel à traiter :** si le backend commit la rotation mais que la réponse réseau et son Set-Cookie sont perdus, le client conserve l'ancien cookie. Le verrou inter-onglets ne peut pas, à lui seul, rendre cette opération idempotente. Ne pas désactiver la détection de rejeu pour contourner ce cas ; concevoir et tester explicitement le comportement serveur/client avant clôture du gate. Issue #7 reste ouverte.


### Analyse approfondie — perte de réponse après commit (28/11/2026)

Le serveur ne peut pas distinguer une répétition légitime après perte de Set-Cookie d'un rejeu malveillant sur la seule base de l'ancien refresh JWT. Un simple délai de grâce affaiblirait la détection de rejeu. Le stockage du successeur en clair est exclu ; une récupération idempotente impliquerait une réponse chiffrée temporaire, une clé dédiée gérée, un identifiant d'opération lié à l'ancien token et une coordination multi-onglets. Aucune modification backend n'a été faite avant revue de menace et de gestion des clés. Voir docs/REFRESH_ROTATION_RECOVERY_DESIGN.md.


## Réévaluation des constats — 30 novembre 2026

Cette section actualise les constats historiques ci-dessus après les travaux de stabilisation. Les observations initiales restent conservées comme historique ; elles ne doivent pas être interprétées comme l'état du code actuel sans vérification.

### Contrôles désormais implémentés dans la branche

- **Documents et RAG :** classification restrictive par défaut ; ACL commune appliquée à la liste, à l'aperçu, au téléchargement et au contexte IA ; portée viewer filtrée en SQL avant chargement des binaires ; vérification SHA-256 avant téléchargement et injection dans le prompt ; contenu documentaire sérialisé comme donnée non fiable, avec instruction explicite contre le prompt injection.
- **Dépôt documentaire :** limite de taille, nom normalisé, contrôle de signature, antivirus obligatoire avec refus fermé si indisponible, extraction via service de parsing isolé ; le profil de production sépare le parseur et limite ses réseaux. La revue runtime de ces frontières reste à réaliser en environnement de recette.
- **RAG :** les sources inaccessibles ou dont l'empreinte est invalide sont exclues avant construction du prompt. Les contrôles doivent encore être complétés par une validation opérationnelle des volumes, des délais et de la disponibilité du service.
- **Sessions :** rotation persistée avec verrouillage du compte et de la session, détection de rejeu, révocation des sessions actives en cas de rejeu, journalisation transactionnelle et tests PostgreSQL de concurrence sur l'endpoint réel. Le comportement multi-onglets est couvert par tests navigateur ; il reste à vérifier sur les navigateurs et conditions réseau représentatifs de la CTF.
- **RBAC :** tests d'invariants de la matrice, refus par défaut, vérification des rôles sensibles, couverture structurelle des dépendances d'autorisation et contrôle explicite de l'authentification sur les endpoints `/me`.
- **Audit :** rapports versionnés et approuvés, export PDF soumis à contrôle d'accès et journalisation, liens de preuves GED avec empreinte initiale et historique append-only ; la suppression des documents référencés est bloquée.

### Risques et preuves encore ouverts

1. La CI verte ne constitue pas un test d'intrusion, une revue humaine indépendante ni une recette métier CTF.
2. Les tests AST de couverture des dépendances ne prouvent pas à eux seuls l'absence d'IDOR, la justesse de chaque permission ni l'absence de fuite de champs. Étendre les tests négatifs route × rôle × ressource et la revue des réponses API.
3. Réaliser une revue de configuration effective des réseaux, conteneurs, parseur, ClamAV, secrets et certificats sur une recette représentative.
4. Exécuter un exercice de sauvegarde/restauration chiffrée sur infrastructure cible isolée ; valider la récupération des clés, WAL/PITR si requis, et mesurer les RPO/RTO. La CI sur base jetable ne remplace pas cette preuve.
5. Vérifier la rétention, l'archivage, la supervision et les alertes de l'outbox/journaux d'audit, y compris les scénarios de panne du collecteur.
6. Faire relire le diff complet de la PR, les migrations jusqu'à `0048_audit_evidence_links`, les droits DB et les procédures d'exploitation par un réviseur humain indépendant.

**Conclusion :** plusieurs constats techniques historiques ont été traités dans le code et couverts par des tests. La Phase 0 reste ouverte jusqu'à l'obtention des preuves opérationnelles et de la revue humaine énumérées ci-dessus.


## Validation CI du HEAD courant — 30 novembre 2026

Le commit `4909bb4b3d5a1d47231726859f4f747dd77cea98` a été validé par deux exécutions CI indépendantes (`46401276222` et `46401285510`), chacune avec 5/5 jobs réussis : backend, frontend, PostgreSQL integration, Compose smoke et production runtime smoke. La correction du test structurel de couverture d'authentification des endpoints `/me` est donc validée sur ce SHA.

Cette preuve n'est pas une revue de sécurité indépendante ni un test d'intrusion. Les tests de permission par rôle et ressource, l'IDOR, la fuite de champs, la revue humaine du diff, la validation de la configuration sur recette CTF et la restauration opérationnelle restent des gates ouverts. La Phase 0 ne doit pas être déclarée close sur la seule base de la CI verte.


## Contrôle complémentaire RAG — 30 novembre 2026

Le service d'indexation RAG vérifie maintenant le SHA-256 du binaire source avant de découper le texte ou d'appeler le service d'embeddings. Le contrôle est fail-closed : absence de fichier, absence d'empreinte ou divergence d'empreinte entraîne un refus avant toute génération d'embeddings ou modification des chunks. Des tests unitaires couvrent ces trois cas ; les fixtures d'intégration PostgreSQL ont été mises à jour pour inclure l'empreinte du binaire.

**Point de remédiation :** les documents historiques dont `file_sha256` est nul ne sont pas indexables tant qu'une procédure de réconciliation approuvée n'a pas établi leur provenance et leur intégrité. Calculer aujourd'hui un hash sur un ancien fichier ne prouve pas qu'il n'a pas été altéré auparavant. Il faut identifier ces documents, les comparer à une source de référence fiable, consigner l'approbation, puis établir une nouvelle base d'intégrité.

Le test dynamique route × permission × rôle est également ajouté ; ses deux exécutions CI sur `aaa52813` ont passé 5/5 jobs. Les commits RAG postérieurs restent en attente de leurs propres résultats CI.


## Revue des ACL sur les rapports et preuves d'audit — 30 novembre 2026

- La lecture d'une version de rapport et l'export PDF vérifient maintenant les droits GED de chaque document référencé dans l'instantané. L'instantané JSON immuable ne doit pas devenir un canal secondaire d'accès aux documents.
- La consultation de l'historique d'un lien de preuve vérifie les droits sur le document lié avant de retourner les événements append-only.
- Trois tests négatifs vérifient qu'un rôle sans accès au document reçoit 404 sur la version du rapport, le PDF et l'historique de preuve. La réponse 404 évite de révéler l'existence d'un document restreint.
- Les documents attachés aux contrats et évaluations fournisseurs sont soumis à une vérification d'autorisation et d'intégrité SHA-256 ; les documents absents ou non accessibles sont refusés, et les empreintes manquantes/altérées entraînent un refus.
- L'endpoint de répertoire des propriétaires de risques n'expose plus l'ensemble des utilisateurs actifs aux rôles non administrateurs ; il limite le résultat aux propriétaires effectivement référencés.

**Preuve automatisée :** HEAD code `966b248d47559fd69b24b5cf8f15fdde677346fd`, workflow `46409590956`, 5/5 jobs réussis. Les contrôles intermédiaires `8365f0f2` et `9490050e` ont aussi obtenu 5/5 jobs (`46409494098`, `46409573367`).

**Limites et risques résiduels :** la couverture négative ajoutée ne remplace pas une revue exhaustive IDOR sur chaque ressource métier, ni une vérification de la matrice d'exposition des champs des réponses API. La revue humaine indépendante, les tests d'intrusion, la recette CTF et la validation des ACL sur données représentatives restent requis. La Phase 0 reste ouverte.


## Revue complémentaire des preuves Actions et de l'annuaire — 30 novembre 2026

- **ACL des preuves d'action :** l'endpoint de vérification d'efficacité refuse les documents que l'utilisateur courant n'est pas autorisé à lire. L'historique des vérifications vérifie aussi les droits sur chaque document lié et masque l'ensemble de l'historique par 404 si une preuve référencée est inaccessible ou absente.
- **Intégrité des preuves :** la création d'un lien de preuve exige un fichier source et une empreinte SHA-256 correspondante. Une empreinte manquante ou une divergence du binaire produit un refus 409 ; aucun lien n'est créé et aucun événement d'audit n'est émis.
- **Traçabilité :** les identifiants générés pour les actions et vérifications sont matérialisés avant l'écriture de l'événement dans l'outbox, évitant une référence d'audit vide.
- **Minimisation de l'annuaire :** la liste des responsables d'actions est réservée à la permission RBAC `actions.manage_assignees`, accordée uniquement à l'administrateur.
- Quatre tests de sécurité couvrent les cas négatifs et le cas de preuve valide. La matrice route × permission × rôle vérifie les droits de la nouvelle permission pour les quatre rôles.

**Preuve CI :** HEAD `ace9f0a8afd8e697f50e8dc8c571585b5802e62e`, workflow `46412966728`, 5/5 jobs réussis. Backend : 710 passés, 77 ignorés ; PostgreSQL : 75 passés ; navigateur réel, frontend, Compose et runtime production : réussis.

**Risques résiduels :** la revue n'est pas une analyse exhaustive IDOR de chaque ressource ni une revue complète des champs exposés par toutes les réponses API. La revue humaine indépendante, les tests d'intrusion, la recette CTF, la réconciliation contrôlée des documents historiques sans empreinte et les exercices opérationnels de restauration restent obligatoires. La Phase 0 reste ouverte.


## Revue ciblée des relations imbriquées — 30 novembre 2026

Une revue statique ciblée des routes imbriquées Fournisseurs et Cartographie a été réalisée sur le HEAD `b2bc46dcd793857baba68fe738d2a8ff0c3daf47` :

- Les opérations sur demandes d'accès, revues, contacts et évaluations fournisseurs recherchent les ressources enfants avec leur identifiant **et** le `supplier_id` du chemin. Les revues et décisions contrôlent en plus les rôles métier : le demandeur ne peut approuver sa demande, l'évaluateur ne peut valider sa propre évaluation, et le demandeur/approbateur initial ne peut effectuer la revue périodique.
- La modification des réponses d'évaluation est limitée à l'évaluateur désigné et à l'état brouillon ; la validation exige une évaluation soumise et une identité distincte.
- La suppression d'une relation d'actifs vérifie que l'identifiant de relation appartient bien à l'actif indiqué dans le chemin. La création verrouille les deux actifs et sérialise les créations de dépendances avant le contrôle de cycle.
- Les tests PostgreSQL existants couvrent notamment la portée fournisseur/actif des demandes d'accès, le cycle d'accès fournisseur, la concurrence et les opérations de relation d'actifs.

**Portée de cette revue :** échantillonnage statique ciblé et lecture des tests existants ; ce n'est pas encore une preuve exhaustive d'absence d'IDOR sur toutes les routes ni une revue complète des champs exposés. Aucun défaut exploitable n'a été confirmé dans les parcours examinés. La suite consiste à automatiser des tests négatifs parent/enfant pour les autres ressources imbriquées et à examiner les schémas de réponse et les exports de chaque domaine.

## Validation documentaire du HEAD — 30 novembre 2026

Le HEAD documentaire `b2bc46dcd793857baba68fe738d2a8ff0c3daf47` a passé le workflow `46413571133` avec **5/5 jobs réussis** : backend, PostgreSQL integration, frontend (dont Playwright réel), Compose smoke et production runtime smoke. Cette preuve valide le SHA documentaire exact ; elle ne remplace pas les gates de revue indépendante, de test d'intrusion et de recette CTF.


## Protection des preuves d'évaluations fournisseurs dans la GED — 30 novembre 2026

La revue a identifié que `SupplierAssessment.answers` conserve certains `evidence_document_id` dans un tableau JSONB, sans contrainte de clé étrangère. La suppression GED pouvait donc laisser une référence de preuve orpheline.

Correctif appliqué :
- `DELETE /documents/{doc_id}` recherche les références d'évaluation fournisseur et répond HTTP 409 si le document est encore utilisé comme preuve.
- Le rattachement des documents aux évaluations verrouille les lignes GED avec `FOR UPDATE`, afin de sérialiser le rattachement et la suppression concurrente (la suppression verrouille elle aussi la ligne documentaire).
- Un test vérifie le refus de suppression sans mutation/commit ; un autre vérifie la prise du verrou lors du rattachement.

**Validation :** HEAD `c5bb5e00e2495ed83e1bf19d25faf946bdd3fc58`, workflows `46415150399` et `46415161765` : 5/5 jobs réussis chacun. La couverture de ces exécutions comprend backend, PostgreSQL, frontend/Playwright, Compose et runtime de production.

**Limite connue :** la recherche JSONB protège la forme actuelle des réponses contenant `evidence_document_id` sous forme de chaîne. Une normalisation relationnelle avec table d'association et FK serait préférable à moyen terme pour garantir l'intégrité référentielle au niveau PostgreSQL, après étude de migration et compatibilité des données historiques. La Phase 0 reste ouverte.


## GED evidence retention — supplier contract version snapshots (2026-11-30)

- Source review found that `SupplierContractVersion.snapshot.document_id` stores the historical contract document reference as a JSONB string. The live `SupplierContract.document_id` foreign key only protects the currently attached document; replacing or clearing that field could otherwise leave an old version snapshot pointing to a deleted GED record.
- GED deletion now rejects documents referenced by supplier contract version snapshots (HTTP 409), in addition to current supplier assessment JSONB evidence, ISO evidence, and audit evidence links.
- Contract updates now lock both the replacement document and the superseded historical document in a stable document-ID order before locking the contract row. The contract row is then re-read under lock; if its document reference changed concurrently, the update fails with HTTP 409 and requires a reload.
- This lock order is intentional: GED deletion locks the document before PostgreSQL checks restrictive foreign keys on the live supplier contract. Locking the contract first and then the document would create a possible deadlock with concurrent deletion.
- Regression coverage added: unit tests for deletion refusal, ordered document locking and concurrent contract updates; a PostgreSQL integration test invokes the real contract PATCH endpoint to replace a document, then proves the superseded document remains protected by the immutable version snapshot.
- CI for the new commits is pending. This control must not be considered validated until backend and PostgreSQL integration jobs pass on the exact resulting HEAD.
- Structural follow-up: consider a normalized relational document-reference table for historical contract/assessment evidence. Do not remove the JSONB compatibility until historical snapshots have been migrated and reconciled.

- La revue du modèle générique `EntityLink` a également identifié des relations typées `DOCUMENT` sans clé étrangère vers GED. La suppression refuse désormais les liens où le document est source ou cible (HTTP 409), avec tests unitaires et PostgreSQL couvrant les deux orientations.


### GED reference inventory — reviewed source paths (2026-11-30)

| Référence | Stockage | Protection de suppression |
|---|---|---|
| Contrat fournisseur courant | FK `SupplierContract.document_id` | PostgreSQL `ON DELETE RESTRICT` |
| Version de contrat fournisseur | JSONB `SupplierContractVersion.snapshot.document_id` | Vérification GED dédiée, HTTP 409 |
| Réponse d'évaluation fournisseur | JSONB `SupplierAssessment.answers[].evidence_document_id` | Vérification GED dédiée, HTTP 409 |
| Preuve ISO | FK `IsoControlEvidence.document_id` | PostgreSQL `ON DELETE RESTRICT` et contrôle API |
| Preuve d'audit | FK `AuditEvidenceLink.document_id` | PostgreSQL `ON DELETE RESTRICT` et contrôle API |
| Vérification d'action | FK `ActionVerification.evidence_document_id` | PostgreSQL `ON DELETE RESTRICT` |
| Relation générique | `EntityLink.source_id/target_id` avec type `DOCUMENT`, sans FK | Vérification GED dédiée sur les deux orientations, HTTP 409 |
| Chunks RAG | FK `DocumentChunk.document_id` | Suppression en cascade contrôlée après vérification des références probantes |

Les instantanés de rapports d'audit conservent également les références documentaires des preuves ; leur association source reste matérialisée par `AuditEvidenceLink`, dont la FK restrictive protège le document. La révocation d'une preuve ajoute un événement d'historique et ne supprime pas l'association source.

Cette matrice résulte de la revue des modèles, des endpoints GED/fournisseurs/audits/actions et des services associés. Elle n'est pas une preuve d'absence de références introduites par des intégrations externes ou des écritures SQL hors application.


### Contrôles complémentaires — preuves fournisseurs et couverture RBAC (30/11/2026)

- Le test PostgreSQL de conservation des preuves fournisseur exécute désormais le véritable endpoint de mise à jour des réponses. Il a révélé que les UUID de preuves sont sérialisés en chaînes dans le JSON des réponses ; le helper de liaison normalise maintenant les UUID/chaînes avant la recherche et le verrouillage GED.
- Le test de remplacement contractuel valide le PATCH réel, la création d'une nouvelle version immuable et la conservation de l'ancien document. Le nettoyage du fixture utilise `SET LOCAL session_replication_role = replica` uniquement dans la transaction de teardown du rôle PostgreSQL de test ; aucun mécanisme applicatif ou de production ne désactive les triggers.
- Le workflow PostgreSQL exécute explicitement les tests `test_supplier_assessment_document_retention_postgres.py`, `test_supplier_contract_version_document_retention_postgres.py` et `test_document_entity_link_retention_postgres.py`. Sur le HEAD code `c2f0dabc9d1d32dfd41b6ca28b0ca8c72b350bba`, le job PostgreSQL a réussi avec **78 tests passés**.
- Le test de matrice RBAC vérifie maintenant qu'aucune nouvelle route non-authentification ne peut être ajoutée sans dépendance `require_permission`, en plus de vérifier toutes les permissions contre chaque rôle.
- CI du HEAD code `c2f0dabc9d1d32dfd41b6ca28b0ca8c72b350bba`, workflow `46423804939` : 5/5 jobs réussis (backend, PostgreSQL, frontend, Compose, runtime production).


### Tests IDOR inter-fournisseurs — ressources enfants (30/11/2026)

- Nouveau test PostgreSQL `test_supplier_nested_resource_scope_postgres.py` : un utilisateur ne peut pas manipuler via le chemin d'un fournisseur A les ressources appartenant à un fournisseur B.
- Scénarios couverts : mise à jour d'un contact, mise à jour d'un contrat, consultation des versions contractuelles et modification des réponses d'évaluation. Chaque opération doit renvoyer 404 et les données du fournisseur propriétaire sont vérifiées inchangées.
- Le fichier est inclus explicitement dans la commande d'intégration PostgreSQL du workflow.
- HEAD code `dfb6a15c798c65ddf49375065b591e8e61b76bc5` : workflow `46425024282`, 5/5 jobs réussis ; intégration PostgreSQL : **79 tests passés**.


### Tests IDOR inter-domain — actifs et missions d'audit (30/11/2026)

- `test_asset_relationships_postgres.py` couvre les suppressions via un mauvais parent : relation de dépendance B–C et association risque-actif de B ne peuvent pas être supprimées sous l'URL de l'actif A ; les deux liens restent présents.
- `test_audit_domain_postgres.py` vérifie qu'une preuve documentaire ne peut pas être rattachée à un constat appartenant à une autre mission d'audit.
- HEAD code `7259be43a74750c34dd1e953170dec5a38b3599d` : workflow `46426894157`, 5/5 jobs réussis ; intégration PostgreSQL : **81 tests passés**.


### Contrôles de projection des réponses API

Des tests de non-régression dédiés vérifient maintenant que les contrats de réponse :
- n'exposent pas les octets binaires des documents GED ;
- n'exposent pas les empreintes de mots de passe, secrets MFA, jetons de renouvellement ou codes de secours dans la réponse d'administration des utilisateurs ;
- ne renvoient pas le refresh token dans le corps JSON (il reste porté par le cookie HTTP-only) ;
- limitent le profil courant à une liste explicite de champs métier non secrets.

Ces tests protègent les contrats ciblés contre une régression de schéma ; ils ne remplacent pas une revue exhaustive de toutes les réponses API et de tous les champs imbriqués.


### Contrats de réponse — prévention des fuites de champs sensibles (30/11/2026)

- `test_response_schema_security.py` protège le schéma GED contre l'exposition du binaire `file_data`, le schéma d'administration contre les secrets d'authentification (hash, secret MFA, jetons de session et codes de récupération), et le schéma TokenPair contre l'exposition du refresh token dans le JSON.
- Le profil `/me/profile` est vérifié comme projection explicite de champs de profil autorisés, sans secrets d'authentification.
- HEAD code `85fc24fb50496d5ee9645f313f8092f4e64fc9b5` : workflow `46428307271`, 5/5 jobs réussis ; backend : **719 tests passés, 83 ignorés** ; PostgreSQL : **81 tests passés**.


### Inventaire statique des routes et couverture RBAC

Une revue statique des 140 routes déclarées dans les endpoints API a été effectuée. Les routes non liées à l'authentification exposent une dépendance `require_permission(module, action)` ; le test AST `test_rbac_route_role_matrix.py` vérifie qu'aucune route de ces fichiers ne manque de permission déclarée et exerce chaque permission découverte contre tous les rôles connus (autorisation attendue ou HTTP 403).

Les fichiers `auth.py` et `me.py` sont exclus de cette règle générique : ils utilisent des mécanismes spécifiques de parcours d'authentification ou l'identité courante. Les endpoints publics d'authentification doivent conserver leurs propres protections (jetons à durée limitée, validation du cookie/origine, révocation et limitation de débit). Le test de matrice RBAC ne constitue pas une preuve d'absence d'IDOR ou de défaut d'autorisation au niveau d'un objet/tenant ; ces contrôles restent évalués séparément.


### Risk lifecycle — enforced state transitions (30/11/2026)

La revue du cycle de vie a identifié deux voies de contournement de l'historique : création directe d'un risque dans un statut autre que l'état initial et modification du statut par l'endpoint CRUD historique.

**Contrôles appliqués sur la branche de stabilisation :**
- Le schéma de création n'accepte que le statut initial `Ouvert`.
- L'endpoint de mise à jour CRUD rejette toute présence du champ `status` avec HTTP 409 ; le changement d'état doit passer par l'endpoint de transition motivée.
- Le statut n'est plus modifiable depuis le formulaire CRUD Vue ; l'interface renvoie vers l'historique des évaluations/transitions.
- L'acceptation formelle n'est pas assimilée à une simple transition technique : elle reste soumise à une décision de gouvernance distincte.
- Tests de non-régression vérifient le refus HTTP 409, l'absence de mutation et d'événement d'audit sur la voie interdite, ainsi que le refus de créer un risque dans un état intermédiaire ou terminal.

**Validation :** HEAD code `f9c2f7c0e10fc612c61410c9359255a9dfb5fce9`, workflows `46435516702` (push) et `46435530440` (pull request) : chacun 5/5 jobs réussis. Les jobs backend, frontend/Playwright, PostgreSQL, Compose et runtime production sont verts.

**Limites / suite :** cette correction ferme les deux contournements identifiés, mais ne valide pas encore l'intégralité du workflow de décision/acceptation des risques, ses délégations, ses seuils ou ses approbations CTF. La revue RBAC/IDOR par ressource et la revue des projections API restent à poursuivre. La Phase 0 n'est pas clôturée.


### Validation complémentaire — concurrence des transitions de risque (30 novembre 2026)

Le test PostgreSQL `test_concurrent_status_transitions_are_serialized_by_postgres_row_lock` exécute deux transitions identiques simultanées sur le même risque via l'endpoint applicatif réel. Il vérifie qu'une seule requête réussit, que l'autre reçoit HTTP 409, que le statut final est cohérent et qu'un seul événement append-only est enregistré.

Validation du commit `3f28d6d405462115670cca22c22a7ccd28a0edf7` : workflows push `46436979291` et pull request `46436991024`, chacun 5/5 jobs réussis (backend, frontend/Playwright, PostgreSQL, Compose et runtime production). Cette preuve porte sur ce SHA ; les gates opérationnelles CTF et la revue humaine indépendante restent ouvertes.


### Authentification et conformité ISO — revue complémentaire (30/11/2026)

**Rotation / logout des refresh tokens**
- L'endpoint logout respecte le même ordre de verrouillage que la rotation : utilisateur, puis session ; il relit la session après acquisition du verrou utilisateur.
- Un ancien cookie dont la session a été remplacée par une rotation déclenche la révocation des sessions encore actives de l'utilisateur afin d'éviter de laisser la session renouvelée authentifiée dans le navigateur.
- Un logout répété sur une session révoquée sans lien de remplacement reste idempotent.
- Un test PostgreSQL couvre le cas rotation puis logout avec l'ancien cookie ; un test unitaire protège l'idempotence.
- Validation du commit précédent `d5a52b3` : push `46441207957` et pull request `46441218143`, tous deux 5/5 jobs réussis. Le job backend du push rapporte 726 tests passés et 87 ignorés ; PostgreSQL rapporte 85 tests passés.

**Preuves et évaluations ISO 27002**
- Consultation des preuves : filtrage par ACL documentaire, validité SHA-256 du fichier et concordance entre l'empreinte enregistrée sur la preuve et celle du document.
- Création, vérification et suppression des associations de preuves : vérification ACL/intégrité et événement d'audit inséré dans la même transaction métier via l'outbox.
- Matrice ISO : les indicateurs de preuves ne comptabilisent que les documents lisibles et intègres dont l'empreinte correspond à celle de la preuve.
- Évaluations ISO : la création est maintenant journalisée transactionnellement dans l'outbox ; si l'audit échoue, la création est annulée.
- Tests ajoutés pour les documents restreints, les empreintes invalides, les métriques de matrice et le rollback si l'outbox échoue. Les nouveaux tests d'évaluation sont soumis à CI sur les commits `86f916b` et `ede5043`.

**Limites restantes :** ces contrôles ne constituent pas encore une revue exhaustive de tous les champs renvoyés par les schémas Pydantic ni de toutes les ressources d'audit. Les autorisations inter-ressources, les projections de réponse et l'examen indépendant du diff restent ouverts. La Phase 0 n'est pas clôturée.


### Protection des instantanés et événements de revue des rapports d'audit (30/11/2026)

La revue a identifié une incohérence d'autorisation : le détail d'une version de rapport appliquait l'ACL des documents sources, mais la liste des versions et les endpoints d'événements de revue ne l'appliquaient pas tous.

- Les listes de versions filtrent maintenant chaque instantané selon les ACL de tous ses documents sources ; les versions contenant une référence documentaire inaccessible ne sont pas retournées.
- La consultation des événements et toute transition de revue d'une version réappliquent le contrôle ACL avant de lire ou modifier l'historique.
- Le contrôle partagé regroupe les lectures de métadonnées documentaires et ne charge que les colonnes nécessaires à l'ACL (identifiant, classification, propriétaire, département), pas les binaires.
- Les tests PostgreSQL couvrent le détail, la liste des versions, la liste des événements et la tentative de transition sur une version contenant un document confidentiel.

**Validation :** commit code `b2c64253c81a17814e0aa5578eb3ff0fa2c48d0b` : push `46443861594` 5/5 jobs réussis ; backend 728 tests passés (88 ignorés), PostgreSQL 86 tests passés. La PR sur le même commit est encore en attente de son job frontend au moment du relevé. Le commit courant de documentation `fb9f4ab1f9608a1feb344d0b74772e22ea8826b8` a déjà obtenu 5/5 jobs réussis sur la PR `46444398764` ; son workflow push attend encore la fin du frontend.

**Limites :** la revue des projections API et du diff complet (295 fichiers) n'est pas achevée. La Phase 0 reste ouverte.

## Mise à jour — 30/11/2026 — validation PostgreSQL du refresh/logout

Le constat historique « PostgreSQL integration tests are required » pour le scénario refresh/logout est partiellement levé : le commit `94c00d6c0b2a08d6424e8c7f8fe2cb6556976342` ajoute `test_concurrent_refresh_and_logout_leave_no_active_replacement_session`. Ce test utilise deux sessions PostgreSQL indépendantes et appelle les endpoints réels en concurrence. Il vérifie que le logout ne laisse aucune session de refresh active, que les événements d'audit attendus sont présents et que l'opération termine dans le délai défini.

Preuve : workflow `46447246590`, 5/5 jobs réussis sur le commit testé. Le job PostgreSQL a exécuté avec succès les migrations, le contrôle de dérive SQLAlchemy, le parcours d'upgrade/downgrade historique, le dump/restore et la suite d'intégration comprenant `test_refresh_rotation_postgres.py`.

Ce résultat ne clôt pas tous les risques d'authentification : la coordination des refresh concurrents entre onglets/appareils, les révocations administratives, le nettoyage des sessions expirées et la supervision de l'outbox doivent être évalués séparément. La preuve CI n'est pas une validation en environnement CTF.

## Validation complémentaire — 30/11/2026 — HEAD e199fb4

Le HEAD code e199fb4f615a1f6773ea5f12f50b680f20c7834d a obtenu 5/5 jobs réussis dans le workflow 46449880252. Le backend a exécuté 735 tests (89 ignorés) ; le job PostgreSQL, les tests navigateur multi-moteurs, le build frontend, Compose et le runtime de production ont réussi.

### Nouvelles preuves
- Refresh/logout : test de concurrence sur PostgreSQL réel, deux sessions indépendantes, absence de session active après logout, événements d'audit attendus et délai anti-interblocage.
- RBAC : les routes métier doivent déclarer une permission explicite ; les routes /me conservent un contrôle distinct d'authentification. La matrice des permissions de routes continue de vérifier chaque permission déclarée contre les rôles connus.
- Audit et reporting : tests HTTP confirmant la lecture des programmes d'audit par l'auditeur, le refus de création pour ce rôle, le refus de lecture pour viewer, ainsi que les droits spécifiques de génération des rapports DG.
- IA : les exceptions de fournisseur ne sont plus exposées aux clients API ; les détails techniques restent dans les logs serveur. Tests HTTP sur les endpoints de génération et de reporting.
- E2E Cartographie : le test de pagination attend explicitement la réception des métadonnées de page et l'activation du bouton avant de poursuivre ; les tests Playwright des trois moteurs ont réussi.

### Réserves maintenues
Cette validation CI n'est pas un pentest, une revue indépendante du diff ni une recette CTF. Les tests objet/IDOR doivent être poursuivis pour les ressources et opérations restantes. Les paramètres réels de production, les secrets et leur rotation, la topologie réseau, les sauvegardes restaurées, le RPO/RTO et la supervision restent à valider dans l'environnement CTF. La Phase 0 n'est donc pas déclarée close.

## Revue des permissions de l'analyse d'impact Cartographie — 30/11/2026

- Le contrôle de visibilité des données fournisseurs dans l'analyse d'impact des actifs est désormais testé selon les rôles : viewer et executive ne déclenchent pas les requêtes fournisseurs ; auditor, autorisé par suppliers.read_assets, peut charger les relations fournisseurs et les autorisations actives.
- Le test vérifie aussi la présence du résumé fournisseur uniquement lorsque le rôle dispose de la permission.
- HEAD code 2887341dd47da88fff2e8fe8b875b01e76fcb174 : workflow 46451044211, 5/5 jobs réussis ; backend 737 passés / 89 ignorés ; PostgreSQL 87 passés.
- La roadmap et la revue de sécurité ont été actualisées. La revue indépendante, le pentest et la recette opérationnelle CTF restent ouverts.

## Synchronisation E2E Cartographie — 30/11/2026

- Le scénario Playwright de gestion des relations d'actifs déclenchait auparavant la fermeture de la modale avant la fin des requêtes GET de rechargement, ce qui provoquait une intermittence Firefox.
- Le test attend maintenant les réponses des mutations et les rechargements fournisseurs, risques, liste des risques et relations avant de poursuivre.
- HEAD code dab14279bff84f4d00d5f0bcc91dfd6f792b156f : workflow 46452122320, 5/5 jobs réussis ; backend 737 passés / 89 ignorés, PostgreSQL 87 passés, frontend/Playwright, Compose et runtime production réussis.
- Le test confirme la stabilité du parcours automatisé ; il ne constitue pas une validation fonctionnelle de la Cartographie sur des données réelles CTF.



## Revue complémentaire — GED, rapports d'audit, mises à jour métier et logout (01/12/2026)

### Constats corrigés

1. **Aperçu documentaire sans contrôle d'intégrité du binaire source**
   - Le téléchargement et l'indexation contrôlaient SHA-256, contrairement à l'aperçu du texte extrait.
   - Correction : si le binaire ou une empreinte est présent, l'aperçu est bloqué en HTTP 409 lorsque l'intégrité n'est pas valide. Les enregistrements historiques purement textuels (binaire et empreinte absents) conservent leur accès ACL ; ils ne sont pas présentés comme cryptographiquement vérifiés.
   - Tests : source altérée refusée, source intacte acceptée, document historique sans binaire toujours consultable.

2. **Décision de revue possible sur un instantané de rapport altéré**
   - L'endpoint de transition des événements de revue vérifiait l'ACL des documents, mais pas le hash canonique de l'instantané avant d'enregistrer une décision.
   - Correction : recalcul SHA-256 avant toute transition ; HTTP 409 et aucune mutation/outbox si l'instantané ne correspond pas.
   - Tests : approbation d'un instantané altéré refusée ; fixtures de revue existantes munies d'un hash valide.

3. **Course refresh/logout liée à l'identité ORM**
   - Le logout chargeait une session candidate avant d'acquérir le verrou utilisateur, puis relisait la même ligne sous verrou. L'identité SQLAlchemy déjà présente dans la session pouvait conserver les attributs antérieurs à la rotation concurrente.
   - Correction : la requête de relecture sous verrou utilise `populate_existing=True`, ce qui force le remplacement de l'état en mémoire par les valeurs PostgreSQL.
   - Test PostgreSQL dédié : charge la candidate dans une session, simule une rotation validée par une autre session, puis vérifie que la relecture verrouillée voit `revoked_at` et `replaced_by_jti_hash` actualisés. Le test concurrent refresh/logout de bout en bout reste également dans la suite.

4. **Valeurs nulles explicites sur des champs métier requis**
   - Les schémas de mise à jour des actions et des risques pouvaient accepter `null` pour certains champs requis ou des titres composés d'espaces.
   - Correction : validation Pydantic avant l'accès à la base ; les champs facultatifs (description, propriétaire, etc.) restent effaçables lorsqu'ils le sont réellement.
   - Tests : null/blank refusés pour les champs requis ; effacement explicite des champs facultatifs accepté.

### Preuve CI

- HEAD code `f4abedbc83a057b30ddfd362ceda114cd6c8661e`.
- Workflow Push `46615526888` : **5/5 jobs réussis**.
- Backend : **755 passés / 90 ignorés**.
- PostgreSQL : **88 passés**.
- Frontend : **36 tests navigateur réussis** sur Chromium, Firefox et WebKit ; build réussi.
- Compose smoke et runtime de production réussis.

### Limites maintenues

La réussite CI ne remplace pas la revue indépendante, le pentest, la recette métier, ni les validations sur l'environnement réel CTF. Les documents historiques sans binaire/empreinte nécessitent une réconciliation avec une source fiable avant d'être utilisés comme preuves cryptographiquement vérifiées. La Phase 0 reste ouverte.


## Revalidation CI et revue ciblée GED/RAG, outbox et Cartographie — 01/12/2026

### Preuve CI sur le HEAD exact
- HEAD code : `5df3e51317bd82bb1044eab79784bd84d2453089`.
- Workflows Push `46626171922` et Pull Request `46626181742` : **5/5 jobs réussis chacun**.
- Backend : **795 tests passés / 90 ignorés**.
- PostgreSQL : **88 tests passés** ; migrations jusqu'à `0048_audit_evidence_links`, contrôle de dérive, upgrade/downgrade, sauvegarde/restauration CI réussis.
- Restauration PostgreSQL CI : **3 secondes** ; version restaurée `0048_audit_evidence_links` et fixture de contrôle présentes.
- Frontend : **36 tests Playwright réussis** sur Chromium, Firefox et WebKit.
- Compose/runtime production smoke réussis ; `npm audit` indique **0 vulnérabilité** dans le contrôle Compose.

### Revue complémentaire effectuée
- Outbox d'audit : l'événement est ajouté à la transaction appelante ; la livraison vers `security_logs` est séparée, verrouillée avec `SKIP LOCKED`, idempotente et réessayable.
- GED/RAG : les contrôles d'accès documentaires sont appliqués avant le contexte IA ; les fichiers sont contrôlés par SHA-256 avant téléchargement, aperçu et indexation ; le remplacement des chunks et l'événement d'indexation partagent la transaction.
- Cartographie : les mutations de liens actif–actif et actif–risque incluent leur événement d'audit dans la transaction ; les contrôles de cycle de dépendance et les verrous des actifs ont été revus. Les parcours IDOR enfants inter-domaines sont déjà couverts par les tests PostgreSQL du lot.
- Administration des comptes : la revue confirme la revalidation de l'administrateur sous verrou, la protection du dernier administrateur actif avec MFA, l'invalidation des sessions et l'audit transactionnel.

Aucun nouveau défaut confirmé nécessitant une modification du code n'a été relevé dans ce périmètre de revue ciblée. Cette revue ciblée n'est pas une revue humaine exhaustive des 299 fichiers de la PR.

### Limites maintenues
Les tests de restauration CI démontrent la procédure automatisée sur une base de test, pas la capacité de restauration de l'infrastructure CTF. Restent obligatoires : restauration réelle avec sauvegardes et clés CTF, validation WAL/PITR et RPO/RTO, configuration réseau/secrets/CORS/SameSite, supervision, pentest indépendant, revue humaine complète et recette RSSI/DI. **La Phase 0 reste ouverte.**


### Revue complémentaire IDOR — conformité, risques et actions (1er décembre 2026)

- Conformité ISO : les lectures de preuves filtrent les documents selon l'ACL GED et vérifient l'intégrité SHA-256 ; la création vérifie que l'évaluation référencée appartient au contrôle ISO demandé ; la vérification et la suppression rechargent et verrouillent les ressources concernées.
- IA avancée : le périmètre documentaire est appliqué en SQL avant la limite de résultats et avant l'injection des extraits dans le prompt ; les documents altérés ou non lisibles sont exclus.
- Cycle de vie des risques : une proposition d'acceptation doit référencer une évaluation résiduelle du même risque ; une proposition de traitement ne peut lier que des actions appartenant à ce risque ; les références de remplacement sont également vérifiées dans le périmètre du risque.
- Actions : la création et la mise à jour vérifient la cohérence des références de contrôle et d'évaluation ISO ; les preuves d'efficacité sont soumises à l'ACL GED et au contrôle d'intégrité ; l'historique est refusé si une preuve liée n'est plus accessible ou intègre.
- Rapports DG : la génération est réservée aux rôles disposant de reports.generate (admin et executive) ; le test HTTP confirme le refus d'un auditeur sans exécution de requête SQL.
- RBAC : le test AST inventorie les routes métier et échoue si une route non-authentification ne déclare pas explicitement de permission ; la matrice exerce les permissions déclarées contre tous les rôles connus.

Aucun défaut IDOR confirmé n'a été relevé dans ces parcours. Cette revue statique et les tests existants ne remplacent pas un pentest ni une revue indépendante exhaustive. Les cas concurrents et les accès par identifiants doivent continuer à être étendus au fil des modules.


## Revalidation migrations PostgreSQL — HEAD e0b2fab (01/12/2026)

La CI Push `46669953324` et la CI Pull Request `46669971281` sont toutes deux **5/5 jobs réussis** sur le HEAD `e0b2fab35dbf42140984dbdc9e5245ab83baf95e`.

- PostgreSQL 16 : **88 tests passés**.
- La base propre est migrée jusqu'à `0048_audit_evidence_links`, puis `alembic check` ne détecte aucune opération de migration supplémentaire.
- Une base historique de test est construite jusqu'à `0024_audit_outbox`, avec une règle de suppression héritée et des données témoins. Elle est migrée jusqu'à head ; les empreintes documentaires, l'historique de contrat fournisseur et la règle FK attendue sont vérifiés.
- `alembic check` ne détecte aucune dérive sur cette base historique après upgrade, puis à nouveau après downgrade jusqu'à `0025_user_auth_version` et ré-upgrade jusqu'à head.
- Le scénario de sauvegarde/restauration CI est réussi et retrouve la version Alembic `0048_audit_evidence_links` ainsi que sa fixture de contrôle.

**Portée et limites :** il s'agit d'une preuve reproductible dans le pipeline CI et d'une simulation de base historique issue de la chaîne Alembic du dépôt. Cela ne prouve pas que la base actuellement exploitée par la CTF correspond à cette baseline. Avant toute intervention CTF, il faut identifier la version réelle, vérifier le schéma et les extensions, établir une sauvegarde restaurable, répéter l'upgrade sur un clone représentatif, vérifier les données et faire approuver le plan de retour arrière. Les validations de restauration réelle, RPO/RTO et continuité restent ouvertes.
