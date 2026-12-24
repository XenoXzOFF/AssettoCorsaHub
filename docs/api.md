# API REST

L'interface web utilise cette API. Elle n'est pas encore considérée comme stable : elle peut changer avant la version 1.0.

Adresse de base par défaut : `http://127.0.0.1:8420`. Les échanges se font en JSON, sauf les téléchargements, les imports ZIP et les flux d'événements.

## Authentification

1. `POST /api/login` renvoie un cookie de session et un jeton `csrf`.
2. Envoyez le cookie à chaque requête.
3. Pour toute écriture, ajoutez l'en-tête `X-CSRF-Token`.

Exemple sous Linux ou macOS :

```bash
curl -c cookies.txt -H "Content-Type: application/json" \
  -d '{"password":"VOTRE_MOT_DE_PASSE"}' http://127.0.0.1:8420/api/login

curl -b cookies.txt http://127.0.0.1:8420/api/installations

curl -b cookies.txt -X POST -H "X-CSRF-Token: JETON_RECU" \
  http://127.0.0.1:8420/api/installations/1/start
```

Supprimez `cookies.txt` après usage : il donne accès au panel.

## Erreurs

```json
{"error": {"code": "conflict", "message": "Le serveur est déjà démarré."}}
```

| Statut | Signification |
| --- | --- |
| 400 | Demande refusée |
| 401 | Connexion requise ou mot de passe incorrect |
| 403 | Jeton CSRF absent ou incorrect |
| 404 | Élément introuvable |
| 409 | Conflit avec l'état actuel |
| 422 | Données, INI ou YAML invalides, ou système non pris en charge |
| 429 | Trop de tentatives de connexion |
| 500 | Erreur interne ou échec d'installation |
| 502 | GitHub ou RCON ne répond pas correctement |

## Compte

| Route | Rôle |
| --- | --- |
| `GET /api/session` | État de la connexion, accessible sans session |
| `POST /api/login` | Connexion : `password` |
| `POST /api/logout` | Déconnexion |
| `POST /api/password` | Changement : `current`, `new` |

## Système et installations

| Route | Rôle |
| --- | --- |
| `GET /api/system` | Système détecté |
| `GET /api/check-path` | Contrôle d'un dossier : paramètre `path` |
| `GET /api/releases` | Versions officielles |
| `GET /api/installations` | Liste des installations |
| `POST /api/installations` | Ajout d'un serveur existant : `name`, `path` |
| `POST /api/installations/install` | Nouvelle installation : `name`, `path`, `version` facultative |
| `PATCH /api/installations/{id}` | Modifie `name`, `path` ou `auto_backup_hours` |
| `POST /api/installations/{id}/remove` | Retrait : `confirmation` (nom exact), `delete_files` |
| `GET /api/installations/{id}/update-check` | Compare à la dernière version stable |
| `POST /api/installations/{id}/version` | `mode` : `update`, `repair` ou `reinstall`, et `version` facultative |
| `GET /api/jobs/{job_id}` | État d'une tâche |
| `GET /api/jobs/{job_id}/events` | Progression en direct (SSE) |
| `GET /api/operations` | Historique : paramètre `installation_id` facultatif |
| `GET /api/export` | Paramètres du panel |

Une installation ou un changement de version renvoie `{"job": "..."}`. L'état de la tâche est `running`, `done` ou `error`.

## Serveur

| Route | Rôle |
| --- | --- |
| `GET /api/installations/{id}/status` | État et informations |
| `GET /api/installations/{id}/events` | Même contenu, toutes les 2 secondes (SSE) |
| `POST /api/installations/{id}/start` | Démarrer |
| `POST /api/installations/{id}/stop` | Arrêter |
| `POST /api/installations/{id}/restart` | Redémarrer |
| `GET /api/installations/{id}/logs` | Liste des journaux |
| `GET /api/installations/{id}/logs/{name}` | Lecture : `lines`, `level`, `search` |
| `GET /api/installations/{id}/logs/{name}/download` | Téléchargement |
| `GET /api/installations/{id}/console` | Disponibilité de RCON |
| `POST /api/installations/{id}/console` | Envoi : `command` |

## Configurations

Les noms acceptés sont `server_cfg.ini`, `entry_list.ini` et `extra_cfg.yml`.

| Route | Rôle |
| --- | --- |
| `GET /api/installations/{id}/config/{name}` | Texte et révision |
| `PUT /api/installations/{id}/config/{name}` | Remplacement : `text`, `revision` |
| `GET /api/installations/{id}/forms/server` | Formulaire de `server_cfg.ini` |
| `PATCH /api/installations/{id}/forms/server` | Modification : `changes`, `revision` |
| `POST /api/installations/{id}/forms/server/infinite-practice` | Ajoute `INFINITE=1` : `revision` |
| `GET /api/installations/{id}/forms/extra` | Options de `extra_cfg.yml` |
| `PATCH /api/installations/{id}/forms/extra` | Modification : `changes`, `revision` |
| `GET /api/installations/{id}/traffic` | Voitures |
| `POST /api/installations/{id}/traffic` | `action`, `ids`, `values`, `count`, `revision` |

La révision obtenue à la lecture doit être renvoyée à l'écriture. Si le fichier a changé, l'API répond 409. La réponse contient la nouvelle révision et `restart_required`.

Exemple pour passer deux voitures en mode IA fixe :

```json
{
  "revision": "REVISION_LUE",
  "action": "update",
  "ids": ["CAR_0", "CAR_1"],
  "values": {"AI": "fixed"}
}
```

Les actions sont `add`, `update`, `remove`, `enable` et `disable`.

## Contenu

`kind` vaut `cars` ou `tracks`.

| Route | Rôle |
| --- | --- |
| `GET /api/installations/{id}/content` | Voitures et circuits |
| `GET /api/installations/{id}/browse` | Fichiers d'un dossier : paramètre `path` |
| `PUT /api/installations/{id}/content/{kind}` | Import : ZIP brut dans le corps, paramètre `overwrite` |
| `POST /api/installations/{id}/content/{kind}/{name}/delete` | Suppression : `{"confirm": true}` |

## Sauvegardes

| Route | Rôle |
| --- | --- |
| `GET /api/installations/{id}/backups` | Liste |
| `POST /api/installations/{id}/backups` | Création : `scope` parmi `config`, `content`, `program`, `full` |
| `GET /api/installations/{id}/backups/{backup_id}` | Détail et fichiers |
| `GET /api/installations/{id}/backups/{backup_id}/download` | Export ZIP |
| `POST /api/installations/{id}/backups/{backup_id}/restore` | Restauration : `{"confirm": true}` |
| `POST /api/installations/{id}/backups/{backup_id}/delete` | Suppression : `{"confirm": true}` |

## Flux d'événements

Les routes SSE envoient des messages `data:` en JSON. Un événement `failure`, avec `code` et `message`, précède la fermeture en cas de problème, par exemple à l'expiration de la session.
