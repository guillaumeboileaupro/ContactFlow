# Task tracking

| ID | Owner | Estimate | Actual | Status | PR | Tests |
|---|---|---|---|---|---|---|
| T01 | Codex | 2h | 23 min 44 s | En revue | [#2](https://github.com/guillaumeboileaupro/ContactFlow/pull/2) | 3 tests Python, build Angular, smoke Compose et contrôles de sécurité locaux réussis |
| T02 | Codex | 3h | Earlier sessions unmeasured; 34 s for current pass | In progress | [#5](https://github.com/guillaumeboileaupro/ContactFlow/pull/5) | 16 synthetic tests, Ruff and Bandit pass locally; encrypted storage not implemented |
| T03 | Codex | 3h | | Blocked T02 | | Pending |
| T04 | Codex | 3h | | Blocked T03 | | Pending |
| T05 | Codex | 3h | | Blocked T04 | | Pending |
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

## T02 · Work in progress

The XLSX parser, migration and preview/confirm prototype are not registered in the application. Local synthetic tests cover 500 rows, malformed headers, formulas, macros, excessive dimensions, duplicate consent, rollback and preview tokens. Sixteen tests passed locally; Ruff and Bandit passed. CI has not run for these uncommitted changes. Encrypted storage and local automatic key management remain unresolved; do not activate the import or use real contact data until both are implemented and verified. Time in earlier sessions was not measured; the current pass took 34 seconds up to the local checks. Draft PR #5 was opened.
