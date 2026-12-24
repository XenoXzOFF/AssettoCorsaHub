# Sauvegardes

Chaque sauvegarde est une archive ZIP placée dans `data/panel/backups`. Elle contient la date, la version d'AssettoServer, son type et la liste de ses fichiers.

## Contenu

| Choix | Ce qui est inclus |
| --- | --- |
| Configurations | `cfg`, `presets` et les fichiers `.txt` à la racine (listes de joueurs) |
| Configurations et contenu | La même chose, plus `content` |
| Programme et configurations | Toute l'installation sauf `content` |
| Installation complète | Toute l'installation |

Les dossiers `logs`, `crash` et `cache` sont toujours exclus.

## Types et conservation

| Type | Création | Conservation |
| --- | --- | --- |
| Manuelle | À votre demande | Jusqu'à suppression |
| Automatique | Chaque jour par défaut | Les 14 dernières |
| Avant modification | Avant l'enregistrement d'un fichier, le remplacement ou la suppression de contenu | Les 30 dernières |
| Avant mise à jour | Avant une mise à jour, réparation ou réinstallation | Jusqu'à suppression |
| Avant restauration | Avant de restaurer | Jusqu'à suppression |

La fréquence automatique se règle dans **Paramètres**. Ces sauvegardes portent sur les configurations, et seulement quand le panel tourne.

Surveillez l'espace disque : les sauvegardes avec contenu peuvent être volumineuses.

## Restaurer

1. Arrêtez le serveur.
2. Ouvrez **Sauvegardes** et cliquez sur **Restaurer**.
3. Confirmez.

L'état actuel est sauvegardé avant toute écriture. Les fichiers présents dans l'archive sont remis en place. Les fichiers ajoutés **depuis** la sauvegarde ne sont pas supprimés.

Si une copie échoue, les fichiers précédents sont rétablis.

## Exporter

**Exporter** télécharge le ZIP. Conservez une copie sur un autre appareil : une panne du disque détruirait à la fois le serveur et ses sauvegardes.

Ces archives contiennent `server_cfg.ini`, donc **les mots de passe du serveur**. Ne les publiez pas.

## Sauvegarder le panel lui-même

Arrêtez le panel et copiez tout le dossier `data`. Le bouton **Paramètres > Exporter les paramètres** produit seulement la liste des installations au format JSON. Il n'existe pas d'import automatique de ce fichier.
