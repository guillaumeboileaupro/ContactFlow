# Checklist de recette manuelle

L’automatisation de navigateur est interdite dans ce projet (`AGENTS.md`). Cette checklist remplace les tests de bout en bout. Elle complète les tests Python : API, contrats de traduction et contrastes.

## Préparation

- Utilisez uniquement des données synthétiques. Ne chargez jamais un export réel pour une recette.
- Démarrez une pile jetable, distincte de votre installation :

  ```sh
  export COMPOSE_PROJECT_NAME=contactflow-recette CONTACTFLOW_PORT=0
  export CONTACTFLOW_INBOX_DIR="$PWD/.test-tmp/inbox"   # boîte de recette, synthétique
  mkdir -p "$CONTACTFLOW_INBOX_DIR"
  docker compose up --build --wait
  docker compose port app 8080          # adresse à ouvrir dans le navigateur
  PYTHONPATH=. uv run python tests/make_synthetic_workbook.py
  PYTHONPATH=. uv run python tests/make_synthetic_workbook.py .test-tmp/invalid.xlsx --invalid
  PYTHONPATH=. uv run python tests/make_synthetic_workbook.py --csv
  ```

- Le classeur `.test-tmp/synthetic-contacts.xlsx` contient 5 contacts :

  | Contact | Abonnement | Téléphone | Particularité |
  |---|---|---|---|
  | alice | Oui | aucun | |
  | bruno | Oui | renseigné | |
  | chloe | Non | aucun | |
  | david | vide | aucun | |
  | emma | Oui | renseigné | adresse en majuscules |

- Recommencez la recette sur au moins un navigateur Chromium et sur Firefox.
- Pour chaque ligne, cochez OK ou KO et notez la date, le navigateur et l’écart constaté.
- Après la recette, supprimez la pile jetable avec `docker compose down --volumes`. Cette commande ne vise que le projet `contactflow-recette`.

## Parcours fonctionnels

| ID | Étapes | Résultat attendu | OK/KO |
|---|---|---|---|
| M01 | Ouvrir l’adresse affichée par `docker compose port`. | La page s’affiche, la console ne montre aucune erreur CSP et l’onglet Réseau ne montre aucune requête hors `127.0.0.1`. | ☐ |
| M02 | Importer `invalid.xlsx`, puis cliquer sur Prévisualiser. | L’erreur « Ligne 7 : date ISO avec fuseau requise. » s’affiche et aucun bouton de confirmation n’apparaît. | ☐ |
| M03 | Importer `synthetic-contacts.xlsx`, prévisualiser, puis confirmer. | « Import confirmé. » s’affiche. Les indicateurs montrent 5 contacts, dont 3 autorisés. chloe et david sont « Non autorisé ». | ☐ |
| M03b | Sur une pile neuve, importer `.test-tmp/synthetic-contacts.csv`, puis prévisualiser et confirmer. | Même résultat que M03 : 5 contacts, dont 3 autorisés. | ☐ |
| M04 | Rechercher « emma ». Filtrer par statut, par abonnement, puis par dates, y compris avec une date de début postérieure à la date de fin. | La liste se met à jour. Une date de début postérieure à la date de fin affiche une alerte. | ☐ |
| M05 | Sélectionner alice, cocher la clause téléphone et prévisualiser. Copier les Cci, l’objet et le message, puis coller dans un éditeur. | Le contenu collé est identique à l’aperçu et ne contient qu’une adresse en Cci. | ☐ |
| M06 | Sélectionner bruno avec la clause téléphone. | La préparation est refusée, car bruno a un téléphone. | ☐ |
| M07 | Préparer un message pour alice, puis cliquer sur « J’ai envoyé ce message ». Sélectionner ensuite alice et david. | La colonne Bienvenue indique « Envoi enregistré » avec une date UTC. « 1 contact(s) déjà accueilli(s) exclu(s) du message. » s’affiche. Avec alice seule, le bouton Prévisualiser est désactivé. | ☐ |
| M07b | Préparer un message pour alice, réimporter `synthetic-contacts.xlsx`, puis cliquer sur « J’ai envoyé ce message ». | L’envoi est enregistré malgré le réimport. | ☐ |
| M07c | Préparer un message pour alice, copier les Cci, cliquer sur « Actualiser », restaurer une sauvegarde prise avant la préparation, puis cliquer sur « J’ai envoyé ce message ». | Le message reste affiché après l’actualisation et la restauration, les cases de sélection et la limite restent verrouillées, et l’envoi est enregistré pour alice. « Abandonner ce message » efface l’aperçu et déverrouille la sélection. | ☐ |
| M07d | Préparer un message pour alice et bob, recharger la page (F5), puis réimporter bob avec l’abonnement à « Non » et cliquer sur « J’ai envoyé ce message ». | Après le rechargement, le message et le verrou réapparaissent. L’envoi est enregistré pour alice et bob ; bob reste exclu de toute nouvelle préparation. Un lecteur d’écran annonce les messages d’état et d’erreur. | ☐ |
| M08 | Sélectionner chloe et préparer un message. | La préparation est refusée, car l’abonnement n’est pas autorisé. | ☐ |
| M09 | Saisir une phrase secrète de 12 caractères ou plus, puis télécharger la sauvegarde. | Un fichier `contactflow-AAAAMMJJ-HHMMSS.cfbackup` est téléchargé et le champ de phrase secrète est vidé. | ☐ |
| M10 | Sélectionner emma, cocher la confirmation, puis supprimer. | emma disparaît de la liste et le total passe à 4. | ☐ |
| M11 | Restaurer la sauvegarde de M09 avec une phrase secrète erronée, d’au moins 12 caractères. En dessous, le bouton Restaurer reste désactivé. | Le message « Phrase secrète incorrecte ou sauvegarde altérée. » s’affiche et les données sont inchangées. | ☐ |
| M12 | Restaurer la même sauvegarde avec la bonne phrase secrète, après avoir coché la confirmation. | « Sauvegarde restaurée. » s’affiche. emma reste supprimée et alice reste « Envoi enregistré ». | ☐ |
| M13 | Réimporter `synthetic-contacts.xlsx`. | emma revient. alice reste « Envoi enregistré ». chloe reste « Non autorisé ». | ☐ |
| M13b | Pour chloe (« Non »), cliquer sur « Lever… », choisir un motif, cocher la confirmation, valider, puis réimporter un fichier où chloe a « Oui ». Recommencer au clavier seul ; Échap ferme le panneau. | Le focus va au titre du panneau. Après validation, chloe est « Non autorisé » avec « Désinscription levée le … UTC ». Après le réimport, chloe est « Autorisé ». | ☐ |
| M13c | Copier `.test-tmp/synthetic-contacts.csv` dans la boîte de dépôt de la pile de recette (`CONTACTFLOW_INBOX_DIR`, par exemple `.test-tmp/inbox`), puis cliquer sur « Analyser maintenant ». Prévisualiser le fichier, le modifier, puis confirmer ; le prévisualiser de nouveau, confirmer, puis réanalyser. | Le fichier est « valide · 5 ligne(s) ». La confirmation après modification est refusée. Après la deuxième confirmation, il est « déjà importé », et un nouvel import indique 0 nouveau et 5 inchangés. | ☐ |
| M13d | Après M13c, consulter « État des imports », puis déposer `invalid.xlsx` dans la même boîte de dépôt et lancer l’analyse. | Le dernier import et la dernière synchronisation affichent la date, la source et 5 ligne(s). L’état de la boîte compte 1 fichier invalide, et les erreurs de lignes valent 1. Aucun nom de fichier n’apparaît dans la section. | ☐ |
| M15 | Avec un client MCP réel, configuré comme dans `docs/MCP_FEASIBILITY.md` et de préférence avec un modèle local : lister les outils, puis appeler chacun d’eux. | Seuls `contactflow_health` et `contactflow_import_status` apparaissent. Les réponses ne contiennent que des nombres et des dates, sans nom de fichier ni adresse. | ☐ |
| M14 | Lancer `docker compose restart`, puis recharger la page. | Les contacts, les accueils enregistrés et les préférences de langue et de thème sont conservés. | ☐ |

## Langue et thème

| ID | Étapes | Résultat attendu | OK/KO |
|---|---|---|---|
| L01 | Choisir English dans le sélecteur Langue. | Tous les textes passent en anglais, `<html lang>` vaut `en`, et le choix persiste après rechargement. | ☐ |
| L02 | En anglais, reproduire M02 et M11. | Les erreurs du serveur s’affichent en anglais, par exemple « Row 7: ISO date with time zone required. ». | ☐ |
| L03 | En anglais, prévisualiser un message. | La note « The welcome message is written in French. » s’affiche. L’aperçu porte `lang="fr"`. | ☐ |
| L04 | Afficher un message d’erreur, puis changer de langue. | Le message affiché change de langue sans nouvelle action. | ☐ |
| L05 | Choisir successivement Clair, Sombre et Système, puis changer le thème du système d’exploitation. | Les couleurs suivent le choix. Avec Système, elles suivent le système. Les champs de date et les barres de défilement suivent aussi le thème. | ☐ |

## Accessibilité

| ID | Étapes | Résultat attendu | OK/KO |
|---|---|---|---|
| A01 | Recharger la page, puis appuyer sur Tab. | Le lien « Aller au contenu » apparaît. Entrée place le focus sur le contenu principal. | ☐ |
| A02 | Faire tout le parcours M03 à M12 au clavier seulement (Tab, Maj+Tab, Espace, Entrée, flèches dans les listes). | Toutes les actions sont réalisables, le focus est toujours visible et aucun piège de focus n’apparaît. | ☐ |
| A03 | Utiliser un lecteur d’écran (NVDA, Orca ou VoiceOver). | Chaque champ annonce son libellé. Chaque case de la liste annonce « Sélectionner <adresse> ». Les messages d’état et les alertes sont annoncés. La légende du tableau est lue. | ☐ |
| A04 | Afficher la page avec un zoom de 200 %, puis dans une fenêtre de 320 px de large. | Aucun texte n’est tronqué. Seul le tableau défile horizontalement, dans sa zone. | ☐ |
| A05 | Activer le mode de contraste élevé de Windows (couleurs forcées). | Les boutons, les badges et le focus restent visibles. | ☐ |
| A06 | Utiliser les deux thèmes. | Les contrastes sont vérifiés automatiquement par `tests/test_frontend_static.py`. Contrôlez visuellement les états désactivés, qui en sont exemptés. | ☐ |

## Clôture

Consignez le résultat dans `TODO.md` : date, navigateurs, lignes KO et anomalies ouvertes. Une ligne KO bloque la publication tant qu’elle n’est pas corrigée ou explicitement acceptée par un humain.
