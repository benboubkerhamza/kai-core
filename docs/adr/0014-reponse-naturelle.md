# ADR 0014 — Réponse naturelle aux questions fermées, à partir des faits seulement

- **Statut :** Accepté
- **Date :** 2026-12-10
- **Décideur :** Hamza
- **Type de porte :** 🚪↔️ (un champ de la décision, un second appel facultatif)
- **Backlog :** D22

## Contexte
À l'usage sur la boîte de test, Hamza trouve Kai « trop rigide » : à « est-ce que j'ai reçu de nouveaux mails aujourd'hui ? », Kai répond par une fiche écrite par le code (« Mails depuis le 10/12/2026 à 00:00 : aucun mail. »), pas par une phrase. C'est voulu : le cerveau ne voit pas le contenu et ne reformule jamais `display` (règles 2 et 3). Mais il connaît les **faits sûrs** (nombre de résultats, identifiants, nombre de mails à traiter…), qui suffisent pour répondre « Non, rien de nouveau aujourd'hui ».

## Options étudiées
### Option A — De meilleurs gabarits dans le code
- \+ Aucune latence.
- − Reste mécanique.

### Option B — Toujours une phrase du cerveau après la capacité
- \+ Naturel partout.
- − ~4-5 s de plus à chaque demande, même quand la fiche se suffit (listes, résumés).

### Option C — Une phrase seulement pour les questions fermées
- \+ Le naturel là où il compte ; pas de latence ailleurs.
- − Le cerveau doit reconnaître une question fermée (mesurable par l'évaluation).

## Décision
**Option C.**
- La décision du cerveau gagne un champ **`then_answer`** : vrai quand Hamza pose une question fermée ou de comptage (« est-ce que j'ai… ? », « combien… ? », « est-ce le seul… ? »).
- Si `then_answer` est vrai, que la capacité a réussi et qu'elle a renvoyé des **faits**, Kai fait un **second appel court** au cerveau, avec le **même contexte que d'habitude** (historique, traces, faits, objets) et **jamais `display`** : il formule une phrase courte. Kai affiche la phrase, **puis la fiche inchangée** en dessous (la phrase ne remplace pas ce que le code a vérifié).
- Si ce second appel échoue, Kai affiche la fiche seule.
- Pour que les questions fermées sur un résumé aient des faits, `mail.summarize` renvoie désormais des faits sûrs : nombre de mails, à traiter, suspects, non résumés.

Les règles 2 et 3 restent intactes : la phrase est construite à partir des faits sûrs ; `display` ne passe jamais par le cerveau et n'est pas reformulé.

## Conséquences
- Positives : réponses naturelles aux questions courtes ; aucun contenu non fiable dans le cerveau.
- Négatives / dettes acceptées : ~4-5 s de plus sur ces questions ; les nombres « à traiter » et « suspects » viennent du classement du sous-agent (sûrs mais influençables) ; `then_answer` n'est pas encore mesuré par l'évaluation du cerveau.
- Ce qui devra être revu, et quand : ajouter `then_answer` aux cas de l'évaluation (catégories D, G) ; si le processus `claude` persistant (revue, I7) réduit la latence, réévaluer l'option B.

## À revoir si
- Le cerveau rate souvent les questions fermées, ou en voit partout (latence inutile).
- La phrase contredit la fiche (elle ne doit s'appuyer que sur les faits).
