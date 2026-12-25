<p align="center">
  <img src="app/static/img/favicon.svg" width="88" alt="Logo d'AssettoServer Manager">
</p>

<h1 align="center">AssettoServer Manager</h1>

<p align="center">
  Installez, configurez et administrez un serveur Assetto Corsa
  <a href="https://github.com/compujuckel/AssettoServer">AssettoServer</a> depuis votre navigateur.
</p>

<p align="center">
  <img alt="Version 0.1.0" src="https://img.shields.io/badge/version-0.1.0-f2c230">
  <img alt="Python 3.11 ou plus" src="https://img.shields.io/badge/python-3.11%2B-3776ab">
  <img alt="Licence MIT" src="https://img.shields.io/badge/licence-MIT-4cc38a">
</p>

> **État du projet : version 0.1.0, en développement.** Le panel fonctionne, mais tout n'a pas encore été testé sur chaque système. Voir [Compatibilité](#compatibilité) et [Roadmap](#roadmap).

## Sommaire

- [Présentation](#présentation)
- [Fonctionnalités](#fonctionnalités)
- [Compatibilité](#compatibilité)
- [Installation rapide](#installation-rapide)
- [Essayer sans vrai serveur](#essayer-sans-vrai-serveur)
- [Créer son premier serveur](#créer-son-premier-serveur)
- [Configuration](#configuration)
- [Mettre à jour le panel](#mettre-à-jour-le-panel)
- [Documentation](#documentation)
- [Architecture](#architecture)
- [Sécurité](#sécurité)
- [Roadmap](#roadmap)
- [Contribuer](#contribuer)
- [Licence et remerciements](#licence-et-remerciements)

## Présentation

AssettoServer est un serveur Assetto Corsa orienté conduite libre, avec trafic IA. Il se règle normalement en modifiant des fichiers INI et YAML à la main. AssettoServer Manager remplace ces manipulations par une interface web en français.

Le panel télécharge AssettoServer depuis son dépôt officiel. Vous n'avez pas besoin d'un serveur déjà installé.

**Ce projet est indépendant** d'AssettoServer et de Kunos Simulazioni. Il ne fournit ni voitures ni circuits : vous devez posséder Assetto Corsa pour récupérer leurs données.

![Tableau de bord en mode simulation](assets/screenshots/dashboard.png)

| Trafic IA | Assistant d'installation |
| --- | --- |
| ![Trafic IA](assets/screenshots/trafic-ia.png) | ![Assistant d'installation](assets/screenshots/assistant-installation.png) |

Captures réelles de l'interface, prises en mode simulation : le serveur et ses données sont fictifs. Autres vues : [éditeur](assets/screenshots/editeur-configuration.png), [logs](assets/screenshots/logs.png), [sauvegardes](assets/screenshots/sauvegardes.png), [paramètres](assets/screenshots/parametres.png).

## Fonctionnalités

| Domaine | Ce que fait le panel |
| --- | --- |
| Installation | Dernière version stable ou version précise, avec progression en direct et test de l'exécutable |
| Maintenance | Mise à jour, réparation et réinstallation, toujours précédées d'une sauvegarde |
| Serveur | Démarrage, arrêt propre, redémarrage et détection des arrêts inattendus |
| Tableau de bord | État, joueurs, voitures IA, circuit, météo, processeur, mémoire et disque |
| Logs | Recherche, filtre par niveau, actualisation automatique et téléchargement |
| Console | Commandes envoyées par RCON, l'interface officielle d'AssettoServer |
| Trafic IA | Édition de `entry_list.ini`, à l'unité ou par groupe |
| Configuration | Formulaires et éditeurs de texte pour `server_cfg.ini` et `extra_cfg.yml` |
| Contenu | Inventaire des voitures et circuits, import d'archives ZIP contrôlées |
| Sauvegardes | Manuelles ou automatiques, avec restauration et export ZIP |
| Multi-serveur | Plusieurs installations dans un même panel |

Les éditeurs conservent les commentaires et les clés inconnues. Chaque modification est validée, puis une sauvegarde est créée avant l'écriture.

## Compatibilité

| Système | Panel | Serveur AssettoServer | Vérification |
| --- | --- | --- | --- |
| Windows 10 / 11 x64 | Oui | Oui | Installation, démarrage et arrêt réels essayés sous Windows 11 |
| Windows 11 ARM64 | Prévu | Archive x64, par émulation | Pas encore testé |
| Linux x64 (glibc) | Oui | Archive officielle disponible | Installateur essayé sur Debian 12, Ubuntu 22.04, Fedora et Arch ; serveur de jeu pas encore testé |
| Linux ARM64 (glibc) | Prévu | Archive officielle disponible | Pas encore testé |
| macOS Apple Silicon | Oui | **Non : aucune version officielle** | Script d'installation essayé |
| macOS Intel | Prévu | **Non : aucune version officielle** | Pas encore testé |

Sur macOS, le panel peut servir à découvrir l'interface en mode simulation. Le serveur de jeu doit tourner sous Windows ou Linux.

**Prérequis :** Python 3.11 ou plus, Git, un accès à GitHub et au moins 500 Mio libres pour AssettoServer, sans compter les voitures et circuits.

## Installation rapide

### Windows (PowerShell)

```powershell
git clone https://github.com/XenoXzOFF/AssettoCorsaHub.git
cd AssettoCorsaHub
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
powershell -ExecutionPolicy Bypass -File scripts\start.ps1
```

### Linux

```bash
git clone https://github.com/XenoXzOFF/AssettoCorsaHub.git
cd AssettoCorsaHub
bash scripts/install.sh
```

Le script propose d'**installer**, de **mettre à jour** ou de **désinstaller** le panel. Lancé en root (ou avec `sudo`), il demande s'il faut créer un **compte dédié** (recommandé) ou utiliser **root**. Il vérifie toutes les dépendances, installe celles qui manquent, règle l'accès au panel et propose le démarrage automatique. Lancé avec un compte ordinaire, il installe le panel dans ce compte ; démarrez-le ensuite avec `bash scripts/start.sh`.

Sur un serveur distant, le script affiche la commande du tunnel SSH à ouvrir depuis votre ordinateur.

### macOS

```bash
git clone https://github.com/XenoXzOFF/AssettoCorsaHub.git
cd AssettoCorsaHub
bash scripts/install_macos.sh
bash scripts/start.sh
```

Le script crée un environnement Python isolé, installe les dépendances puis affiche une adresse et un **code d'installation**. Ouvrez cette adresse, saisissez le code et choisissez votre nom et votre mot de passe (12 caractères au minimum). Pour arrêter le panel, appuyez sur `Ctrl+C`.

L'installation de Python, le démarrage automatique et la désinstallation sont détaillés dans le [guide d'installation](docs/installation.md).

## Essayer sans vrai serveur

Le mode simulation propose l'interface complète avec un faux serveur et ses propres données, dans `data/simulation`. Il ne télécharge pas AssettoServer.

```powershell
# Windows
powershell -ExecutionPolicy Bypass -File scripts\start.ps1 -Simulation
```

```bash
# Linux et macOS
bash scripts/start.sh --simulation
```

Une [démo statique](demo/README.md), sans installation ni backend, est aussi incluse dans le dépôt, avec tous les guides dans sa page **Documentation**. Elle n'est pas encore publiée en ligne : suivez [Mettre en ligne le site et la démo](docs/demo-site.md).

## Créer son premier serveur

1. Ouvrez **Installation AssettoServer**, choisissez un dossier vide et cliquez sur **Installer**.
2. Dans **Contenu > Importer**, ajoutez les données de vos voitures et de votre circuit au format ZIP.
3. Dans **Configuration générale > Serveur**, choisissez le nom, le circuit et les ports.
4. Dans **Trafic IA**, remplacez les deux voitures d'exemple par des modèles que vous avez importés.
5. Dans le **Dashboard**, cliquez sur **Démarrer**.

Si le serveur s'arrête aussitôt, la page **Console et logs** en donne la raison. Le cas le plus courant est `No data.acd found` : les données d'une voiture manquent. Voir le [guide pas à pas](docs/assettoserver-installation.md).

## Configuration

Les réglages du panel se font par variables d'environnement ou dans un fichier `.env` à créer à la racine. Un [modèle prêt à copier](docs/configuration.md#modèle-de-fichier-env) est fourni.

| Variable | Défaut | Rôle |
| --- | --- | --- |
| `ASM_HOST` | `127.0.0.1` | Adresse d'écoute |
| `ASM_PORT` | `8420` | Port du panel |
| `ASM_ALLOWED_HOSTS` | `127.0.0.1,localhost` | Noms d'hôte acceptés |
| `ASM_COOKIE_SECURE` | `0` | Mettre `1` derrière un proxy HTTPS |
| `ASM_DATA_DIR` | `data/panel` | Base, sauvegardes et logs du panel |
| `ASM_MAX_UPLOAD_MB` | `2048` | Taille maximale d'une archive importée |
| `ASM_SIMULATION` | `0` | Active le mode simulation |
| `ASM_UPDATER` | vide | Défini par les scripts de lancement (`service` ou `supervisor`) ; ne pas le modifier |

Détails et accès distant : [configuration du panel](docs/configuration.md).

## Mettre à jour le panel

Arrêtez le panel, copiez le dossier `data`, puis lancez :

```bash
git pull
.venv/bin/python -m pip install -r requirements.txt
```

Si le panel a été installé en root sous Linux, lancez plutôt `git pull` puis `bash scripts/install.sh` : le script garde vos choix et redémarre le service.

Sous Windows, remplacez `.venv/bin/python` par `.\.venv\Scripts\python.exe`. La version du panel et celle d'AssettoServer sont indépendantes : AssettoServer se met à jour depuis la page **Installations**.

## Documentation

| Guide | Contenu |
| --- | --- |
| [Accueil](docs/index.md) | Par où commencer |
| [Installation](docs/installation.md) | Windows, Linux, macOS, démarrage automatique |
| [Configuration](docs/configuration.md) | Fichier `.env` et accès distant |
| [Installer AssettoServer](docs/assettoserver-installation.md) | De l'assistant au premier démarrage |
| [Gérer le serveur](docs/server-management.md) | Démarrage, états, logs et console |
| [Trafic IA](docs/ai-traffic.md) | Voitures, modes IA et densité |
| [Éditeurs](docs/config-editors.md) | Fichiers INI et YAML |
| [Sauvegardes](docs/backups.md) | Création, restauration, conservation |
| [Sécurité](docs/security.md) | Protections, permissions et HTTPS |
| [Site et démo](docs/demo-site.md) | GitHub Pages ou votre propre serveur |
| [Dépannage](docs/troubleshooting.md) | Problèmes fréquents |
| [FAQ](docs/faq.md) | Questions courantes |
| [API REST](docs/api.md) | Toutes les routes |
| [Architecture et plan](docs/architecture.md) | Principes, limites et phases à venir |
| [Audit](AUDIT.md) | Problèmes trouvés, corrigés et ouverts |
| [Développement](docs/development.md) | Architecture, tests et outils |
| [Contribution](docs/contributing.md) | Proposer une modification |

## Architecture

```text
Navigateur  --  JavaScript sans framework
     |   REST + Server-Sent Events
app/api       Routes FastAPI, session et CSRF
app/panel.py  Opérations combinant plusieurs services
app/services  Installation, processus, INI, YAML, sauvegardes, logs
app/core      Réglages, erreurs, chemins, SQLite
```

Les fichiers du serveur restent la référence : le panel les relit au lieu d'en garder une copie dans sa base. Voir [Développement](docs/development.md).

## Sécurité

- Le panel n'écoute que sur votre machine par défaut.
- Le mot de passe est haché avec Argon2id, et les tentatives de connexion sont limitées.
- Les sessions utilisent un cookie `HttpOnly` et un jeton CSRF.
- Les archives sont contrôlées avant extraction, et aucune commande ne passe par un shell.
- Le panel n'a pas besoin des droits administrateur. Sous Linux, l'installateur peut créer un compte dédié ; faire tourner le panel en root reste possible, mais **déconseillé**.

N'ouvrez jamais le port 8420 directement sur Internet. Utilisez un VPN ou un proxy HTTPS, comme expliqué dans le [guide de sécurité](docs/security.md).

## Roadmap

- [x] Installation et mise à jour d'AssettoServer
- [x] Gestion du processus, des logs et de la console RCON
- [x] Éditeurs INI et YAML, trafic IA
- [x] Sauvegardes et restauration
- [x] Authentification et mode simulation
- [x] Interface contrôlée dans un navigateur, sur ordinateur et en largeur mobile
- [x] Documentation, page de présentation et démo statique
- [x] Script d'installation Windows
- [x] Scripts d'installation Linux et macOS
- [x] Service système Linux, avec compte dédié ou root
- [x] Assistant de premier lancement et diagnostic de connexion
- [ ] Interface entièrement en direct, sans rechargement
- [ ] Page des mises à jour du panel (l'API existe déjà)
- [ ] Courses, chronos et résultats
- [ ] Plusieurs utilisateurs et permissions par serveur
- [ ] Tests sous Linux et macOS : workflow écrit, tous les essais doivent encore réussir
- [ ] Mise en ligne du site et de la démo : workflow écrit, à activer
- [ ] Releases automatiques : workflow écrit, à valider avec une première version
- [ ] Image Docker
- [ ] Traduction anglaise

Les cases cochées désignent des éléments réellement essayés, sous Windows 11 ou sur les machines de GitHub Actions.

## Contribuer

Les [rapports de bug et propositions](https://github.com/XenoXzOFF/AssettoCorsaHub/issues) sont les bienvenus. Lisez d'abord le [guide de contribution](CONTRIBUTING.md) et le [code de conduite](CODE_OF_CONDUCT.md). Pour une faille, suivez la [politique de sécurité](SECURITY.md). Les changements sont listés dans le [journal des modifications](CHANGELOG.md).

## Licence et remerciements

© 2026 XenoXzOFF. Projet distribué sous [licence MIT](LICENSE).

Merci à l'équipe d'[AssettoServer](https://github.com/compujuckel/AssettoServer), sans qui ce panel n'aurait pas d'objet, et aux projets FastAPI, Uvicorn, Pydantic, PyYAML, psutil, HTTPX et argon2-cffi.
