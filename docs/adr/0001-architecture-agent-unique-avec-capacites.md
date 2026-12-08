# ADR 0001 — Architecture : un agent principal avec des capacités (« agents as tools »)

- **Statut :** Accepté
- **Date :** 2026-12-08
- **Décideur :** Hamza
- **Type de porte :** 🚪➡️ sens unique
- **Backlog :** D0

## Contexte
Kai doit, à terme, couvrir beaucoup de domaines (mails, agenda, santé via l'Apple Watch, TV…) et rester extensible. La vision de départ était un orchestrateur qui délègue à un agent LLM par domaine.
Contraintes : moteur `claude -p` à ≈ 8 s par appel ([spike](../../spikes/claude_headless/README.md)), un seul utilisateur, sécurité forte (contenu non fiable dans les mails).

## Options étudiées
1. **Agent unique avec outils, certains outils étant des sous-agents** — 1 appel LLM (+1 si sous-agent).
2. Routeur + agents spécialisés — 2 appels ; ne gère pas les demandes qui touchent plusieurs domaines.
3. Orchestrateur + un agent LLM par domaine (vision initiale) — 3+ appels (≈ 25 s ou plus) ; un appel LLM même pour « mets la chaîne 6 ».
4. Agents en réseau qui se passent la main (*swarm*) — imprévisible, difficile à sécuriser.
5. Workflows fixes — rapide mais pas conversationnel → complément futur.
6. Événementiel / proactif → à ajouter plus tard par-dessus.

Détail des compromis : [decisions.md, D0](../decisions.md).

## Décision
Option 1. **Kai est un seul agent LLM**, mon unique interlocuteur. Chaque domaine est une **capacité** respectant un contrat commun (D4). Une capacité est soit **une fonction** (rapide, aucun appel LLM), soit **un sous-agent**.

Règle : **un composant ne devient un agent que s'il doit raisonner** sur beaucoup de données, **ou s'il doit mettre du contenu non fiable en quarantaine**.

## Conséquences
- ✅ La latence n'est payée que là où elle apporte quelque chose ; une commande simple coûte 1 appel.
- ✅ La vision « un module par domaine » est conservée.
- ✅ Les mails ne sont lus que par un sous-agent sans outils d'action (quarantaine).
- ⚠️ Au-delà de quelques dizaines de capacités, il faudra les charger dynamiquement (ne présenter à Kai que les capacités pertinentes).
- 🔁 À revoir si : les demandes multi-domaines complexes deviennent fréquentes et que Kai les gère mal → envisager un orchestrateur avec planification (option 3) pour ces cas-là seulement.
- Évolutions prévues compatibles : parler directement à un sous-agent (D8), workflows planifiés, mode proactif.
