# Conception du domaine Audit & Gouvernance PGCC

**Statut :** conception technique de référence — à implémenter par tranches verticales  
**Branche de travail :** `chore/phase0-stabilization`  
**Issue de suivi :** #10

## 1. Décision d'architecture

PGCC doit distinguer deux notions qui ne doivent pas être confondues :

1. **Journal technique de sécurité** : événements applicatifs déjà gérés par `audit_outbox`, `security_logs` et `security_logger`. Il trace les opérations sensibles de la plateforme. Il reste append-only et transactionnel.
2. **Domaine métier Audit** : programme d'audit, missions, périmètres, constats, éléments probants, réponses contradictoires, recommandations, plans d'action et clôture. Il représente les activités d'audit conduites à la CTF.

Le domaine métier Audit réutilise le journal technique pour tracer ses propres opérations. Il ne remplace pas les journaux de sécurité et ne stocke pas les constats dans `security_logs.details`.

## 2. Principes non négociables

- Chaque lecture ou mutation métier est protégée côté API par une permission dédiée ; la navigation frontend ne constitue jamais un contrôle d'accès.
- Les décisions, changements d'état, validations et clôtures sont historisés. Les événements historiques ne sont pas modifiés ou supprimés silencieusement.
- Une preuve est un lien vers un document GED existant ou un objet probant géré par le module Documents ; ne pas dupliquer le binaire dans le domaine Audit.
- Un constat peut être relié à plusieurs risques, contrôles ISO, fournisseurs, actifs et documents. Les liens doivent être explicites et validés côté serveur ; ne pas supposer que le modèle générique `EntityLink` couvre déjà tous ces types.
- Une recommandation peut générer une ou plusieurs actions. La clôture d'une action ne clôture pas automatiquement le constat : une vérification indépendante et une décision explicite sont nécessaires.
- Les rôles actuels (admin, executive, auditor, viewer) sont des rôles techniques. Ne pas déduire automatiquement une délégation, une direction, une autorité d'approbation ou une séparation organisationnelle CTF à partir de ces rôles.
- Les seuils de gravité, les délais, les autorités, les délégations et le programme annuel doivent être configurables et rester inactifs ou neutres tant que la CTF ne les a pas validés.
- Aucun contenu généré par IA ne peut constituer un constat, une preuve, une réponse validée ou une décision sans validation humaine attribuée.

## 3. Modèle métier cible

Les noms ci-dessous sont des noms de travail. Avant migration, les modèles et conventions réels du dépôt doivent être vérifiés.

### 3.1 Programme d'audit

Entité `AuditProgram` :
- identifiant UUID, code unique, titre, description ;
- période de référence (année ou dates), statut ;
- propriétaire / responsable identifié par relation utilisateur lorsque possible ;
- version de programme, dates de création et mise à jour.

Un programme regroupe plusieurs missions. Le système ne préremplit pas des audits obligatoires ni des fréquences réglementaires non configurées.

### 3.2 Mission d'audit

Entité `AuditEngagement` :
- référence unique, titre, type, objectifs, critères et méthodologie ;
- programme parent facultatif ;
- dates prévues et réelles ;
- responsable et équipe d'audit ;
- périmètre descriptif et unités concernées ;
- état courant, version et informations de clôture.

Le type d'audit reste un référentiel configurable (ex. interne, réglementaire, fournisseur, technique), sans imposer une taxonomie non validée.

### 3.3 Périmètre

Entité `AuditScopeItem` :
- mission, type d'objet, identifiant de l'objet, description et justification ;
- inclusion/exclusion explicite, auteur et date ;
- intégrité référentielle vérifiée à chaque ajout.

Le périmètre doit être historisé. Les relations vers actifs, applications, fournisseurs, processus ou directions seront implémentées avec des clés étrangères lorsque le modèle cible est stable, plutôt qu'une relation polymorphe non contrainte par défaut.

### 3.4 Constat

Entité `AuditFinding` :
- référence unique dans la mission, titre, description factuelle ;
- critère/référentiel et condition observée ;
- cause et conséquence/risque, séparées de l'observation ;
- niveau de gravité issu d'un référentiel configurable ;
- responsable de réponse, état, dates de détection et de validation ;
- liens vers risques et contrôles concernés.

La gravité doit être définie par une table de référence versionnée. Aucun seuil numérique ou niveau « critique/majeur/mineur » ne doit être codé en dur sans décision CTF.

### 3.5 Preuves et pièces justificatives

Une preuve métier référence un document GED existant :
- document_id, version ou empreinte observée ;
- type de preuve, description, auteur de l'association et date ;
- lien avec mission, constat ou recommandation ;
- classification et ACL héritées du document source.

L'accès à une preuve doit revalider les permissions du document à chaque consultation, téléchargement, export et utilisation par l'IA. Le simple fait d'être membre d'une mission ne donne pas automatiquement accès à un document classifié.

### 3.6 Contradictoire et recommandations

- `AuditResponse` : réponse du responsable audité, versionnée, datée, avec statut de revue.
- `AuditRecommendation` : recommandation, justification, priorité configurable, responsable, échéance et statut.
- Les réponses et changements de statut sont conservés dans un historique append-only.
- Les pièces jointes et commentaires sont soumis aux mêmes contrôles de classification et de rétention que la GED.

### 3.7 Historique

Un historique métier dédié (par exemple `AuditEvent`) conserve :
- objet concerné, type d'événement, état avant/après ;
- acteur, horodatage UTC, motif obligatoire pour les décisions sensibles ;
- identifiant de corrélation et métadonnées non sensibles.

Il complète le journal technique existant. L'événement technique correspondant est écrit via `enqueue_audit_event` dans la transaction métier. Les deux traces doivent être atomiques pour les mutations critiques.

## 4. Cycle de vie proposé

Le workflow doit être configurable et versionné. Un cycle de base à confirmer lors de la recette métier :

- Mission : préparation → planifiée → en cours → contradictoire → rapport à valider → clôturée.
- Constat : brouillon → confirmé → réponse attendue → réponse reçue → recommandation suivie → vérification → clôturé.
- États alternatifs : annulé, suspendu ou contesté, selon règles validées.

Ces libellés sont une proposition de conception, pas une politique CTF. Les transitions sont contrôlées côté serveur avec préconditions, permissions, motif et tests. Les transitions interdites retournent une erreur explicite et ne produisent aucune mutation.

## 5. Autorisations et séparation des tâches

Créer des permissions dédiées, au minimum :
- `audits.read`
- `audits.create`
- `audits.update`
- `audits.manage_scope`
- `audits.manage_findings`
- `audits.submit_response`
- `audits.validate_response`
- `audits.manage_recommendations`
- `audits.close`
- `audits.export`

Le format exact sera aligné sur la matrice RBAC existante avant implémentation. La séparation auteur/validateur doit être appliquée aux opérations où elle est requise. Il faut tester les refus par API, y compris les tentatives d'accès à une mission hors périmètre et les accès directs aux preuves.

Ne pas attribuer ces permissions automatiquement à un rôle sur la seule base de son nom. Les règles de rôle initiales seront explicites, documentées et révisables.

## 6. API cible

Routes indicatives, à adapter aux conventions FastAPI existantes :
- `GET/POST /api/v1/audits/programs`
- `GET/POST /api/v1/audits/engagements`
- `GET/PATCH /api/v1/audits/engagements/{id}`
- `POST /api/v1/audits/engagements/{id}/scope`
- `GET/POST /api/v1/audits/engagements/{id}/findings`
- `GET/PATCH /api/v1/audits/findings/{id}`
- `POST /api/v1/audits/findings/{id}/responses`
- `POST /api/v1/audits/findings/{id}/recommendations`
- `POST /api/v1/audits/findings/{id}/transitions`
- `GET /api/v1/audits/engagements/{id}/history`

Toutes les listes doivent être paginées, triées sur des champs autorisés et filtrées côté serveur. Les endpoints d'export doivent réappliquer les mêmes ACL et filtres que les lectures.

## 7. Interface utilisateur

Parcours à construire :
1. liste des programmes et missions avec filtres, état et échéances ;
2. fiche mission avec objectifs, équipe, périmètre et historique ;
3. registre des constats avec recherche, filtres et gravité ;
4. fiche constat avec faits, critères, causes, conséquences, preuves et liens GRC ;
5. espace contradictoire avec réponses versionnées ;
6. suivi des recommandations et actions associées ;
7. rapport de mission avec sources, constats, réponses, réserves et validation.

Les vues doivent gérer les états chargement, vide, erreur, accès refusé et conflit de mise à jour. Les éléments sensibles ne sont jamais masqués uniquement côté client : l'API ne les renvoie pas si l'utilisateur n'est pas autorisé.

## 8. Migrations et intégrité

- Migrations Alembic additives, avec contraintes FK, unicité, index de recherche et checks adaptés.
- Tester base neuve, upgrade depuis la dernière version supportée, downgrade contrôlé et cohérence SQLAlchemy/PostgreSQL.
- Les références aux utilisateurs/documents/risques/contrôles/actions utilisent les clés et règles de suppression déjà présentes dans le dépôt.
- Pas de suppression en cascade de constats, réponses, historiques ou preuves référencées.
- Les opérations concurrentes de transition utilisent verrouillage optimiste ou `SELECT FOR UPDATE`, selon le pattern validé.
- Les écritures métier et événements d'audit critiques sont atomiques.

## 9. Stratégie de tests

- Unitaires : validation de schémas, règles de transition, gravité configurable, champs obligatoires et séparation auteur/validateur.
- API : matrice rôle × permission × opération, accès hors périmètre, IDOR, pagination, filtres, export.
- PostgreSQL : contraintes, relations, transactions, rollback, concurrence, historique append-only et atomicité outbox.
- GED : ACL héritées, changement de classification, document supprimé/archivé, accès direct et export.
- E2E : mission complète, constat, contradictoire, recommandation, action, vérification et clôture.
- Non-régression : risques, actions, ISO, fournisseurs, documents et journaux de sécurité.

## 10. Tranches de livraison

1. **Socle données** : programme, mission, périmètre, migrations et RBAC read/create/update.
2. **Constats** : modèle, API, cycle de vie, historique et audit transactionnel.
3. **Preuves GED** : association contrôlée et tests ACL bout en bout.
4. **Contradictoire/recommandations** : réponses versionnées, actions liées et vérification indépendante.
5. **UI et rapports** : parcours complets, exports autorisés et tests navigateur.
6. **Gouvernance** : référentiels, délégations et approbations configurables après validation des règles CTF.

Chaque tranche doit être livrée avec ses tests et sa documentation. Aucun grand lot ne doit être fusionné en bloc sans preuve de non-régression.

## 11. Points à confirmer par la CTF avant activation métier

- typologie et périodicité des audits ;
- directions, services, périmètres et propriétaires ;
- référentiel de gravité et délais de réponse ;
- rôles d'auditeur, responsable audité, valideur et autorité de clôture ;
- séparation des tâches et délégations ;
- règles de contradictoire, diffusion et confidentialité des rapports ;
- durée de conservation des dossiers et pièces justificatives ;
- formats et circuits d'approbation des rapports.

Ces paramètres peuvent être préparés dans l'administration, mais ne doivent pas être activés avec des valeurs inventées.

## 12. Critères d'acceptation du domaine

Le domaine Audit ne sera déclaré exploitable que lorsque :
- les parcours mission → constat → preuve → réponse → recommandation → action → vérification → clôture fonctionnent ;
- les ACL sont appliquées côté serveur à chaque lecture et export ;
- l'historique métier est complet et protégé ;
- les événements d'audit sont atomiques et consultables ;
- les migrations et tests de non-régression passent sur le SHA candidat ;
- les paramètres métier CTF sont validés et configurés ;
- la recette utilisateur est formalisée.

**État :** conception cadrée, implémentation non commencée. La présence des journaux techniques existants ne signifie pas que le module métier Audit est livré.
