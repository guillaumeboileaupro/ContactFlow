# Task tracking

| ID | Owner | Estimate | Actual | Status | PR | Tests |
|---|---|---|---|---|---|---|
| T01 | Codex | 2h | 23 min 44 s | Fusionnée | [#2](https://github.com/guillaumeboileaupro/ContactFlow/pull/2) | 3 tests Python, build Angular, smoke Compose et contrôles de sécurité locaux réussis |
| T02 | Codex | 3h | Previous sessions unmeasured; current session 4 min 25 s to dependency retest | Fusionnée | [#5](https://github.com/guillaumeboileaupro/ContactFlow/pull/5) | 23 synthetic tests, Ruff and Bandit pass locally; CI verte sur e6722bb |
| T03 | Codex | 3h | 1 min 26 s measured to local checks; CI excluded | Fusionnée | [#6](https://github.com/guillaumeboileaupro/ContactFlow/pull/6) | 26 tests Python, build Angular, Ruff et Bandit réussis localement |
| T04 | Codex | 3h | 2 min 44 s measured to local checks; CI excluded | Fusionnée | [#7](https://github.com/guillaumeboileaupro/ContactFlow/pull/7) | 32 tests synthétiques, Ruff, Bandit et build Angular réussis localement |
| T05 | Claude Code | 3h | 12 min 36 s measured to local checks, T04 merge wait included; CI excluded | Fusionnée sans revue indépendante (autorisation humaine explicite) | [#8](https://github.com/guillaumeboileaupro/ContactFlow/pull/8) | 38 tests synthétiques, Ruff, Bandit, build Angular, smoke Compose et scans Trivy réussis localement |
| T06 | Claude Code | 3h | 7 min 0 s measured to local checks; CI excluded | Fusionnée sans revue indépendante (autorisation humaine explicite) | [#9](https://github.com/guillaumeboileaupro/ContactFlow/pull/9) | 50 tests Python après intégration du correctif #11 (42 à l’ouverture), dont 5 statiques (traductions, contrastes), Ruff, Bandit, build Angular, étape Docker `test`, smoke Compose, Trivy `fs` et `config` réussis localement ; recette manuelle non exécutée |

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

## T05 · Fusion

La PR #8 a été fusionnée le 25 novembre 2026 sans revue indépendante, sur autorisation humaine explicite ; CI verte sur `6eaf6cf`. Une revue indépendante a posteriori reste recommandée.

## T06 · Fusion

La PR #9 a été fusionnée le 28 novembre 2026 (`a0d4a3e`) sans revue indépendante, sur autorisation humaine explicite. Elle intégrait le correctif #11 (commit `24bc05d`) ; CI verte sur ce commit, avec 50 tests.

## État de la V1 au 28 novembre 2026

Les tâches T01 à T06 sont fusionnées. Restent ouverts :
- la [checklist de recette manuelle](docs/MANUAL_TESTS.md), non exécutée : aucun parcours n’a été vérifié dans un navigateur réel ;
- une revue indépendante a posteriori des PR #8, #9, #11, #13, #15, #16, #18, #20, #22, #24, #26, #28 et #30 : faite le 29 novembre 2026 par des agents Claude distincts (voir « Revues a posteriori »), sans remplacer la revue Codex ; les correctifs #32, #34, #36, #37, #38 et #40 ont été relus de la même façon le 6 décembre 2026 ; Codex a relu la première version de #42 et #44 (sans constat sur #44) ; #43, #45, #46 et #47 n’ont pas été relues ;
- l’import du fichier de référence comportant une colonne supplémentaire, à vérifier par l’utilisateur ;
- la vérification dans un navigateur des lignes M07 et M07b de la checklist, ajoutées avec le correctif P3.

Les trois points mineurs (P3) de la revue de T04 sont corrigés (PR #13, voir ci-dessous).

## T06 · Vérifications locales

Décision humaine : T06 est attribuée à Claude Code et l’interdiction d’automatiser un navigateur est maintenue ; les tests de bout en bout sont remplacés par la [checklist manuelle](docs/MANUAL_TESTS.md) et par des tests Python.

Interface en français et en anglais, avec persistance locale et `<html lang>` mis à jour. Les messages de l’API sont traduits côté interface, y compris les erreurs par ligne d’import. Les messages affichés suivent un changement de langue. Thèmes clair, sombre et système avec `color-scheme`. Ajouts d’accessibilité : lien d’évitement, légende de tableau, `aria-busy`, résumé annoncé, cases de 20 px, mode de couleurs forcées. La bordure des champs du thème clair a été corrigée : 2,55:1 (et environ 1,6:1 avec la couleur d’origine), désormais 4,0:1. Ajouts de documentation : [installation et exploitation](docs/INSTALL.md), checklist manuelle et générateur de classeur synthétique.

Résultats locaux : 42 tests Python, Ruff, Bandit, build Angular, étape Docker `test`, smoke Compose (projet jetable `contactflow-t06`), Trivy `fs` et `config`. Deux mutations volontaires (traduction retirée, contraste dégradé) ont fait échouer les tests statiques. Non effectuées : la recette manuelle (navigateurs, lecteur d’écran, zoom, couleurs forcées) et l’installation sous macOS ou Windows. Revue indépendante et approbation humaine attendues. Temps mesuré : 7 min 0 s, de la création de la branche aux contrôles locaux, hors CI.

## V2 backlog (proposed, not started)

| ID | Owner | Status |
|---|---|---|
| T07 | Claude Code | Fusionnée sans revue indépendante (autorisation humaine explicite) · [#15](https://github.com/guillaumeboileaupro/ContactFlow/pull/15) |
| T08 | Codex | Awaiting export walkthrough |
| T09 | Claude Code | Fusionnée sans revue indépendante (autorisation humaine explicite) · [#20](https://github.com/guillaumeboileaupro/ContactFlow/pull/20) |
| T10 | Claude Code | Fusionnée sans revue indépendante (autorisation humaine explicite) · [#24](https://github.com/guillaumeboileaupro/ContactFlow/pull/24) |
| T11 | Claude Code | Fusionnée sans revue indépendante (autorisation humaine explicite) · [#28](https://github.com/guillaumeboileaupro/ContactFlow/pull/28) |
| T12 | Claude Code | Fusionnée sans revue indépendante (autorisation humaine explicite) · [#16](https://github.com/guillaumeboileaupro/ContactFlow/pull/16) |
| T13 | Claude Code | Fusionnée sans revue indépendante (autorisation humaine explicite) · [#22](https://github.com/guillaumeboileaupro/ContactFlow/pull/22) |
| T14 | Claude Code | Passe intermédiaire fusionnée sans revue indépendante (autorisation humaine explicite) · [#26](https://github.com/guillaumeboileaupro/ContactFlow/pull/26) ; passe finale après T08 et T11 |

## Correctif · colonnes supplémentaires ignorées

Constat (28 novembre 2026) : un export de référence avec une 10e colonne personnelle, en cours de remplissage, était refusé par le message « Nombre de colonnes invalide. ». La structure a été vérifiée par l’utilisateur avec un script qui n’affiche aucune valeur. Décision humaine : ignorer ces colonnes avec un avertissement. Jusqu’à 16 colonnes supplémentaires après les neuf attendues sont acceptées, sans jamais lire leurs cellules ; chacune produit un avertissement non bloquant dans la prévisualisation ; un en-tête attendu répété reste refusé. SPEC et README sont mis à jour. Tests : 45 tests Python dont 7 nouveaux, synthétiques ; une mutation volontaire (avertissements supprimés) les fait échouer. PR #11 fusionnée le 28 novembre 2026 sans revue indépendante, sur autorisation humaine explicite ; CI verte sur `c00b75a`. Intégration dans la PR #9 : l’avertissement y est traduit et suit le thème. Un test statique vérifie qu’un motif anglais existe pour chaque message « Colonne… », et que le contraste de l’avertissement est conforme dans les deux thèmes.

## Correctif · points P3 de la revue de T04

1. Un envoi réel est enregistré même si le contact a été réimporté entre la préparation et la confirmation ; l’abonnement retiré, l’accueil déjà enregistré, la restauration et la suppression restent bloquants (restauration et suppression : comportement modifié par #32, voir « Revues a posteriori »). Le jeton n’est consommé qu’après un enregistrement réussi : une indisponibilité du stockage n’oblige plus à préparer de nouveau.
2. Plusieurs préparations peuvent être en attente (20 au plus, 30 minutes) ; la plus ancienne est évincée au-delà.
3. Les contacts déjà accueillis restent sélectionnables (suppression), mais sont exclus de la préparation du message, avec une indication ; le serveur continue de refuser toute préparation qui les inclurait.

Tests : 53 tests Python, dont 3 de régression qui échouent sur le code précédent ; build Angular réussi. README et checklist (M07, M07b) mis à jour. PR #13 fusionnée le 28 novembre 2026 (`32fe875`) sans revue indépendante, sur autorisation humaine explicite ; CI verte sur `25226a8`, avec 53 tests.

## T07 · Vérifications locales

Décision humaine (28 novembre 2026) : T07 est attribuée à Claude Code et construite sur une hypothèse de format documentée dans `SPEC.md`, faute d’export CSV réel examiné (T08). Le module `backend/csv_import.py` produit les mêmes lignes que l’import XLSX : validation des en-têtes et des lignes mise en commun dans `imports.py`, même règle pour les colonnes supplémentaires, même import transactionnel et additif (aucune suppression sur absence), persistance des désinscriptions. UTF-8 seul (BOM toléré), séparateur `;` ou `,` détecté sans ambiguïté, guillemets stricts, NUL refusé, 4 096 caractères au plus par champ, 10 000 lignes au plus. Le jeton de prévisualisation est lié au contenu et au type du fichier. L’interface accepte `.csv`, et les nouveaux messages sont traduits.

Résultats locaux : 67 tests Python, dont 14 CSV ; un CSV et un XLSX de mêmes lignes produisent un résultat identique. Deux mutations volontaires (BOM non géré, mode strict retiré) font échouer les tests. Ruff, Bandit et build Angular réussis. Non vérifié : un export CSV réel (T08) et le parcours dans un navigateur (M03b). L’idempotence (réimport sans nouvelle ligne d’historique) relève de T09. Temps mesuré : 4 min 5 s de la création de la branche à la documentation, hors CI.

## T07 · Fusion

PR #15 fusionnée le 28 novembre 2026 (`76cdb5b`) sans revue indépendante, sur autorisation humaine explicite ; CI verte sur `e229d02`, avec 67 tests.

## T12 · Vérifications locales

Décision humaine (28 novembre 2026) : T12 est attribuée à Claude Code. `tests/test_history_guarantees.py` vérifie, par l’API HTTP et pour les deux formats (XLSX puis CSV, CSV puis XLSX, CSV puis CSV) :
- persistance de la désinscription ;
- accumulation de l’historique, avec affichage de la dernière version ;
- maintien d’un accueil enregistré après réimport, et refus des doublons ;
- fusion des variantes de casse, avec refus en cas de consentement contradictoire dans un même fichier ;
- enregistrement d’un envoi après réimport, mais refus si l’abonnement a été retiré entre-temps ;
- maintien de la désinscription et de l’accueil d’un contact supprimé puis réimporté ;
- absence de modification d’un contact absent d’un fichier ultérieur.

Aucune anomalie trouvée : les garanties existantes tiennent pour le CSV. Deux mutations volontaires (désinscription non persistante, contrôle d’accueil retiré) font échouer 3 puis 5 des 17 tests.

Écart ouvert, décision humaine requise : R06 prévoit qu’une désinscription persiste « jusqu’à vérification explicite », mais aucune action ne permet de la lever après vérification. Aujourd’hui, une désinscription est définitive, sauf suppression puis réimport, qui la conserve aussi. Il faut décider si une levée manuelle, confirmée et tracée, doit être ajoutée.

Résultats locaux : 84 tests Python, Ruff et Bandit réussis. Temps mesuré : 57 s, de la création de la branche à la documentation, hors CI.

## T12 · Fusion

PR #16 fusionnée le 28 novembre 2026 (`97b856a`) sans revue indépendante, sur autorisation humaine explicite ; CI verte sur `ae33267`, avec 84 tests.

## État de la V2 au 28 novembre 2026

- Terminées : T07 (import CSV, sur hypothèse de format) et T12 (tests de garanties).
- En attente d’une action humaine :
  - T08 : confirmer le format CSV sur un export réel, avec `.test-tmp/csv_structure.py` ;
  - ~~T11 : vérifier les capacités officielles de Proton Free~~ : fusionnée (PR #28) ;
  - ~~décider d’une levée manuelle des désinscriptions (écart R06)~~ : ajoutée (PR #18).
- T09 : construite sur une hypothèse (boîte de dépôt, confirmation humaine obligatoire), à confirmer avec T08.
- T13 (tableau de bord des imports) : fusionnée (PR #22).
- T10 (faisabilité MCP locale) : fusionnée (PR #24). Décisions humaines en attente : IA distante (R13), maintien du prototype, jeton local pour les points d’accès de données.
- Bloquée : T14, en attente de T08, et des décisions des études T10 et T11.

## R06 · Levée manuelle des désinscriptions

Décision humaine (29 novembre 2026) : ajouter la levée manuelle. `POST /api/contacts/opt-out/lift` agit sur un seul contact désinscrit, avec confirmation explicite et motif choisi dans une liste fermée (pas de texte libre). Chaque levée est tracée dans `opt_out_lifts` (migration v4) et s’affiche dans le répertoire. Fonctionnement prudent : le contact reste non autorisé jusqu’au prochain import « Oui », et un « Non » ultérieur le désinscrit de nouveau. Une restauration antérieure rétablit la désinscription, et une suppression efface les levées. Les sauvegardes v3 sont migrées à la restauration. Interface : badge « Désinscrit », bouton « Lever… », panneau de confirmation avec gestion du focus et fermeture par Échap, textes traduits.

Résultats locaux : 91 tests Python, dont 7 nouveaux. Une mutation volontaire (levée qui rend le contact autorisé immédiatement) en fait échouer 2. Ruff et build Angular réussis. Non vérifié : parcours dans un navigateur (M13b). Temps mesuré : 3 min 31 s jusqu’aux tests, hors documentation et CI. PR #18 fusionnée le 29 novembre 2026 (`ec4d641`) sans revue indépendante, sur autorisation humaine explicite ; CI verte sur `6a31565`, avec 91 tests.

## T09 · Vérifications locales

Décision humaine (29 novembre 2026) : T09 est attribuée à Claude Code et construite sur une hypothèse. Les fichiers sont déposés à la main dans `inbox/`, monté en lecture seule. Une analyse planifiée (au démarrage, puis toutes les 300 s) valide sans importer, et l’import exige une prévisualisation puis une confirmation humaine sur un fichier inchangé.
- Idempotence : empreinte SHA-256 des fichiers importés (`import_files`, migration v5, ni nom ni contenu) et aucune ligne d’historique ajoutée pour un contact inchangé.
- Reprise : un fichier illisible est réessayé à l’analyse suivante, et un stockage indisponible à la confirmation laisse le jeton valide.
- Journaux : agrégats seulement, activés en production (`configure_logging`).
- Liste des fichiers : 50 au plus, liens symboliques et fichiers cachés ignorés.

Résultats locaux : 100 tests Python, dont 9 pour la boîte de dépôt. Les échecs de lecture sont simulés, car les tests Docker tournent en root, ce qui rend `chmod` inopérant. Deux mutations volontaires (contrôle de fichier inchangé retiré, idempotence retirée) font chacune échouer un test. Ruff, Bandit (sans exception), build Angular, étape Docker `test` et smoke Compose réussis. Dans le conteneur : CSV synthétique détecté valide, écriture refusée (« Read-only file system »), journal agrégé visible. Non vérifié : parcours dans un navigateur (M13c) et procédure d’export réelle (T08). Temps mesuré : 8 min 34 s jusqu’aux vérifications Docker, hors documentation et CI. PR #20 fusionnée le 29 novembre 2026 (`c2c9fa2`) sans revue indépendante, sur autorisation humaine explicite ; CI verte sur `dafb000`, avec 100 tests.

## T13 · Vérifications locales

Décision humaine (29 novembre 2026) : T13 est attribuée à Claude Code. `GET /api/import/status` renvoie uniquement des agrégats :
- disponibilité du stockage ;
- nombre d’imports par source ;
- dernier import réussi et dernière synchronisation depuis la boîte de dépôt (date UTC avec décalage, format, source, nombre de lignes) ;
- pour la boîte : date de la dernière analyse, erreur de dossier, fichiers par état, erreurs de lignes, fichiers à confirmer et déjà importés.

Aucun nom de fichier, aucune empreinte, aucune valeur de contact. L’interface ajoute la section « État des imports », traduite et mise à jour après chaque opération.

Résultats locaux : 103 tests Python, dont 3 nouveaux. Une mutation volontaire (noms de fichiers ajoutés à la réponse) fait échouer le test de confidentialité. Ruff, Bandit et build Angular réussis. Non vérifié : parcours dans un navigateur (M13d). Temps mesuré : 2 min 38 s jusqu’aux tests, hors documentation et CI. PR #22 fusionnée le 29 novembre 2026 (`d82edb1`) sans revue indépendante, sur autorisation humaine explicite ; CI verte sur `79d024a`, avec 103 tests.

## T10 · Vérifications locales

Décision humaine (29 novembre 2026) : T10 est attribuée à Claude Code. Conclusion : c’est faisable dans le périmètre (voir `docs/MCP_FEASIBILITY.md`). Prototype `tools/mcp_status.py` : bibliothèque standard seulement, transport stdio (aucun port), deux outils sans argument en lecture seule, adresse loopback imposée, réponse reconstruite à partir d’une liste fermée. Aucun outil de liste de contacts, d’import ni d’envoi.

Résultats locaux :
- 112 tests Python, dont 9 MCP : API réelle, liste fermée, erreurs de protocole, refus d’une adresse distante, transport stdio de bout en bout.
- Une mutation volontaire (réponse brute) fait échouer le test de confidentialité.
- Ruff, Bandit sans exception (`urlopen` remplacé par `http.client`) et étape Docker `test` réussis ; Ruff et Bandit couvrent désormais `tools/`.
- L’exemple documenté fonctionne contre l’application en conteneur.

Non vérifié : un client MCP réel (M15). Les révisions du protocole ont été reprises de mémoire.

Décisions humaines requises :
- usage avec une IA distante (R13) ;
- adoption du prototype comme outil maintenu ;
- jeton local pour les points d’accès de données.

Temps mesuré : 2 min 26 s jusqu’aux tests, hors étude et CI. PR #24 fusionnée le 29 novembre 2026 (`4de8b28`) sans revue indépendante, sur autorisation humaine explicite ; CI verte sur `08975ef`, avec 112 tests.

## T14 · Passe intermédiaire (auto-revue, 29 novembre 2026)

Décision humaine : faire une passe intermédiaire sur l’état fusionné (T07, T09, T10, T12, T13, R06) avant T08 et T11. Il s’agit d’une **auto-revue** : tout le code V2 examiné a été écrit par Claude Code. Elle ne remplace pas la revue indépendante a posteriori des PR concernées. La passe finale reste à faire après T08 et T11.

| ID | Gravité | Constat | Correction | Test de régression |
|---|---|---|---|---|
| F1 | P1 (confidentialité) | La boîte de dépôt par défaut (`./inbox`) se trouvait dans le dépôt : des exports réels y auraient côtoyé le répertoire de travail lu par les outils et les agents (contraire à `SECURITY.md` et `AGENTS.md`). | Valeur par défaut `~/ContactFlow-inbox`, hors du dépôt ; `inbox/.gitkeep` supprimé ; documentation et `SECURITY.md` mis à jour. | `test_compose_inbox_default_is_outside_the_repository` |
| F2 | P2 | Une exception inattendue lors de l’analyse d’un fichier arrêtait toute l’analyse, et `logger.exception` aurait journalisé une trace avec des chemins. Reproduit par une sonde : aucun fichier listé. | Échec isolé par fichier (marqué invalide) ; seul le type d’exception est journalisé. | `test_one_failing_file_does_not_stop_the_scan` |
| F3 | P3 | Jetons de prévisualisation de la boîte de dépôt non plafonnés. | Plafond de 20, le plus ancien étant évincé. | `test_preview_tokens_are_capped` |
| F4 | P3 (doc) | `INSTALL.md` indiquait le schéma « version 3 ». | Corrigé en version 5. | — |
| F5 | P3 | `/health` répondait 500 pour une base d’une version plus récente. | Réponse 503 ; base inchangée. | `test_health_reports_unavailable_for_a_newer_database` |

Les quatre tests de régression échouent sur le code précédent.

Contrôlé sans constat :
- import CSV : encodage, guillemets stricts, limites, lien du jeton au type ;
- levée R06 : prudente et tracée, effacée à la suppression ;
- restauration : tables v4 et v5, désinscriptions conservées ;
- idempotence de `save_import` ;
- `/api/import/status` : agrégats seulement ;
- MCP : liste fermée, loopback, stdio ;
- boîte de dépôt : refus des noms hors liste et des liens symboliques, lecture seule effective ;
- Bandit sans exception, Trivy `fs` et `config`, smoke Compose.

Non contrôlé : parcours dans un navigateur (checklist), client MCP réel, export réel (T08), Proton (T11).

Recommandation : un fichier d’export réel se trouve actuellement dans `data/`, dans le dépôt. Il est ignoré par Git, mais présent dans le répertoire de travail. Le déplacer hors du dépôt, par exemple dans `~/ContactFlow-inbox`.

Résultats locaux : 116 tests Python, Ruff, Bandit, build Angular, étape Docker `test`, smoke Compose (boîte de recette dans `.test-tmp`), Trivy `fs` et `config`. Temps mesuré : 2 min 34 s jusqu’aux corrections et tests, hors vérifications finales et CI. PR #26 fusionnée le 29 novembre 2026 (`97e8deb`) sans revue indépendante, sur autorisation humaine explicite ; CI verte sur `e819df5`, avec 116 tests.

Actions utilisateur requises après cette fusion :
- créer `~/ContactFlow-inbox` (`mkdir -m 755 ~/ContactFlow-inbox`) ;
- déplacer l’export réel hors de `data/` ;
- redémarrer l’application pour monter le nouvel emplacement.

## T11 · Vérification Proton Mail Free

Décision humaine (29 novembre 2026) : T11 est attribuée à Claude Code. Vérification sur les pages d’aide officielles de Proton, sans date de mise à jour affichée, donc à revérifier avant toute décision.
- Constats pour l’offre Free : ni Bridge, ni jetons SMTP (réservés aux offres payantes avec domaine personnalisé), ni API publique d’envoi documentée.
- Limites de l’offre Free : 50 envois par heure et 150 par jour ; chaque destinataire (À, Cc, Cci) compte ; limites possiblement plus basses pour un compte récent ; blocage possible jusqu’à 48 heures.
- Conclusion : le flux manuel est conservé, comme l’exigent `AGENTS.md`, R08 et R17.
- Modification : la note sur la limite de destinataires rappelle ces plafonds, en français et en anglais. La limite par défaut, 50, correspond déjà au plafond horaire.

Décision humaine (29 novembre 2026) : le plafond du serveur passe de 500 à 50 destinataires (`MAX_RECIPIENTS`) et le champ de l’interface est borné de 1 à 50. Test de régression `test_recipient_cap_matches_proton_free_hourly_limit` (renommé `test_per_message_recipient_cap_is_50` par #40) : 50 destinataires acceptés, 51 refusés. PR #30 fusionnée le 29 novembre 2026 (`c7b6d28`) sans revue indépendante, sur autorisation humaine explicite ; CI verte sur `904aa3d`, avec 117 tests.

Non vérifié : comportement réel d’un compte Proton (aucun accès à un compte, à juste titre). Résultats locaux : 116 tests Python (dont le test de couverture des traductions) et build Angular réussis. PR #28 fusionnée le 29 novembre 2026 (`1b47c8a`) sans revue indépendante, sur autorisation humaine explicite ; CI verte sur `57f77ec`.

## Revues a posteriori (29 novembre 2026)

Quatre agents Claude au contexte vierge, distincts de l’auteur mais du même modèle, ont relu les 13 PR fusionnées sans revue, en lecture seule et sur données synthétiques. Chaque constat a été reproduit par l’auteur avant publication. Ces revues ne remplacent pas la revue Codex exigée par `AGENTS.md`. Les avis sont publiés en commentaire sur chaque PR.

- Approuvées : #8, #9, #11, #18, #26, #28, #30 (points P3 seulement).
- Changements demandés (aucun P0 ni P1, 9 P2) :
  - #13 : deux P2, corrigés par #32 ;
  - #15 : le test « jeton lié au type » passerait même sans cette liaison ;
  - #16 : un fichier contenant deux fois la même adresse n’est pas idempotent (l’historique passe de 2 à 4 puis à 6) ;
  - #20 : une FIFO substituée après l’analyse bloque le serveur ;
  - #22 : l’état de la boîte de dépôt reste périmé après un envoi de fichier, une restauration ou une suppression ;
  - #24 : un type inattendu arrête le serveur MCP ; la garantie « aucun nom de fichier » est surévaluée ; la version 2025-03-26 est annoncée sans prise en charge des lots.
- P3 relevé sur #8, proposé en P2 : une restauration accepte un contact à la fois désinscrit et éligible (sauvegarde fabriquée, phrase secrète requise).

Tous les P2 sont corrigés : #13 par #32, #15, #16 et #8 par #36, #20 et #22 par #37, #24 par #38 (voir les sections ci-dessous). Les P3 sont corrigés par #40.

## Correctif #32 · enregistrement des accueils envoyés

- Le jeton d’enregistrement est lié aux adresses mises en Cci, et non plus aux identifiants et à un compteur global : supprimer ou restaurer d’autres contacts n’annule plus l’enregistrement d’un message envoyé. Une adresse supprimée depuis est ignorée. L’abonnement retiré et l’accueil déjà enregistré restent bloquants.
- Interface : le message préparé survit aux actualisations, aux imports et aux restaurations, jusqu’à « J’ai envoyé ce message » ou « Abandonner ce message ». La sélection est verrouillée pendant ce temps. Les copies ne créent plus de nouveau jeton.
- Tests : 4 tests de régression côté serveur, plus une vérification statique de l’interface ; tous échouent sur le code précédent. Le test qui verrouillait l’ancien comportement a été mis à jour. Ligne M07c ajoutée à la checklist.
- Limites : un rechargement de la page perd encore le message préparé ; le comportement à l’écran n’a été vérifié que par lecture du code.

Résultats : étape Docker `test` verte (122 tests, Ruff, Bandit) et build Angular réussi. Temps mesuré : 5 min 37 s. PR #32 fusionnée le 2 décembre 2026 (`296fd26`) sans revue indépendante, sur autorisation humaine explicite ; CI verte sur la tête de branche.

PR docs #33 fusionnée le 6 décembre 2026 (`879b6bd`).

## Correctif #34 · audit npm et image d’exécution

- La CI de #33 échouait à l’audit npm (`--audit-level=high`) : `cross-spawn` 7.0.6 (critique) et `tar` 7.5.23 (élevé). `cross-spawn` passe en 7.1.2 et `tar` est forcé en 8.1.0 par `overrides` dans `frontend/package.json`, car même le dernier `pacote` exige `tar` ^7. Le seuil d’audit n’a pas été abaissé.
- Restent 10 alertes modérées (`glob`, `minimatch`), qui demandent Angular CLI 22.
- Le scan Trivy de l’image a ensuite relevé 7 vulnérabilités élevées dans Alpine (`busybox`, `ssl_client`, OpenSSL). Le Dockerfile installe les versions corrigées ; ces versions épinglées sont à retirer quand l’image de base sera reconstruite.

Temps mesuré : 4 min 19 s pour la partie npm (partie Trivy non chronométrée). PR #34 fusionnée le 2 décembre 2026 (`b1087dc`) sans revue indépendante, sur autorisation humaine explicite ; CI verte sur `cf037d1`.

## Correctif #36 · idempotence des imports et contenu des sauvegardes

- Revue de #16 : pour une adresse présente plusieurs fois dans un même fichier, seule la dernière ligne entre dans l’historique et le contact n’est compté qu’une fois. Un refus n’importe où dans le fichier l’emporte. Réimporter le même fichier ne change plus rien.
- Revue de #15 : le test de liaison du jeton au type de fichier échoue désormais si cette liaison est retirée.
- Revue de #8 : une restauration refuse un contenu incohérent (contact désinscrit mais éligible, adresse invalide, date sans fuseau) avec « Sauvegarde incohérente. ».

Tests de régression, tous en échec sur le code précédent. Étape Docker `test` : 128 tests, Ruff et Bandit. Temps mesuré : 3 min 33 s. PR #36 fusionnée le 6 décembre 2026 (`899555a`) sans revue indépendante, sur autorisation humaine explicite ; CI verte sur `d409c51`.

## Correctif #37 · fichiers spéciaux et état de la boîte de dépôt

- Revue de #20 : un fichier qui n’est pas un fichier ordinaire (FIFO, périphérique) est refusé immédiatement, sans bloquer ; la lecture se fait hors de la boucle d’événements. Le cache d’analyse tient compte de l’inode et de la date de changement : un fichier réécrit sur place, même avec sa date de modification restaurée, est réanalysé.
- Revue de #22 : l’état « déjà importé » est recalculé à chaque consultation de l’état et de la liste, donc juste après un envoi de fichier, une restauration ou une suppression.

4 tests de régression, tous en échec sur le code précédent (le test FIFO bloque). Étape Docker `test` : 132 tests, Ruff et Bandit. Temps mesuré : 7 min 39 s. PR #37 fusionnée le 6 décembre 2026 (`2f642cd`) sans revue indépendante, sur autorisation humaine explicite ; CI verte sur `e78f442`.

## Correctif #38 · robustesse du serveur MCP

- Revue de #24 : une valeur de type inattendu renvoyée par l’API devient `null` au lieu d’arrêter le serveur. Les dates ne passent que si elles sont au format ISO 8601 strict, donc aucun texte libre (nom de fichier, adresse) ne peut sortir. La révision 2025-03-26 n’est plus proposée, car elle impose les lots JSON-RPC.
- Points P3 traités : réponses du client ignorées ; `id` nul ou booléen et méthode absente refusés ; lignes limitées à 64 Kio ; port, paramètres et identifiant vérifiés au démarrage ; refus d’un certificat auto-signé documenté.
- Limite : toujours pas vérifié avec un vrai client MCP (ligne M15).

15 nouveaux cas de test, tous en échec sur le code précédent. 152 tests Python, Ruff et Bandit réussis localement. Temps mesuré : 2 min. PR #38 fusionnée le 6 décembre 2026 (`11ad081`) sans revue indépendante, sur autorisation humaine explicite ; CI verte sur `3e465a4`.

PR docs #39 fusionnée le 6 décembre 2026 (`32f6b12`).

## Correctif #40 · points P3 des revues a posteriori

- **Import CSV (#15) :** « Ligne N » désigne la première ligne physique de l’enregistrement. Seules les neuf valeurs lues sont soumises à la limite de longueur. Un séparateur final dans l’en-tête n’est plus une colonne sans titre, mais une valeur placée sous ce titre vide reste refusée.
- **Boîte de dépôt (#20, #22) :** tests ajoutés pour un jeton expiré, un nom contenant `../`, un lien symbolique substitué après l’analyse et un stockage indisponible à la confirmation. Les compteurs sont libellés « fichiers distincts importés », classés selon la source de leur dernier import.
- **Compose :** sans `HOME` ni `CONTACTFLOW_INBOX_DIR`, Compose s’arrête avec un message au lieu de monter `/ContactFlow-inbox`.
- **Accessibilité (#9) :** la bordure du bouton de suppression atteint un contraste de 3:1 dans les deux thèmes, et la paire est testée. Aucune traduction ne peut être vide. Les 15 zones d’annonce restent dans la page ; seul leur contenu change.
- **Sauvegarde (#8) :** scrypt s’exécute hors de la boucle d’événements, à la sauvegarde comme à la restauration.
- **Message d’accueil (#13, #30) :**
  - un contact ne peut figurer que dans un seul message en attente ;
  - « Abandonner ce message » libère le verrou côté serveur (`POST /api/manual-mail/discard`) ;
  - au-delà de 20 messages en attente, une nouvelle préparation est refusée au lieu d’évincer la plus ancienne ;
  - au-delà de 50 destinataires, le message d’erreur est explicite ;
  - le plafond de 50 est documenté comme une limite par message : le rythme horaire n’est pas contrôlé.
- **Documentation Proton (#28) :** l’attente d’une heure et le blocage anti-spam discrétionnaire de 48 heures sont distingués. L’absence d’API publique d’envoi cite les pages consultées.
- **Changement de comportement :** après un rechargement de la page, les contacts du message préparé restent verrouillés jusqu’à l’expiration de la préparation (30 minutes).
- **Non vérifié :** les annonces avec une vraie technologie d’assistance.

Les tests des correctifs échouent sur le code précédent ; les tests ajoutés sur la boîte de dépôt couvrent un comportement existant. 163 tests Python ; étape Docker `test` (pytest, Ruff, Bandit) et build Angular réussis. Temps mesuré : 12 min. PR #40 fusionnée le 6 décembre 2026 (`238a741`) sans revue indépendante, sur autorisation humaine explicite ; CI verte sur `444f07c`.

## Exception en cours · paquets Alpine épinglés

Le 18 décembre 2026, le build de l’image échouait sur `main` : Alpine avait remplacé cinq des révisions épinglées le 13 décembre. Comme prévu, le digest de `python:3.12-alpine` a été mis à jour (Alpine 3.25.1, Python 3.12.16), ce qui a rendu inutiles les épinglages de `krb5-libs`, OpenSSL et des anciennes révisions. La nouvelle base présente déjà quatre alertes élevées, corrigées dans le dépôt Alpine : le Dockerfile épingle donc `busybox`, `busybox-binsh` et `ssl_client` 1.38.0-r13 (CVE-2026-124747), ainsi que `sqlite-libs` 3.54.1-r1 (CVE-2026-119586). Échéance : la prochaine mise à jour du digest, ou le 31 janvier 2027 au plus tard. Si une version épinglée disparaît, il faut mettre à jour le digest et retirer les épinglages devenus inutiles, sans abaisser le seuil du scan.

Décision possible : remplacer les versions exactes par `apk upgrade --no-cache`. Le build ne casserait plus à chaque nouvelle révision, et Trivy continuerait de bloquer les alertes ; en contrepartie, l’image ne serait plus reproductible à l’identique.

## Revues a posteriori des correctifs (6 décembre 2026)

Trois agents Claude au contexte vierge, distincts de l’auteur mais du même modèle, ont relu #32, #34, #36, #37, #38 et #40. Les avis sont publiés sur chaque PR et ne remplacent pas la revue Codex.

- Approuvées : #36 (aucun constat), #34 et #37 (points P3).
- Changements demandés : #32 (un P1), #40 (un P2), corrigés par #42 ; #38 (trois P2), corrigés par `fix/mcp-stdio`.

PR docs #41 fusionnée le 6 décembre 2026 (`cb18532`).

## Correctif #42 · enregistrement des envois et reprise d’un message

- P1 de #32 : un abonnement retiré après la préparation ne bloque plus l’enregistrement du lot. L’accueil est enregistré pour chaque adresse mise en Cci qui existe encore ; le contact reste exclu de toute nouvelle préparation.
- P2 de #40 : après un rechargement de la page dans le même onglet, le message en attente est repris (`POST /api/manual-mail/resume`). Seul le jeton est conservé dans l’onglet.
- P2 relevé par Codex sur #42 : un échec passager de la reprise n’efface plus le jeton.
- Limite : si l’abonnement est retiré et que la préparation expire avant l’enregistrement, l’envoi ne peut plus être enregistré.
- Non vérifié : le parcours dans un navigateur (M07c, M07d).

165 tests. PR #42 fusionnée le 13 décembre 2026 (`8a22a24`) sans revue indépendante de la version finale, sur autorisation humaine explicite ; CI verte sur `3140a8e`.

## Correctif #43 · SQLite et stockage des artefacts

- `sqlite-libs` 3.54.1-r0 dans l’image d’exécution et échéance des paquets épinglés (voir « Exception en cours »).
- Quota de stockage des artefacts atteint : image publiée depuis `main` seulement et conservée 7 jours ; 87 anciennes archives supprimées avec accord humain.
- Sur `main` (`8a22a24`), tous les contrôles ont réussi, mais la publication de l’image a échoué sur le quota (voir « État de la CI de `main` »).

PR #43 fusionnée le 13 décembre 2026 (`0df33b9`) sans revue indépendante, sur autorisation humaine explicite ; CI verte sur `7dccd4f`.

## Correctif #45 · image de base

Relancée le 18 décembre 2026, la CI de `main` échouait au build : des révisions Alpine épinglées avaient disparu. Digest de l’image de base mis à jour et nouvelles versions épinglées (voir « Exception en cours »). Trivy sans alerte élevée ou critique, tests sous Python 3.12.16 et démarrage vérifiés localement. PR #45 fusionnée le 18 décembre 2026 (`697ac52`) sans revue indépendante, sur autorisation humaine explicite ; CI verte sur `8889120`.

## Correctif #44 · points restants des revues

- Serveur MCP (#38) : un JSON trop imbriqué, un UTF-8 invalide ou un identifiant non encodable n’arrêtent plus le serveur. La limite de 64 Kio porte sur des octets. Un message sans `id` ni méthode reçoit une erreur.
- Boîte de dépôt (#37) : deux confirmations simultanées ne peuvent plus utiliser le même jeton ; il est rendu si l’import échoue. Un test vérifie que la lecture se fait hors de la boucle d’événements.
- `SECURITY.md` (#34) : la portée de l’exception `tar` 8 est corrigée.
- Constat P3 de #37 écarté : la mise à jour de l’état « déjà importé » n’a pas de course avec l’analyse, car `SecureStorage.open()` garde un verrou exclusif pendant toute la lecture et la mise à jour.
- Non vérifié : un vrai client MCP (M15).

173 tests ; huit cas échouent sur le code précédent. Codex l’a relue sans constat. Conflit avec #45 dans `SECURITY.md` et `TODO.md` résolu en gardant les deux modifications. PR #44 fusionnée le 18 décembre 2026 (`57f2bc8`) sans revue indépendante complète, sur autorisation humaine explicite ; CI verte sur `56e8c00`.

## État de la CI de `main` (18 décembre 2026)

Sur `57f2bc8`, tous les contrôles réussissent (tests, audits, build, démarrage, scans Trivy). Seule la publication de l’image échoue : « Artifact storage quota has been hit ». Il ne reste pourtant qu’environ 50 Mo d’artefacts sur les trois dépôts du compte, et les 87 anciennes archives ont été supprimées le 13 décembre. Hypothèse non vérifiée (le jeton `gh` n’a pas accès à la facturation) : le quota gratuit se mesure en moyenne sur le mois, et les 2,3 Go conservés jusqu’au 13 décembre l’ont épuisé pour décembre.

À faire : consulter la page Billing de GitHub (Actions et Storage), puis relancer la CI de `main` début janvier 2027 ou après avoir fixé un budget. En attendant, l’image se construit localement (`docker compose up --build`).

## Reste à faire au 18 décembre 2026

Aucun correctif connu n’est en attente. Restent :
- ~~optionnel : passer à Angular 22~~ : fait par #47 (voir ci-dessous) ;
- T08 : réponses humaines sur l’export réel, puis passe finale de T14 ;
- checklist manuelle dans un navigateur, notamment M07c, M07d et M15 (vrai client MCP) ;
- les trois décisions de T10 sur le serveur MCP ;
- choix entre versions Alpine épinglées et `apk upgrade` (voir « Exception en cours ») ;
- créer `~/ContactFlow-inbox` et sortir l’export réel de `data/` ;
- la revue Codex des PR fusionnées sans revue.

## Mise à jour Angular 22 (#47)

- Angular 22.3 (CLI et build 22.3.2, cœur 22.3.4) et TypeScript 6.0.3, via `ng update` dans le conteneur Node 22 de la CI.
- Migrations automatiques : une seule s’applique au code. Le composant déclare `ChangeDetectionStrategy.Eager`, pour garder le comportement de détection des changements d’Angular 21. La migration qui masquait deux diagnostics de modèle n’a pas été conservée : le build passe sans eux.
- Angular CLI 22 ne dépend plus de `pacote` : l’override `tar` 8.1.0 est retiré, et `npm audit` ne signale plus aucune alerte, modérées comprises.
- Angular 22 exige Node 22.22.3 ou plus récent : le build local doit passer par Docker ou par Node 22 (`frontend/node_modules` a été réinstallé dans le conteneur).
- Vérifié localement : 173 tests, étape Docker `test`, audit npm, démarrage avec `/health` et page servie, Trivy `fs` sans alerte. Non vérifié : l’interface dans un navigateur ; la checklist manuelle est d’autant plus utile après ce changement de version majeure.

Temps mesuré : 8 min, hors CI. PR #47 fusionnée le 18 décembre 2026 (`ee66d51`) sans revue indépendante, sur autorisation humaine explicite ; CI verte sur `3ba6ffa`. PR docs #46 fusionnée le même jour (`5108dbe`).

Sur `main` (`ee66d51`), tous les contrôles réussissent, audit npm et scans Trivy compris ; seule la publication de l’image échoue encore sur le quota de stockage (voir « État de la CI de `main` »).
