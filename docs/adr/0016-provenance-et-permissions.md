# ADR 0016 — Provenance par l'appelant, politique dans le cœur, outils selon les droits

- **Statut :** Accepté ; Q1, Q2 et Q4 **implémentés le 2026-12-11** (provenance `propre` seulement, politique appliquée aux lectures et aux actions, registre qui refuse les droits incohérents) ; Q3 (`kai-write`) à la première écriture réelle
- **Date :** 2026-12-10
- **Décideur :** Hamza
- **Type de porte :** 🚪➡️ (sécurité de toutes les actions à venir)
- **Backlog :** D17 (revue critique du 2026-12-09, C2 et I6)

## Contexte
`permissions` et `nature` sont déclarées par chaque capacité mais lues nulle part : le moindre privilège ne tient qu'au droit `Mail.Read` de l'application Microsoft. L'ADR 0015 choisit entre trois niveaux (exécuter puis annuler / confirmer / confirmer avec un code) selon **qui a proposé** une action et **ce qu'elle exige** : deux informations que rien ne fournit.

Scénario de référence : en handoff (D8), l'agent Mail lit un mail piégé, puis propose « Archives sur m4 », m4 étant l'alerte de sécurité de la banque. Action réversible, un seul objet : sans provenance, elle s'exécuterait sans confirmation.

## Options étudiées
- **Q1 Provenance** — a. par l'appelant (le code sait quel LLM a produit la décision) ; b. par la donnée (étiquette de contamination sur chaque valeur, CaMeL complet).
- **Q2 Politique** — A. fonction Python du cœur, testée ; B. fichier de configuration ; C. chaque capacité déclare son niveau (❌ une capacité qui se note elle-même).
- **Q3 Droits Microsoft** — i. une application lecture + écriture (le jeton de rafraîchissement donne l'écriture à n'importe quel code) ; ii. une application et un cache de jetons séparés pour l'écriture.
- **Q4 Accès** — donner à chaque capacité seulement les outils de ses droits (« object capabilities ») ; ou accès global + vérifications.

## Décision
**Q1 a, Q2 A, Q3 ii, Q4 oui.**

1. **Provenance par l'appelant.** Chaque décision porte une provenance **posée par le code**, jamais par le LLM : `propre` (boucle du cerveau, qui ne lit jamais de contenu non fiable) ou `contaminée` (boucle d'un agent qui en a lu). Aujourd'hui, seule `propre` existe ; `contaminée` arrive avec le handoff.
2. **Politique dans le cœur.** Une fonction pure `policy(droits, provenance, proposition) → exécuter | confirmer | confirmer avec code | refuser`, appliquée par le cœur **avant** tout `run` / `execute`, testée cas par cas. Règles initiales (ADR 0015) :
   - lecture : exécuter, quelle que soit la provenance ;
   - action réversible, ≤ 5 objets, provenance propre, aucun mail suspect touché : exécuter puis permettre d'annuler ;
   - action réversible sinon (volume, provenance contaminée, mail suspect) : confirmer (« oui » lu par le code) ;
   - action irréversible ou visible par d'autres : confirmer avec un code ;
   - droit inconnu ou capacité hors du périmètre de l'agent : refuser.
3. **Droits séparés chez Microsoft** (à la première écriture réelle) : une application « kai-write » et un cache de jetons distincts, connexion par `kai-login --write`. Le code de lecture ne détient pas de quoi écrire.
4. **Outils selon les droits.** Le point d'assemblage donne à une capacité `mail:read` un **lecteur** (aucune méthode d'écriture) ; seule une capacité `mail:write` reçoit un **écrivain**. Le registre refuse une incohérence (une capacité de lecture qui déclare un droit d'écriture, une `ActionCapability` sans droit d'écriture).

## Conséquences
- Positives : `permissions` cesse d'être décoratif ; une capacité boguée ne peut pas dépasser ses droits ; la contamination d'un agent est connue du cœur sans faire confiance au LLM.
- Négatives / dettes acceptées : provenance grossière (toute décision d'un agent contaminé l'est entière) ; politique modifiable seulement par du code ; deux connexions Microsoft le jour de l'écriture.
- Ce qui devra être revu, et quand : au handoff (D8), première provenance `contaminée` réelle ; à la première écriture réelle (Q3) ; si des actions légitimes d'un agent contaminé deviennent trop souvent confirmées → envisager la provenance par la donnée (Q1 b).

## À revoir si
- Un paramètre d'une décision propre doit venir d'un contenu non fiable (ex. une adresse lue dans un mail) → provenance par la donnée.
- La politique devient trop grosse pour une fonction lisible.
- Kai change de fournisseur de messagerie (la séparation Q3 dépend du fournisseur d'identité).
