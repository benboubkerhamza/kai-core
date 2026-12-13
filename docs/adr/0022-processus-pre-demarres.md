# ADR 0022 — Latence : processus `claude` pré-démarrés, à usage unique

- **Statut :** Accepté ; implémenté le 2026-12-13
- **Date :** 2026-12-13
- **Décideur :** Hamza
- **Type de porte :** 🚪↔️ (tout est dans `ClaudeCliClient`, derrière `LLMClient`)
- **Backlog :** D34 · **Spike :** [spikes/latency](../../spikes/latency/README.md)

## Contexte
Chaque appel `claude -p` coûtait environ 6,5 s, dont environ 4 s de **démarrage du CLI**. Un message comme « réponds à Paul » (cerveau, puis agent) prenait plus de 10 s.

Le spike montre :
- le mode texte n'attend sa question que 3 s : impossible de démarrer le processus à l'avance ;
- un processus persistant (`--input-format stream-json`) répond en 1 s, mais **se souvient des questions précédentes** : une fuite de contexte entre appels (il a retrouvé le « mot secret » de la question d'avant) ;
- un processus `stream-json` démarré à l'avance et utilisé **une seule fois** répond en 2 à 3 s, **sans fuite**.

## Options étudiées
- **A. Statu quo** : un processus par appel.
- **B. Pré-démarrage jetable** : un processus prêt par rôle, une question, jeté.
- **C. Conversation persistante par rôle** : le plus rapide, mais change notre gestion de la mémoire, et une erreur de cloisonnement ferait passer le contenu des mails au cerveau.

## Décision
**B.**
1. Tous les appels passent en `--input-format stream-json` : un processus peut être lancé avant de recevoir sa question. Les réglages d'isolation sont inchangés. Le test de fumée sécurité passe dans ce mode (3/3).
2. **Un processus ne sert qu'une question**, puis il est arrêté. Aucun état n'est partagé entre appels.
3. Pour chaque rôle (couple prompt système + schéma), une réserve de **N processus prêts** : 1 pour le cerveau, **2 pour l'agent**, qui enchaîne souvent deux appels dans le même message (lire, puis écrire).
4. La réserve démarre **après l'affichage de la réponse** (`refill()`), pendant qu'Hamza lit et tape, **jamais pendant un message**. Mesuré : démarrer la réserve pendant un message faisait passer ce message de 11 s à 47 s (les démarrages se disputent le processeur).
5. Le prompt système ne contient plus rien qui change d'un appel à l'autre : **la date et l'heure passent dans le message**. Vérifié par évaluation : cerveau dev 25/26 (l'échec, L1, réussit 3 fois sur 3 en relance : du bruit) ; agent, cas dépendant des dates, 6/6.

## Conséquences
- Positives (scénario réel de 4 messages, 12 s entre deux) : « réponds à Paul » passe de 10,0 à **4,2 s**, une réponse du cerveau de 6,7 à **2,4 s** ; total de 31,9 à **20,9 s**.
- Négatives / dettes acceptées :
  - le **1er message** de la session reste lent (rien n'est prêt) : on pourrait pré-démarrer dès le lancement de Kai ;
  - **trois processus en attente** occupent de la mémoire vive (environ 200 à 300 Mo chacun) ;
  - les mesures sont bruitées sur un poste qui fait aussi tourner Claude Code.
- À revoir, et quand : à chaque mise à jour du CLI (le comportement de `stream-json` peut changer : test de fumée) ; si un moteur API en streaming devient possible (ADR 0002).

## À revoir si
- Le CLI change le comportement de `stream-json` (attente, sortie structurée).
- La mémoire vive devient un problème : réserve de 1 pour l'agent.
- Les messages enchaînent souvent plus de 2 appels de l'agent : réserve de 3.
