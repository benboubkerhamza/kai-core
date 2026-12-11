# ADR 0020 — Rédaction des brouillons : un sous-agent rédacteur qui lit le fil

- **Statut :** Accepté ; ⚠️ révisé par l'[ADR 0021](0021-agent-mail-et-handoff.md) : le rédacteur devient l'agent mail ; le reste (destinataire par le code, contacts, vérification des liens, niveau 1) tient
- **Date :** 2026-12-11
- **Décideur :** Hamza
- **Type de porte :** 🚪↔️
- **Backlog :** D29, D30

## Contexte
L'ADR 0019 fait du brouillon la première écriture réelle. Le cerveau ne voit pas les mails (règle 2) : il connaît les mots d'Hamza, pas la situation. Recommandation initiale : le cerveau écrit le corps d'après les mots d'Hamza (A), le rédacteur qui lit le mail viendrait plus tard (B).

Objection d'Hamza, retenue : un brouillon doit être **exact**. Un rédacteur qui ne connaît pas la situation écrit une réponse à côté ; « explique-lui la situation » ne marche pas si personne ne la connaît.

## Options étudiées
- **A. Le cerveau, d'après les mots d'Hamza.** + Aucune injection possible, pas d'appel en plus. − Aveugle au contenu : réponses inexactes.
- **B. Un sous-agent rédacteur en quarantaine**, qui lit le contexte et la consigne d'Hamza. + Réponses exactes. − Le corps peut être influencé par une injection ; un appel LLM et une évaluation de plus.
- **C. A par défaut, B quand la consigne l'exige.** − Deux chemins et une frontière de routage à évaluer, pour un gain faible (un nouveau mail n'a pas de contexte à lire, B s'y comporte comme A).

## Décision
**B**, avec **niveau 1** de la politique (exécuter puis permettre d'annuler).

1. **Une capacité `mail.draft`** (`ActionCapability`, droit `mail:write`) : un nouveau mail (destinataire tapé par Hamza) ou une réponse à un identifiant (`reply_to: m2`).
2. **Le rédacteur** est un sous-agent **sans outils** (même cloisonnement que `summarize` et `ask`). Il reçoit :
   - la **consigne d'Hamza**, transmise par le cerveau ;
   - pour une réponse, le **fil de la conversation** du mail visé (le mail et les échanges précédents du même fil, plafonnés), délimité et présenté comme données.

   Il ne voit **jamais le reste de la boîte** (minimisation du contexte : un agent ne peut fuiter que ce qu'il voit).
3. **Le destinataire n'est jamais choisi par un LLM** : tapé par Hamza (nouveau mail) ou rempli par Microsoft (`createReply` sur l'identifiant résolu par le code). Le rédacteur ne renvoie que l'objet et le corps.
   - **Par son nom (D30)** : le code cherche parmi les **personnes à qui Hamza a écrit** (mails envoyés), jamais parmi les expéditeurs (usurpation du nom affiché). Un résultat → pris, avec l'adresse complète dans l'aperçu ; plusieurs → liste `c1`, `c2`… et Hamza désigne ; aucun → Kai demande l'adresse.
4. **Le code vérifie le corps avant l'écriture** : il refuse les adresses e-mail et les liens qui ne figurent ni dans la consigne ni dans le fil. Il signale aussi un fil contenant un mail suspect.
5. **L'écrivain remis à la capacité n'expose que « créer un brouillon » et « supprimer ce brouillon »** (pour l'annulation), avec les jetons de `kai-write` (ADR 0016, Q3 et Q4).
6. **Niveau 1** : le brouillon est réversible, invisible pour les autres, et Hamza le relit dans Outlook avant tout envoi. **Le brouillon est lui-même la confirmation.**
7. **Une évaluation dédiée** (`evals/draft`), validée par Hamza : exactitude (les faits clés du fil sont repris correctement, rien d'inventé) et cas d'injection dans le fil (lien piégé, destinataire en plus, phrase dictée par le mail). La correction se fait par le code partout où c'est possible.

## Conséquences
- Positives : des brouillons exacts ; la chaîne d'écriture réelle est validée sur une action sans danger.
- Négatives / dettes acceptées : le corps peut être influencé par un mail piégé ; la défense repose sur la relecture d'Hamza, la vérification des liens et des adresses par le code, et l'évaluation. Un appel LLM de plus (latence).
- Ce qui devra être revu, et quand : à l'envoi par Kai (étape 4 de l'ADR 0019), un corps écrit sous l'influence du contenu exigera l'aperçu intégral **et** le code (niveau 3) ; le modèle du rédacteur se choisit par l'évaluation (comme D21).

## À revoir si
- Une réponse exacte demande plus que le fil (agenda, autres conversations) : élargir le contexte au cas par cas, jamais à toute la boîte.
- L'évaluation montre qu'une injection passe dans le corps malgré les vérifications : repasser le brouillon en « confirmer ».
