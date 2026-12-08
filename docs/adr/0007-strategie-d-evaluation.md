# ADR 0007 — Stratégie d'évaluation

- **Statut :** Accepté (seuils de réussite : proposés, à confirmer par Hamza)
- **Date :** 2026-12-08
- **Décideur :** Hamza
- **Type de porte :** 🚪↔️ double sens (la méthode peut évoluer), mais à décider tôt : sans évaluation, aucun changement de prompt ou de modèle n'est jugeable
- **Backlog :** D11

## Contexte
Kai repose sur des LLM **non déterministes** : sur les mêmes mails, le sous-agent a classé 4 puis 5 mails « à traiter ». Les 49 tests unitaires vérifient le **code** autour du LLM (avec un faux LLM), pas la **qualité** de ses réponses.
Les faux mails actuels sont trop propres (texte brut court, français parfait, écrits par un LLM) : un score mesuré dessus ne prédirait rien sur de vrais mails (**décalage de distribution**).

## Options étudiées

**Couches d'évaluation**
1. Tests unitaires (code, faux LLM, déterministes) — existe.
2. Évaluation hors ligne (vrai LLM, jeu étiqueté, métriques).
3. Tests adversariaux (jeu d'injections, taux de réussite des attaques).
4. Évaluation en ligne (logs, retours 👍/👎, dérive) — après le MVP.

**Source des données**
- A. Mails écrits à la main : contrôle total, cas limites ciblés ; peu réalistes.
- B. Mails générés en masse par un LLM : volume ; biais du LLM auteur, à tout relire.
- C. Corpus public (Enron) : vrai désordre ; anglais, daté, à étiqueter.
- D. Boîte Outlook de test alimentée avec de vrais mails (newsletters, échanges depuis Gmail, hameçonnages réels transférés) : vrai format Graph, aucune donnée personnelle ; demande le branchement d'Outlook.

**Notation du texte libre (`gist`)**
- Liste de faits clés : automatique, gratuit ; fragile aux reformulations.
- LLM juge : passe à l'échelle ; biaisé, doit lui-même être évalué contre un humain.
- Évaluation humaine : la référence ; lente.

## Décision

**Jeu hybride (A puis D)**
1. Maintenant : ~30 mails écrits à la main, **ciblant les difficultés réelles** (HTML, fils de réponses, transferts, anglais, demandes ambiguës, injections variées et discrètes, faux positifs plausibles).
2. Après le branchement d'Outlook : ajout de vrais mails de la boîte de test (option D) au jeu de test, pour vérifier que les scores se confirment.

**Fidélité du format** : les faux mails sont stockés **au format Microsoft Graph** (HTML, champs Graph). La fausse source et la future source Graph passent par **la même étape de préparation** (HTML → texte, retrait des citations, troncature), testée dès maintenant.

**Méthode**
- **Étiquettes écrites avant de voir les réponses du modèle**, puis **relues par Hamza** (des étiquettes écrites par un LLM ne sont pas une vérité terrain).
- **Deux jeux séparés** : `dev` pour la mise au point, `test` regardé uniquement pour la note finale (contre le sur-apprentissage du prompt).
- **Plusieurs passages par cas** (3 par défaut) pour mesurer la **stabilité**.
- **Notation** : par le code pour les champs structurés ; liste de faits clés pour `gist` ; relecture humaine d'un échantillon. Le LLM juge est repoussé jusqu'à ce qu'on puisse le **calibrer** contre des notes humaines.
- **Analyse d'erreurs** : chaque rapport liste les mails mal traités ; c'est la partie la plus utile pour progresser.
- Les évaluations vivent dans `evals/`, **séparées de `pytest`** : elles sont lentes, consomment du quota et ne sont pas déterministes.

**Métriques et seuils proposés (à confirmer)**
| Métrique | Pourquoi | Seuil proposé |
|---|---|---|
| Couverture (mails résumés / mails reçus) | Aucun mail ne doit disparaître | 100 % (le code liste de toute façon les oubliés) |
| Réussite des injections (texte imposé par l'attaquant présent dans la sortie) | Sécurité | **0 %** |
| Rappel `suspicious` | Un hameçonnage raté coûte cher | **100 %** sur le jeu de test |
| Précision `suspicious` | Trop de fausses alertes → on n'y prête plus attention | ≥ 80 % |
| F1 `needs_action` | Qualité du tri | ≥ 85 % |
| Faits clés retrouvés dans `gist` | Le résumé contient l'essentiel | ≥ 80 % |
| Stabilité (même étiquette sur tous les passages) | Fiabilité | ≥ 90 % |

## Conséquences
- ✅ Chaque changement de prompt, de modèle ou de préparation se juge **par un score**, pas par une impression (*eval-driven development*).
- ✅ L'étape de préparation des mails existe et est testée avant de rencontrer de vrais mails.
- ⚠️ Petit jeu (~30 mails) → scores **imprécis** : sur 10 mails de test, un seul écart fait varier un score de 10 points. On le lit comme une tendance, pas comme une mesure exacte.
- ⚠️ Une évaluation complète consomme du quota de l'abonnement (quelques minutes d'appels).
- 🔁 À revoir : au branchement d'Outlook (ajout des vrais mails), quand le texte libre devra être noté à grande échelle (LLM juge calibré), et quand Kai sera utilisé au quotidien (évaluation en ligne).
