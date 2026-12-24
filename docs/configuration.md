# Configurer le panel

Le panel lit des variables d'environnement qui commencent par `ASM_`, ainsi que le fichier `.env` placé à la racine du projet. Une variable d'environnement l'emporte sur le fichier. Tout changement demande un redémarrage du panel.

## Modèle de fichier .env

Créez un fichier nommé `.env` à la racine et copiez-y ce modèle. Ce fichier est ignoré par Git. Le mot de passe du panel ne s'y règle pas : il se choisit au premier lancement, dans le navigateur.

```ini
# Adresse et port d'écoute du panel
ASM_HOST=127.0.0.1
ASM_PORT=8420
# Noms d'hôte ou adresses IP acceptés, sans port
ASM_ALLOWED_HOSTS=127.0.0.1,localhost
# 1 uniquement si le panel est servi en HTTPS
ASM_COOKIE_SECURE=0
# Vide : data/panel
ASM_DATA_DIR=
# Taille maximale d'une archive importée, en Mio
ASM_MAX_UPLOAD_MB=2048
# 1 : interface complète avec un faux serveur
ASM_SIMULATION=0
```

## Variables

| Variable | Défaut | Description |
| --- | --- | --- |
| `ASM_HOST` | `127.0.0.1` | Adresse d'écoute. `0.0.0.0` accepte toutes les interfaces réseau |
| `ASM_PORT` | `8420` | Port, de 1 à 65535 |
| `ASM_ALLOWED_HOSTS` | `127.0.0.1,localhost` | Noms ou adresses saisis dans le navigateur, sans port |
| `ASM_COOKIE_SECURE` | `0` | `1` limite le cookie de session au HTTPS |
| `ASM_DATA_DIR` | `data/panel` | Dossier de données du panel |
| `ASM_MAX_UPLOAD_MB` | `2048` | Taille maximale d'un ZIP importé |
| `ASM_SIMULATION` | `0` | `1` active le faux serveur, avec le dossier `data/simulation` par défaut |
| `ASM_UPDATER` | vide | Défini par les scripts de lancement (`service` ou `supervisor`) ; ne pas le modifier |

Pour les options à activer, `1`, `true`, `yes`, `oui` et `on` sont acceptés.

## Dossier de données

| Élément | Contenu |
| --- | --- |
| `panel.db` | Base SQLite : installations, historique, sessions, empreinte du mot de passe |
| `backups/` | Sauvegardes, un dossier par installation |
| `logs/panel.log` | Journal du panel, limité à 2 Mio avec 5 archives |
| `run/` | Sortie du dernier démarrage de chaque serveur |
| `uploads/` | Archives en cours d'import, supprimées ensuite |
| `servers/` | Emplacement proposé pour les nouveaux serveurs |

Certains éléments n'apparaissent qu'à leur première utilisation. Pour déplacer ce dossier, arrêtez le panel, copiez-le en entier, puis changez `ASM_DATA_DIR`. Les serveurs déplacés doivent ensuite être corrigés dans **Installations > Modifier**.

## Accès depuis un autre appareil

Exemple sur un réseau local de confiance, avec un panel à l'adresse `192.168.1.20` :

```ini
ASM_HOST=0.0.0.0
ASM_ALLOWED_HOSTS=127.0.0.1,localhost,192.168.1.20
```

Sans HTTPS, le mot de passe circule en clair sur ce réseau. Pour un accès depuis Internet, suivez le [guide de sécurité](security.md).

## Réglages propres à un serveur

La fréquence des sauvegardes automatiques se choisit dans la page **Paramètres**. Le nom, le circuit, les ports de jeu et la météo se règlent dans les [éditeurs de configuration](config-editors.md).
