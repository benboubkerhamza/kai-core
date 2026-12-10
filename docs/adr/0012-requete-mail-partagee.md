# ADR 0012 — Une requête Mail typée, partagée par trois capacités

- **Statut :** Accepté ; champs confirmés par le [spike Graph](../../spikes/graph_search/README.md) (tout tient dans un seul `$filter` + tri), implémenté le 2026-12-09
- **Date :** 2026-12-09
- **Décideur :** Hamza
- **Type de porte :** 🚪↔️ (une capacité, un domaine) ; le modèle `MailQuery` deviendra une porte à sens unique quand d'autres capacités Mail s'appuieront dessus
- **Backlog :** D18, D19

## Contexte
Hamza juge le domaine Mail rigide : chaque besoin a ajouté une capacité ou une option (résumer par période, afficher par numéro, afficher par recherche dans la session). « Tous les mails liés à la SNCF, même non chargés » ou « mes nouveaux mails » (= non lus) en demanderaient encore. L'évaluation de référence du cerveau (2026-12-09) montre par ailleurs :
- routage parfait sur l'affichage (catégories B et C, 3 modèles) : aucune confusion entre capacités ;
- un conflit entre la demande « depuis 2 mois » et la limite de 30 jours (D19).

## Options étudiées
### Option A — Ajouter `mail.search` à côté de l'existant
- \+ Rien à casser.
- − Deux façons de chercher des mails (`summarize` cherche les siens, `search` aussi) : un embranchement de plus.

### Option B — Une requête typée partagée par toutes les capacités Mail
- \+ Une seule façon de chercher, réutilisée partout ; « résume les non lus de la SNCF depuis 2 mois » en une décision du cerveau, sans enchaînement (D14).
- − Refonte de `summarize` (paramètre) et de l'évaluation.

### Option C — Une capacité unique `mail(action, requête)`
- − Écartée par l'ADR 0011 (droits mélangés quand l'écriture arrivera).

Sous-question : fusionner `show` dans `search` (2 capacités) ou le garder (3) ? Garder : `search` est la barre de recherche d'Outlook, `show` le clic sur un mail ; un résumé ne remplace pas le texte intégral ; le routage mesuré ne montre aucune confusion.

## Décision
**Option B, trois capacités** :
```
MailQuery = { since, until, from, subject, unread, limit }   ← validée par le code, lecture seule

mail.search(requête)               fonction   : liste des mails (la barre de recherche)  → m1, m2…
mail.show(identifiant | requête)   fonction   : un mail en entier (le clic)
mail.summarize(requête | identifiants)  sous-agent : résumé, au plus 50 mails (ADR 0008)
```
- **La composition se fait dans le code**, pas par le cerveau : `summarize(requête)` exécute en interne la même recherche que `search`. Une seule décision du cerveau par demande.
- **D19 : plus de limite de 30 jours.** Le volume est borné par le plafond de 50 mails et l'annonce des mails écartés (ADR 0008). Les dates dans le futur restent refusées. La règle des dates de CLAUDE.md est mise à jour.
- **Où chercher** : `search` et `summarize` interrogent la boîte (Graph) ; `show` cherche d'abord dans la session (C1, ADR 0010), où se trouvent les mails déjà listés.
- **Champs de la requête** : la liste ci-dessus est l'intention. Un **spike Graph** vérifie d'abord ce que la recherche Graph sait combiner sur un compte personnel (restrictions connues entre `$search`, `$filter` et `$orderby`), avant de figer le modèle.

## Conséquences
- Positives : moins d'embranchements ; « nouveaux mails » (non lus), « tous les mails de X », « depuis 2 mois » deviennent exprimables ; `search` sans LLM répond vite.
- Négatives / dettes acceptées : refonte de `mail.summarize` et des cas A de l'évaluation du cerveau ; la fausse source doit savoir filtrer comme Graph (sinon tests et réalité divergent) ; sans limite de date, une requête large télécharge davantage avant le plafond (garde-fou `MAX_FETCH` de la source Graph).
- Ce qui devra être revu, et quand : après le spike (champs réels) ; après la refonte, par **la même évaluation du cerveau** enrichie de cas `search` (« tous les mails de la SNCF », « mes nouveaux mails »).

## À revoir si
- Le spike montre que Graph ne peut pas combiner les filtres utiles sur un compte perso → filtrer une partie côté code, ou réduire la requête.
- Le cerveau confond `search` et `summarize` (« montre-moi mes mails de la SNCF » : liste ou résumé ?) → préciser les descriptions, ou trancher dans les étiquettes.
- D14 (enchaînement) arrive : `summarize(identifiants)` deviendra le chemin principal après un `search`.

## Révision
- **2026-12-10 — [ADR 0018](0018-afficher-des-mails.md)** : `mail.search` et `mail.show` sont fusionnés en une seule capacité d'affichage, dont la forme dépend du nombre de mails (seuil 5). La requête partagée reste ; elle devient la sélection commune (`MailSelection`).
