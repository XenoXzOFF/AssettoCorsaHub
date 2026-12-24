# Mettre en ligne le site et la démo

Le site regroupe la page de présentation, cette documentation et une démo complète du panel. Ce sont des fichiers statiques : ni base de données, ni Python une fois construits.

La démo reprend l'interface réelle avec des données fictives. Elle n'agit sur aucun serveur et sa page **Documentation** contient tous les guides. Vous pouvez donc la publier sans risque pour votre vrai panel.

## Avec GitHub Pages

C'est la méthode la plus simple : gratuite, en HTTPS et mise à jour à chaque envoi sur `main`.

1. Sur GitHub, ouvrez le dépôt puis **Settings > Pages**.
2. Dans **Build and deployment**, choisissez **GitHub Actions** comme **Source**.
3. Ouvrez l'onglet **Actions**, choisissez **Site**, puis **Run workflow**.

L'adresse s'affiche à la fin de l'exécution. Pour ce dépôt, c'est `https://xenoxzoff.github.io/AssettoCorsaHub/`, avec la démo dans `demo/`.

L'étape 2 ne se fait qu'une fois. Tant qu'elle manque, l'exécution **Site** échoue à l'étape `configure-pages`.

## Sur votre propre serveur Linux

Cet exemple convient à un serveur Debian ou Ubuntu, connecté en root. Il utilise le serveur web [Caddy](https://caddyserver.com/), qui obtient lui-même un certificat HTTPS.

Construisez d'abord les fichiers, depuis le dossier cloné du dépôt :

```bash
apt install python3-venv caddy
python3 -m venv /tmp/site-venv
/tmp/site-venv/bin/python -m pip install -r requirements-dev.txt
SITE_URL=https://demo.example.com /tmp/site-venv/bin/python scripts/build_site.py dist/site
mkdir -p /var/www/assetto-demo
cp -r dist/site/. /var/www/assetto-demo/
```

Remplacez `demo.example.com` par un nom de domaine qui pointe vers votre serveur. Ajoutez ensuite ce bloc à `/etc/caddy/Caddyfile` :

```text
demo.example.com {
    root * /var/www/assetto-demo
    file_server
}
```

Rechargez Caddy, puis ouvrez votre domaine :

```bash
systemctl reload caddy
```

Les ports 80 et 443 doivent être ouverts dans le pare-feu. Pour mettre le site à jour, lancez `git pull`, puis de nouveau la construction et la copie.

## Sur votre ordinateur

```bash
python -m pip install -r requirements-dev.txt
python scripts/build_site.py dist/site
python -m http.server 8000 --bind 127.0.0.1 --directory dist/site
```

Ouvrez <http://127.0.0.1:8000/> pour le site et <http://127.0.0.1:8000/demo/> pour la démo. Ouvrir directement les fichiers sans serveur web ne fonctionne pas : les navigateurs bloquent alors les modules JavaScript.
