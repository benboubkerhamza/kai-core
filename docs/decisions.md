# Kai — Backlog des décisions

Chaque décision importante passe par ici avant de devenir un ADR dans [adr/](adr/).
Légende : 🚪➡️ porte à sens unique (coûteuse à défaire) · 🚪↔️ porte à double sens (réversible).

| # | Décision | Porte | Statut |
|---|---|---|---|
| D0 | Style d'architecture | 🚪➡️ | ✅ [ADR 0001](adr/0001-architecture-agent-unique-avec-capacites.md) |
| D1 | Moteur LLM | 🚪↔️ (si isolé) | ✅ [ADR 0002](adr/0002-moteur-llm-claude-code-headless.md) |
| D2 | Boîte mail de test & accès | 🚪↔️ | ✅ [ADR 0003](adr/0003-boite-mail-de-test-outlook-graph.md) |
| D3 | Implémentation de la boucle de Kai (qui appelle les outils) | 🚪➡️ | ✅ [ADR 0004](adr/0004-boucle-de-kai-en-python.md) — option A |
| D4 | Contrat d'une capacité | 🚪➡️ | ✅ [ADR 0005](adr/0005-contrat-des-capacites.md) |
| D5 | Stockage des secrets | 🚪➡️ | ⏳ À trancher |
| D6 | Interface de chat | 🚪↔️ | ✅ [ADR 0006](adr/0006-outillage-et-structure-du-projet.md) — REPL terminal |
| D7 | Découpage des capacités : par domaine ou par appareil | 🚪↔️ (tôt), 🚪➡️ (tard) | ⏳ Avant la 2ᵉ capacité |
| D8 | Parler directement à un sous-agent (handoff) | 🚪↔️ | 🕒 Après le MVP |
| D9+ | Mémoire long terme, permissions des actions, mode proactif, où tourne Kai | — | 🕒 Après le MVP |
| D10 | Outillage & structure (uv, Python 3.14, ruff/pytest/mypy, `src/`) | 🚪↔️ | ✅ [ADR 0006](adr/0006-outillage-et-structure-du-projet.md) |
| D11 | Stratégie d'évaluation | 🚪↔️ (à décider tôt) | ✅ [ADR 0007](adr/0007-strategie-d-evaluation.md) — jeu hybride ; seuils à confirmer |

> **Les décisions se contraignent entre elles.** D1 (pas de clé API) élimine d'office les frameworks multi-agents classiques (LangGraph, CrewAI, AutoGen…) branchés sur une API : ils ont besoin d'une clé API. Une bonne décision réduit l'espace des options suivantes.

---

## D0 — Style d'architecture ✅ (révisé)

**Historique.** Premier choix : orchestrateur + un agent LLM par domaine. **Rouvert** après analyse de la latence et de l'utilité : « mets la chaîne 6 » ne demande aucun raisonnement, en faire un agent LLM ajoute un appel lent et faillible pour rien.

| # | Option | Appels LLM / demande | Pour | Contre |
|---|---|---|---|---|
| 1 | **Agent unique avec outils, certains outils étant des sous-agents** | 1 (+1 si sous-agent) | Rapide ; simple ; sous-agents seulement là où ils servent | Au-delà de quelques dizaines d'outils, il faudra les charger dynamiquement |
| 2 | Routeur + agents spécialisés | 2 | Contextes propres | Ne gère pas les demandes qui touchent plusieurs domaines |
| 3 | Orchestrateur + sous-agents LLM partout | 3+ | Gère tout, image de « Jarvis » | Lent, coûteux, difficile à déboguer |
| 4 | Agents en réseau, qui se passent la main entre eux (*swarm*) | Variable | Flexible | Imprévisible, difficile à sécuriser |
| 5 | Workflows fixes | 0–1 | Rapide, fiable | Pas conversationnel → **complément** (briefing du matin) |
| 6 | Événementiel / proactif | — | Le vrai « Jarvis » | Processus permanent → **à ajouter plus tard** par-dessus |

**Décision (Hamza) : option 1, « agents as tools ».**
- Kai = un seul agent LLM, mon unique interlocuteur.
- Chaque domaine = une **capacité** (contrat D4). Une capacité est **une fonction** (TV, agenda) ou **un sous-agent** (Mail, Santé).
- Règle : **un composant ne devient un agent que s'il doit raisonner** (beaucoup de données à analyser) **ou s'il doit mettre du contenu non fiable en quarantaine** (les mails).

**Conséquences.** La latence n'est payée que là où elle sert. Pour un Jarvis vraiment réactif (voix, < 2 s), c'est le **moteur** qu'il faudra changer (D1), pas l'architecture.

---

## D1 — Moteur LLM ✅

| Option | + | − |
|---|---|---|
| **Claude Code headless (`claude -p`) via l'abonnement Enterprise** | 0 € ; modèle de pointe ; déjà installé | Dépend d'un CLI ; lent à démarrer à chaque appel ; limites de débit ; compte d'entreprise (→ données de test uniquement) |
| Clé API Anthropic | Interface stable, streaming, contrôle fin | Coût, que je ne veux pas engager pour l'instant |
| Modèle local (Ollama) | Gratuit, données 100 % locales | Qualité inférieure, besoin de GPU/RAM |

**Décision (Hamza).** `claude -p` headless.
**Condition pour que la porte reste à double sens :** le code n'appelle jamais `claude` directement ; il passe par une interface `LLMClient`. Changer de moteur = écrire une nouvelle implémentation.

---

## D2 — Boîte mail de test & accès ✅

**Décision (Hamza).** Une nouvelle adresse **Outlook** dédiée aux tests.

**Conséquences techniques (proposées) :**
- Accès via **Microsoft Graph API**, scope **`Mail.Read`** uniquement (moindre privilège).
- Authentification **MSAL en *device code flow*** : client public → **aucun secret d'application à stocker**.
- Prérequis : une *app registration* Microsoft Entra qui accepte les comptes Microsoft personnels (peut demander un compte Azure gratuit → spike).

---

## D3 — Implémentation de la boucle de Kai ✅ → [ADR 0004](adr/0004-boucle-de-kai-en-python.md)

> Tranché : **option A**, après le [spike `claude -p`](../spikes/claude_headless/README.md) (routage 12/12, aucune fuite sans outils, ≈ 8 s par appel).

**Question.** Kai doit appeler des outils. Avec `claude -p`, qui exécute ces appels ?

| Option | Comment ça marche | + | − |
|---|---|---|---|
| **A. Boucle en Python** | Python envoie la conversation + la liste des capacités à `claude -p` (**sans aucun outil Claude Code**). Le LLM répond en JSON : soit `{appel: capacité, paramètres}`, soit `{réponse}`. Python **valide** le JSON, exécute la capacité, renvoie le résultat au LLM, et boucle. | Tu construis toi-même la boucle d'agent (le cœur du métier) ; chaque appel est validé et journalisé par le code ; testable | Plus de code ; il faut gérer soi-même l'historique et les erreurs de JSON |
| B. Claude Code + serveur MCP | `claude -p` reçoit un serveur MCP qui expose les capacités ; Claude Code exécute lui-même les appels | Peu de code ; standard MCP | Logique opaque ; c'est le LLM (via le CLI) qui détient les outils ; plus dur à tester |

**Recommandation : A** — retenue par Hamza. Les capacités restent exposables en MCP plus tard (via un adaptateur), sans réécriture.

**Pourquoi c'est une porte à sens unique :** c'est là qu'on fixe **qui détient le pouvoir d'agir** (le code ou le LLM).

---

## D4 — Contrat d'une capacité ✅ → [ADR 0005](adr/0005-contrat-des-capacites.md)

> Tranché : typage sélectif (enums pour `Nature`, `Permission`, `ErrorCode`), modèles Pydantic d'entrée/sortie, résultat affiché par le code et **jamais transmis au cerveau** (pattern « dual LLM »), dates converties par le LLM et bornées par le code. La proposition initiale ci-dessous est conservée pour l'historique.

**C'est l'interface la plus importante du projet** : chaque future capacité devra la respecter.

Proposition (à discuter) :
- **Identité** : `name`, `description` (lue par Kai pour choisir).
- **Entrée** : paramètres structurés et validés (schéma Pydantic, ex. `since: datetime`).
- **Sortie** : résultat **structuré** (ex. `{summary, items[{from, subject, needs_action}], errors}`) — jamais du texte libre que Kai pourrait prendre pour des instructions.
- **Droits déclarés** : `mail:read`, `tv:control`… Une capacité avec droit d'écriture exigera une confirmation de ma part (D9).
- **Nature** : `function` ou `subagent` — invisible pour Kai, utile pour les logs, la sécurité et le futur handoff (D8).

| Option de transport | + | − |
|---|---|---|
| **Classe Python dans le même processus** | Simple, rapide, testable | Tout tourne dans un seul processus |
| Serveur MCP par capacité | Standard, réutilisable par d'autres clients | Plus de plomberie pour un MVP |
| HTTP / protocole agent-à-agent (A2A) | Déployable séparément | Sur-dimensionné pour 1 utilisateur |

**Recommandation.** Classe Python en processus pour le MVP. **C'est le contrat qui est la porte à sens unique, pas le transport.**

---

## D5 — Stockage des secrets ⏳

| Option | + | − |
|---|---|---|
| **Gestionnaire d'identifiants Windows** via `msal-extensions` / `keyring` | Chiffré par l'OS (DPAPI), lié à ma session, rien en clair sur le disque | Spécifique à l'OS (mais `keyring` est multiplateforme) |
| Fichier chiffré local | Portable | Il faut gérer la clé de chiffrement… quelque part |
| Fichier `.env` / JSON en clair | Simple | ❌ Rejeté : en clair, facile à commiter par erreur |

**Recommandation.** Gestionnaire d'identifiants Windows.

---

## D6 — Interface de chat ⏳

| Option | + | − |
|---|---|---|
| **Chat dans le terminal (REPL)** | Simple, suffisant pour valider Kai | Peu agréable à long terme |
| Interface web locale | Plus confortable | Du travail d'interface qui n'apprend rien sur les agents |
| Voix / mobile | L'expérience « Jarvis » finale | Hors périmètre du MVP |

**Recommandation.** REPL terminal pour le MVP. Porte à double sens **si** le cœur ne dépend pas de l'interface (une fonction `kai.handle(message) -> réponse`).

---

## D7 — Découpage des capacités : par domaine ou par appareil ⏳

| Option | Exemple | + | − |
|---|---|---|---|
| **Par domaine**, les appareils sont des outils | Santé → `apple_watch`, plus tard `balance` ; Mail → `outlook`, `gmail` | Correspond à mes questions ; ajouter un appareil = ajouter un outil | Une capacité peut grossir |
| Par appareil | Apple Watch, Balance, Outlook, Gmail séparés | Simple à délimiter | Kai doit fusionner plusieurs réponses ; doublons |

**Recommandation.** Par domaine. Pour la TV, les deux découpages se confondent.
**Quand trancher :** avant la 2ᵉ capacité.

---

## D8 — Parler directement à un sous-agent (handoff) 🕒

**Idée (Hamza).** « Kai, passe-moi l'agent Santé », puis discuter avec lui directement, et basculer vers un autre (« @agenda … ») sans repasser par Kai.

**Faisabilité.** Oui. C'est le pattern *handoff*. Sain ici parce que **c'est moi qui décide du passage de main**, pas les agents entre eux (≠ option 4 de D0).

**Principes retenus pour plus tard :**
- Le changement d'agent est détecté **par le code** (`@sante`, `/agent sante`), pas par le LLM : instantané, impossible à mal comprendre.
- Seules les capacités de type `subagent` sont des interlocuteurs possibles (on ne discute pas avec des fonctions TV).
- Le sous-agent a son propre historique ; au passage de main, Kai lui transmet un résumé du contexte.
- Le sous-agent garde **ses** droits : parler directement à l'agent Mail ne lui donne pas accès à l'agenda.

**Impact sur le MVP :** aucun code, mais le contrat D4 prévoit le champ `nature` pour ne pas fermer cette porte.
