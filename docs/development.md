# Développement

## Préparer l'environnement

Après avoir cloné le dépôt et créé `.venv` comme dans le [guide d'installation](installation.md) :

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
```

Sous Windows, remplacez `.venv/bin/python` par `.\.venv\Scripts\python.exe` dans tout ce guide.

Travaillez en [mode simulation](../README.md#essayer-sans-vrai-serveur) : il utilise une base séparée et un faux serveur.

## Organisation du code

| Dossier | Rôle |
| --- | --- |
| `app/core` | Réglages, erreurs, chemins sûrs, écriture atomique, SQLite |
| `app/services` | Logique métier, indépendante du web |
| `app/api` | Routes, validation des requêtes, session |
| `app/panel.py` | Assemblage des services et opérations combinées |
| `app/static` | CSS et modules JavaScript, sans étape de compilation |
| `app/templates` | Page HTML unique |
| `scripts/dev` | Outils de maintenance |
| `tests` | Tests automatisés |

### Principaux services

| Module | Rôle |
| --- | --- |
| `system_info` | Détection du système et des outils |
| `releases`, `downloader`, `archives` | Versions officielles, téléchargement, extraction |
| `installer` | Installation, mise à jour, réparation et retour arrière |
| `installations`, `processes` | Registre des serveurs et cycle de vie |
| `ini`, `yaml_config` | Modification ciblée des fichiers |
| `server_config`, `traffic` | Formulaire serveur et voitures |
| `config_files`, `backups` | Écriture protégée et sauvegardes |
| `content`, `logs`, `rcon` | Contenu, journaux et commandes |
| `auth`, `jobs` | Session et tâches longues |
| `simulation`, `fake_server` | Mode simulation |

## Règles de conception

- Un nom de fichier venant de l'extérieur passe toujours par `app/core/paths.py`.
- Une erreur destinée à l'utilisateur hérite de `PanelError`, avec un message français.
- Un processus se lance avec une liste d'arguments, jamais avec `shell=True`.
- Une configuration s'écrit par `ConfigFiles.edit`, qui valide et sauvegarde.
- Les options d'AssettoServer sont lues dans ses fichiers, pas supposées.
- Côté navigateur, les données passent par la fonction `h()`, jamais par `innerHTML`.

## Vérifier son travail

```bash
.venv/bin/python -m pytest
.venv/bin/python -m ruff check app tests scripts
.venv/bin/python scripts/dev/check_js.py
```

Le dernier script demande Node.js. Les tests n'ont besoin ni d'Internet ni d'un vrai serveur.

## Outils

| Commande | Effet |
| --- | --- |
| `scripts/dev/upstream_info.py release` | Affiche la dernière version stable officielle |
| `scripts/dev/upstream_info.py cat CHEMIN` | Affiche un fichier du dépôt AssettoServer |
| `scripts/dev/try_install.py DOSSIER` | Télécharge et installe réellement AssettoServer |
| `scripts/dev/try_server.py DOSSIER` | Démarre puis arrête réellement une installation |
| `scripts/dev/screenshots.py` | Contrôle l'interface dans Edge ou Chrome et crée les captures |

Lancez-les avec le Python de `.venv`. `screenshots.py` demande aussi `pip install playwright`.

## Ajouter une langue

Dans `app/static/js/i18n.js`, le texte français sert de clé. Ajoutez un dictionnaire à `LOCALES`, puis appelez `setLocale`. Les messages d'erreur du backend sont en français et ne sont pas encore traduisibles.

## Versions

Le fichier `VERSION` contient la version du panel, selon le versionnement sémantique :

- MAJOR : changement incompatible ;
- MINOR : nouvelle fonction ;
- PATCH : correction.

Pour préparer une version, lancez toutes les vérifications, modifiez `VERSION` et le badge du README, puis créez une étiquette Git `vX.Y.Z`. La publication automatique n'est pas encore en place.
