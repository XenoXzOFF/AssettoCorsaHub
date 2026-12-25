# Audit du 25 décembre 2026

Cet audit porte sur le panel 0.1.0, à partir du commit `2060b16`. Il distingue ce qui a été **constaté en exécutant le code** de ce qui reste à vérifier. Un problème n'est marqué « Corrigé » que si le test indiqué a réussi.

## Méthode

- Lecture du backend, de l'interface, des scripts et des workflows.
- Tests automatisés, analyse de style et contrôle de la syntaxe JavaScript.
- Sondes lancées contre le panel en mode simulation : routes, premier lancement, ports, mises à jour simultanées.
- Parcours complet de l'interface et de la démo dans Microsoft Edge, en 1440 px et 390 px de large.
- `pip-audit` sur les dépendances et `bandit` sur le code.
- Résultats de GitHub Actions sous Linux, Windows et macOS.
- Comparaison avec le code source d'AssettoServer v0.0.54.

## Problèmes corrigés

### ASM-01 — Impossible de créer le compte administrateur

- **Gravité** : CRITICAL
- **Fichiers** : `app/static/js/main.js`, `scripts/install.sh`
- **Fonctionnalité** : premier lancement
- **Explication** : les scripts ne demandaient plus de mot de passe et affichaient l'adresse d'une page d'installation qui n'existait pas dans l'interface.
- **Cause confirmée** : un développement inachevé a été envoyé sur `main`.
- **Correction** : assistant de premier lancement dans `app/static/js/setup.js`, protégé par un code à usage unique.
- **Validation** : `test_first_launch_creates_the_only_account`, `test_setup_code_attempts_are_limited` et parcours dans un navigateur par `scripts/dev/screenshots.py`.

### ASM-02 — Tableau de bord figé

- **Gravité** : HIGH
- **Fichiers** : `app/api/server.py`, `app/static/js/pages-server.js`
- **Fonctionnalité** : état du serveur en direct
- **Explication** : l'interface ouvrait le flux `/events`, qui répondait 404. L'état ne changeait plus sans recharger la page.
- **Cause confirmée** : route retirée avant l'adaptation de l'interface.
- **Correction** : route rétablie ; elle n'envoie désormais que les changements.
- **Validation** : `test_interface_only_calls_existing_routes` compare tous les appels de l'interface aux routes existantes, puis démarrage observé dans un navigateur.

### ASM-03 — Tous les nouveaux serveurs utilisaient les mêmes ports

- **Gravité** : HIGH
- **Fichier** : `app/panel.py`
- **Fonctionnalité** : plusieurs serveurs
- **Explication** : chaque installation recevait 9600, 9600 et 8081. Le second serveur ne pouvait pas démarrer à côté du premier.
- **Cause confirmée** : ports fixes dans le modèle de configuration.
- **Correction** : des ports libres sont attribués à l'installation. Un démarrage en conflit est refusé, avec le nom de l'autre serveur.
- **Validation** : `test_new_servers_get_their_own_ports`.

### ASM-04 — Commandes de console refusées

- **Gravité** : MEDIUM
- **Fichiers** : `app/services/rcon.py`, `app/static/js/pages-server.js`
- **Fonctionnalité** : console RCON
- **Explication** : l'interface suggérait `/help`. En RCON, AssettoServer n'accepte pas le `/` réservé au tchat.
- **Cause confirmée** : lecture du code d'AssettoServer v0.0.54.
- **Correction** : le `/` initial est retiré et l'exemple est devenu `say Bonjour`.
- **Validation** : `test_rcon_protocol` contrôle la commande reçue par un faux serveur RCON. L'essai avec un vrai serveur reste à faire.

### ASM-05 — Retour arrière du panel sans contrôle final

- **Gravité** : MEDIUM
- **Fichier** : `app/updater.py`
- **Fonctionnalité** : mise à jour du panel
- **Explication** : après l'échec d'une mise à jour, l'ancienne version était relancée et annoncée comme rétablie sans vérifier qu'elle répondait.
- **Cause probable** : l'essai Linux de GitHub Actions échouait à cette étape. Il interrogeait le panel avant la fin de son redémarrage.
- **Correction** : le panel est interrogé après le retour arrière, et le message dit s'il ne répond pas.
- **Validation** : `tests/test_panel_updates.py` et `scripts/dev/try_update.py supervisor`, qui installe une version, puis une version cassée. Le même essai avec systemd est lancé par le workflow Tests.

### ASM-06 — Ancienne interface possible après une mise à jour

- **Gravité** : LOW
- **Fichier** : `app/main.py`
- **Fonctionnalité** : fichiers de l'interface
- **Explication** : les scripts étaient servis sans règle de cache. Un navigateur pouvait garder les anciens après une mise à jour.
- **Cause probable** : comportement normal des navigateurs, non reproduit pendant l'audit.
- **Correction** : le navigateur doit revalider chaque fichier.
- **Validation** : `test_index_and_assets_are_served` contrôle l'en-tête.

## Problèmes ouverts

| Identifiant | Gravité | Fichier ou domaine | Constat | Suite prévue |
| --- | --- | --- | --- | --- |
| ASM-07 | HIGH | `app/static/js/` | Seuls l'état du serveur, les logs et les tâches se rafraîchissent seuls. Les autres pages demandent un rechargement, alors que `GET /api/live` signale déjà les changements | Phase 1 |
| ASM-08 | HIGH | Dépôt Git | Des commits automatiques envoient sur `main` des fichiers en cours d'écriture. C'est l'origine d'ASM-01 et d'ASM-02 | Désactiver cet automatisme, ou travailler sur une branche |
| ASM-09 | MEDIUM | `app/api/` | Mises à jour du panel, joueurs, listes d'accès et liens « Install missing content » existent dans l'API, mais pas encore dans l'interface | Phase 1 |
| ASM-10 | MEDIUM | `app/services/backups.py` | Les sauvegardes `manual`, `pre_update` et `pre_restore` ne sont jamais purgées et peuvent remplir le disque | Phase 2, conservation réglable |
| ASM-11 | LOW | `.github/workflows/pages.yml` | La publication du site échoue tant que GitHub Pages n'est pas activé dans les réglages du dépôt | Action du propriétaire |

## Erreur « handshake failed »

Le message affiché par Assetto Corsa ne suffit pas à connaître la cause, et le serveur concerné n'était pas accessible pendant l'audit. **Ce cas n'est donc pas marqué comme corrigé.**

Le diagnostic ajouté dans **Gestion du serveur** contrôle le TCP, l'UDP et le HTTP depuis la machine, chacun avec sa propre méthode. Il lit ensuite la dernière tentative dans le journal d'AssettoServer. Il indique que l'accès depuis Internet ne peut pas être vérifié de l'intérieur, et ne modifie jamais un pare-feu.

## Sécurité

| Point contrôlé | Résultat |
| --- | --- |
| Dépendances | `pip-audit` : aucune vulnérabilité connue |
| Code Python | `bandit` : aucun problème grave ; 2 alertes moyennes examinées, qui sont des comparaisons d'adresse et non des ouvertures de port |
| Injection de commandes | Aucun `shell=True` ; arguments toujours séparés |
| XSS | Données insérées comme texte ; `innerHTML` ne reçoit que des icônes constantes et, dans la démo, les guides du dépôt |
| Accès aux API | Toutes les routes exigent une session, sauf 5 routes publiques listées dans `tests/test_api.py` |
| CSRF, essais répétés, chemins, archives ZIP | Couverts par des tests |

**Limites connues** : un seul compte existe, sans rôles ni permissions. L'archive d'une mise à jour est contrôlée par la somme SHA-256 publiée par GitHub, sans signature propre au projet. Chaque serveur de jeu tourne avec le même compte système que le panel : ils ne sont pas isolés entre eux.

## Compatibilité constatée

| Système | Constat |
| --- | --- |
| Windows 11 | Panel, interface et tests essayés sur une vraie machine |
| Debian 12, Ubuntu 22.04, Fedora, Arch | Script d'installation essayé dans des conteneurs |
| Ubuntu | Service système essayé, avec compte dédié et avec root |
| macOS | Script d'installation essayé ; AssettoServer ne publie aucune version pour ce système |
| Windows 10, macOS Intel, Linux ARM64 | Non essayés |
