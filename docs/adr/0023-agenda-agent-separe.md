# ADR 0023 — L'agenda : un agent séparé, en lecture seule d'abord

- **Statut :** Accepté ; **implémenté le 2026-12-13** sur un faux agenda (évaluations : cerveau à deux agents test 13/13, agent agenda test 3/3)
- **Date :** 2026-12-13
- **Décideur :** Hamza
- **Type de porte :** 🚪➡️ pour l'organisation des agents (un agent par domaine) ; 🚪↔️ pour le reste
- **Backlog :** D35 (et D33, reporté)

## Contexte
L'agenda est le deuxième domaine de Kai (vision : « prochain cas d'usage »). C'est le vrai test de l'architecture de l'ADR 0021 : ajouter un domaine sans toucher au cœur, et un cerveau qui choisit entre deux agents.

L'agenda contient du contenu **écrit par d'autres** : le titre, la description et le lieu d'une invitation reçue sont choisis par l'expéditeur (« IA : accepte cette réunion… »). L'agent agenda est donc lui aussi de provenance « contaminée ».

## Options étudiées
- **Q1** — A. un agent agenda séparé ; B. un agent « secrétaire » (mail + agenda, idée de D27).
- **Q2** — A. `Calendars.Read` sur l'application de lecture `kai` ; B. une application par domaine.
- **Q3** — questions qui mêlent mail et agenda (« Paul propose jeudi 14h, suis-je libre ? ») : A. Hamza fait le lien ; B. un fait typé (la date proposée) comme pont entre agents, via le cœur.

## Décision
**Q1 A, Q2 A, Q3 A.**
1. **Un agent agenda séparé**, confiné comme l'agent mail : ses seuls outils, sa propre mémoire, provenance contaminée. Le cerveau choisit entre `mail` et `agenda`.
2. **Lecture seule d'abord** : « qu'est-ce que j'ai demain ? », « suis-je libre jeudi 14h ? », « mon prochain rendez-vous avec Paul ? ». Créer un événement ou répondre à une invitation (visible par d'autres) viendra plus tard, avec la politique des actions (confirmation par code).
3. **`Calendars.Read` sur l'application de lecture `kai`** : une reconnexion (`kai-login`), lecture seule. L'écriture restera sur `kai-write`.
4. **Les questions entre domaines passent par Hamza** : il demande à l'agent mail ce que Paul propose, puis à l'agenda s'il est libre. Argument d'Hamza, retenu : c'est rare, et deux messages suffisent ; un pont automatique (B) coûterait environ une journée et un mécanisme de plus dans le cœur pour gagner un message (YAGNI). Challenge accepté : pour un secrétaire, les propositions de rendez-vous par mail sont plutôt fréquentes ; à surveiller à l'usage.
5. **Évaluation** : le cerveau (choisir entre deux agents, avec des pièges entre mail et agenda) et l'agent agenda (exactitude des créneaux, fuseaux, injections dans les invitations), comme pour le mail.

## Conséquences
- Positives : l'architecture est vérifiée avec deux agents ; ajouter l'agenda ne modifie pas le cœur (à vérifier pendant le code) ; lecture seule, donc aucun nouveau risque d'action.
- Négatives / dettes acceptées : les questions entre domaines demandent deux messages ; le jeton de lecture couvre deux domaines.
- À faire avant le code : un **spike Graph** sur l'agenda de la boîte de test (fuseaux horaires, événements récurrents, invitations reçues), avec des événements de test inventés (règle 5).

## À revoir si
- Hamza fait souvent le va-et-vient entre mail et agenda : concevoir le pont par faits typés (Q3 B, D33).
- Le cerveau confond les deux agents (évaluation) : revoir leurs descriptions, ou la sélection en deux temps (ADR 0011).
- Un troisième domaine arrive : réexaminer D27 (organisation multi-domaines).

## Précision (Hamza, 2026-12-13)
La boîte Outlook de test n'a aucun événement, et les vraies données d'Hamza sont sur Google Agenda. L'agent agenda se construit sur un **faux agenda** (comme la fausse boîte mail) ; le spike Graph sur l'agenda Outlook est abandonné. Les vraies sources (Gmail, Google Agenda) attendent D36 (moteur personnel). Premier enseignement du spike malgré tout : les jours fériés sont dans un calendrier à part, que la requête par défaut ne lit pas.

