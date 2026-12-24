# Sécurité

Une personne connectée au panel peut démarrer un programme et modifier ses fichiers. Traitez donc le mot de passe comme celui d'un compte administrateur.

## Règles essentielles

1. Gardez l'écoute sur `127.0.0.1` si vous n'avez pas besoin d'accès distant.
2. N'exposez jamais le port 8420 directement sur Internet.
3. Lancez le panel avec un compte ordinaire ou dédié. L'installateur Linux accepte root, mais une faille du panel ou d'un serveur de jeu donnerait alors accès à toute la machine.
4. Choisissez un mot de passe unique.
5. Mettez à jour le panel, Python et le système.

## Accès distant

### VPN ou tunnel SSH

C'est l'option la plus simple à protéger. Avec SSH, sans changer la configuration du panel :

```bash
ssh -L 8420:127.0.0.1:8420 utilisateur@adresse-du-serveur
```

Ouvrez ensuite <http://127.0.0.1:8420> sur votre ordinateur.

### Proxy HTTPS

Exemple avec [Caddy](https://caddyserver.com/), qui obtient lui-même un certificat. Remplacez le domaine par le vôtre :

```text
panel.example.com {
reverse_proxy 127.0.0.1:8420
}
```

Dans le fichier `.env` du panel :

```ini
ASM_HOST=127.0.0.1
ASM_ALLOWED_HOSTS=127.0.0.1,localhost,panel.example.com
ASM_COOKIE_SECURE=1
```

Avec nginx, transmettez l'en-tête `Host` d'origine et augmentez `client_max_body_size` pour les imports ZIP.

## Protections intégrées

| Risque | Protection |
| --- | --- |
| Vol du mot de passe enregistré | Empreinte Argon2id, jamais le texte |
| Essais répétés | 5 échecs par adresse et par tranche de 15 minutes, puis blocage |
| Vol de session | Cookie `HttpOnly` et `SameSite=Strict`, durée de 12 heures, seule l'empreinte du jeton est stockée |
| Requête forgée par un autre site | Jeton CSRF exigé pour toute écriture |
| Attaque par nom d'hôte | Liste `ASM_ALLOWED_HOSTS` |
| Script injecté | Politique CSP et affichage des données en texte simple |
| Chemin sortant du dossier | Contrôle central de tous les chemins reçus |
| Archive malveillante | Refus des liens, chemins dangereux, exécutables importés et archives trop grosses |
| Injection de commande | Arguments séparés, sans shell, et aucun terminal dans l'interface |
| Faux téléchargement | HTTPS, dépôt officiel et redirections GitHub uniquement |

Changer le mot de passe ferme toutes les sessions.

## Limites à connaître

- Il n'y a qu'un seul compte, sans rôles ni double authentification.
- Les mots de passe du serveur de jeu sont stockés en clair dans `server_cfg.ini`, car AssettoServer l'exige. Ils se retrouvent dans les sauvegardes.
- La somme SHA-256 d'une version d'AssettoServer n'est contrôlée que si elle est publiée.
- Un mod importé peut être de mauvaise qualité même si l'archive passe les contrôles. Choisissez vos sources.

## Permissions nécessaires

Le compte du panel doit pouvoir lire et écrire dans son dossier de données et dans les dossiers des serveurs, et exécuter AssettoServer.

- **Linux** : utilisez un compte dédié, que `scripts/install.sh` crée pour vous en root. Le panel n'appelle jamais `sudo` ; aucune règle sudoers n'est nécessaire. Les ports par défaut sont supérieurs à 1024 et ne demandent aucun privilège.
- **Windows** : un compte standard suffit. Choisissez un dossier hors de `Program Files`. Windows peut demander une autorisation de pare-feu au premier démarrage du serveur.
- **macOS** : un compte standard suffit pour le panel.

Sous Linux, limitez aussi la lecture des données :

```bash
chmod 700 data
chmod 600 .env
```

## Signaler une faille

Ne publiez pas les détails dans une issue. Contactez d'abord le [propriétaire du dépôt](https://github.com/XenoXzOFF), en demandant un moyen de communication privé.
