# Spike — Réduire la latence d'un appel `claude -p` sans toucher à l'isolation

- **Date :** 2026-12-13 · Claude Code 2.1.339 · Windows 11 · modèle Haiku
- **Décision éclairée :** D34 (latence) — voir [docs/decisions.md](../../docs/decisions.md)
- **Code :** [spike.py](spike.py) (jetable) · résultats bruts : `h3.json`, `h4.json` (H1 et H2 : chiffres ci-dessous, le script a planté sur H2)
- **Précédent :** [spike claude_headless](../claude_headless/README.md) (2026-12-08) : environ 4 s de démarrage du CLI par appel.

## Hypothèses & résultats

| # | Hypothèse | Résultat |
|---|---|---|
| H1 | Le démarrage du CLI coûte encore environ 4 s par appel | ✅ Total 6,3 à 7,5 s, dont 2 à 3 s de travail de l'API : **environ 4 s de démarrage** |
| H2 | Pré-démarrer le processus, puis lui donner la question plus tard, cache ce démarrage | ⚠️ Oui, mais **le CLI n'attend sa question que 3 s** (« no stdin data received in 3s ») : 2,0 s après envoi si on attend 3 s, **échec** si on attend 8 s. Inutilisable pendant qu'Hamza tape |
| H3 | Un processus persistant (`--input-format stream-json`) répond vite à plusieurs questions | ✅ 0,7 à 1,2 s après envoi… mais ❌ **c'est une seule conversation** : à la 3e question, il se souvient du mot secret de la 1re. Fuite de contexte entre appels |
| H4 | Un processus en mode `stream-json`, démarré à l'avance (il attend sans limite), utilisé pour **une seule** question puis jeté | ✅ **1,9 à 3,3 s après envoi** (contre environ 6,5 s à froid), sortie structurée correcte, **aucune fuite** (« aucun » mot secret) |

## Ce qu'on apprend

1. **Le levier n'est pas le modèle mais le démarrage** (confirmé deux fois).
2. **Persistant ≠ sans état.** Un processus qui reçoit plusieurs questions les mémorise : utilisable seulement si l'on accepte une conversation continue par rôle (et jamais partagée entre le cerveau et un agent).
3. **Pré-démarrage jetable** (H4) : on garde « un processus neuf par appel », donc l'isolation et l'absence d'état, mais le démarrage a lieu **pendant qu'Hamza tape**. Gain attendu : environ 4 s par appel, soit environ 8 s sur « réponds à Paul » (cerveau + agent).
4. **Contraintes de H4 :** le prompt système et le schéma JSON sont fixés au lancement du processus. Ce qui change à chaque appel (date et heure) doit passer dans le message. Un processus en attente occupe de la mémoire (un par rôle). Le mode `stream-json` doit être couvert par le test de fumée sécurité.

## Conclusion

H4 est la piste : un « pool » d'un processus pré-démarré par rôle (cerveau, agent mail), utilisé une fois puis remplacé, dans l'implémentation de `LLMClient` (rien ne change ailleurs). Décision D34 à trancher par Hamza.
