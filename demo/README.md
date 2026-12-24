# Démonstration statique

La démo réutilise l'interface réelle du panel. Seul `app/static/js/api.js`, l'unique fichier qui parle au réseau, est remplacé par `demo/api.js`.

- Les données fictives sont dans `demo_data/state.js`.
- La page **Documentation** (`docs.js`) affiche les guides du dossier `docs/`, convertis à la construction.
- Tout reste dans la mémoire de l'onglet : recharger la page remet la démo à zéro.
- Il n'y a aucun backend, donc aucun accès à un fichier, un processus ou une commande.
- La page interdit toute connexion réseau aux scripts avec la règle CSP `connect-src 'none'`.

Pour la construire et l'ouvrir :

```bash
python -m pip install -r requirements-dev.txt
python scripts/build_site.py dist/site
python -m http.server 8000 --bind 127.0.0.1 --directory dist/site
```

Ouvrez ensuite <http://127.0.0.1:8000/demo/>. Pour la publier, suivez [ce guide](../docs/demo-site.md).
