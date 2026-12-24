# Assetto Corsa Hub

Panel web pour administrer un serveur Assetto Corsa ou AssettoServer, avec un script `setup.sh` qui récupère, installe et met à jour l'ensemble.

![Vue d'ensemble du panel avec des données de démonstration](docs/apercu.png)

## Fonctions

- **Vue d'ensemble :** circuit, grille et pilotes connectés, lus sur l'API HTTP du serveur de jeu
- **Grille :** ajout, duplication et modification des voitures, livrées, pilotes et places IA
- **Réglages :** circuit, places, aides, conditions et ports de `server_cfg.ini`
- **Trafic IA :** activation, édition de `extra_cfg.yml` et contrôle des prérequis du circuit
- **Presets :** configurations complètes à enregistrer et à appliquer
- **Historique :** copie de chaque fichier avant modification, avec retour en arrière

Le panel fonctionne avec Node.js 24 et SQLite, sans aucune dépendance npm.

## Démonstration

Ouvrez `public/demo.html` dans un navigateur : la page utilise un serveur fictif et n'a besoin d'aucune installation. Sur un panel installé, elle est disponible à l'adresse `/demo`.

Pour la publier avec GitHub Pages, activez **Settings > Pages > Deploy from a branch**, branche `main`, dossier `/ (root)`. Elle sera alors à l'adresse `https://xenoxzoff.github.io/AssettoCorsaHub/public/demo.html`.

## Installation rapide

```bash
curl -fsSLO https://raw.githubusercontent.com/XenoXzOFF/AssettoCorsaHub/main/setup.sh
sudo bash setup.sh install
```

Le script demande les trois chemins du serveur de jeu, télécharge le panel et Node.js si nécessaire, puis crée le service. Le mot de passe du compte `admin` s'affiche une seule fois à la fin ; il se trouve aussi dans `/etc/ac-panel/environment`, lisible par root.

## Prérequis

- Ubuntu 22.04 ou plus récent, ou Debian 11 ou plus récent
- Architecture x86_64, systemd et accès root
- 2 Gio d'espace libre (réglable)
- Un serveur AssettoServer ou acServer déjà installé, hors des dossiers du panel
- Un accès Internet vers GitHub et nodejs.org

## Chemins du serveur de jeu

Ces trois chemins absolus sont **obligatoires**. Le script ne les devine pas : il les demande, puis vérifie leur contenu.

| Variable | Dossier attendu | Contenu vérifié |
|---|---|---|
| `AC_SERVER_DIR` | dossier AssettoServer | exécutable `AssettoServer` ou `acServer` |
| `AC_SERVER_CFG_DIR` | dossier `cfg` | `server_cfg.ini` et `entry_list.ini` |
| `AC_SERVER_CONTENT_DIR` | dossier `content` | `cars` et `tracks` |

Ils peuvent se trouver sur un autre disque et contenir des espaces. Ils sont transmis au panel sous forme de variables d'environnement portant les mêmes noms.

La saisie accepte `~`, la complétion avec Tab et le chemin de l'exécutable à la place de son dossier.

Le script ne modifie jamais le contenu de ces dossiers. Par défaut, le panel y accède en lecture seule : pour qu'il puisse modifier la configuration, acceptez l'écriture quand le script le demande, ou définissez `AC_SERVER_ACCESS=rw`.

Si l'utilisateur `acpanel` n'a pas les droits nécessaires, par exemple quand le serveur est dans `/root`, le script affiche les commandes `setfacl` à exécuter. Il ne les lance qu'après votre accord au clavier, jamais avec `--yes`. Dans `/root`, elles permettent seulement de traverser le dossier, pas d'en lister le contenu.

Seul `cfg` devient modifiable : le dossier du serveur et `content` restent en lecture seule. Redémarrez le serveur de jeu pour appliquer un changement.

## Installation

En mode interactif, le script demande les informations manquantes :

```bash
sudo bash setup.sh install
```

Sans interaction, en remplaçant les valeurs d'exemple par les vôtres :

```bash
sudo AC_SERVER_ACCESS=rw \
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

Le compte, les sessions, les presets et l'historique sont dans `/var/lib/ac-panel/database/panel.db`.

Les sauvegardes utilisent la commande `.backup` de SQLite, cohérente même quand le panel fonctionne, puis contrôlent l'intégrité de la copie.

## Mise à jour et restauration

`update` sauvegarde l'état actuel, construit la nouvelle version à part, applique les migrations service arrêté, puis bascule. Si le panel ne répond pas, l'ancienne version et ses données sont rétablies.

`restore` crée d'abord une sauvegarde de sécurité. Si le code correspondant n'est plus disponible, `--data-only` restaure les données et la configuration en gardant le code actuel, sans garantie de compatibilité.

## Variables

| Variable | Défaut | Rôle |
|---|---|---|
| `AC_PANEL_REPOSITORY` | ce dépôt | dépôt Git du panel |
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
| `AC_PANEL_PORT` | `8080` | port d'écoute |
| `AC_PANEL_HEALTH_PATH` | `/api/health` | endpoint de santé |
| `AC_PANEL_HEALTHCHECK_TIMEOUT` | `60` | attente maximale, en secondes |
| `AC_PANEL_APP_ENV_FILE` | | variables importées à la première installation |
| `AC_PANEL_SECRET_KEYS` | `ADMIN_PASSWORD` | secrets à générer, séparés par des virgules |
| `AC_PANEL_BACKUP_RETENTION` | `10` | sauvegardes conservées, `0` pour illimité |
| `AC_PANEL_MIN_FREE_MB` | `2048` | espace libre minimal, en Mio |
| `AC_PANEL_MEMORY_MAX` | `1G` | mémoire maximale du service |
| `AC_SERVER_ACCESS` | `ro` | accès au dossier `cfg` : `ro` ou `rw` |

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
- **Port déjà utilisé :** définissez `AC_PANEL_PORT`.
- **Accès refusé au serveur de jeu :** donnez à `acpanel` les droits sur les trois dossiers, y compris la traversée des dossiers parents.
- **Erreur `\r` au lancement :** le fichier a des fins de ligne Windows. Ajoutez `*.sh text eol=lf` à `.gitattributes`.

## Développement

```bash
npm ci
npm test
```

Pour lancer le panel, définissez `ADMIN_PASSWORD` (12 caractères minimum), `AC_SERVER_CFG_DIR` et `AC_SERVER_CONTENT_DIR`, puis exécutez `npm start`.

À chaque envoi, GitHub Actions lance les tests du panel et un cycle complet de `setup.sh` sur Ubuntu avec systemd : `test/install.sh` se termine par une purge, ne le lancez que sur une machine jetable.

## Limites

- Les tests utilisent un serveur de jeu simulé : l'affichage en direct reste à vérifier avec votre AssettoServer.
- Le panel ne démarre pas, n'arrête pas et ne redémarre pas le serveur de jeu.
- Enregistrer la grille réécrit les sections `CAR_n` de `entry_list.ini` ; leurs commentaires sont perdus, mais l'ancienne version reste dans l'historique.
- Un seul compte, `admin`. Seule l'architecture x86_64 est prise en charge.
