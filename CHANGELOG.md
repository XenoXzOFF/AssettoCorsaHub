# Journal des modifications

Ce fichier suit le [versionnement sémantique](https://semver.org/lang/fr/). Il concerne la version du panel, pas celle d'AssettoServer.

## [0.1.0] - Non publiée

### Ajouté

- Installation, mise à jour, réparation et réinstallation d'AssettoServer depuis les versions officielles.
- Gestion de plusieurs installations et de leur processus.
- Tableau de bord, logs filtrables et console RCON.
- Éditeurs de `server_cfg.ini`, `extra_cfg.yml` et `entry_list.ini`.
- Gestion du trafic IA, à l'unité ou par groupe.
- Import contrôlé de voitures et de circuits.
- Sauvegardes manuelles et automatiques, restauration et export.
- Compte administrateur protégé par Argon2id, sessions et CSRF.
- Mode simulation et démonstration statique.
- Scripts d'installation pour Windows, Linux et macOS.
- Installation Linux en root : compte dédié ou root au choix, service système.
- Vérification des dépendances et installation automatique de celles qui manquent.
- Page Documentation dans la démo, sommaire et navigation entre guides sur le site.
- Animations de l'interface et du site, désactivées si le système demande moins de mouvement.
- Documentation en français.
- Assistant de premier lancement, protégé par un code à usage unique.
- Mise à jour du panel avec sauvegarde et retour arrière (API et scripts, page à venir).
- Diagnostic de connexion des joueurs : TCP, UDP, HTTP et dernière tentative du journal.
- Ports libres attribués à chaque nouveau serveur, démarrage refusé en cas de conflit.
- Audit et plan de développement.

### Corrigé

- État du serveur figé sur le tableau de bord.
- Commandes de console refusées quand elles commençaient par `/`.
- Interface d'une ancienne version gardée par le navigateur après une mise à jour.
