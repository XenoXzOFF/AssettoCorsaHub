# Contribuer

Merci de vouloir améliorer le projet. Les corrections de texte sont aussi utiles que le code.

## Signaler un bug

Vérifiez d'abord le [dépannage](troubleshooting.md) et les [issues existantes](https://github.com/XenoXzOFF/AssettoCorsaHub/issues). Indiquez ensuite :

- le système et son architecture ;
- les versions de Python, du panel et d'AssettoServer ;
- les étapes pour reproduire le problème ;
- le résultat attendu et le résultat obtenu ;
- les logs utiles, **sans mot de passe ni adresse IP**.

Pour une faille, suivez plutôt le [guide de sécurité](security.md#signaler-une-faille).

## Proposer une fonction

Décrivez le besoin avant la solution. Pour un changement important, ouvrez une issue avant de coder.

## Envoyer une modification

1. Créez un fork, puis une branche : `git switch -c ma-correction`.
2. Préparez l'[environnement de développement](development.md).
3. Faites un changement limité à un seul sujet.
4. Ajoutez un test si le comportement change.
5. Mettez la documentation à jour.
6. Lancez toutes les vérifications.
7. Ouvrez une pull request qui explique le problème et la solution.

## Style

- Code Python compatible 3.11, lignes de 100 caractères au maximum.
- Commentaires et messages en français simple, noms du code en anglais.
- Pas de nouvelle dépendance sans raison expliquée.
- Pas de fonction annoncée dans la documentation avant qu'elle existe.
- Aucun contenu de jeu, mot de passe ou fichier du dossier `data` dans un commit.

## Conduite

Restez respectueux et concentrez les critiques sur le travail, pas sur les personnes. Le propriétaire du dépôt peut retirer les messages insultants ou discriminatoires.

Les contributions acceptées sont publiées sous la [licence MIT](../LICENSE) du projet.
