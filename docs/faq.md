# Questions fréquentes

### Est-ce un projet officiel d'AssettoServer ?

Non. C'est un panel indépendant qui télécharge AssettoServer depuis son dépôt officiel.

### Faut-il posséder Assetto Corsa ?

Oui, pour obtenir les données des voitures et des circuits. Le jeu n'a pas besoin de tourner sur la machine du serveur.

### Le panel fournit-il des mods ?

Non. Il importe seulement les archives que vous choisissez.

### Puis-je gérer plusieurs serveurs ?

Oui. Utilisez un dossier et des ports différents pour chacun. Le serveur affiché se choisit en haut du menu.

### Puis-je continuer à modifier les fichiers à la main ?

Oui. Le panel relit les fichiers. S'ils changent pendant qu'une page est ouverte, il refuse d'écraser votre modification.

### Le serveur s'arrête-t-il si je ferme le navigateur ?

Non. Il continue aussi quand vous arrêtez le panel avec `Ctrl+C`. Fermer la fenêtre de console sous Windows peut en revanche arrêter les programmes qu'elle contient.

### Le serveur redémarre-t-il seul après un plantage ?

Non. Le panel signale l'arrêt inattendu et vous laisse décider.

### Pourquoi pas de serveur sur macOS ?

AssettoServer ne publie pas de version macOS. Utilisez une machine Windows ou Linux.

### Une image Docker est-elle disponible ?

Pas pour le moment.

### Existe-t-il une démonstration en ligne ?

Le dépôt contient une [démo statique](../demo/README.md), qui n'est pas encore publiée. Le mode simulation, décrit dans le [README](../README.md#essayer-sans-vrai-serveur), permet d'essayer l'interface chez vous.

### Le panel envoie-t-il des données ?

Il contacte GitHub pour la liste et les archives d'AssettoServer. Il n'a pas de télémétrie. AssettoServer a son propre comportement réseau, distinct de celui du panel.

### L'interface existe-t-elle en anglais ?

Non. Le code prévoit l'ajout de langues, voir [Développement](development.md#ajouter-une-langue).

### Quelle différence entre la version du panel et celle d'AssettoServer ?

La version du panel est affichée en bas du menu. Celle d'AssettoServer figure dans la page **Installations**. Elles évoluent séparément.
