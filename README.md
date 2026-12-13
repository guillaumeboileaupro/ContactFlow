# ContactFlow

![ContactFlow](frontend/src/assets/logo.svg)

Application locale mono-utilisateur de gestion des contacts et de préparation de communications administratives. Le socle T01 réunit Angular, FastAPI et SQLite. Le projet prévoit un envoi manuel dans Proton webmail.

Documentation : [installation et exploitation](docs/INSTALL.md) · [checklist de recette manuelle](docs/MANUAL_TESTS.md).

*English:* ContactFlow is a local, single-user contact administration tool. Run `docker compose up --build --wait` and open <http://127.0.0.1:8080/>; the interface can be switched to English and to a dark theme from the header. Operating documentation is in French.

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

Le workflow GitHub Actions vérifie les PR vers `main` et les commits sur `main`. Il compile Angular, teste et analyse Python, audite les dépendances npm, démarre l’image et vérifie le service via HTTP. Trivy contrôle les secrets, les dépendances verrouillées et l’image. Les seuils de sécurité bloquent les alertes élevées ou critiques. Après réussite des contrôles sur un commit de `main`, le workflow joint l’image Linux amd64 dans l’artefact `contactflow-image`, conservé 7 jours ; une PR passe les mêmes contrôles sans publier d’image. Après extraction de l’artefact, charger l’image et la démarrer avec le fichier Compose de la même révision.

```sh
docker load --input contactflow.tar
docker compose -p contactflow-ci up --no-build --pull never --wait
```

## Import et stockage sécurisé

L’API accepte les neuf colonnes définies dans `SPEC.md`. Un classeur XLSX est envoyé à `POST /api/import/preview` comme corps brut, avec son type MIME XLSX et un en-tête `Origin` correspondant à l’origine locale. Une prévisualisation valide retourne un jeton à usage unique ; `POST /api/import/confirm` reçoit le même fichier et ce jeton dans `X-ContactFlow-Preview`. La prévisualisation ne modifie pas les contacts. Les erreurs empêchent la confirmation. Un fichier CSV est aussi accepté (type `text/csv`), selon une hypothèse de format décrite dans `SPEC.md` qui reste à confirmer sur un export réel : mêmes neuf colonnes, UTF-8 avec ou sans BOM, séparateur `;` ou `,` détecté, guillemets RFC 4180. L’import reste additif : un contact absent du fichier n’est ni supprimé ni modifié. Jusqu’à 16 colonnes supplémentaires placées après les neuf colonnes attendues sont ignorées : leurs cellules ne sont ni lues ni enregistrées, et la prévisualisation affiche un avertissement par colonne. Une colonne supplémentaire qui reprend un en-tête attendu rend le fichier ambigu et bloque l’import. Les dimensions XLSX sont confrontées aux coordonnées réelles des cellules ; un classeur incohérent est rejeté sans importer de lignes. L’interface permet de choisir un classeur, de consulter la prévisualisation et de confirmer l’import.

SQLite fonctionne en mémoire ; son instantané est chiffré avec AES-256-GCM par la bibliothèque `cryptography` avant toute écriture. Une clé aléatoire est créée automatiquement avec les permissions 0600 dans le volume de clé, séparé du volume de données. L’application refuse l’accès si une base existe et que sa clé est absente, invalide ou incorrecte. Ne supprimez pas le volume de clé : sans elle, les données chiffrées sont irrécupérables. `docker compose down --volumes` supprime les deux volumes ; la commande de vérification ci-dessus doit uniquement viser un projet de test jetable.

Les deux volumes restent accessibles à l’administrateur de la machine ; un vol qui emporte à la fois les données et la clé n’est pas empêché par cette séparation. Protégez la machine et ses volumes. Utiliser uniquement des données synthétiques à ce stade. Les sauvegardes chiffrées protègent contre la perte simultanée de la machine et de la clé locale ; voir ci-dessous.

## Répertoire administratif

Le tableau de bord affiche le total des contacts, le nombre dont l’abonnement est autorisé et les dates extrêmes d’inscription. La liste présente la dernière version importée de chaque contact, avec recherche, filtres de statut et d’abonnement, intervalle de dates et sélection manuelle. Les dates sont filtrées selon la date calendaire présente dans l’horodatage d’origine. La sélection reste locale à la page et ne déclenche aucune communication.

## Préparation manuelle de bienvenue

Sélectionnez les contacts, définissez la limite de destinataires, puis prévisualisez le message neutre. La clause facultative de téléphone est disponible uniquement si tous les contacts sélectionnés n’ont pas de numéro. La prévisualisation vérifie l’éligibilité et l’absence d’un accueil déjà enregistré ; les boutons de copie reprennent ce message sans le préparer de nouveau, et les adresses sont préparées pour le champ Cci. Tant que le message n’est pas marqué envoyé ou abandonné (« Abandonner ce message »), la sélection reste verrouillée et le message reste affiché, même après une actualisation, un import ou une restauration. Envoyez manuellement depuis votre messagerie, puis utilisez « J’ai envoyé ce message » seulement après l’envoi effectif. Cette action enregistre l’accueil et sa date dans la base chiffrée ; l’enregistrement porte sur les adresses mises en Cci : il reste possible après un réimport, une restauration ou la suppression d’autres contacts ; une adresse supprimée depuis n’est pas enregistrée ; un envoi est un fait : un abonnement retiré après la préparation n’empêche pas d’enregistrer l’accueil (le contact reste exclu de toute nouvelle préparation), et un accueil déjà enregistré n’est pas compté deux fois. Si la préparation a expiré, le message d’erreur indique comment enregistrer un message déjà envoyé sans le renvoyer. Un contact ne peut figurer que dans un seul message en attente : une deuxième préparation qui l’inclut est refusée tant que le premier message n’est ni enregistré ni abandonné. Un rechargement de la page dans le même onglet retrouve le message préparé : seul son jeton aléatoire est conservé dans l’onglet, jamais les adresses. Si l’onglet est fermé, ses contacts restent verrouillés jusqu’à l’expiration de la préparation (30 minutes). « Abandonner ce message » ne l’efface qu’une fois le verrou libéré côté serveur. Au plus 20 préparations peuvent être en attente ; au-delà, une nouvelle préparation est refusée, sans en évincer aucune. Un jeton n’est consommé qu’une fois l’enregistrement réussi. Un message compte au plus 50 destinataires ; ce plafond est par message, et le rythme horaire de Proton n’est pas contrôlé. Les contacts déjà accueillis restent sélectionnables, pour la suppression par exemple, mais sont exclus automatiquement du message, avec une indication.

La limite configurable ne garantit pas la livraison. La vérification de l’abonnement ne remplace pas la validation préalable de la base légale et des obligations applicables. Aucune connexion à une messagerie ni aucun envoi automatique ne sont effectués. La copie nécessite l’autorisation du presse-papiers par le navigateur ; les adresses contenant des caractères non pris en charge par la validation conservatrice sont refusées.

## Sauvegarde, restauration et suppression

Le panneau « Données locales » télécharge une sauvegarde chiffrée (`.cfbackup`). Elle est chiffrée par AES-256-GCM avec une clé dérivée par scrypt (N = 2^17, r = 8, p = 1) d’une phrase secrète de 12 caractères minimum ; elle ne dépend pas de la clé locale et peut donc être restaurée sur une nouvelle installation. Conservez-la hors de la machine ; sans la phrase secrète, elle est irrécupérable. La phrase secrète n’est ni stockée ni journalisée.

La restauration exige une confirmation explicite, vérifie l’intégrité, la version et la structure exacte de la base (tables et index de l’application uniquement, sans déclencheur ni vue), puis la cohérence du contenu (aucun contact désinscrit et éligible, adresses et dates valides), puis remplace les contacts. Les désinscriptions, accueils enregistrés et suppressions effectués depuis la sauvegarde sont conservés. Une sauvegarde provenant d’une autre installation n’est acceptée dans une installation non vide que si celle-ci n’a encore supprimé aucun contact. Un message préparé reste enregistrable après une restauration ou une suppression : il est rattaché aux adresses mises en Cci.

La suppression des contacts sélectionnés exige une confirmation et efface leurs coordonnées, leur historique et leur accueil. SQLite écrase les pages libérées (`secure_delete`) et la base est compactée ; l’ancien fichier chiffré est remplacé atomiquement. Pour chaque contact supprimé, une empreinte HMAC-SHA256 salée de l’adresse normalisée est conservée avec l’indicateur de désinscription et la date d’accueil : un réimport conserve ainsi la désinscription et évite un second accueil, et la restauration d’une sauvegarde plus ancienne supprime à nouveau le contact. Cette empreinte est pseudonyme, pas anonyme ; elle est effacée lorsque le contact est réimporté. Les sauvegardes déjà téléchargées contiennent toujours les contacts supprimés depuis : supprimez ou remplacez-les selon votre politique de conservation.

Aucune durée de conservation automatique n’est appliquée : elle relève d’une décision humaine fondée sur la base légale retenue. L’application envoie des en-têtes de sécurité (CSP restrictive, `frame-ancestors 'none'`, `nosniff`, `no-referrer`).

## Langue, thème et accessibilité

L’interface est disponible en français et en anglais, avec les thèmes clair, sombre ou système. Les choix sont conservés dans le navigateur (`localStorage`), sans aucun envoi au serveur. Les messages d’erreur de l’API, rédigés en français, sont traduits côté interface ; `tests/test_frontend_static.py` échoue si un message du serveur n’a pas de traduction. Le message de bienvenue reste rédigé en français. La page propose un lien d’évitement et une légende de tableau, annonce les états et respecte le mode de couleurs forcées. Les contrastes des deux thèmes sont vérifiés automatiquement (WCAG AA : 4,5:1 pour le texte, 3:1 pour les bordures de champ et le focus). L’automatisation de navigateur est interdite : les parcours réels sont couverts par la [checklist manuelle](docs/MANUAL_TESTS.md).

## Levée d’une désinscription

Une désinscription persiste d’un import à l’autre. Après une vérification explicite, le bouton « Lever… » d’un contact désinscrit ouvre un panneau : choix du motif dans une liste fermée, case de confirmation, puis validation. La levée est enregistrée avec sa date et son motif. Elle ne rend pas le contact autorisé immédiatement : il le redevient au prochain import qui indique « Oui » pour lui (vous pouvez reconfirmer le même fichier), et un « Non » ultérieur le désinscrit de nouveau. Restaurer une sauvegarde antérieure à la levée rétablit la désinscription.

## Boîte de dépôt (hypothèse T09)

Créez d’abord le dossier `~/ContactFlow-inbox` (`mkdir -m 755 ~/ContactFlow-inbox`). Il se trouve volontairement **hors du dépôt**, pour que des exports réels ne soient jamais présents dans le répertoire de travail lu par les outils de développement. Déposez-y vos exports XLSX ou CSV. Le conteneur le lit en lecture seule et l’analyse au démarrage, puis toutes les 5 minutes (`CONTACTFLOW_INBOX_INTERVAL`, en secondes) ou à la demande avec « Analyser maintenant ». Le panneau d’import liste chaque fichier avec son état. Un fichier valide se prévisualise, puis s’importe seulement après votre confirmation ; un fichier modifié depuis la prévisualisation est refusé. Un fichier déjà importé est signalé, y compris s’il a été importé par le formulaire ou si une restauration l’a retiré, sans attendre l’analyse suivante ; le réimporter ne change rien. Seuls les fichiers ordinaires sont lus : un lien symbolique, un tube ou un périphérique est refusé, même s’il remplace un fichier après l’analyse. Les journaux ne contiennent que des nombres. Le dossier peut être remplacé par `CONTACTFLOW_INBOX_DIR`, à condition qu’il reste hors du dépôt.

## État des imports

La section « État des imports » du tableau de bord affiche :
- le dernier import réussi (date, source, nombre de lignes) ;
- la dernière synchronisation depuis la boîte de dépôt ;
- le nombre de fichiers distincts importés (un même fichier importé deux fois compte une fois, sous la source de son dernier import) ;
- l’état de la boîte de dépôt (fichiers à confirmer, invalides, illisibles ou trop volumineux) ;
- les erreurs de lignes en attente et la date de la dernière analyse.

Elle se met à jour après chaque import, analyse, restauration ou suppression. Elle ne présente que des agrégats, sans nom de fichier ni donnée de contact.

## Serveur MCP local (prototype T10)

`tools/mcp_status.py` permet à un client MCP lancé localement de consulter la santé de l’application et l’état agrégé des imports, sans aucune donnée de contact ni outil d’envoi. L’étude de faisabilité, les risques et les décisions requises sont décrits dans [docs/MCP_FEASIBILITY.md](docs/MCP_FEASIBILITY.md). L’usage avec un client d’IA distant n’est pas autorisé par défaut (R13).

## Proton Mail Free

L’offre Free n’offre ni Bridge, ni jetons SMTP, ni API d’envoi : l’envoi reste manuel dans le webmail, comme l’exigent les règles du projet. Elle limite l’envoi à 50 e-mails par heure et 150 par jour, chaque destinataire en Cci comptant pour un envoi. ContactFlow refuse donc toute préparation de plus de 50 destinataires ; la limite reste réglable de 1 à 50. Voir [docs/PROTON_FEASIBILITY.md](docs/PROTON_FEASIBILITY.md), vérifié le 29 novembre 2026.
