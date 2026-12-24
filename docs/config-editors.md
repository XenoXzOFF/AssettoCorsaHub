# Éditeurs de configuration

La page **Configuration générale** propose deux formulaires et trois éditeurs de texte.

| Onglet | Fichier | Usage |
| --- | --- | --- |
| Serveur | `server_cfg.ini` | Réglages courants |
| Options AssettoServer | `extra_cfg.yml` | Options propres à AssettoServer |
| `server_cfg.ini` | idem | Texte complet |
| `extra_cfg.yml` | idem | Texte complet |
| `entry_list.ini` | idem | Texte complet, sinon voir [Trafic IA](ai-traffic.md) |

## Ce qui se passe à l'enregistrement

1. Le panel vérifie que le fichier n'a pas changé depuis son ouverture.
2. Il valide le résultat. Un fichier invalide n'est jamais écrit, et la ligne en cause est indiquée quand elle est connue.
3. Il crée une [sauvegarde](backups.md).
4. Il remplace le fichier en une seule opération.

Les formulaires ne changent que les valeurs modifiées. Les commentaires, l'ordre et les clés inconnues sont conservés. **Redémarrez le serveur** pour appliquer les changements.

La validation porte sur la syntaxe et, dans les formulaires, sur le type et les limites des valeurs. Elle ne garantit pas qu'AssettoServer acceptera chaque réglage : consultez les logs au démarrage.

## Formulaire Serveur

Il regroupe le nom, les mots de passe, le circuit, les ports, la météo et les sessions de pratique, de qualification et de course.

- Un champ de session vide n'est pas ajouté au fichier, car la simple présence de `[QUALIFY]` ou `[RACE]` active cette session.
- Si `INFINITE=1` manque dans `[PRACTICE]`, un bouton l'ajoute sans toucher aux autres sections.

## Options AssettoServer

AssettoServer crée `extra_cfg.yml` à son premier démarrage. Avant cela, l'onglet indique que le fichier n'existe pas.

Le panel n'affiche que les options présentes dans ce fichier. Les descriptions, en anglais, sont les commentaires écrits par AssettoServer. Les listes et réglages de plugins ne figurent pas dans le formulaire : modifiez-les dans l'éditeur de texte.

Pour les décimales, le point et la virgule sont acceptés.

## Erreurs courantes

| Message | Solution |
| --- | --- |
| Le fichier a été modifié entre-temps | Rechargez la page, puis refaites la modification |
| La clé est en double | Gardez une seule des deux lignes |
| Clé placée avant toute section | Ajoutez une ligne `[SECTION]` au-dessus |
| Syntaxe YAML invalide | Vérifiez les espaces en début de ligne ; les tabulations sont interdites |

Pour revenir en arrière, restaurez la sauvegarde « Avant modification » correspondante.
