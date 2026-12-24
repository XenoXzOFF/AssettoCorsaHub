# AC Panel : installation et administration

`setup.sh` installe et administre un panel web pour serveur Assetto Corsa : installation, mise à jour avec rollback, sauvegarde, restauration, diagnostic et désinstallation.

> **État du projet**
> Ce dépôt contient le script d'installation, pas le code du panel. Le script n'a pas encore été validé sur un vrai serveur Ubuntu ou Debian : faites un premier essai sur une machine de test.

## Prérequis

- Ubuntu 22.04 ou plus récent, ou Debian 11 ou plus récent
- Architecture x86_64, systemd et accès root
- 2 Gio d'espace libre (réglable)
- Un serveur AssettoServer ou acServer déjà installé, hors des dossiers du panel
- Un panel Node.js avec lockfile (npm, pnpm ou yarn), ou Python avec `requirements.txt` ou `pyproject.toml`
- Une URL du panel qui répond en 2xx sans authentification, pour vérifier son démarrage
- **SQLite uniquement** : un projet qui référence PostgreSQL, MySQL ou MongoDB est refusé

## Chemins du serveur de jeu

Ces trois chemins absolus sont **obligatoires**. Le script ne les devine pas : il les demande, puis vérifie leur contenu.

| Variable | Dossier attendu | Contenu vérifié |
|---|---|---|
| `AC_SERVER_DIR` | dossier AssettoServer | exécutable `AssettoServer` ou `acServer` |
| `AC_SERVER_CFG_DIR` | dossier `cfg` | `server_cfg.ini` et `entry_list.ini` |
| `AC_SERVER_CONTENT_DIR` | dossier `content` | `cars` et `tracks` |

Ils peuvent se trouver sur un autre disque et contenir des espaces. Ils sont transmis au panel sous forme de variables d'environnement portant les mêmes noms.

Le script ne modifie jamais ces dossiers, ni leurs permissions. Par défaut, le panel y accède en lecture seule. Pour qu'il puisse modifier les configurations :

1. définissez `AC_SERVER_ACCESS=rw` ;
2. accordez vous-même les droits nécessaires à l'utilisateur `acpanel`.

## Installation

En mode interactif, le script demande les informations manquantes :

```bash
sudo bash setup.sh install
```

Sans interaction, en remplaçant les valeurs d'exemple par les vôtres :

```bash
sudo AC_PANEL_REPOSITORY="https://exemple.com/votre/panel.git" \
     AC_PANEL_HEALTH_PATH="/votre/endpoint" \
     AC_SERVER_DIR="/chemin/exact/assettoserver" \
     AC_SERVER_CFG_DIR="/chemin/exact/assettoserver/cfg" \
     AC_SERVER_CONTENT_DIR="/chemin/exact/assettoserver/content" \
     bash setup.sh install --yes
```

Les valeurs sont enregistrées dans `/etc/ac-panel/setup.conf`. Pour changer un chemin, relancez `install` avec la nouvelle valeur.

Le panel écoute sur `127.0.0.1` par défaut. Pour un accès distant, utilisez un reverse proxy HTTPS ou un tunnel SSH. Le script ne modifie pas le pare-feu.

## Commandes

| Commande | Effet |
|---|---|
| `sudo bash setup.sh` | menu interactif |
| `sudo bash setup.sh install` | installe, ou répare l'existant |
| `sudo bash setup.sh update` | met à jour, avec retour arrière en cas d'échec |
| `sudo bash setup.sh status` | affiche l'état du panel |
| `sudo bash setup.sh restart` | redémarre et vérifie l'API |
| `sudo bash setup.sh logs --follow` | suit les journaux (`--lines N`, `--errors`) |
| `sudo bash setup.sh backup` | sauvegarde (`--with-code` pour inclure le code) |
| `sudo bash setup.sh restore --backup ID` | restaure une sauvegarde |
| `sudo bash setup.sh doctor` | diagnostic non destructif |
| `sudo bash setup.sh uninstall` | désinstalle en gardant les données |
| `sudo bash setup.sh uninstall --purge` | supprime aussi données, secrets et sauvegardes |

- `--yes` accepte toutes les confirmations, y compris la purge et les migrations reconnues.
- `--non-interactive` ne pose aucune question et s'arrête si une confirmation est nécessaire.
- `--force` reconstruit le panel même si la version n'a pas changé.

## Base SQLite

Configurez le panel pour enregistrer sa base dans `/var/lib/ac-panel/database`. Le nom de la variable à définir dépend du panel ; elle se place dans `/etc/ac-panel/environment`.

Une base enregistrée hors de `/var/lib/ac-panel` **n'est pas sauvegardée**. Le script avertit s'il n'en trouve aucune.

Les sauvegardes utilisent la commande `.backup` de SQLite, cohérente même quand le panel fonctionne, puis contrôlent l'intégrité de la copie.

## Mise à jour et restauration

`update` sauvegarde l'état actuel, construit la nouvelle version à part, applique les migrations service arrêté, puis bascule. Si le panel ne répond pas, l'ancienne version et ses données sont rétablies.

`restore` crée d'abord une sauvegarde de sécurité. Si le code correspondant n'est plus disponible, `--data-only` restaure les données et la configuration en gardant le code actuel, sans garantie de compatibilité.

## Variables

| Variable | Défaut | Rôle |
|---|---|---|
| `AC_PANEL_REPOSITORY` | | dépôt Git du panel |
| `AC_PANEL_BRANCH` | branche par défaut | branche ou tag |
| `AC_PANEL_COMMIT` | | commit exact exigé |
| `AC_PANEL_RELEASE_URL` | | archive HTTPS, à la place de Git |
| `AC_PANEL_RELEASE_SHA256` | | empreinte de l'archive, obligatoire avec l'URL |
| `AC_PANEL_APP_SUBDIR` | | sous-dossier de l'application |
| `AC_PANEL_RUNTIME` | `auto` | `auto`, `node` ou `python` |
| `AC_PANEL_PACKAGE_MANAGER` | `auto` | `auto`, `npm`, `pnpm` ou `yarn` |
| `AC_PANEL_NODE_MAJOR` | détectée | version majeure de Node.js |
| `AC_PANEL_BUILD_CMD` | détectée | build, ou `none` |
| `AC_PANEL_START_CMD` | détectée | démarrage, obligatoire en Python |
| `AC_PANEL_MIGRATE_CMD` | détectée | migration, ou `none` |
| `AC_PANEL_HOST` | `127.0.0.1` | adresse d'écoute |
| `AC_PANEL_PORT` | détecté, sinon `8080` | port d'écoute |
| `AC_PANEL_HEALTH_PATH` | détecté | endpoint de santé |
| `AC_PANEL_HEALTHCHECK_TIMEOUT` | `60` | attente maximale, en secondes |
| `AC_PANEL_APP_ENV_FILE` | | variables importées à la première installation |
| `AC_PANEL_SECRET_KEYS` | | secrets à générer, séparés par des virgules |
| `AC_PANEL_BACKUP_RETENTION` | `10` | sauvegardes conservées, `0` pour illimité |
| `AC_PANEL_MIN_FREE_MB` | `2048` | espace libre minimal, en Mio |
| `AC_PANEL_MEMORY_MAX` | `1G` | mémoire maximale du service |
| `AC_SERVER_ACCESS` | `ro` | accès au serveur de jeu : `ro` ou `rw` |

`AC_PANEL_USER`, `AC_PANEL_SERVICE`, `AC_PANEL_HOME`, `AC_PANEL_DATA` et `AC_PANEL_CONFIG` permettent aussi de changer l'utilisateur, le service et les emplacements lors de la première installation. Si vous changez `AC_PANEL_CONFIG`, redonnez-le à chaque commande.

## Fichiers et permissions

| Chemin | Contenu | Accès |
|---|---|---|
| `/opt/ac-panel` | code et versions | root, lecture seule pour le panel |
| `/var/lib/ac-panel` | base, presets, fichiers envoyés | panel |
| `/var/lib/ac-panel/backups` | sauvegardes | root uniquement |
| `/etc/ac-panel/environment` | variables et secrets | root uniquement |
| `/etc/ac-panel/setup.conf` | paramètres du script | root uniquement |
| `/var/log/ac-panel-setup.log` | journal du script | root uniquement |

Les sauvegardes contiennent les secrets : gardez toute copie externe dans un endroit protégé.

## Codes de sortie

| Code | Signification |
|---|---|
| 0 | succès |
| 1 | erreur générale |
| 2 | argument invalide |
| 3 | prérequis manquant |
| 4 | permissions insuffisantes |
| 5 | conflit ou verrou indisponible |
| 6 | sauvegarde ou restauration échouée |
| 7 | healthcheck échoué |
| 8 | rollback effectué ou requis |

## Dépannage

- **Le panel ne démarre pas :** lancez `doctor`, puis `logs --lines 200`.
- **Endpoint de santé inconnu :** définissez `AC_PANEL_HEALTH_PATH`.
- **Port déjà utilisé :** définissez `AC_PANEL_PORT`.
- **Accès refusé au serveur de jeu :** donnez à `acpanel` les droits sur les trois dossiers, y compris la traversée des dossiers parents.
- **Erreur `\r` au lancement :** le fichier a des fins de ligne Windows. Ajoutez `*.sh text eol=lf` à `.gitattributes`.

## Limites

- L'intégration avec AssettoServer et le trafic IA dépend du panel et reste à vérifier.
- Le panel n'a pas le droit de démarrer ou d'arrêter le service du serveur de jeu.
- Bun, les projets sans lockfile Node.js et les architectures autres que x86_64 ne sont pas pris en charge.
