# Faisabilité d’un serveur MCP local (T10)

## Objet et périmètre

Le plan V2 (`DEV_PLAN.md`) demande d’évaluer un accès MCP local limité à l’état agrégé des imports et à la santé de l’application, avec authentification et moindre privilège. Les données de contact et les outils d’envoi sont exclus, et aucune exposition MCP externe n’est autorisée.

**Conclusion : c’est faisable dans ce périmètre.** Un prototype fonctionnel, `tools/mcp_status.py`, est livré et testé. Son usage avec un client d’IA distant reste une **décision humaine** (voir « Décisions requises »).

## Architecture du prototype

```
Client MCP (lancé par l’utilisateur)
   │  stdio, JSON-RPC 2.0, un message par ligne ; aucun port ouvert
   ▼
tools/mcp_status.py  (bibliothèque standard Python, sans dépendance)
   │  GET uniquement, sur une adresse loopback uniquement
   ▼
ContactFlow : GET /health et GET /api/import/status (agrégats de T13)
```

Deux outils, sans argument :

| Outil | Source | Renvoie |
|---|---|---|
| `contactflow_health` | `GET /health` | `{"application": "ok" \| "unavailable"}` |
| `contactflow_import_status` | `GET /api/import/status` | nombre de fichiers distincts importés, classés selon la source de leur dernier import ; dernier import et dernière synchronisation (date, format, source, nombre de lignes) ; état agrégé de la boîte de dépôt |

## Garanties et preuves

| Garantie | Mise en œuvre | Test (`tests/test_mcp_status.py`) |
|---|---|---|
| Aucune donnée de contact, aucun nom de fichier | Réponse reconstruite champ par champ à partir d’une liste fermée : nombres entiers, libellés d’un ensemble fermé, dates au format ISO 8601 strict ; aucun texte libre ne passe ; une valeur de type inattendu devient `null` sans interrompre le serveur | `test_allowlist_drops_unexpected_fields`, `test_dates_must_be_strict_iso_timestamps`, `test_unexpected_value_types_become_null_without_crashing` ; une mutation qui renvoie la réponse brute fait échouer les tests |
| Agrégats issus de l’API réelle | Les outils appellent les points d’accès de T13 | `test_tools_expose_aggregates_from_the_real_api` |
| Aucune exposition réseau | Transport stdio seulement : le serveur n’écoute sur aucun port | `test_stdio_transport_end_to_end` |
| Moindre privilège | Deux requêtes GET codées en dur ; outils sans argument (tout argument est refusé) ; aucune méthode d’écriture, de liste de contacts ou d’envoi ; requêtes JSON-RPC mal formées refusées sans arrêter le serveur (imbrication excessive, UTF-8 invalide, identifiant non encodable), ligne limitée à 64 Kio (octets) | `test_protocol_errors_and_no_arguments`, `test_json_rpc_edge_cases`, `test_hostile_lines_never_stop_the_server`, `test_deeply_nested_api_answer_is_not_fatal`, `test_oversized_line_is_refused_and_the_next_message_still_answered` |
| Adresse locale uniquement | `CONTACTFLOW_URL` doit être une adresse loopback en http(s), avec un port valide, sans chemin, paramètre ni identifiant ; sinon, refus de démarrer (code 2). En https, le certificat est vérifié : un certificat auto-signé sur loopback est refusé (l’outil répond « ContactFlow injoignable ») | `test_only_loopback_addresses_are_accepted`, `test_refuses_to_start_on_a_remote_url` |
| Aucune dépendance ajoutée | Bibliothèque standard seulement (`http.client`, `json`), donc aucun risque de chaîne d’approvisionnement supplémentaire ; Bandit sans exception | étape Docker `test` (Ruff et Bandit sur `tools/`) |

**Authentification.** Le canal stdio n’est accessible qu’au processus client qui lance le serveur, sous le compte de l’utilisateur. Le prototype ne crée aucun secret et ne stocke aucun identifiant.

## Limites et risques

1. **L’API locale n’est pas authentifiée.** Tout processus local peut déjà lire `GET /api/contacts` sur `127.0.0.1` ; c’est le modèle mono-utilisateur de R01. Le serveur MCP n’ajoute pas cette exposition, mais il ne la supprime pas non plus. Un client d’IA disposant par ailleurs d’outils génériques (shell, requêtes HTTP, lecture de fichiers) pourrait lire les contacts sans passer par ce serveur. *Recommandation :* n’utiliser ce serveur qu’avec un client privé de tels outils, ou ajouter un jeton local pour les points d’accès de données (tâche distincte).
2. **IA externe (R13).** Avec un client d’IA hébergé à distance, les agrégats (nombres et dates, sans donnée de contact) seraient envoyés au fournisseur. Cela ne divulgue aucun contact, mais R13 exclut l’IA externe : une décision humaine explicite est nécessaire. Un modèle exécuté localement éviterait la question.
3. **Compatibilité protocolaire non vérifiée avec un vrai client.** Le prototype suit le transport stdio et les méthodes `initialize`, `ping`, `tools/list` et `tools/call` des révisions 2024-11-05 et 2025-06-18 du protocole. La révision 2025-03-26 n’est pas proposée : elle impose la prise en charge des lots JSON-RPC (*batches*), que le prototype refuse ; un client qui la demande se voit proposer 2025-06-18. Ces révisions ont été reprises de mémoire, et le prototype n’a été testé qu’avec un client simulé. Il faut le vérifier avec un client MCP réel (ligne M15 de la checklist) et selon la spécification en vigueur.
4. **Maintenance.** Sans SDK, toute évolution du protocole doit être reportée à la main : c’est le prix de l’absence de dépendance.
5. **Exécution sur l’hôte.** Le prototype n’est pas inclus dans l’image Docker. Il nécessite Python sur la machine de l’utilisateur : testé avec Python 3.12 ; la syntaxe utilisée exige au moins Python 3.10.

## Décisions requises

- Autoriser ou non l’usage avec un client d’IA distant (R13), ou le réserver à un modèle local.
- Adopter le prototype comme outil maintenu, ou le garder comme preuve de faisabilité.
- Ajouter, ou non, un jeton local pour les points d’accès de données (limite 1).

## Essai manuel

L’application doit tourner (`docker compose up --wait`). La plupart des clients MCP acceptent une configuration de ce type :

```json
{
  "mcpServers": {
    "contactflow-status": {
      "command": "python3",
      "args": ["/chemin/vers/ContactFlow/tools/mcp_status.py"],
      "env": {"CONTACTFLOW_URL": "http://127.0.0.1:8080"}
    }
  }
}
```

Essai sans client, depuis un terminal :

L’exemple ci-dessous a été vérifié contre l’application en conteneur : les deux outils répondent avec des agrégats seulement.

```sh
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"contactflow_import_status","arguments":{}}}' \
  | python3 tools/mcp_status.py
```
