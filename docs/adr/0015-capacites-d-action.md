# ADR 0015 — Capacités d'action : préparer, puis exécuter par le cœur ; annuler plutôt que confirmer quand c'est sûr

- **Statut :** Accepté ; **socle implémenté le 2026-12-11** (`core/actions.py`, `core/policy.py`, action factice dans `tests/test_actions.py`), aucune écriture réelle
- **Date :** 2026-12-10
- **Décideur :** Hamza
- **Type de porte :** 🚪➡️ (contrat des capacités d'écriture : à fixer avant la première)
- **Backlog :** D16 (revue critique du 2026-12-09, I3 et I4)

## Contexte
Kai ne fait que lire. Les ambitions d'Hamza (catégories Outlook, brouillons, envoi de mails, agenda) demandent des **actions**. Aujourd'hui `run(params)` exécute immédiatement et rien ne tient une action « en attente » ni un moyen de revenir en arrière.

Position d'Hamza : la plupart des actions sont réversibles ; les confirmer toutes crée de la **fatigue de confirmation** ; il préfère « exécuter, puis annuler si besoin », et réserver la confirmation aux actions lourdes comme l'envoi (principe de design « annuler plutôt que confirmer »). Challengé sur trois points, acceptés :
1. **Annuler suppose un journal** de l'état d'avant ; certaines actions ne se défont pas (suppression définitive) ou ont un effet chez d'autres (accepter une invitation, répondre).
2. **On ne défait que ce qu'on a vu** : une action discrète déclenchée par un agent ayant lu un mail piégé (ranger l'alerte de la banque dans les archives) ne sera jamais annulée.
3. **Le volume** : annuler 200 changements est facile, repérer les mauvais parmi 200 ne l'est pas.

## Options étudiées
### Forme du contrat
- **A — `run` renvoie parfois une proposition** : rien n'empêche une capacité d'écrire directement ; la règle tient par discipline.
- **B — Un type à part, `ActionCapability`** : `propose` sans effet ; `execute` appelé **seulement par le cœur** ; le type impose la séparation.
- **C — Tout en deux phases, lectures comprises** : cérémonie inutile.

### Qui lit le « oui »
- **i — Le code, sur des mots exacts** ; tout autre message annule.
- **ii — Le LLM interprète** : il pourrait décider à la place d'Hamza qu'il a confirmé.
- **iii — i + code à recopier** pour les actions lourdes.

## Décision
**1. Contrat B.** Une capacité qui modifie quoi que ce soit est une `ActionCapability` :
- `propose(params, ctx)` → `Proposal` (aucun effet) : action **typée** (liste fermée), cibles **résolues par le code** (identifiants de session → objets réels), **aperçu rendu par le code** (jamais par un LLM : ce qui est confirmé est exactement ce qui s'exécute), nombre d'objets touchés, réversibilité ;
- `execute(proposal, ctx)` → résultat **et** un enregistrement d'annulation, appelé **uniquement par le cœur** ;
- `undo(enregistrement, ctx)`, **ou** la déclaration `irreversible = True`.

**Journal d'annulation obligatoire** : le cœur garde, pour la session, les enregistrements des actions exécutées ; « annule » (détecté par le code) défait la dernière. Une capacité qui ne sait pas se défaire se déclare irréversible.

**2. Trois niveaux, choisis par le cœur** (le principe est décidé ici ; seuils et provenance sont implémentés avec D17) :

| Niveau | Quand | Comportement |
|---|---|---|
| **Exécuter puis permettre d'annuler** | Réversible, **peu d'objets** (≤ 5 au départ), proposé par le **cerveau propre** | Exécution immédiate, **compte rendu affiché par le code**, « annule » possible |
| **Confirmer d'abord** (oui/non, lu par le code — option i) | Réversible mais beaucoup d'objets, **ou** proposé par un agent qui a lu du contenu non fiable (handoff), **ou** touchant un mail suspect | Aperçu, puis « oui » exact ; tout autre message annule ; expiration au message suivant ; une seule proposition en attente |
| **Confirmer avec un code** (option iii) | **Irréversible ou visible par d'autres** : envoi, réponse, suppression, accepter une invitation | « tape oui 4 » |

**3. Contexte d'exécution** : `run`, `propose`, `execute` et `undo` reçoivent un `ctx` (table d'objets, horloge, journal) au lieu de l'injecter au constructeur (revue, I3), tant qu'il n'y a que 3 capacités.

**4. Pas d'écriture réelle avec cet ADR.** Le mécanisme est validé avec une **capacité d'action factice dans les tests**. La première écriture réelle (catégories Outlook) attend D17 et une **application Microsoft séparée** portant le droit d'écriture (revue, C2) ; la boîte reste en lecture seule (`Mail.Read`).

## Conséquences
- Positives : le type rend impossible une écriture sans passage par le cœur ; le confort « annuler » pour les petites actions ; la confirmation garde sa valeur parce qu'elle est rare.
- Négatives / dettes acceptées : chaque action doit coder son annulation ; le journal est en mémoire (perdu à la fermeture de Kai) ; le seuil de 5 objets est une estimation.
- Ce qui devra être revu, et quand : à l'implémentation de D17 (seuils, provenance) ; à la première capacité d'action réelle.

## À revoir si
- Une action réversible a des effets différés chez d'autres (ex. une règle Outlook qui transfère) → la classer irréversible.
- Les annulations deviennent fréquentes → le seuil du niveau 1 est trop haut.
- Le journal doit survivre à un redémarrage (actions longues, mode proactif).

## Notes d'implémentation (2026-12-11)
- Une tentative de confirmation ratée (« oui » quand un code est attendu, « oui 12 » au lieu de « oui 47 ») annule **par le code**, sans appel au cerveau : sinon ce « oui » partait au cerveau, qui devait deviner.
- « non », « annule », « laisse tomber », « stop » annulent une proposition sans appel au cerveau ; tout autre message l'annule puis est traité normalement.
- Le code de confirmation est un nombre aléatoire de 10 à 99 (`secrets`).
- **Dette :** seules les actions reçoivent `ctx` ; les capacités de lecture gardent la table d'objets au constructeur (migration de `run` à faire quand une 4ᵉ capacité arrivera).
- Rien n'empêche techniquement une capacité d'appeler `execute` d'une autre : la séparation tient par le type et la revue de code (aucun chemin du cœur ne le fait hors de `Kai._execute`).
