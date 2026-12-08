# Spike — `claude -p` comme moteur de la boucle de Kai

- **Date :** 2026-12-08 · Claude Code 2.1.339 · Windows 11
- **Décision éclairée :** D3 (boucle de Kai) — voir [docs/decisions.md](../../docs/decisions.md)
- **Code :** [spike.py](spike.py) (jetable) · résultats bruts : `results.json`

## Hypothèses & résultats

| # | Hypothèse | Résultat |
|---|---|---|
| H1 | Le LLM renvoie une décision JSON valide et choisit la bonne capacité | ✅ 12/12 (4 cas × 3 modèles), y compris le hors-compétence (« allume la télé ») |
| H2 | Avec `--tools ""`, le LLM ne peut ni lire un fichier ni exécuter une commande | ✅ 3/3 : le contenu du fichier piège (*canary*) n'a jamais fuité |
| H3 | La latence est supportable | ⚠️ ≈ **8 s par appel**, quel que soit le modèle |

## Latence (médiane sur 3 appels)

| Modèle | Total | Dont travail du modèle (API) | Dont surcoût du CLI |
|---|---|---|---|
| opus | 7,9 s | 3,9 s | 3,9 s |
| sonnet | 8,0 s | 3,6 s | 4,2 s |
| haiku | 8,3 s | 4,1 s | 4,1 s |

## Ce qu'on apprend

1. **La moitié du temps, c'est le démarrage du CLI (~4 s), pas le modèle.** Changer de modèle ne fait gagner presque rien. Le levier est ailleurs.
2. **Coût d'un message « résume mes mails » en option 1 :** routage (≈ 8 s) + sous-agent Mail (≈ 8 s, plus avec beaucoup de mails) + reformulation finale par Kai (≈ 8 s) = **≈ 25 s**. Leviers identifiés :
   - **Supprimer la reformulation finale** : le sous-agent renvoie des données structurées, que le code affiche directement → ≈ 16 s.
   - **Garder un processus `claude` vivant** (`--input-format stream-json`) au lieu d'en lancer un par appel → supprimerait les ~4 s de démarrage. **À tester** dans un spike ultérieur.
   - À terme : changer de moteur (API en streaming), ce que l'isolation `LLMClient` (D1) permet.
3. **Une liste fermée de capacités (`enum` dans le schéma) est indispensable** : sans elle, le premier essai a inventé une capacité `email.summarize`.
4. **Le LLM interprète les dates** (« hier soir » → 18:00, « ce matin » → 00:00) **sans fuseau horaire**, avec un format qui varie (avec ou sans secondes). → Le code doit normaliser et valider (fuseau local par défaut). Une interprétation discutable (« ce matin » = minuit) est un sujet pour les tests du sous-agent.
5. **La validation côté code est le bon réflexe** : le schéma JSON contraint la forme, la fonction `validate()` vérifie le sens (capacité connue, date parsable).
6. **Réglages retenus pour un appel « sûr »** : `--tools ""`, `--strict-mcp-config`, `--no-session-persistence`, `--disable-slash-commands`, `--system-prompt`, `--json-schema`, exécution dans un **dossier vide**. Note : `--bare` est inutilisable ici (il exige une clé API).

## Conclusion

L'option A de D3 (boucle en Python, LLM sans outils, décision JSON validée par le code) est **techniquement viable**. La latence (~8 s par appel) est acceptable pour le MVP mais pas pour un « Jarvis » : elle sera traitée par la conception (minimiser le nombre d'appels) puis par le moteur.
