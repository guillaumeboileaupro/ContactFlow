# Task tracking

| ID | Owner | Estimate | Actual | Status | PR | Tests |
|---|---|---|---|---|---|---|
| T01 | Codex | 2h | 23 min 44 s | Fusionnée | [#2](https://github.com/guillaumeboileaupro/ContactFlow/pull/2) | 3 tests Python, build Angular, smoke Compose et contrôles de sécurité locaux réussis |
| T02 | Codex | 3h | Previous sessions unmeasured; current session 4 min 25 s to dependency retest | Fusionnée | [#5](https://github.com/guillaumeboileaupro/ContactFlow/pull/5) | 23 synthetic tests, Ruff and Bandit pass locally; CI verte sur e6722bb |
| T03 | Codex | 3h | 1 min 26 s measured to local checks; CI excluded | Fusionnée | [#6](https://github.com/guillaumeboileaupro/ContactFlow/pull/6) | 26 tests Python, build Angular, Ruff et Bandit réussis localement |
| T04 | Codex | 3h | 2 min 44 s measured to local checks; CI excluded | Fusionnée | [#7](https://github.com/guillaumeboileaupro/ContactFlow/pull/7) | 32 tests synthétiques, Ruff, Bandit et build Angular réussis localement |
| T05 | Claude Code | 3h | 12 min 36 s measured to local checks, T04 merge wait included; CI excluded | En revue | [#8](https://github.com/guillaumeboileaupro/ContactFlow/pull/8) | 38 tests synthétiques, Ruff, Bandit, build Angular, smoke Compose et scans Trivy réussis localement |
| T06 | Codex | 3h | | Blocked T05 | | Pending |

## T01 · Vérifications du 25 novembre 2026

Le temps réel mesure le délai entre l’inspection Git initiale et la préparation de la PR après publication de la branche, interruption du serveur et relances comprises.

- `docker build --target test .` a exécuté les 3 tests pytest, Ruff et Bandit avec succès. Cas couverts : SQLite disponible, fichier synthétique invalide et rejet d’un hôte non autorisé.
- `npm ci` et `npm run build` ont réussi. `npm audit --audit-level=high` a passé le seuil avec 16 alertes modérées dans les dépendances de développement.
- `docker compose up --build --wait` et `python3.12 tests/smoke.py` ont confirmé la publication sur `127.0.0.1`, la réponse de `/health` et le service du bundle Angular. Le projet et le volume jetables ont été supprimés après le test.
- Trivy a contrôlé les secrets, les verrous (y compris les dépendances de développement) et l’image d’exécution. Aucune alerte élevée ou critique sur le résultat final. Le paquet Kerberos correctif est épinglé dans l’image Alpine.
- Le smoke test HTTP vérifie la livraison des fichiers Angular. L’exécution du rendu dans un navigateur relève des tests de bout en bout prévus en T06.
- [État de la CI GitHub et de la livraison](https://github.com/guillaumeboileaupro/ContactFlow/pull/2/checks). Revue indépendante Claude Code et approbation humaine attendues.

## Workspace correction · 25 novembre 2026

T01 worktree `ContactFlow-t01` was clean, including untracked and ignored files; its HEAD `fbeb3534fd2d3b563daeb77894a11a106b0e8b40` matched the remote tracking branch. It was removed and the existing T01 branch checked out in the main repository. PR #2 remains in review; no merge was performed. Workspace policy documentation and its local check are pending independent review. Correction estimate and actual time: not measured. CI for these uncommitted changes: not run.

## T02 · Vérifications locales

Le stockage SQLite est sérialisé en mémoire puis chiffré par AES-256-GCM ; une clé aléatoire persistante est conservée dans un volume distinct. L’import est activé uniquement après ouverture du stockage sécurisé. Vingt-trois tests synthétiques passent localement, ainsi que Ruff et Bandit : colonnes, 500 lignes, consentement strict, historique, annulation, chiffrement, réouverture et erreurs de clé. Les tests de clé absente ou incorrecte vérifient que la base n’est pas écrasée. CI : voir les contrôles de la PR #5 ; le résultat sur le commit final reste à vérifier. La protection de l’hôte et les sauvegardes chiffrées restent nécessaires ; les deux volumes ne protègent pas contre la perte simultanée de la machine et de la clé. Temps des sessions précédentes non mesuré ; 4 min 25 s mesurées pour la session courante jusqu’aux tests après correction de dépendance, attente CI comprise. Revue indépendante et validation humaine requises avant fusion.

Le premier scan CI de cette mise à jour a signalé trois vulnérabilités élevées de `cryptography` 46.0.7 ; le verrou a été mis à jour vers 50.0.2 et les tests locaux ont été relancés. Vérifier le scan sur le nouveau commit.

Deux anomalies de revue ont été reproduites puis corrigées : dimensions XLSX sous-déclarées et conversion différée de cellules malformées. Les deux cas de régression passent localement ; 31 s mesurées pour cette passe jusqu’aux tests locaux. La CI du nouveau commit reste à vérifier.

## T03 · Vérifications locales

Répertoire chiffré en lecture, recherche, filtres administratifs, dates, sélection manuelle et parcours de prévisualisation XLSX. Les 26 tests Python synthétiques, Ruff, Bandit et le build Angular passent localement. Aucun test navigateur automatisé : les règles du projet l’interdisent ; les interactions réelles et l’accessibilité manuelle restent à vérifier. CI à vérifier sur la PR #6 ; revue indépendante attendue. Temps mesuré depuis l’inspection des outils jusqu’aux contrôles locaux : 1 min 26 s, hors attente CI ; cette durée ne couvre pas la préparation antérieure.

La revue automatique a identifié la conversion incorrecte des dates ISO compactes ou par semaine ; l’API retourne désormais la date calendaire normalisée, avec test synthétique de régression.

## T04 · Vérifications locales

Préparation neutre avec copie Cci, objet et corps après revalidation ; confirmation explicite et historique chiffré, refus des doublons, jeton à usage unique et migration SQLite v2. Trente-deux tests synthétiques, Ruff, Bandit et build Angular passent localement. Les tests couvrent opt-out, reimport, limites, origine, adresse dangereuse, clause téléphone, doublons, migration et annulation atomique. Validation manuelle du parcours navigateur et du presse-papiers non effectuée ; CI à vérifier sur la PR #7 ; revue indépendante attendue. Temps mesuré jusqu’aux contrôles locaux : 2 min 44 s, hors CI.

## T05 · Vérifications locales

Sauvegarde chiffrée par phrase secrète (scrypt N = 2^17, AES-256-GCM), indépendante de la clé locale ; restauration confirmée avec contrôle d’intégrité, de version et de schéma exact (déclencheurs, vues et tables inconnues refusés), coût scrypt borné. La restauration conserve les désinscriptions, accueils et suppressions postérieurs à la sauvegarde ; une sauvegarde d’une autre installation est refusée si des suppressions existent localement. Suppression confirmée et atomique avec `secure_delete` et VACUUM ; empreinte HMAC salée conservée pour maintenir désinscription et accueil au réimport. Restauration et suppression invalident les messages préparés. En-têtes de sécurité (CSP, anti-cadre, nosniff, no-referrer). CI : contrôle de l’espace de travail, scan Trivy de configuration du Dockerfile, annulation des exécutions de PR remplacées, smoke test avec aller-retour de sauvegarde dans le conteneur.

Résultats locaux : 38 tests Python synthétiques, Ruff, Bandit, build Angular, étape Docker `test`, smoke Compose (projet jetable `contactflow-t05`) et scans Trivy `fs` et `config` réussis. Deux mutations volontaires (fusion de restauration désactivée, suppression non sécurisée) ont fait échouer les tests ciblés. Non vérifié : parcours navigateur (téléchargement, sélection de fichier) ; Trivy ne couvre pas Compose ni le workflow. Aucune durée de conservation automatique : décision humaine requise. Revue indépendante et approbation humaine attendues. Temps mesuré : 12 min 36 s depuis la création de la branche, attente de la fusion de T04 comprise, hors CI.

## V2 backlog (proposed, not started)

| ID | Owner | Status |
|---|---|---|
| T07 | Codex | Blocked T06 |
| T08 | Codex | Awaiting export walkthrough |
| T09 | Codex | Blocked T07/T08 |
| T10 | Codex | Blocked T09 |
| T11 | Codex | Feasibility pending |
| T12 | Codex | Blocked T07 |
| T13 | Codex | Blocked T09 |
| T14 | Codex | Blocked T07-T13 |

## Correctif · colonnes supplémentaires ignorées

Constat (28 novembre 2026) : un export de référence avec une 10e colonne personnelle, en cours de remplissage, était refusé par le message « Nombre de colonnes invalide. ». La structure a été vérifiée par l’utilisateur avec un script qui n’affiche aucune valeur. Décision humaine : ignorer ces colonnes avec un avertissement. Jusqu’à 16 colonnes supplémentaires après les neuf attendues sont acceptées, sans jamais lire leurs cellules ; chacune produit un avertissement non bloquant dans la prévisualisation ; un en-tête attendu répété reste refusé. SPEC et README sont mis à jour. Tests : 45 tests Python dont 7 nouveaux, synthétiques ; une mutation volontaire (avertissements supprimés) les fait échouer. La traduction anglaise des deux nouveaux messages sera ajoutée lors de l’intégration avec la PR #9 (T06). Revue indépendante et approbation humaine attendues.
