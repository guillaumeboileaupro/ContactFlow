# Installation et exploitation

ContactFlow est une application locale mono-utilisateur. Elle n’écoute que sur `127.0.0.1` et n’est pas conçue pour être exposée sur un réseau.

## Prérequis

- Linux. Seul Linux a été vérifié ; macOS et Windows avec WSL 2 devraient fonctionner avec Docker Desktop, mais n’ont pas été testés.
- Docker Engine 28 ou ultérieur, ou Docker Desktop équivalent, avec Docker Compose v2 (`docker compose up --wait`).
- Environ 1 Go d’espace disque pour les images.
- Un disque chiffré est recommandé pour la machine hôte.

## Installation depuis les sources

```sh
git clone https://github.com/guillaumeboileaupro/ContactFlow.git
cd ContactFlow
docker compose up --build --wait
```

Ouvrez <http://127.0.0.1:8080/>. Pour utiliser un autre port, lancez par exemple `CONTACTFLOW_PORT=8181 docker compose up --build --wait`. L’application reste limitée à `127.0.0.1`.

## Installation depuis l’artefact CI

Chaque exécution réussie du workflow sur `main` publie l’artefact `contactflow-image`, conservé 7 jours ; les PR sont contrôlées de la même façon, mais ne publient pas d’image. Passé ce délai, relancez le workflow de la révision voulue ou construisez l’image localement. Sinon, téléchargez l’artefact de cette révision, puis lancez l’image avec le fichier `compose.yaml` de la même révision :

```sh
docker load --input contactflow.tar
docker compose -p contactflow-ci up --no-build --pull never --wait
```

## Premier lancement

1. La clé de stockage est créée dans le volume `contactflow-key` et la base chiffrée dans le volume `contactflow-data`.
2. Choisissez la langue et le thème en haut de la page. Ces préférences sont conservées dans le navigateur.
3. Avant d’importer des données réelles, vérifiez la base légale du traitement et les obligations applicables. Un abonnement « Oui » ne suffit pas (`SPEC.md`, R16).
4. Faites une première sauvegarde chiffrée, puis rangez-la hors de la machine, avec la phrase secrète stockée séparément.

## Mise à jour

```sh
# 1. Télécharger une sauvegarde chiffrée depuis l’interface
git pull
docker compose up --build --wait
```

Les volumes sont conservés lors d’une mise à jour. Le schéma de la base est migré automatiquement au premier accès (version 5 actuellement). Une base créée par une version plus récente que l’application est refusée et reste intacte.

## Boîte de dépôt

Créez le dossier avant le premier démarrage : `mkdir -m 755 ~/ContactFlow-inbox`. Sinon, Docker le crée lui-même, il appartient alors à root et vous ne pourrez pas y déposer de fichier. Déposez les exports dans ce dossier, ou dans celui indiqué par `CONTACTFLOW_INBOX_DIR`, qui doit rester **hors du dépôt**. Le conteneur, qui tourne avec l’utilisateur 10001, doit pouvoir lire les fichiers : des droits `0644` sur les fichiers et `0755` sur le dossier suffisent. Un fichier en `0600` appartenant à un autre utilisateur sera signalé comme illisible. L’intervalle d’analyse se règle avec `CONTACTFLOW_INBOX_INTERVAL`, en secondes. Supprimez les fichiers de la boîte de dépôt une fois importés et sauvegardés, selon votre politique de conservation.

## Sauvegarde et restauration

- **Sauvegarde :** panneau « Données locales ». La phrase secrète doit faire au moins 12 caractères ; une phrase de plusieurs mots est recommandée. Sans elle, la sauvegarde est irrécupérable.
- **Restauration :** sur une nouvelle machine, installez l’application puis restaurez le fichier. Les désinscriptions, accueils et suppressions effectués depuis la sauvegarde sont conservés.
- **Fichiers de sauvegarde :** conservez-les selon votre politique de conservation. Un ancien fichier contient encore les contacts supprimés depuis sa création.

## Arrêt et désinstallation

```sh
docker compose down             # arrête l’application, conserve les données
docker compose down --volumes   # SUPPRIME définitivement les données et la clé
```

N’exécutez `down --volumes` qu’après avoir vérifié qu’une sauvegarde restaurable existe. Supprimer seulement le volume `contactflow-key` rend la base illisible.

## Dépannage

| Symptôme | Cause probable | Action |
|---|---|---|
| `/health` répond `503` | Clé absente, invalide ou avec des permissions trop larges, ou base altérée | Ne supprimez rien. Consultez `docker compose logs app` : les journaux ne contiennent aucune donnée de contact. Restaurez une sauvegarde dans une installation neuve si la clé est perdue. |
| Port déjà utilisé | Un autre service écoute sur 8080 | Définissez `CONTACTFLOW_PORT` avec un port libre. |
| « Origine non autorisée. » | La page est ouverte par un nom d’hôte autre que `127.0.0.1` ou `localhost` | Utilisez l’adresse affichée au démarrage. |
| « Encodage non pris en charge : UTF-8 requis. » | Le CSV est enregistré dans un autre encodage, Windows-1252 par exemple | Réenregistrez le fichier en « CSV UTF-8 » depuis le tableur. |
| La copie dans le presse-papiers échoue | Le navigateur refuse l’accès au presse-papiers | Autorisez le presse-papiers pour `127.0.0.1`, puis recommencez la copie. |
| « Cette sauvegarde provient d’une autre installation… » | L’installation actuelle contient déjà des suppressions | Restaurez dans une installation neuve, après une sauvegarde de l’installation actuelle. |

## Vérification de l’installation

```sh
curl --fail http://127.0.0.1:8080/health   # {"status":"ok"}
```

La recette complète est décrite dans [MANUAL_TESTS.md](MANUAL_TESTS.md).
