# ADR 0004 — La boucle de Kai est en Python : le LLM décide, le code valide et exécute

- **Statut :** Accepté
- **Date :** 2026-12-08
- **Décideur :** Hamza
- **Type de porte :** 🚪➡️ sens unique
- **Backlog :** D3

## Contexte
Kai (ADR 0001) doit appeler des capacités. Avec `claude -p` (ADR 0002), il faut choisir **qui exécute les appels** : le code ou le LLM. C'est la frontière de sécurité du système : elle détermine qui détient le pouvoir d'agir.

## Options étudiées
- **A. Boucle en Python** : `claude -p`, **sans aucun outil**, renvoie une décision JSON (`call_capability` + paramètres, ou `answer`) ; Python la **valide** puis exécute la capacité.
- B. Claude Code + serveur MCP : Claude Code exécute lui-même les capacités. Moins de code, mais logique opaque, et c'est le LLM qui détient les outils.
- C. Framework multi-agents (LangGraph, CrewAI…) : ❌ exclu, clé API requise.

## Décision
Option A, validée par le [spike `claude -p`](../../spikes/claude_headless/README.md) : 12/12 décisions de routage correctes, aucune fuite lors du test sans outils.

Principes :
1. Le LLM **ne possède aucun outil**. Il ne fait que produire une décision.
2. La décision respecte un **schéma JSON**, et la liste des capacités y est **fermée** (`enum`).
3. Le code **valide la forme et le sens** de chaque décision (capacité connue, paramètres valides, dates normalisées avec fuseau horaire) avant toute exécution.
4. Chaque décision et chaque exécution sont **journalisées**.
5. Quand c'est possible, le code affiche directement le résultat structuré d'une capacité, sans demander à Kai de le reformuler (un appel LLM de moins ≈ −8 s).

## Conséquences
- ✅ Sécurité : une injection de prompt peut, au pire, produire une décision **valide parmi les capacités autorisées**. Les capacités d'écriture futures exigeront en plus ma confirmation.
- ✅ Testable et débogable : chaque décision est un JSON journalisé, rejouable.
- ✅ Apprentissage : je comprends la boucle d'agent de l'intérieur.
- ⚠️ Plus de code à maintenir : historique de conversation, gestion des JSON invalides, nouvelles tentatives.
- 🔁 Les capacités restent exposables en MCP plus tard via un adaptateur, sans réécriture. À revoir si le maintien de la boucle devient plus coûteux que sa valeur.
