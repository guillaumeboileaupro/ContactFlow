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

L’interface s’ouvre sur [127.0.0.1:8080](http://127.0.0.1:8080/). Angular et l’API partagent cette origine. `GET /health` répond `200` si SQLite est disponible et `503` si la vérification échoue. Le volume `contactflow-data` conserve un instantané SQLite chiffré entre les démarrages ; le volume distinct `contactflow-key` conserve sa clé. `CONTACTFLOW_PORT` permet de changer le port hôte tout en gardant l’écoute sur `127.0.0.1`.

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

## Import et stockage sécurisé

L’API accepte les neuf colonnes définies dans `SPEC.md`. Un classeur XLSX est envoyé à `POST /api/import/preview` comme corps brut, avec son type MIME XLSX et un en-tête `Origin` correspondant à l’origine locale. Une prévisualisation valide retourne un jeton à usage unique ; `POST /api/import/confirm` reçoit le même fichier et ce jeton dans `X-ContactFlow-Preview`. La prévisualisation ne modifie pas les contacts. Les erreurs empêchent la confirmation. Les dimensions XLSX sont confrontées aux coordonnées réelles des cellules ; un classeur incohérent est rejeté sans importer de lignes. L’interface permet de choisir un classeur, de consulter la prévisualisation et de confirmer l’import.

SQLite fonctionne en mémoire ; son instantané est chiffré avec AES-256-GCM par la bibliothèque `cryptography` avant toute écriture. Une clé aléatoire est créée automatiquement avec les permissions 0600 dans le volume de clé, séparé du volume de données. L’application refuse l’accès si une base existe et que sa clé est absente, invalide ou incorrecte. Ne supprimez pas le volume de clé : sans elle, les données chiffrées sont irrécupérables. `docker compose down --volumes` supprime les deux volumes ; la commande de vérification ci-dessus doit uniquement viser un projet de test jetable.

Les deux volumes restent accessibles à l’administrateur de la machine ; un vol qui emporte à la fois les données et la clé n’est pas empêché par cette séparation. Protégez la machine et ses volumes. Utiliser uniquement des données synthétiques à ce stade. Les sauvegardes chiffrées, leur restauration et la suppression restent prévues dans T05.

## Répertoire administratif

Le tableau de bord affiche le total des contacts, le nombre dont l’abonnement est autorisé et les dates extrêmes d’inscription. La liste présente la dernière version importée de chaque contact, avec recherche, filtres de statut et d’abonnement, intervalle de dates et sélection manuelle. Les dates sont filtrées selon la date calendaire présente dans l’horodatage d’origine. La sélection reste locale à la page et ne déclenche aucune communication.

## Préparation manuelle de bienvenue

Sélectionnez les contacts, définissez la limite de destinataires, puis prévisualisez le message neutre. La clause facultative de téléphone est disponible uniquement si tous les contacts sélectionnés n’ont pas de numéro. Chaque bouton de copie vérifie à nouveau l’éligibilité et l’absence d’un accueil déjà enregistré ; les adresses sont préparées pour le champ Cci. Envoyez manuellement depuis votre messagerie, puis utilisez « J’ai envoyé ce message » seulement après l’envoi effectif. Cette action enregistre l’accueil et sa date dans la base chiffrée ; un jeton périmé ou une sélection modifiée est refusé. En cas de refus, actualisez la liste et recommencez la préparation.

La limite configurable ne garantit pas la livraison. La vérification de l’abonnement ne remplace pas la validation préalable de la base légale et des obligations applicables. Aucune connexion à une messagerie ni aucun envoi automatique ne sont effectués. La copie nécessite l’autorisation du presse-papiers par le navigateur ; les adresses contenant des caractères non pris en charge par la validation conservatrice sont refusées.
