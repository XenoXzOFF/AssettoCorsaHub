# Architecture et plan de développement

Ce document décrit l'architecture retenue et l'ordre des travaux. Les bugs connus sont dans [AUDIT.md](https://github.com/XenoXzOFF/AssettoCorsaHub/blob/main/AUDIT.md).

## Principes

- **Les fichiers d'AssettoServer font foi.** Le panel les relit et ne modifie que les valeurs changées.
- **Le panel tourne sans privilège.** Seul le remplacement du programme passe par un service séparé, qui n'accepte qu'un numéro de version.
- **Un seul flux par onglet.** Le serveur envoie les changements par SSE et le navigateur envoie ses actions par l'API REST.
- **Aucune promesse sans source.** Une donnée qu'AssettoServer ne fournit pas est annoncée comme indisponible.

## Organisation

| Dossier | Rôle |
| --- | --- |
| `app/api` | Routes, session, CSRF et permissions |
| `app/panel.py` | Opérations qui combinent plusieurs services |
| `app/services` | Un module par sujet : processus, contenu, sauvegardes, RCON, téléchargements |
| `app/core` | Réglages, base, chemins et écriture sûre des fichiers |
| `app/updater.py` | Remplacement et retour arrière du panel |
| `app/static` | Interface, sans étape de compilation |
| `demo`, `site` | Démo simulée et page de présentation |

## Données

La base SQLite contient aujourd'hui les réglages, les installations, l'état des processus, l'historique et les sessions. Il est prévu d'ajouter :

| Table | Contenu |
| --- | --- |
| `users` | Nom, empreinte du mot de passe, rôle, état du compte |
| `permissions` | Droits d'un utilisateur sur un serveur |
| `invitations` | Jeton haché, rôle et date d'expiration |
| `races` | Courses enregistrées d'un serveur |
| `laps` | Tours lus dans le journal d'AssettoServer |
| `schema_version` | Version du schéma, pour migrer et contrôler un retour arrière |

## Ce qu'AssettoServer permet

Ces points ont été vérifiés dans le code de la version 0.0.54.

| Besoin | Constat |
| --- | --- |
| Joueurs, voitures, connexion | Fournis par son API HTTP |
| Tours, temps et coupures de piste | Écrits dans le journal à chaque tour |
| Position et écarts en direct | Non fournis par l'API HTTP |
| Fichiers de résultats de session | Non créés |
| Commandes | Par RCON : `kick`, `ban`, `settime`, `setweather`, `say`, etc. |
| Contenu manquant | Seuls des liens sont annoncés ; AssettoServer n'héberge aucun fichier |

Les **résultats** seront donc construits par le panel à partir des tours lus dans le journal. Ils ne contiendront ni écarts ni positions en direct.

## Phases

Une phase n'est terminée que lorsque ses tests passent sur GitHub Actions et que sa documentation est à jour.

| Phase | Contenu |
| --- | --- |
| 1. Interface en direct | Flux unique, vue de tous les serveurs, page des mises à jour, joueurs, listes d'accès, liens CDN |
| 2. Identité visuelle | Couleurs, photos libres de droits, en-têtes et vignettes de circuits, conservation des sauvegardes |
| 3. Courses | Course rapide, courses enregistrées, sessions, voitures et grille |
| 4. Chronos et résultats | Lecture des tours, meilleurs temps, historique |
| 5. Utilisateurs | Rôles, permissions par serveur, invitations, journal d'audit |
| 6. Contenu | Manifeste CDN avec SHA-256, import multiple, doublons, clonage et export d'un serveur |
| 7. Publication | Première version, site et démo en ligne |
