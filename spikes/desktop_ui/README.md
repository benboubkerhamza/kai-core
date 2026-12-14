# Spike — Interface hybride : fenêtre native + HTML (`pywebview`)

- **Date :** 2026-12-14 · Windows 11 · Python 3.14.10 · WebView2 159 (Edge)
- **Décision éclairée :** D37, Q1 (l'hybride) — voir [docs/decisions.md](../../docs/decisions.md)
- **Code :** [spike.py](spike.py) (fenêtre et carte de mail), [mic_probe.py](mic_probe.py) (sonde micro) — jetables
- **Lancer :** `uv run --no-project --python 3.14 --with pywebview python spikes/desktop_ui/spike.py`

## Hypothèses & résultats

| # | Hypothèse | Résultat |
|---|---|---|
| H0 | `pywebview` (et `pythonnet`, son pont vers WebView2) s'installe sous Python 3.14 sur le poste d'Hamza | ✅ Installation et import réussis ; WebView2 déjà présent (version 159) |
| H1 | La fenêtre s'ouvre vite | ✅ Prête en **1,4 à 1,7 s** |
| H2 | La page appelle Python directement, sans serveur réseau | ✅ **6 à 14 ms** par appel (`js_api`) ; aucun port ouvert |
| H3 | Un mail piégé (HTML, script, image distante) affiché par `textContent` ne fait rien | ✅ Script **non exécuté**, **aucune image** chargée ; une CSP stricte (`default-src 'none'`, `img-src 'none'`) en défense supplémentaire |
| H4 | La page accède au micro (pour la voix, D38) | ⚠️ **Non** si la page est injectée en texte (contexte jugé « non sûr ») ; ✅ **oui** si elle est chargée **depuis un fichier**, toujours sans serveur |

## Ce qu'on apprend

1. **L'hybride tient ses promesses** : une vraie fenêtre, du HTML et du CSS, un pont direct avec Python, et pas de serveur réseau (la surface CSRF / DNS rebinding d'une page web locale disparaît).
2. **La page doit être chargée depuis un fichier** (pas injectée en texte) pour avoir accès au micro.
3. ⚠️ **WebView2 accorde le micro sans demander.** Pratique pour la voix, mais un script injecté pourrait écouter : la règle « jamais le HTML d'un mail, toujours `textContent`, CSP stricte » devient vitale. Deux défenses de plus à prévoir : n'activer le micro que pendant l'écoute, et l'indiquer visiblement.
4. **Pour la voix (D38)**, le micro peut aussi être lu directement par Python (transcription locale) : la page n'aurait alors jamais besoin du micro. À trancher dans D38.
5. Non testé ici, à faire pendant la construction : le raccourci clavier global pour appeler Kai, l'icône près de l'horloge, la fenêtre toujours au premier plan.

## Conclusion

L'hybride est viable sur le poste d'Hamza. On peut écrire l'ADR 0025 (D37) et construire.
