# ContactFlow

![ContactFlow](frontend/src/assets/logo.svg)

Application locale mono-utilisateur de gestion des contacts et de préparation de communications administratives. Le socle T01 réunit Angular, FastAPI et SQLite. Le projet prévoit un envoi manuel dans Proton webmail.

## Démarrage

Prérequis locaux. Docker Engine 28 ou ultérieur et Docker Compose v2 avec prise en charge de `up --wait`.

```sh
docker compose up --build --wait
curl --fail http://127.0.0.1:8080/health
docker compose down
```

L’interface s’ouvre sur [127.0.0.1:8080](http://127.0.0.1:8080/). Angular et l’API partagent cette origine. `GET /health` répond `200` si SQLite est disponible et `503` si la vérification échoue. Le volume Docker conserve le fichier SQLite de socle entre les démarrages. `CONTACTFLOW_PORT` permet de changer le port hôte tout en gardant l’écoute sur `127.0.0.1`.

## Vérification de T01

Le build Docker utilise les verrous `frontend/package-lock.json` et `uv.lock`, ainsi que des images de base épinglées par empreinte. Le test Compose s’exécute avec un projet jetable et un port loopback alloué par Docker.

```sh
docker build --target test .
export COMPOSE_PROJECT_NAME=contactflow-t01-smoke CONTACTFLOW_PORT=0
docker compose up --build --wait
python3 tests/smoke.py
docker compose down --volumes
```

Le workflow GitHub Actions vérifie les PR vers `main` et les commits sur `main`. Il compile Angular, teste et analyse Python, audite les dépendances npm, démarre l’image et vérifie le service via HTTP. Trivy contrôle les secrets, les dépendances verrouillées et l’image. Les seuils de sécurité bloquent les alertes élevées ou critiques. Après réussite des contrôles, le workflow joint l’image Linux amd64 dans l’artefact `contactflow-image`. Après extraction de l’artefact, charger l’image et la démarrer avec le fichier Compose de la même révision.

```sh
docker load --input contactflow.tar
docker compose -p contactflow-ci up --no-build --pull never --wait
```

Utiliser uniquement des données synthétiques à ce stade. Le schéma métier et les migrations sont prévus dans T02. Les contrôles de sauvegarde, de restauration et de suppression sont prévus dans T05.
