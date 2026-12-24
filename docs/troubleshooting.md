# Dépannage

Commencez par regarder au bon endroit :

- **le serveur de jeu ne marche pas** : page **Console et logs**, journal « Dernier démarrage » ;
- **le panel ne marche pas** : terminal du panel et fichier `data/panel/logs/panel.log`.

## Le panel

### Python est introuvable ou trop ancien

Vérifiez `python --version`. Il faut 3.11 ou plus. Sous Windows, rouvrez PowerShell après l'installation. Si l'environnement a été créé avec une ancienne version, supprimez `.venv` et recréez-le.

### `No module named app`

La commande doit être lancée depuis la racine du projet, le dossier qui contient `app` et `requirements.txt`.

### `No module named fastapi`

Vous n'utilisez pas le Python de l'environnement. Appelez `.\.venv\Scripts\python.exe` sous Windows ou `.venv/bin/python` ailleurs.

### Le port 8420 est déjà utilisé

Un autre panel tourne peut-être déjà. Sinon, changez `ASM_PORT` dans `.env`.

### `Invalid host header`

L'adresse saisie dans le navigateur n'est pas autorisée. Ajoutez-la, sans port, à `ASM_ALLOWED_HOSTS`, puis redémarrez le panel.

### Mot de passe oublié

Lancez la commande `set-password` du [guide d'installation](installation.md). L'ancien mot de passe et toutes les sessions sont annulés.

### Trop de tentatives

Attendez 15 minutes ou redémarrez le panel.

### La connexion réussit, puis l'écran de connexion revient

`ASM_COOKIE_SECURE=1` exige HTTPS. Remettez `0` si vous utilisez une adresse en `http://`.

## Installation d'AssettoServer

### GitHub est injoignable ou la limite est atteinte

Vérifiez la connexion et le pare-feu. GitHub limite les requêtes anonymes par adresse IP : réessayez une heure plus tard.

### Le test de démarrage a échoué

Sous Linux, les binaires officiels demandent glibc. Une distribution qui utilise musl, comme Alpine, peut ne pas convenir. Vérifiez aussi que le disque n'est pas monté avec l'option `noexec`. Sous Windows, un antivirus peut bloquer le programme.

### Espace disque insuffisant

Libérez de la place ou choisissez un autre disque. Le minimum contrôlé est de 500 Mio.

## Démarrage du serveur

### `'ADMIN_PASSWORD' must not be empty`

Définissez le mot de passe administrateur dans **Configuration générale > Serveur**.

### `No data.acd found`

Le fichier `data.acd` de cette voiture manque. Importez la voiture avec ses données, comme expliqué dans le [guide d'installation du serveur](assettoserver-installation.md).

L'option `IgnoreConfigurationErrors.MissingCarChecksums` permet de démarrer malgré tout, mais des joueurs pourront alors utiliser des données modifiées. Réservez-la à un essai privé.

### Un port est déjà utilisé

Deux serveurs ne peuvent pas partager les mêmes ports. Donnez à chacun des ports UDP, TCP, HTTP et RCON différents.

### `extra_cfg.yml` n'existe pas

AssettoServer le crée au premier démarrage. Démarrez le serveur une fois, même si ce démarrage échoue ensuite pour une autre raison de configuration.

### Arrêt forcé sous Windows

L'arrêt propre exige que le serveur partage la console du panel. S'il a été lancé ailleurs, ou avant un redémarrage du panel, il peut falloir le forcer.

## En jeu

### Les joueurs ne trouvent pas le serveur

Contrôlez les redirections de port et le pare-feu. Pour apparaître dans le lobby, activez **Publier dans le lobby**. Essayez d'abord une connexion depuis le réseau local.

### `Failed to connect: handshake failed`

Le jeu n'a pas pu terminer sa connexion au serveur. Essayez de rejoindre le serveur, puis ouvrez **Gestion du serveur > Connexion des joueurs > Diagnostiquer**. Le panel lit le journal d'AssettoServer et distingue trois cas :

| Constat | Cause | Solution |
| --- | --- | --- |
| Aucune tentative reçue | Le port est fermé avant le serveur | Ouvrir les ports de jeu dans le pare-feu et chez l'hébergeur |
| Tentative refusée | Mot de passe, voiture, places ou bannissement | Corriger la configuration ou le choix du joueur |
| Tentative acceptée | Le port UDP est bloqué, ou le contenu diffère | Ouvrir aussi l'UDP, ou réinstaller le contenu |

Sous Linux, cette commande ouvre dans `ufw` ou `firewalld` les ports de tous vos serveurs :

```bash
sudo bash scripts/open_ports.sh
```

Le port de jeu (9600 par défaut) doit être ouvert en **TCP et en UDP**, et le port HTTP (8081 par défaut) en TCP. Le pare-feu de votre hébergeur se règle dans son propre espace client.

### Aucun trafic IA

Reprenez les quatre conditions du [guide du trafic IA](ai-traffic.md), puis cherchez « AI » dans les logs.

## Demander de l'aide

Ouvrez une [issue](https://github.com/XenoXzOFF/AssettoCorsaHub/issues) avec le système, la version de Python, celle du panel, celle d'AssettoServer, les étapes et le message exact. **Retirez les mots de passe et adresses IP** des logs.
