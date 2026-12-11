# ADR 0018 — Une seule capacité pour afficher des mails ; la forme dépend du nombre, pas des mots

- **Statut :** ⚠️ Révisé par l'[ADR 0021](0021-agent-mail-et-handoff.md) : `mail.show` devient un outil de l'agent mail. Statut d'origine : Accepté — **révise l'ADR 0012** (qui gardait `search` et `show` séparés)
- **Date :** 2026-12-10
- **Décideur :** Hamza
- **Type de porte :** 🚪↔️ (capacités de lecture)
- **Backlog :** D26 (revue critique des outils Mail du 2026-12-10 ; frustration d'Hamza face aux « jeux de langage »)

## Contexte
Avec `mail.search` (la liste) et `mail.show` (le mail complet), le cerveau devait deviner, **d'après les mots d'Hamza**, quelle forme il voulait (« montre », « détaille », « ouvre », « liste »…), et l'évaluation devait arbitrer ces nuances (routes « préférées »). Hamza : « il y a trop de distinctions à faire, n'y a-t-il pas un moyen d'empêcher ces jeux de langage ? ». La revue critique des outils Mail avait aussi relevé le vrai chevauchement : la **désignation des mails** recopiée dans chaque capacité, et une recherche propre à `show` (session seulement, autre comparaison de texte).

## Options étudiées
- **Garder les deux et fixer des règles de vocabulaire** : c'est ce qui a produit les jeux de langage ; chaque nouvelle formulation rouvre la question.
- **Élargir `show` seulement** (D26 première version) : `show` sur plusieurs mails et toute la boîte, `search` à côté : le choix entre les deux reste.
- **Fusionner `search` et `show`** : une capacité « afficher des mails » ; la forme dépend du **nombre** de mails trouvés, que le code connaît.

## Décision
**Fusion, seuil de 5.** `mail.show` devient la seule capacité d'affichage ; `mail.search` disparaît.
- Entrée : la **sélection partagée** (`MailSelection` : identifiants **ou** requête `MailQuery`), la même que `summarize` et `ask` ; la requête interroge **toute la boîte** (plus de recherche propre à la session, plus de seconde façon de comparer le texte).
- **1 à 5 mails : affichés en entier.** **Plus de 5 : la liste** (numéro, date, expéditeur, objet, lu ou non), puis « lesquels veux-tu ouvrir ? ». Au plus 50 lignes de liste.
- Faits pour le cerveau : nombre de mails, identifiants dans l'ordre affiché, liste tronquée ou non, mails affichés en entier ou non. Les questions « combien ? », « est-ce que j'ai… ? » passent par là, avec la phrase de l'ADR 0014.

Il reste **trois sorties nettement différentes** : **les mails eux-mêmes** (`show`), **un résumé** (`summarize`), **une réponse précise** (`ask`).

**Évaluation** : on n'exige plus de route « préférée » quand deux sorties sont raisonnables ; strict là où l'erreur coûte (sécurité, mauvais mail, mauvaise période, invention), tolérant ailleurs. Le taux de route préférée ne sert plus qu'à repérer une vraie confusion.

## Conséquences
- Positives : plus de nuances de vocabulaire à deviner ni à étiqueter ; une seule façon de désigner des mails, réutilisable par les futures actions ; une seule fonction de comparaison du texte.
- Négatives / dettes acceptées : 2 à 5 mails complets d'un coup peuvent faire un long affichage ; « liste-moi mes 3 mails » affichera les 3 en entier (la forme suit le nombre, pas la demande).
- Ce qui devra être revu, et quand : si Hamza veut souvent une liste là où le code affiche en entier (ou l'inverse) → ajuster le seuil, ou ajouter un paramètre explicite.

## À revoir si
- Le seuil de 5 gêne à l'usage.
- Une action future a besoin d'une liste sans affichage (sélection pure) → une fonction interne, pas une capacité de plus.
