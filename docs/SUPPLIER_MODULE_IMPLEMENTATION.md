# Implémentation — Référentiel Fournisseurs

## Tranche 1 — Référentiel et contacts

- Modèles SQLAlchemy `Supplier` et `SupplierContact`.
- Migration Alembic `0012_supplier_register`.
- API CRUD de base, archivage logique, recherche et pagination par limit/offset.
- Gestion des contacts professionnels, désactivation plutôt que suppression.
- Permissions dédiées `suppliers:read/create/update/archive/manage_contacts/export`.
- Journalisation des créations, modifications et archivages.
- Codes fournisseurs normalisés et indexés avec unicité insensible à la casse.
- Aucun endpoint de suppression physique et aucun stockage de secrets.

### Routes

- `GET/POST /api/v1/suppliers/`
- `GET/PATCH /api/v1/suppliers/{supplier_id}`
- `POST /api/v1/suppliers/{supplier_id}/archive`
- `GET/POST /api/v1/suppliers/{supplier_id}/contacts`
- `PATCH /api/v1/suppliers/{supplier_id}/contacts/{contact_id}`

### Suite

Contrats et pièces justificatives, évaluations versionnées, accès tiers et relations explicites avec actifs/risques seront ajoutés dans des tranches indépendantes avec migrations et tests dédiés.


## Tranche 2 — Contrats et clauses SSI

- Modèle SupplierContract relié au fournisseur par FK RESTRICT.
- Référence contractuelle unique par fournisseur, insensible à la casse.
- Dates contrôlées côté API et base; préavis borné; renouvellement explicite.
- Clauses SSI suivies individuellement : confidentialité, notification d'incident, droit d'audit, continuité, réversibilité, localisation, sous-traitance, restitution/destruction.
- Référence facultative au document existant (documents.id) : aucun stockage binaire ni duplication documentaire.
- API : lecture paginée, création et modification; aucune suppression physique.
- Permissions dédiées : lecture Admin/Auditor, gestion Admin.
- Migration Alembic 0013_supplier_contracts; downgrade limité à la nouvelle table.
- Pas d'automatisation de statut ni d'alertes avant mise en place d'un service de notifications et de règles de date validées.


## Tranche 2 — Contrats et clauses SSI

- Modèle SupplierContract relié au fournisseur par FK RESTRICT.
- Référence contractuelle unique par fournisseur, insensible à la casse.
- Dates contrôlées côté API et base; préavis borné; renouvellement explicite.
- Clauses SSI suivies individuellement : confidentialité, notification d'incident, droit d'audit, continuité, réversibilité, localisation, sous-traitance, restitution/destruction.
- Référence facultative au document existant (documents.id) : aucun stockage binaire ni duplication documentaire.
- API : lecture paginée, création et modification; aucune suppression physique.
- Permissions dédiées : lecture Admin/Auditor, gestion Admin.
- Migration Alembic 0013_supplier_contracts; downgrade limité à la nouvelle table.
- Pas d'automatisation de statut ni d'alertes avant mise en place d'un service de notifications et de règles de date validées.

## Tranche 3 — Évaluations de sécurité fournisseurs

- Évaluations historisées par fournisseur et type (initiale, périodique, renouvellement, incident, changement majeur).
- Chaque évaluation conserve un instantané JSONB du questionnaire et sa version : les changements futurs ne modifient pas l'historique.
- Réponses structurées avec score, commentaire et référence facultative à une preuve du module Documents.
- Calcul pondéré déterministe côté serveur, score sur 100 et niveau de risque explicite; les données manquantes ne sont jamais assimilées à la conformité.
- Cycle : Brouillon → À valider → Validée. Les réponses deviennent non modifiables après soumission.
- Séparation des tâches : l'évaluateur ne peut pas valider sa propre évaluation.
- Une approbation simple est interdite pour un risque Élevé ou Critique; une approbation conditionnelle ou un refus est alors requis.
- Permissions dédiées : Admin pour évaluer et valider; Admin/Auditor en lecture.
- Migration Alembic 0014_supplier_assessments; aucune modification des tables historiques.
- La validation reste une décision humaine; le score ne modifie pas automatiquement le statut du fournisseur.
### Contrôle de confiance du questionnaire

- Le client ne transmet plus la définition ni les pondérations du questionnaire.
- Les versions publiées sont définies côté serveur; la création charge une copie profonde de la version autorisée et la conserve en instantané dans l'évaluation.
- Une version inconnue est rejetée. Cela empêche un utilisateur de modifier les pondérations ou les questions afin de manipuler le score.
- Toute évolution du référentiel doit publier une nouvelle version; les évaluations historiques conservent leur propre instantané.

## Tranche 4 — Relations Fournisseurs ↔ Cartographie

- Table d'association dédiée `supplier_asset_links`, sans détourner le graphe technique `asset_relationships`.
- Typologie métier : héberge, maintient, administre, accède, fournit, autre.
- Qualification des accès : aucun, standard, privilégié; indicateur séparé d'accès aux données.
- Périmètre de prestation, date de prochaine revue et statut conservés sur le lien.
- Consultation réservée aux rôles Admin/Auditor; création et terminaison réservées à Admin.
- Les relations sont terminées logiquement, jamais supprimées physiquement; l'historique est conservé.
- Les actifs retirés/décommissionnés et fournisseurs archivés ne peuvent pas recevoir de nouveau lien.
- Les deux clés étrangères utilisent RESTRICT afin d'éviter les suppressions en cascade sur les référentiels.
- Migration additive `0015_supplier_asset_links`; aucun changement des tables Cartographie ou des modules historiques.


### Tranche 5 — Consultation croisée depuis les deux référentiels

- Depuis une fiche fournisseur, l'utilisateur autorisé consulte les actifs liés, leurs rôles, niveaux d'accès, accès aux données et échéances de revue.
- Depuis la fiche d'un actif, l'utilisateur autorisé consulte les fournisseurs associés avec leur code, raison sociale, type de relation et qualification d'accès.
- La consultation inverse est exposée par `GET /suppliers/assets/{asset_id}/suppliers`; la consultation fournisseur par `GET /suppliers/{supplier_id}/assets`.
- Les listes retournent les identifiants lisibles des référentiels associés, sans imposer au profil auditeur un accès général à l'inventaire.
- Les autorisations `read_assets` et `manage_assets` restent dans le périmètre RBAC `suppliers`; elles ne sont pas dupliquées dans le module `assets`.
- La gestion et la terminaison logique restent réservées à Admin; les profils Auditor peuvent consulter; Executive ne reçoit pas l'accès détaillé aux liens.
- Les écrans existants de Cartographie, fournisseurs, risques et dépendances sont conservés; les nouvelles sections sont conditionnées par les permissions dédiées.


### Tranche 6 — Cycle de vie des autorisations d'accès fournisseurs

Une relation fournisseur–actif ne constitue pas une autorisation. Le modèle `supplier_access_requests` porte une décision d'accès interne distincte, nominative et limitée dans le temps.

- Demande interne : justification, périmètre, niveau Standard/Privilégié, accès aux données, dates de début/fin et prochaine revue.
- Éligibilité : fournisseur approuvé ou approuvé sous conditions, relation fournisseur–actif active, actif non retiré/décommissionné et demande non rétroactive.
- Décision : approbation ou refus avec commentaire obligatoire; le demandeur ne peut pas approuver sa propre demande.
- Révocation : réservée à Admin, motif obligatoire, auteur et horodatage conservés.
- Expiration : clôture explicite par Admin après la date de fin; l'identité et la date de décision initiale sont conservées.
- Unicité : index PostgreSQL partiel garantissant au plus une demande/autorisation ouverte par relation fournisseur–actif, y compris en cas de concurrence.
- Consultation : Admin et Auditor; demande, décision, révocation et expiration réservées à Admin.
- Journalisation : création, décision, révocation et expiration sont inscrites dans le journal de sécurité.
- L'autorisation est une preuve de gouvernance; elle ne provisionne ni ne désactive techniquement un compte dans les systèmes cibles. La révocation doit être suivie de l'action technique correspondante et de sa vérification.
- Les dates de revue sont enregistrées; les rappels automatiques et la synchronisation avec IAM/PAM restent des étapes ultérieures.


### Tranche 7 — Contrôle de cohérence et analyse d'impact

- L'analyse d'impact distingue désormais les relations d'inventaire fournisseur–actif des autorisations réellement approuvées.
- Seules les autorisations au statut `Approuvé`, dont la période couvre la date courante et dont le fournisseur n'est pas archivé, sont comptabilisées comme accès actifs.
- Les indicateurs distinguent les niveaux déclarés sur les relations et les accès privilégiés / accès aux données effectivement autorisés.
- Les fiches Cartographie affichent explicitement que les métadonnées de relation ne constituent pas une autorisation d'accès.
- L'index PostgreSQL partiel garantit l'unicité d'une demande/autorisation ouverte par relation, même en cas de soumissions concurrentes.


## Tranche 8 — Revues périodiques des autorisations d'accès

- Nouvelle table append-only `supplier_access_reviews`, liée à l'autorisation par FK RESTRICT.
- Historique immuable des revues : réviseur, date, décision, commentaire, niveau et accès aux données avant/après, prochaine échéance.
- Décisions possibles : maintien, réduction effective des privilèges ou révocation.
- Une réduction ne peut jamais augmenter les droits; elle doit réduire le niveau Privilégié vers Standard et/ou retirer l'accès aux données.
- Une revue ne peut être réalisée ni par le demandeur initial ni par l'approbateur initial.
- Seules les autorisations approuvées et actuellement dans leur période de validité peuvent être revues.
- Toute décision non révocatoire doit fixer une nouvelle date de revue comprise entre la date du jour et la fin de l'autorisation.
- La révocation par revue conserve les métadonnées de révocation et libère l'index partiel des demandes ouvertes.
- Permissions : Admin pour exécuter une revue; Admin/Auditor pour consulter l'historique.
- API : GET/POST `/{supplier_id}/access-requests/{access_request_id}/reviews`.
- Migration additive `0017_supplier_access_reviews`; aucune modification destructive des données historiques.
- La revue est une décision de gouvernance. La désactivation ou l'ajustement technique des comptes fournisseurs doit être exécuté et vérifié dans les systèmes cibles.


## Tranche 9 — Liaison des dépendances fournisseurs au registre des risques

- Nouvelle association relationnelle `supplier_risk_links` entre un fournisseur et un risque existant.
- Unicité fournisseur/risque pour éviter les doublons; les actifs restent liés directement au même risque via `asset_risk_links`.
- Typologie contrôlée : dépendance opérationnelle, hébergement, maintenance, accès aux données, accès privilégié, sous-traitance, autre.
- Contexte métier obligatoire et traçabilité du créateur.
- FK RESTRICT vers fournisseur, risque et utilisateur : pas de suppression en cascade de données de gouvernance.
- API GET/POST `/{supplier_id}/risks`.
- Contrôle croisé des permissions : lecture fournisseur + lecture risque; création/gestion réservée à Admin avec `suppliers:manage_risks` et `risks:update`.
- Association non destructive : aucune suppression de risque ni de fournisseur via ce lien.
- Migration additive `0018_supplier_risk_links`.
- Le score du risque existant n'est pas recalculé automatiquement à partir du score fournisseur : toute réévaluation demeure une décision d'analyse de risque documentée.


## Tranche 10 — Immutabilité des preuves TPRM (migrations 0036–0037)

- Migration `0036_supplier_snapshots_lock` ajoute un trigger PostgreSQL qui interdit UPDATE et DELETE sur `supplier_risk_snapshots`, conformément au caractère immuable des instantanés mensuels.
- Migration `0037_supplier_review_lock` ajoute un trigger PostgreSQL append-only sur `supplier_access_reviews`, qui sont des enregistrements d'audit de revue périodique.
- Les deux protections sont également créées dans le chemin de démarrage local `create_all` de `main.py`, de façon idempotente.
- Le test d'intégration PostgreSQL tente UPDATE et DELETE sur les deux tables, vérifie le rejet par les triggers et confirme que les données restent intactes.
- La route de capture d'instantané conserve la contrainte d'unicité mensuelle et convertit un conflit concurrent en HTTP 409 ; l'audit outbox est dans la même transaction.

### Preuves CI sur HEAD `41fa5c33fdfe27fd95fb843731735fb7d411e4a6`

- Push `46192229187` et Pull Request `46192233675` : **5/5 jobs réussis chacun**.
- Backend : **634 passed / 68 skipped / 1 warning**.
- PostgreSQL Integration : **67 passed / 1 warning**.
- Playwright : **27/27 réussis** ; build frontend, Compose Smoke et Production Runtime Smoke réussis.

**Limite :** les évaluations fournisseurs sont protégées par les contrôles de cycle de vie API, mais les champs de contenu des évaluations soumises ne disposent pas encore d'un trigger DB dédié. Cette invariance reste une tranche de durcissement distincte.


## Tranche 11 — Gel des évaluations fournisseurs après soumission (migration 0038)

- Migration `0038_supplier_assessment_lock` ajoute un trigger PostgreSQL sur `supplier_assessments`.
- Tant que l'évaluation est en `Brouillon`, les réponses restent modifiables et le brouillon peut être supprimé.
- Le passage `Brouillon → À valider` constitue le gel : questionnaire, version, périmètre, réponses, évaluateur, date de soumission, score et niveau de risque deviennent immuables.
- Le seul changement autorisé depuis `À valider` est la validation formelle vers `Validée`, avec décision, validateur distinct, date de validation et éventuelle prochaine revue.
- Les évaluations validées/clôturées ne peuvent plus être modifiées ni supprimées.
- Le trigger reprend les contrôles de séparation des tâches et interdit l'approbation inconditionnelle d'un risque fournisseur `Élevé` ou `Critique`.
- Le test PostgreSQL vérifie le refus d'altération des réponses, le refus de suppression après soumission, l'autorisation du chemin légitime de validation et l'immutabilité après validation.

### Preuves CI sur HEAD `1d5d5866f88eab932c33908a1d380c781d9fef3e`

- Push `46192571420` et Pull Request `46192576141` : **5/5 jobs réussis chacun**.
- Backend : **634 passed / 69 skipped / 1 warning**.
- PostgreSQL Integration : **68 passed / 1 warning**.
- Playwright : **27/27 réussis** ; build frontend, Compose Smoke et Production Runtime Smoke réussis.

La validation CTF du questionnaire, des décisions et des règles de traitement reste distincte de ces invariants techniques.


### Complément DB — séparation des tâches et décisions TPRM (HEAD acc79a4)

Le trigger `0038_supplier_assessment_lock` contrôle aussi au niveau PostgreSQL :

- l'ensemble des valeurs de décision autorisées (`Approuvé`, `Approuvé sous conditions`, `Refusé`) ;
- l'interdiction pour l'évaluateur de valider sa propre évaluation ;
- l'interdiction d'approuver sans condition un niveau `Élevé` ou `Critique`.

Les tests PostgreSQL couvrent maintenant ces deux refus, en plus du gel des réponses et de la transition légitime vers `Validée`.

CI Push `46192990922` et PR `46192994766` : **5/5 jobs réussis chacun** ; Backend **634 passed / 69 skipped / 1 warning** ; PostgreSQL **68 passed / 1 warning** ; Playwright **27/27** ; Compose Smoke et Production Runtime Smoke réussis.


## Tranche 12 — Sérialisation des mises à jour contractuelles

La route `PATCH /suppliers/{supplier_id}/contracts/{contract_id}` verrouille maintenant la ligne du contrat avec `SELECT FOR UPDATE` avant de calculer et appliquer les changements. Cela évite les mises à jour concurrentes perdues entre deux gestionnaires. Le test unitaire compile la requête PostgreSQL et vérifie la présence du verrou, ainsi que l'exécution de l'audit et du commit.

La sérialisation ne remplace pas l'historique des avenants : la conservation append-only des versions contractuelles (état avant/après, auteur, date, motif, document signé) reste à développer et est suivie dans l'issue #9.

CI HEAD `2772405e5956b3cdc20fe65a322172e31104874b` : Push `46193445354` et PR `46193449117`, **5/5 jobs réussis chacun** ; Backend **635 passed / 69 skipped / 1 warning** ; PostgreSQL **68 passed / 1 warning** ; Playwright **27/27** ; build, Compose Smoke et Production Runtime Smoke réussis.


## Tranche 13 — Historique immuable des contrats (migration 0039)

- Nouvelle table `supplier_contract_versions` avec un snapshot JSONB complet des champs contractuels (référence, dates, statut, clauses SSI, propriétaire interne et référence au document), le numéro de version, l'auteur disponible, l'horodatage, l'origine et le motif éventuel.
- Toute création via l'API produit la version 1 dans la même transaction que le contrat et l'événement d'audit.
- Toute modification via PATCH verrouille le contrat, puis ajoute un snapshot suivant dans la même transaction que la modification et l'audit. Le verrou de ligne sérialise le calcul du numéro de version.
- Nouveau GET `/{supplier_id}/contracts/{contract_id}/versions`, protégé par `suppliers:read_contracts`, limité aux 100 dernières versions.
- Trigger PostgreSQL interdit UPDATE et DELETE des versions.
- Les contrats déjà présents sont repris en version 1 par la migration. L'auteur historique et le motif d'origine sont explicitement laissés inconnus ; aucune identité n'est inventée.
- Le motif de modification peut être fourni via `change_reason` (5 à 2000 caractères). Les appels API historiques sans motif sont conservés et identifiés comme `legacy_patch` ; leur historique n'est pas supprimé.
- Le document signé reste stocké dans le référentiel Documents ; le snapshot conserve son identifiant et les métadonnées contractuelles, jamais le binaire.

La migration `0039_supplier_contract_versions` est additive et réversible. Le trigger append-only est également installé dans le schéma de développement `create_all`.

**Limites :** l'interface web expose désormais la consultation des versions et snapshots. Les avenants signés et leur workflow d'approbation restent une décision de gouvernance distincte. La version historique n'est pas une preuve de signature ni une validation juridique.


### Interface de l'historique contractuel

La fiche Contrats du frontend propose maintenant un bouton **Versions** pour chaque contrat. Il interroge l'endpoint de consultation, affiche la chronologie (type, date, origine, motif) et permet d'ouvrir le snapshot JSON correspondant. Les entrées historiques sans motif sont identifiées comme telles ; aucune identité d'auteur n'est inventée.


### Couverture navigateur de l'historique contractuel

Un scénario Playwright dédié `frontend/tests/browser/supplier-contract-versions.spec.js` couvre l'accès à la fiche fournisseur, l'ouverture du contrat, l'appel au endpoint des versions, l'affichage des deux versions et l'ouverture du snapshot. La validation effective reste conditionnée au workflow frontend du HEAD courant.
