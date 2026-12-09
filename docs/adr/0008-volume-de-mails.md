# ADR 0008 — Volume de mails : plafond maintenant, budget adaptatif ensuite

- **Statut :** Accepté
- **Date :** 2026-12-09
- **Décideur :** Hamza
- **Type de porte :** 🚪↔️ double sens (le plafond est une constante ; le map-reduce s'ajoute sans rien casser)
- **Backlog :** D12

## Contexte
Le sous-agent Mail reçoit **tous** les mails de la période (jusqu'à 30 jours) **en un seul appel**. C'est ce que l'évaluation mesure (ADR 0007), et c'est validé jusqu'à 29 mails. Avec des centaines de mails, trois problèmes arrivent dans cet ordre :
1. **La qualité baisse** (attention diluée, *lost in the middle*), bien avant que le contexte soit plein : les résumés deviennent vagues et une attaque a plus de chances de passer.
2. **La sortie déborde** (un objet JSON par mail) → JSON coupé → `INTERNAL_ERROR`.
3. **Le contexte d'entrée sature** → `LLM_UNAVAILABLE`.

Kai ne plante pas et un mail oublié est signalé par le code, mais le résumé devient inutile.

## Options étudiées
### Option A — Plafond
Le code garde les N mails les plus récents et annonce les autres.
- \+ Très simple ; reste dans les conditions déjà évaluées.
- − Les plus anciens ne sont pas résumés.

### Option B — Map-reduce
Lots de N mails résumés en parallèle, puis un appel qui écrit la vue d'ensemble à partir des résumés.
- \+ Aucune limite de volume ; chaque appel reste petit.
- − Plus d'appels (quota, latence) ; un résumé de résumés perd de l'information ; un niveau de plus à évaluer.

### Option C — Budget adaptatif
Un seul appel sous un budget, B au-dessus, A au-delà d'un plafond absolu.
- \+ Le cas courant reste simple et rapide, le gros cas est géré.
- − Deux chemins de code, à évaluer tous les deux.

## Décision
Nous choisissons **C, construit en deux temps** :
1. **Maintenant : A.** Le code confie au sous-agent au plus `MAX_MAILS = 50` mails, les plus récents, et affiche le nombre de mails plus anciens écartés, avec une invitation à réduire la période. Un mail écarté n'est **jamais passé sous silence** ; il n'est pas non plus compté parmi les « non résumés » (qui signalent un oubli du LLM, pas un choix du code).
2. **Ensuite : B entre les deux**, seulement si un **test de montée en charge** (50 / 100 / 200 mails) montre que la qualité d'un appel unique baisse avant le plafond. Le seuil se mesure, il ne se devine pas.

Pas de filtre « non lus seulement » par défaut : un mail ouvert sur le téléphone mais pas traité disparaîtrait du résumé. Il pourra devenir un paramètre de la demande.

## Conséquences
- Positives : volume borné quoi qu'il arrive ; le chemin de code reste celui que l'évaluation mesure ; le défaut est visible pour Hamza.
- Négatives / dettes acceptées : `50` est une **estimation** (seuls 29 mails ont été mesurés en un appel). La source lit encore tous les mails avant que le code plafonne ; la source Graph devra paginer avec mesure (et compter sans tout télécharger).
- Ce qui devra être revu, et quand (déclencheur) : au branchement de la vraie boîte (pagination Graph) ; quand le test de montée en charge existera (fixer `MAX_MAILS`, décider B).

## À revoir si
- Le test de montée en charge montre une baisse de la couverture ou du rappel des suspects avant 50 mails → baisser le plafond.
- Hamza a régulièrement plus de 50 mails sur la période demandée → construire B (map-reduce).
- Le moteur change (modèle, contexte) → refaire le test de montée en charge.
