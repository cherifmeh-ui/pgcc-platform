# Sécurité documentaire et feuille de route RAG

Mise à jour : 25 novembre 2026

## Contrôles déjà présents dans le dépôt

- Upload limité à 10 Mio + 1 octet, avec rejet au-delà de la limite.
- Formats limités à PDF et DOCX ; signature PDF contrôlée et structure DOCX vérifiée avant extraction.
- Extraction PDF limitée à 50 pages ; archive DOCX limitée en nombre d'entrées, taille décompressée et ratio de compression.
- Texte extrait limité à 2 000 000 caractères ; erreurs du parseur renvoyées sans détails internes.
- Classification dérivée de `doc_type` : `PSSI`, `PROCEDURE` et `REGLEMENT_INTERIEUR` sont `INTERNAL`; les autres types, inconnus ou absents sont `RESTRICTED`.
- Les rôles admin, executive et auditor peuvent consulter les deux classifications ; viewer est limité aux documents `INTERNAL`.
- Cette première politique est fondée sur le rôle et le type de document ; elle ne fournit pas encore de contrôle d'accès par département, propriétaire, dossier ou besoin d'en connaître.
- Le filtrage est appliqué à la liste, à l'aperçu et au téléchargement direct. Un document restreint ou inconnu est masqué au viewer par une réponse 404.
- La création et la suppression des documents ainsi que l'indexation RAG ajoutent leur événement d'audit dans la transaction métier.
- L'identité du fichier est protégée par l'index PostgreSQL unique `uq_documents_filename_ci`, insensible à la casse et aux espaces périphériques.
- Les tests unitaires et PostgreSQL couvrent classification, accès croisé liste/preview/download, extraction, suppression concurrente avec indexation et rollback de l'indexation si l'audit échoue.

## Constat précis sur le RAG

Le service actuel sait **indexer** un document : il génère les embeddings, remplace les chunks dans une transaction et journalise l'opération. Il ne contient pas de méthode de recherche/récupération de chunks et aucune route de requête RAG n'a été identifiée dans l'API actuelle.

En conséquence :
- Il n'existe pas encore de chemin de récupération RAG auquel appliquer ou tester un filtrage ACL.
- Les chunks ne portent pas de classification, de version documentaire ni de provenance de page fiable.
- Aucun endpoint de recherche RAG ne doit être exposé avant l'ajout d'un contrôle d'accès à la récupération.

### Règle obligatoire avant toute route de récupération

La récupération doit joindre `document_chunks` à `documents` et appliquer la politique d'accès **dans la requête SQL avant le classement/limitation des résultats**. Ne pas récupérer les meilleurs chunks puis filtrer seulement après le top-k : cela peut créer des fuites indirectes et dégrader le rappel. La même fonction de politique doit couvrir la liste, l'aperçu, le téléchargement et le contexte transmis au modèle.

Tests requis : viewer ne récupère jamais un chunk issu d'un document `RESTRICTED`, y compris lorsque ce chunk serait le meilleur résultat vectoriel ; les rôles privilégiés conservent l'accès prévu ; les types inconnus restent refusés par défaut ; aucune donnée restreinte ne figure dans le prompt ou les sources retournées.

## Risques résiduels et décisions de mise en production

- Aucun antivirus, moteur de détection ou mécanisme de quarantaine n'est intégré.
- L'extraction s'exécute dans le processus API ; les limites de taille ne remplacent pas un bac à sable isolé ni une politique de temps/mémoire au niveau du système.
- Les fichiers et textes extraits sont stockés dans PostgreSQL ; aucune stratégie complète de stockage objet privé, chiffrement applicatif, rétention et purge n'est encore formalisée.
- Aucun hash SHA-256 persistant du fichier original ni historique immuable des versions n'est enregistré.
- La suppression physique est possible lorsqu'aucune preuve ISO ne référence le document ; une politique d'archivage et de conservation doit être définie.
- L'indexation RAG est synchrone dans la requête API. Une file de travaux, des états `pending/processing/completed/failed`, des reprises et des limites de ressources restent à concevoir.
- Le contenu extrait est non fiable et peut contenir des instructions d'injection de prompt. Il doit toujours être traité comme une donnée, jamais comme une instruction système.
- Aucun workflow complet de validation/approbation des preuves n'est implémenté.

## Portes de sortie

Avant une mise en production, chaque risque ci-dessus doit être corrigé ou faire l'objet d'une acceptation formelle du propriétaire du système. Les points bloquants sont : antivirus/quarantaine ou acceptation documentée, isolation du parsing, politique de conservation, ACL RAG avant toute récupération, et revue de sécurité humaine.


## Addendum — état consolidé au 25 novembre 2026

Cette section prévaut sur les constats historiques ci-dessus lorsqu'ils sont contradictoires.

### Contrôles désormais présents et validés

- ClamAV est intégré au dépôt et au chemin d'upload avant toute extraction, écriture métier ou indexation RAG. L'indisponibilité du moteur bloque le dépôt (fail-closed) ; un verdict infecté est refusé.
- Le profil Docker Compose `antivirus` démarre un daemon ClamAV sur le réseau privé, sans port publié sur l'hôte.
- Le workflow CI démarre le vrai daemon, attend l'état healthy, accepte un contenu propre et confirme la détection du fichier de test EICAR.
- Les documents ont un SHA-256 persistant, un propriétaire et un département. La politique d'accès est appliquée aux opérations de liste, aperçu, téléchargement et contexte IA ; des tests PostgreSQL couvrent les accès autorisés et les refus inter-départements.
- La récupération de contexte IA réapplique la classification et l'ACL canonique avant insertion dans le prompt. Ne pas ajouter de nouvelle route de recherche vectorielle sans filtrage ACL dans la requête SQL avant le classement/top-k.
- Les mutations documentaires et événements d'audit sont intégrés à la même transaction dans les parcours déjà migrés ; la couverture transactionnelle doit être vérifiée pour chaque nouveau parcours.

### Durcissement du parseur en cours

- Le parseur reste exécuté dans le processus backend à ce stade ; il n'est donc pas encore considéré comme isolé.
- L'extraction PDF échoue désormais en cas d'erreur d'extraction d'une page au lieu d'indexer silencieusement un document partiel.
- Les limites d'extraction sont appliquées pendant l'accumulation du texte, et non uniquement après construction d'une grande chaîne.
- Les archives DOCX sont contrôlées avant parsing : nombre d'entrées, taille décompressée, ratio de compression, présence du document XML, doublons et entrées chiffrées.
- Les nouveaux tests unitaires de ces contrôles doivent réussir dans le workflow du HEAD courant avant validation.

### Conditions restantes avant clôture Phase 0

1. Déployer un service de parsing isolé : non-root, image minimale, réseau sans sortie Internet, aucun accès PostgreSQL/ClamAV/stockage, filesystem en lecture seule, limites CPU/mémoire/PID/temps et taille d'entrée bornée. Le backend doit valider la réponse du service et échouer fermé.
2. Ajouter des tests d'intégration Compose couvrant PDF/DOCX valide, fichier malformé, dépassement de délai, limite de mémoire et arrêt du service.
3. Répéter la restauration et mesurer les objectifs RPO/RTO dans l'environnement cible avec les responsables opérationnels ; les tests CI ne valent pas recette de reprise de production.
4. Configurer et vérifier en production TLS/reverse proxy, gestion des secrets, journalisation centralisée, supervision ClamAV et mise à jour des signatures.
5. Achever la revue des permissions et des frontières transactionnelles d'audit, puis faire accepter formellement les risques résiduels.

La Phase 0 demeure ouverte jusqu'à la validation des tests, de l'isolation et des contrôles opérationnels, puis la revue humaine finale.

## Contrôle des dépendances critiques — 26 novembre 2026

- Le chargement du service RAG dans le endpoint documentaire est désormais obligatoire. L'ancien repli `except ImportError: rag_service = None` masquait une dépendance manquante et désactivait silencieusement l'indexation ; une erreur d'import doit maintenant empêcher le démarrage et déclencher une correction de déploiement.
- Commit de correction : `f4197d8`. Le workflow GitHub Actions associé est en attente au moment de cette note ; cette modification n'est pas encore déclarée validée.
- Le parsing PDF/DOCX reste exécuté dans le processus API. Il ne faut pas présenter les limites applicatives actuelles comme une sandbox OS. La prochaine évolution doit isoler le parseur dans un service dédié sans accès à la base ni à Internet, avec limites de ressources et protocole strict.

## État vérifié — 26 novembre 2026

- Le workflow du HEAD `15718efc516f80ca3ae127701de718a5a9890851` (`45782195858`) a terminé avec les quatre jobs réussis : backend, PostgreSQL, frontend et Docker Compose.
- ClamAV est utilisé avant l'extraction ; l'intégration Compose teste un fichier propre et EICAR avec le vrai daemon.
- Le SHA-256 original, `owner_id` et `department` sont persistés. La politique documentaire est réutilisée dans les opérations de consultation et de contexte IA existantes.
- Le service RAG est une dépendance obligatoire au chargement de l'endpoint documentaire : aucun repli silencieux vers `None`.
- Le parseur PDF/DOCX reste dans le processus API. Aucun service parser distinct n'existe encore dans `docker-compose.yaml`. Les contrôles de taille et d'archive ne sont pas une sandbox.
- Aucun endpoint de recherche vectorielle RAG n'est actuellement identifié dans le service ; ne pas exposer de récupération top-k sans appliquer les ACL dans la requête SQL avant le classement.
- Prochaine décision : isoler le parsing derrière un protocole interne authentifié/contrôlé, avec taille de requête et réponse bornées, image non-root, filesystem en lecture seule, réseau sans egress, absence d'accès DB/secret/ClamAV, limites CPU/mémoire/PID/temps, timeout et échec fermé. Couvrir le contrat et les pannes en tests unitaires puis en intégration Compose.


## Parser isolé — première implémentation

Le chemin d'upload appelle désormais un service de parsing distinct après ClamAV. Le service n'a qu'un réseau Docker interne, sans accès à PostgreSQL ni à Internet, fonctionne en non-root et sous limites CPU/RAM/PID, avec filesystem en lecture seule. Le backend valide la réponse et échoue fermé si le service est absent. L'intégration Compose doit encore confirmer ce nouveau chemin avant toute déclaration de validation.


## Revue ACL du contexte IA et validation parser isolé — 28 novembre 2026

### Contexte documentaire transmis à l'assistant IA

La route `POST /ai-advanced/query-context` effectue une récupération textuelle par type/référence de contrôle (ce n'est pas une recherche vectorielle top-k). La politique d'accès viewer est poussée dans la requête SQL **avant** le tri et la limite de trois documents ; le contrôle Python réapplique ensuite la politique canonique et vérifie le SHA-256 des fichiers avant qu'un extrait soit ajouté au prompt.

Les nouveaux tests de `backend/tests/test_ai_advanced_document_acl.py` appellent la route de contexte et vérifient :

- que le SQL contient les prédicats de classification, propriétaire et département avant `LIMIT` ;
- qu'un document restreint n'entre pas dans le prompt ni dans les sources retournées ;
- qu'un fichier dont le binaire ne correspond plus au SHA-256 est écarté ;
- qu'un rôle sans `documents:read` reçoit HTTP 403 avant toute requête DB ou appel IA.

Ces tests d'endpoint utilisent une base mockée et vérifient la construction SQL/prompt ; ils complètent, sans les remplacer, les tests PostgreSQL réels de classification, propriétaire et département.

### Parser isolé et antivirus — preuves de runtime CI

Sur le HEAD `5f805058da49efc9488aed77b76ff69dc6c86d17` :

- Push `46190851782` et Pull Request `46190856364` : **5/5 jobs réussis chacun**.
- Backend : **633 passed / 66 skipped / 1 warning**.
- PostgreSQL Integration : **65 passed / 1 warning**.
- Playwright : **27/27 réussis** sur Chromium, Firefox et WebKit ; build frontend réussi.
- Compose Smoke : extraction DOCX via le parser réel, refus d'un token incorrect, indisponibilité parser traitée en fail-closed, réseau parser isolé, verdict ClamAV propre et détection EICAR réussis.
- Production Runtime Smoke : vérifications équivalentes sur la stack de production, y compris parser, TLS/proxy et isolation réseau, réussies.

### Risques résiduels

- Le parser est isolé du réseau applicatif et de la base, mais son image de base et les images tierces doivent encore être gérées avec une politique de pinning/digest et de mise à jour contrôlée.
- La revue du déploiement réel (DNS, proxy, secrets, egress, supervision ClamAV, collecte des alertes) reste une gate CTF.
- La recherche vectorielle top-k n'est pas exposée. Toute future route de récupération vectorielle devra appliquer les ACL dans la requête SQL avant le classement et la limite.
- La rétention, l'archivage, la purge et le chiffrement des documents au repos restent à définir/valider avec l'exploitation CTF.

**État :** les contrôles automatisés d'ACL du contexte IA et le parser isolé sont validés sur CI ; la Phase 0 n'est pas clôturée tant que les gates opérationnels et la revue de sécurité finale ne sont pas réalisés.
