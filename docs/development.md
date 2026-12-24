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
| `scripts/build_site.py` | Construit la vitrine, la documentation et la démo dans `dist/site` |
| `scripts/dev/check_site.py` | Contrôle le site et la démo, puis recrée la bannière et l'image de partage |

Lancez-les avec le Python de `.venv`. `screenshots.py` et `check_site.py` demandent aussi `pip install playwright`.

## Site et démo

La démo reprend les fichiers de `app/static` et remplace seulement `api.js` par `demo/api.js`. Si vous ajoutez une route utilisée par l'interface, ajoutez sa version simulée dans ce fichier.

Pour publier le site, choisissez une fois **Settings > Pages > Source : GitHub Actions**. Le workflow `pages.yml` le met ensuite à jour à chaque envoi sur `main`. Le backend du panel n'est jamais publié.

## Ajouter une langue

Dans `app/static/js/i18n.js`, le texte français sert de clé. Ajoutez un dictionnaire à `LOCALES`, puis appelez `setLocale`. Les messages d'erreur du backend sont en français et ne sont pas encore traduisibles.

## Versions

Le fichier `VERSION` contient la version du panel, selon le versionnement sémantique :

- MAJOR : changement incompatible ;
- MINOR : nouvelle fonction ;
- PATCH : correction.

Pour publier une version :

1. lancez toutes les vérifications ;
2. modifiez `VERSION`, le badge du README et `CHANGELOG.md`, avec la date ;
3. fusionnez ces changements dans `main` ;
4. créez et envoyez l'étiquette : `git tag v0.1.0`, puis `git push origin v0.1.0`.

Le workflow `release.yml` relance les tests, vérifie que l'étiquette correspond à `VERSION`, puis publie les archives, leurs sommes SHA-256 et les notes de version.
