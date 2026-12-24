# Installer le panel

Le panel s'installe dans un environnement Python isolé. Il n'a pas besoin de droits administrateur pour fonctionner.

## 1. Installer Python et Git

Git suffit si vous utilisez le script d'installation : il installe Python lorsqu'il manque, avec `winget` sous Windows et Homebrew sous macOS. Pour une installation à la main, il faut Python 3.11 ou plus. Vérifiez avec `python --version` ou `python3 --version`.

**Windows**

```powershell
winget install Python.Python.3.12
winget install Git.Git
```

Fermez puis rouvrez PowerShell après l'installation.

**Debian 12 et Ubuntu 24.04, ou plus récents**

```bash
sudo apt update
sudo apt install python3 python3-venv git
```

Les versions antérieures de ces distributions peuvent fournir un Python trop ancien.

**Fedora**

```bash
sudo dnf install python3 git
```

**Arch Linux**

```bash
sudo pacman -S python git
```

**macOS, avec Homebrew**

```bash
brew install python git
```

## 2. Télécharger le panel

```bash
git clone https://github.com/XenoXzOFF/AssettoCorsaHub.git
cd AssettoCorsaHub
```

Les commandes suivantes se lancent toutes depuis ce dossier.

## Installation avec le script

C'est la méthode conseillée. Le script effectue les étapes 3 et 5 ci-dessous. Sous Linux, il commence par demander s'il faut installer, mettre à jour ou désinstaller le panel. Vous pouvez le relancer sans risque : il garde le compte existant.

| Système | Installer | Lancer |
| --- | --- | --- |
| Windows | `powershell -ExecutionPolicy Bypass -File scripts\install.ps1` | `powershell -ExecutionPolicy Bypass -File scripts\start.ps1` |
| Linux | `bash scripts/install.sh` | `bash scripts/start.sh` |
| macOS | `bash scripts/install_macos.sh` | `bash scripts/start.sh` |

Pour lancer aussi le panel à l'ouverture de votre session, ajoutez `-StartAtLogon` sous Windows ou `--service` sous Linux et macOS.

### Linux en root

Sur un serveur où vous êtes connecté en root, lancez `bash scripts/install.sh`. Avec un compte qui a `sudo`, lancez `sudo bash scripts/install.sh`. Le script pose ces questions :

| Question | Choix |
| --- | --- |
| Compte | Compte dédié, `asm` par défaut (recommandé), ou root |
| Accès | Tunnel SSH (recommandé), ou accès direct par le réseau en HTTP |
| Démarrage | Service système, lancé avec la machine |

| | Compte dédié | root |
| --- | --- | --- |
| Emplacement | `/opt/assettoserver-manager` | Le dossier cloné |
| Droits | Le compte n'écrit que dans `data` | Toute la machine |

Le dossier cloné sert ensuite aux mises à jour : gardez-le.

Avant d'installer le panel, le script vérifie chaque dépendance et installe aussitôt celles qui manquent, avec `apt`, `dnf` ou `pacman` : Python 3.11 ou plus et son module venv, Git, tar, OpenSSL, les certificats HTTPS et la bibliothèque C++. Avec un compte ordinaire, il passe par `sudo` pour ces paquets seulement. AssettoServer contient déjà .NET : il n'y a rien d'autre à installer pour lui.

Pour une installation sans question :

```bash
sudo bash scripts/install.sh --account asm --service --yes
```

`--root` choisit root, `--network ADRESSE` ouvre l'accès direct et `--help` liste toutes les options. Avec un compte dédié, un mot de passe oublié se remplace ainsi :

```bash
cd /opt/assettoserver-manager
sudo runuser -u asm -- .venv/bin/python -m app set-password
```

Les étapes suivantes décrivent la même installation à la main.

## 3. Installer les dépendances

**Windows**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

**Linux et macOS**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Il n'est pas nécessaire d'« activer » l'environnement : les commandes de ce guide appellent directement le bon Python.

## 4. Régler le panel (facultatif)

Les valeurs par défaut conviennent pour un usage sur la même machine. Sinon, créez un fichier `.env` à partir du modèle du [guide de configuration](configuration.md).

## 5. Créer le compte administrateur

Au premier lancement, le panel affiche une adresse et un code à usage unique. Ouvrez l'adresse, saisissez le code, puis choisissez votre nom et votre mot de passe. Le code empêche un inconnu de créer le compte à votre place ; il est détruit ensuite.

Pour revoir le code, remplacez `set-password` par `setup-code` dans les commandes suivantes. Telles quelles, elles servent à remplacer un mot de passe oublié :

**Windows**

```powershell
.\.venv\Scripts\python.exe -m app set-password
```

**Linux et macOS**

```bash
.venv/bin/python -m app set-password
```

Il doit contenir au moins 12 caractères. Rien ne s'affiche pendant la saisie, c'est normal.

## 6. Lancer le panel

**Windows**

```powershell
.\.venv\Scripts\python.exe -m app
```

**Linux et macOS**

```bash
.venv/bin/python -m app
```

Ouvrez <http://127.0.0.1:8420>. Vous pouvez maintenant [installer AssettoServer](assettoserver-installation.md).

## Démarrage automatique

Le service système Linux est installé et contrôlé à chaque envoi sur GitHub. Les autres méthodes n'ont pas encore été essayées en conditions réelles : vérifiez le résultat après un redémarrage.

### Linux, service utilisateur

`bash scripts/install.sh --service` installe un service systemd dans votre compte, sans `sudo`. Pour qu'il reste actif sans session ouverte, lancez une fois `sudo loginctl enable-linger VOTRE_COMPTE`.

```bash
systemctl --user status assettoserver-manager
systemctl --user restart assettoserver-manager
systemctl --user disable --now assettoserver-manager
```

### Linux, service système

Lancé en root, `scripts/install.sh` propose de créer ce service. Il démarre avec la machine, sans session ouverte :

```bash
systemctl status assettoserver-manager
systemctl restart assettoserver-manager
journalctl -u assettoserver-manager -f
```

Redémarrer le panel laisse les serveurs de jeu en marche. Pour retirer le service :

```bash
sudo systemctl disable --now assettoserver-manager
sudo rm /etc/systemd/system/assettoserver-manager.service
sudo systemctl daemon-reload
```

### Windows avec le Planificateur de tâches

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install.ps1 -StartAtLogon
```

Selon les réglages de Windows, la création de la tâche peut demander un PowerShell administrateur. Le panel, lui, tourne avec votre compte ordinaire.

Le panel démarre à l'ouverture de votre session. Gardez sa fenêtre ouverte, vous pouvez la réduire. Pour retirer la tâche :

```powershell
Unregister-ScheduledTask -TaskName "AssettoServer Manager"
```

### macOS avec launchd

```bash
bash scripts/install_macos.sh --service
```

Pour retirer l'agent :

```bash
launchctl unload ~/Library/LaunchAgents/assettoserver-manager.plist
rm ~/Library/LaunchAgents/assettoserver-manager.plist
```

## Mettre à jour le panel

1. Arrêtez le panel.
2. Copiez le dossier `data` en lieu sûr.
3. Lancez `git pull`, puis la commande `pip install` de l'étape 3.
4. Relancez le panel.

Pour une installation Linux faite en root, `git pull` puis `sudo bash scripts/install.sh` dans le dossier cloné remplacent les étapes 3 et 4. Le compte, les réglages et le mot de passe sont conservés.

## Désinstaller

Sous Linux et macOS, `bash scripts/uninstall.sh` arrête et retire le panel. Il demande s'il faut garder les serveurs, les sauvegardes et les réglages, et les garde par défaut. `--help` liste les options.

Sous Windows, ou à la main :

1. Arrêtez les serveurs depuis le panel, puis le panel lui-même.
2. Supprimez le service ou la tâche de démarrage automatique.
3. Sauvegardez ce que vous voulez garder, puis supprimez le dossier du panel.

**Attention :** l'emplacement proposé par l'assistant pour AssettoServer se trouve dans `data/panel/servers`. Supprimer le dossier du panel supprime aussi ces serveurs et toutes les sauvegardes.
