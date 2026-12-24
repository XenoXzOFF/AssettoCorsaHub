# Trafic IA

La page **Trafic IA** modifie `cfg/entry_list.ini`, la liste des places du serveur. Une section `[CAR_n]` correspond à une place, pour un joueur ou pour l'IA.

## Conditions nécessaires

1. `EnableAi` est activé dans **Configuration générale > Options AssettoServer**.
2. Le circuit possède une spline IA. La page **Contenu > Circuits** indique « présente » ou « absente ».
3. Au moins une voiture est en mode `auto` ou `fixed`.
4. Le serveur a été redémarré après les changements.

## Modes

| Mode | Usage de la place |
| --- | --- |
| `none` | Réservée aux joueurs |
| `auto` | IA tant qu'aucun joueur ne l'occupe |
| `fixed` | Toujours réservée à l'IA |

Gardez assez de places `none` ou `auto` pour vos joueurs.

## Ajouter et modifier

- **Ajouter une voiture** crée jusqu'à 255 places identiques en une fois, dans la limite de 255 voitures au total.
- **Modifier** donne accès au modèle, au skin, au pilote, à l'équipe, au mode IA et aux autres clés présentes.
- Pour une modification groupée, cochez des lignes. La case d'en-tête sélectionne toutes les lignes filtrées.

Les listes et la recherche filtrent par modèle, pilote ou n'importe quelle valeur.

## Activer et désactiver

Une voiture désactivée est gardée dans une section `[DISABLED_CAR_n]`, qu'AssettoServer ignore. Vous pouvez la réactiver sans perdre ses réglages. Il doit toujours rester au moins une voiture active.

## Numérotation

AssettoServer ignore les voitures situées après un numéro manquant. Le panel renumérote donc les sections après un ajout, une suppression ou une désactivation.

## Réglages utiles

Ces options se trouvent dans le groupe `AiParams` de `extra_cfg.yml`. Seules celles de votre version sont affichées.

| Option | Effet |
| --- | --- |
| `TrafficDensity` | Densité générale. AssettoServer déconseille de dépasser 1 |
| `AiPerPlayerTargetCount` | Nombre de voitures IA visé par joueur |
| `MaxAiTargetCount` | Limite globale approximative |
| `MaxSpeedKph` | Vitesse maximale par défaut |
| `RightLaneOffsetKph` | Décalage de vitesse pour les voies de droite |
| `TwoWayTraffic` | Autorise l'apparition de voitures en sens inverse |
| `MaxPlayerCount` | Limite de joueurs, pour garder des places à l'IA. `0` désactive |
| `HideAiCars` | Masque le nom des voitures IA |

Changez une valeur à la fois, puis surveillez le processeur dans le Dashboard.
