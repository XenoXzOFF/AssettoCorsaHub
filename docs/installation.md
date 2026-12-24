# Installer le panel

Le panel s'installe dans un environnement Python isolé. Il n'a pas besoin de droits administrateur.

## 1. Installer Python et Git

Il faut Python 3.11 ou plus. Vérifiez avec `python --version` ou `python3 --version`.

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

C'est la méthode conseillée. Le script effectue les étapes 3 et 5 ci-dessous. Vous pouvez le relancer sans risque : il garde le mot de passe existant.

| Système | Installer | Lancer |
| --- | --- | --- |
| Windows | `powershell -ExecutionPolicy Bypass -File scripts\install.ps1` | `powershell -ExecutionPolicy Bypass -File scripts\start.ps1` |
| Linux | `bash scripts/install.sh` | `bash scripts/start.sh` |
| macOS | `bash scripts/install_macos.sh` | `bash scripts/start.sh` |

Pour lancer aussi le panel à l'ouverture de votre session, ajoutez `-StartAtLogon` sous Windows ou `--service` sous Linux et macOS.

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

## 5. Créer le mot de passe administrateur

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

Ces méthodes n'ont pas encore été essayées en conditions réelles : vérifiez le résultat après un redémarrage.

### Linux, service utilisateur

`bash scripts/install.sh --service` installe un service systemd dans votre compte, sans `sudo`. Pour qu'il reste actif sans session ouverte, lancez une fois `sudo loginctl enable-linger VOTRE_COMPTE`.

```bash
systemctl --user status assettoserver-manager
systemctl --user restart assettoserver-manager
systemctl --user disable --now assettoserver-manager
```

### Linux, service système avec compte dédié

Cette variante convient à un serveur distant. Elle utilise le dossier `/opt/assettoserver-manager`.

```bash
sudo useradd --system --create-home --shell /usr/sbin/nologin asm
sudo git clone https://github.com/XenoXzOFF/AssettoCorsaHub.git /opt/assettoserver-manager
sudo chown -R asm:asm /opt/assettoserver-manager
cd /opt/assettoserver-manager
sudo -u asm python3 -m venv .venv
sudo -u asm .venv/bin/python -m pip install -r requirements.txt
sudo -u asm .venv/bin/python -m app set-password
```

Créez `/etc/systemd/system/assettoserver-manager.service` :

```ini
[Unit]
Description=AssettoServer Manager
After=network-online.target
Wants=network-online.target

[Service]
User=asm
Group=asm
WorkingDirectory=/opt/assettoserver-manager
ExecStart=/opt/assettoserver-manager/.venv/bin/python -m app
Restart=on-failure
KillMode=process
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
```

`KillMode=process` laisse les serveurs de jeu en marche quand vous redémarrez le panel. Activez ensuite le service :

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now assettoserver-manager
systemctl status assettoserver-manager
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

## Désinstaller

1. Arrêtez les serveurs depuis le panel, puis le panel lui-même.
2. Supprimez le service ou la tâche de démarrage automatique.
3. Sauvegardez ce que vous voulez garder, puis supprimez le dossier du panel.

**Attention :** l'emplacement proposé par l'assistant pour AssettoServer se trouve dans `data/panel/servers`. Supprimer le dossier du panel supprime aussi ces serveurs et toutes les sauvegardes.
