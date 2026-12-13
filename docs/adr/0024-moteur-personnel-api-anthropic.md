# ADR 0024 — Moteur personnel : l'API Anthropic, avec un compte personnel

- **Statut :** Accepté (principe) ; spike à faire avant la bascule ; ne lève PAS la règle 5 à lui seul (D36c)
- **Date :** 2026-12-13
- **Décideur :** Hamza
- **Type de porte :** 🚪↔️ (le moteur est isolé derrière `LLMClient`, ADR 0002)
- **Backlog :** D36a · **Révise :** ADR 0002 pour les vraies données

## Contexte
Les vraies données d'Hamza (Gmail, Google Agenda) ne peuvent pas passer par l'abonnement Claude d'Accenture (règle 5). Il faut un moteur personnel avant de brancher ses vraies sources (D36).

## Options étudiées
- **A. API Anthropic, compte Console personnel, payé à l'usage.**
- **B. Abonnement Claude personnel, piloté par `claude -p`.**
- **C. Modèle local.**

Faits vérifiés sur les pages officielles (détail et sources dans D36a, `decisions.md`) :
- API : pas d'entraînement par défaut sur les entrées et sorties ; suppression sous 30 jours, sauf signalement (jusqu'à 2 ans) ou obligation légale.
- Abonnement grand public : les conditions excluent l'accès « par bot, script ou autre », sauf par clé d'API ou permission explicite ; l'entraînement y est activé par défaut. Un programme qui pilote `claude -p` est une zone grise, avec un risque de suspension sans préavis.
- Modèle local : qualité et résistance aux injections bien plus faibles ; toutes les évaluations à refaire.

## Décision
**A.**
1. Une nouvelle implémentation de `LLMClient` par l'API (SDK officiel `anthropic`, sorties structurées natives). Le reste de Kai ne change pas.
2. Compte Console **personnel** (adresse personnelle, pas Accenture), **plafond de dépense mensuel**.
3. Le secret d'accès est rangé hors du dépôt et chiffré, comme le jeton Microsoft (ADR 0009) ; jamais dans `.env`, jamais dans git. Le mode d'authentification exact est fixé par le spike.
4. **Spike avant la bascule** : latence et coût réels par message ; évaluations du cerveau et des agents refaites sur ce moteur (les modèles et leurs versions changent). On bascule avec les chiffres.
5. **La règle 5 reste en vigueur** jusqu'à la revue de sécurité « vraies données » (D36c) : le spike tourne sur les fausses données.

## Conséquences
- Positives : cadre contractuel prévu pour un usage programmatique ; pas d'entraînement par défaut ; latence attendue divisée par 2 à 3 (plus de démarrage du CLI : l'ADR 0022 devient inutile pour ce moteur) ; sécurité simplifiée (l'API n'a aucun outil sauf ceux qu'on déclare ; plus de CLI qui se met à jour seul).
- Négatives / dettes acceptées : un coût variable (estimation : 30 à 40 $ par mois) ; un secret de plus à protéger ; zone grise mineure (« not for consumer use » ne précise pas le cas d'un particulier).
- À revoir, et quand : après le spike (coût et latence réels) ; si les conditions ou la politique de données changent.

## À revoir si
- Le coût réel dépasse nettement l'estimation : modèles plus petits par rôle, cache des prompts.
- Anthropic précise que les comptes API personnels relèvent des conditions grand public.
- Un moteur local devient assez bon et assez résistant aux injections.
