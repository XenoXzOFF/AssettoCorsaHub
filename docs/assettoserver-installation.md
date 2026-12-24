# Installer AssettoServer

Ce guide va de l'assistant au premier démarrage.

## Avant de commencer

- Un serveur Windows x64, Linux x64 ou Linux ARM64. AssettoServer ne publie pas de version macOS.
- Au moins 500 Mio libres, plus la place des voitures et circuits.
- Une copie d'Assetto Corsa, pour récupérer les données de contenu.

## 1. Lancer l'assistant

Ouvrez **Installation AssettoServer**. La page affiche le système détecté et l'archive officielle correspondante.

1. Donnez un nom au serveur.
2. Choisissez une version. « Dernière version stable » convient dans la plupart des cas ; les préversions sont signalées.
3. Indiquez un dossier **vide ou inexistant**. Les dossiers système sont refusés.
4. Cliquez sur **Installer**.

Le panel effectue alors ces étapes :

1. contrôle du système, du dossier et de l'espace disque ;
2. téléchargement depuis le dépôt GitHub officiel ;
3. contrôle de la taille, et de la somme SHA-256 si GitHub la publie ;
4. extraction contrôlée dans un dossier temporaire ;
5. test de l'exécutable avec `--help` ;
6. mise en place des fichiers et création de la configuration initiale.

En cas d'échec, le dossier créé est supprimé. La version stable v0.0.54 n'a pas de somme de contrôle publiée : le panel l'indique et vérifie seulement la taille.

## 2. Ajouter les voitures et le circuit

AssettoServer ne contient aucun contenu de jeu. Le serveur attend cette structure :

```text
content/
  cars/<modele>/data.acd
  cars/<modele>/skins/<skin>/
  tracks/<circuit>/
```

Dans votre copie du jeu, ces dossiers se trouvent aussi sous `content/cars` et `content/tracks`. Pour les importer :

1. créez un ZIP contenant un dossier par voiture, ou par circuit ;
2. ouvrez **Contenu > Importer** ;
3. choisissez le type, puis le fichier ZIP.

Les chemins de type `content/cars/...` dans l'archive sont aussi reconnus. Voitures et circuits s'importent séparément. Limites : 20 000 fichiers et 4 Gio une fois extraits. Les fichiers exécutables sont refusés.

Ne redistribuez pas de contenu dont vous n'avez pas les droits.

## 3. Régler le serveur

Dans **Configuration générale > Serveur** :

- **Circuit** : nom exact du dossier dans `content/tracks` ;
- **Configuration de piste** : à remplir seulement si le circuit a plusieurs tracés ;
- **Mot de passe administrateur** : déjà généré au hasard, vous pouvez le changer (8 caractères au minimum) ;
- **Nombre maximum de joueurs** et ports.

Dans **Trafic IA**, la configuration initiale contient deux `abarth500`. Remplacez-les par des modèles que vous avez importés. Le skin doit être le nom d'un dossier de `skins`.

## 4. Démarrer

Cliquez sur **Démarrer** dans le Dashboard. Au premier lancement, AssettoServer crée `cfg/extra_cfg.yml` avec les options de sa version. L'onglet **Options AssettoServer** devient alors utilisable.

Si l'état passe à **Erreur**, ouvrez **Console et logs** puis le [guide de dépannage](troubleshooting.md).

## 5. Ouvrir les ports

Pour accueillir des joueurs extérieurs, ouvrez ces ports dans le pare-feu et redirigez-les sur la box. Valeurs par défaut :

| Port | Protocole | Usage |
| --- | --- | --- |
| 9600 | UDP et TCP | Jeu |
| 8081 | TCP | Informations du serveur pour Content Manager |

**N'ouvrez pas le port 8420**, celui du panel.

## Ajouter un serveur existant

Dans **Installations**, indiquez le dossier qui contient l'exécutable AssettoServer. Le panel n'y change rien. Sa version est lue dans les logs, si elle s'y trouve.

## Mettre à jour, réparer, réinstaller

Ces actions sont dans **Installations**. Le serveur doit être arrêté, et une sauvegarde du programme et des configurations est créée d'abord.

| Action | Effet |
| --- | --- |
| Mettre à jour | Installe la version choisie, la dernière stable par défaut |
| Réparer | Remplace seulement les fichiers du programme absents ou modifiés |
| Réinstaller | Remplace tous les fichiers du programme |

Vos fichiers existants dans `cfg`, `content`, `presets` et `logs` ne sont pas remplacés. Si la copie échoue, l'état précédent est rétabli.

## Retirer un serveur

**Retirer** demande de recopier le nom de l'installation. Par défaut, les fichiers restent sur le disque. L'option de suppression n'existe que pour les dossiers créés par le panel. Elle efface tout le dossier : exportez d'abord une [sauvegarde](backups.md).
