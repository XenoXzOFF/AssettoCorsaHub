# Gérer le serveur

Le serveur actif se choisit dans la liste en haut du menu. Toutes les pages concernent ce serveur.

## États

| État | Signification |
| --- | --- |
| En ligne | Le processus tourne |
| Démarrage | Le processus tourne depuis moins d'une minute et son API HTTP ne répond pas encore |
| Arrêté | Le serveur a été arrêté normalement |
| Erreur | Le serveur s'est arrêté sans demande de votre part |

En cas d'erreur, le code de sortie est affiché s'il est connu. AssettoServer v0.0.54 peut renvoyer 0 même après une erreur de configuration : fiez-vous aux logs.

## Démarrer et arrêter

- **Démarrer** refuse un second lancement si le serveur tourne déjà, même s'il a été lancé hors du panel.
- **Arrêter** demande un arrêt propre et attend jusqu'à 20 secondes, puis force l'arrêt. Le panel indique quand il a fallu forcer.
- **Redémarrer** enchaîne les deux.

Fermer le panel n'arrête pas les serveurs lancés. Au retour du panel, ils sont retrouvés automatiquement. Le code de sortie d'un serveur arrêté pendant l'absence du panel reste inconnu.

Le panel ne relance pas un serveur après un arrêt inattendu.

## Tableau de bord

Les données sont actualisées toutes les deux secondes. Le nombre de joueurs, la météo en cours et l'adresse publique viennent de l'API HTTP d'AssettoServer. Un tiret signifie que l'information n'est pas disponible.

Le nombre de voitures IA correspond aux places en mode `auto` ou `fixed` dans `entry_list.ini`, pas aux voitures présentes sur la piste à cet instant.

## Logs

La page **Console et logs** affiche au plus 1 000 lignes et se met à jour toutes les 3 secondes.

- **Dernier démarrage** est la sortie du serveur capturée par le panel. Elle est remplacée à chaque démarrage.
- Les autres fichiers viennent du dossier `logs` d'AssettoServer.

Vous pouvez filtrer par niveau, chercher un texte et télécharger le fichier. Pour les gros journaux, l'affichage porte sur les 4 derniers Mio ; le téléchargement contient tout.

## Console RCON

La console utilise l'interface officielle d'AssettoServer, désactivée par défaut.

1. Dans **Options AssettoServer**, donnez à `RconPort` un port libre, par exemple `9700`.
2. Redémarrez le serveur.
3. Envoyez une commande, par exemple `say Bonjour`. Les commandes s'écrivent sans `/`.

Le panel se connecte avec le mot de passe administrateur du serveur. N'ouvrez pas ce port sur Internet. L'historique ne garde que le premier mot de chaque commande.
