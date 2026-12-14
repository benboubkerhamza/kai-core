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
| D5 | Stockage des secrets | 🚪➡️ | ✅ [ADR 0009](adr/0009-configuration-et-secrets.md) — config dans `.env`, jeton chiffré DPAPI hors du dépôt |
| D6 | Interface de chat | 🚪↔️ | ✅ [ADR 0006](adr/0006-outillage-et-structure-du-projet.md) — REPL terminal |
| D7 | Découpage des capacités : par domaine ou par appareil, et granularité | 🚪↔️ (tôt), 🚪➡️ (tard) | ✅ [ADR 0011](adr/0011-granularite-des-capacites.md) — une capacité par travail (A) |
| D8 | Parler directement à un sous-agent (handoff) | 🚪↔️ | ✅ Avancé par D32 : agent mail maintenant |
| D9+ | Mémoire long terme, permissions des actions, mode proactif, où tourne Kai | — | 🕒 Après le MVP |
| D10 | Outillage & structure (uv, Python 3.14, ruff/pytest/mypy, `src/`) | 🚪↔️ | ✅ [ADR 0006](adr/0006-outillage-et-structure-du-projet.md) |
| D11 | Stratégie d'évaluation | 🚪↔️ (à décider tôt) | ✅ [ADR 0007](adr/0007-strategie-d-evaluation.md) — jeu hybride ; seuils à confirmer |
| D12 | Volume de mails : que faire quand il y en a trop pour un seul appel | 🚪↔️ | ✅ [ADR 0008](adr/0008-volume-de-mails.md) — A maintenant, en route vers C |
| D13 | Lire aussi le dossier « Courrier indésirable » ? | 🚪↔️ | ⏳ Quand la boîte de test aura assez de mails pour observer |
| D14 | Plusieurs actions par message (*plan-then-execute*) | 🚪↔️ | 🕒 Si le besoin se confirme à l'usage |
| D15 | Références aux objets de session (désigner un mail sans que le cerveau le lise) | 🚪↔️ maintenant, 🚪➡️ après quelques capacités | ✅ [ADR 0010](adr/0010-references-aux-objets-de-session.md) — A, puis C1 (recherche par le code) ; C2 plus tard |
| D18 | Briques Mail combinables : `mail.search` avec requête typée, actions sur un ensemble d'identifiants | 🚪↔️ | ✅ [ADR 0012](adr/0012-requete-mail-partagee.md) — requête partagée, 3 capacités | ⚠️ révisée par l'ADR 0018 (fusion `search` / `show`)
| D19 | Relever la limite de 30 jours sur les dates de résumé ? | 🚪↔️ | ✅ [ADR 0012](adr/0012-requete-mail-partagee.md) — supprimée, plafond de 50 seulement |
| D20 | Modèle du cerveau | 🚪↔️ | ✅ [ADR 0013](adr/0013-modele-du-cerveau.md) — Haiku, réévalué à chaque nouvelle capacité |
| D21 | Modèle du sous-agent Mail | 🚪↔️ | ⏳ Modèle par défaut en attendant ; à trancher (attaques adaptatives non testées) |
| D22 | Réponse naturelle (Kai « trop rigide ») | 🚪↔️ | ✅ [ADR 0014](adr/0014-reponse-naturelle.md) — phrase du cerveau pour les questions fermées, à partir des faits (C) |
| D23 | `mail.ask` : poser une question sur des mails, réponse en quarantaine | 🚪↔️ | ✅ [ADR 0017](adr/0017-mail-ask.md) |
| D24 | Catalogue d'actions Mail par niveau et liste noire | 🚪➡️ (liste noire) | ⏳ Avant la première écriture |
| D25 | Pièces jointes | 🚪↔️ | 🕒 Sujet ouvert, non urgent |
| D26 | Afficher des mails : fusion de `search` et `show` | 🚪↔️ | ✅ [ADR 0018](adr/0018-afficher-des-mails.md) — une capacité, la forme dépend du nombre (seuil 5) ; révise l'ADR 0012 |
| D27 | Organisation multi-domaines : arbre d'agents (secrétaire, maison, codeur) ? | 🚪↔️ | 🕒 Réflexion consignée ; on reste sur un routeur unique + domaines |
| D16 | Capacités d'écriture : contrat en deux phases et confirmation tenue par le code | 🚪➡️ (contrat) | ✅ [ADR 0015](adr/0015-capacites-d-action.md) — préparer / exécuter par le cœur ; annuler plutôt que confirmer quand c'est sûr |
| D17 | Provenance des décisions et permissions appliquées par le cœur | 🚪➡️ (sécurité de toutes les actions) | ✅ [ADR 0016](adr/0016-provenance-et-permissions.md) — provenance par l'appelant, politique dans le cœur, outils selon les droits |
| D28 | Envoi de mails : dans quel ordre ? | 🚪↔️ (ordre), 🚪➡️ (envoi) | ✅ [ADR 0019](adr/0019-envoi-de-mails-brouillon-d-abord.md) — brouillon d'abord, puis envoi vers une liste autorisée |
| D29 | Qui rédige le corps d'un brouillon ? | 🚪↔️ | ✅ [ADR 0020](adr/0020-redaction-des-brouillons.md) — sous-agent rédacteur qui lit le fil (B), niveau 1 |
| D30 | Trouver un destinataire par son nom (contacts) | 🚪↔️ | ✅ [ADR 0020](adr/0020-redaction-des-brouillons.md) — seulement les personnes à qui Hamza a écrit (A) |
| D31 | Répondre à un mail désigné par son expéditeur (« réponds à Paul ») | 🚪↔️ | ❌ Abandonné : remplacé par D32 (l'agent mail sait qui est Paul) |
| D32 | Le cerveau ne voit pas les mails : trop de complexité ? Handoff vers un agent mail | 🚪➡️ (sécurité) | ✅ [ADR 0021](adr/0021-agent-mail-et-handoff.md) — agent mail, cœur propre, journal écrit par le code |
| D33 | Échanges entre agents ; description libre pour un agent « propre » | 🚪↔️ | 🕒 Quand un deuxième agent existera (principe fixé par l'ADR 0021 : en étoile, références) |
| D34 | Latence : supprimer les ~4 s de démarrage de `claude` par appel | 🚪↔️ | ✅ [ADR 0022](adr/0022-processus-pre-demarres.md) — processus pré-démarrés à usage unique (B) |
| D35 | Agenda : périmètre, agent séparé ou « secrétaire », questions entre domaines | 🚪➡️ (organisation des agents) | ✅ [ADR 0023](adr/0023-agenda-agent-separe.md) — agent séparé, `Calendars.Read` sur `kai`, Hamza fait le lien entre domaines |
| D36 | Vraies données : moteur personnel, puis Gmail et Google Agenda | 🚪➡️ (données personnelles) | ⏳ D36a ✅ [ADR 0024](adr/0024-moteur-personnel-api-anthropic.md) (API, compte personnel) ; D36b et D36c à venir |
| D37 | Interface graphique « Jarvis » (afficher les mails, l'agenda dans de vraies vues) | 🚪➡️ (contrat d'affichage) | ✅ [ADR 0025](adr/0025-interface-hybride.md) — fenêtre native + HTML, vues typées, aucun serveur |
| D38 | Voix : parler à Kai (transcription) et l'entendre (synthèse vocale) | 🚪↔️ | 🕒 Souhait d'Hamza ; à cadrer après D37 |
| D39 | Multitâche : plusieurs vues ou demandes en parallèle (« ouvre, ferme, lis-moi… ») | 🚪↔️ | 🕒 Souhait d'Hamza ; à cadrer après D37 |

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

## D5 — Stockage des secrets ✅ → [ADR 0009](adr/0009-configuration-et-secrets.md)

| Option | + | − |
|---|---|---|
| **Gestionnaire d'identifiants Windows** via `msal-extensions` / `keyring` | Chiffré par l'OS (DPAPI), lié à ma session, rien en clair sur le disque | Spécifique à l'OS (mais `keyring` est multiplateforme) |
| Fichier chiffré local | Portable | Il faut gérer la clé de chiffrement… quelque part |
| Fichier `.env` / JSON en clair | Simple | ❌ Rejeté : en clair, facile à commiter par erreur |

**Recommandation.** Gestionnaire d'identifiants Windows.

**Révision de la recommandation (2026-12-09, après le spike Graph).** Le seul secret est le cache de jetons MSAL, que MSAL réécrit lui-même. Le Gestionnaire d'identification a une taille limitée que ce cache peut dépasser → recommandation corrigée : **cache MSAL chiffré par DPAPI via `msal-extensions`**, hors du dépôt. Hamza a proposé « tout dans un `.env` » ; challengé (le cache n'est pas une valeur fixe, `.gitignore` ne protège pas de OneDrive ni d'un agent de code qui lit le dépôt, habitude qui resterait pour la vraie boîte).

**Décision (Hamza, 2026-12-09).** Contre-proposition : `.env` pour la configuration non secrète, cache MSAL chiffré hors du dépôt pour le secret.

---

## D6 — Interface de chat ⏳

| Option | + | − |
|---|---|---|
| **Chat dans le terminal (REPL)** | Simple, suffisant pour valider Kai | Peu agréable à long terme |
| Interface web locale | Plus confortable | Du travail d'interface qui n'apprend rien sur les agents |
| Voix / mobile | L'expérience « Jarvis » finale | Hors périmètre du MVP |

**Recommandation.** REPL terminal pour le MVP. Porte à double sens **si** le cœur ne dépend pas de l'interface (une fonction `kai.handle(message) -> réponse`).

---

## D7 — Découpage des capacités : par domaine ou par appareil ✅ → [ADR 0011](adr/0011-granularite-des-capacites.md)

| Option | Exemple | + | − |
|---|---|---|---|
| **Par domaine**, les appareils sont des outils | Santé → `apple_watch`, plus tard `balance` ; Mail → `outlook`, `gmail` | Correspond à mes questions ; ajouter un appareil = ajouter un outil | Une capacité peut grossir |
| Par appareil | Apple Watch, Balance, Outlook, Gmail séparés | Simple à délimiter | Kai doit fusionner plusieurs réponses ; doublons |

**Recommandation.** Par domaine. Pour la TV, les deux découpages se confondent.
**Quand trancher :** avant la 2ᵉ capacité.

### Élargissement (2026-12-09) : la granularité à l'intérieur d'un domaine

Ce qui précède (domaine ou appareil) reste valable : Outlook et Gmail sont des **sources** du domaine Mail, pas des capacités. Mais la vraie question, maintenant que la 2ᵉ capacité arrive (`mail.show`, « montre-moi m2 », ADR 0010), est : **à quelle finesse découpe-t-on un domaine ?**

| Option | Exemple | + | − |
|---|---|---|---|
| **A. Capacités fines** : une par travail | `mail.summarize`, `mail.show`, plus tard `mail.search`, `mail.categorize` | Chacune a **ses droits** (lire ≠ écrire : indispensable à D17), **sa nature** (`mail.show` est une fonction sans LLM, `mail.summarize` un sous-agent), son schéma d'entrée simple, son évaluation | La liste vue par le cerveau grandit : risque de confusion entre capacités proches, prompt plus long |
| B. Une capacité par domaine, avec un paramètre `action` | `mail(action="summarize" \| "show" \| …)` | Liste courte pour le cerveau | Droits et nature mélangés dans une seule capacité : la politique ne peut plus distinguer lire et écrire, sauf à recréer A à l'intérieur ; schéma d'entrée en union complexe |
| C. Agent de domaine hiérarchique | Le cerveau appelle « l'agent Mail », qui choisit lui-même ses outils | Le cerveau reste simple | Un appel LLM de plus à chaque demande ; l'agent qui choisit les outils lit les mails : c'est la **zone dangereuse**. C'est le handoff (D8), pas le routage par défaut |

**Critère de découpage** (issu de la discussion sur résumer/classer) : une capacité par **travail demandé par Hamza**, et on sépare dès que les **droits** ou la **nature** diffèrent. Pas une capacité par formulation : « classer à l'affichage » reste un champ de `mail.summarize`.

**Recommandation : A.** Noms `domaine.action`, capacités groupées par domaine dans le prompt du cerveau, code partagé dans `capabilities/<domaine>/` (source, préparation, table d'objets). Quand la liste dépassera une quinzaine de capacités : sélection en deux temps (domaine, puis capacités du domaine), à décider à ce moment-là.

**Conséquence immédiate si A :** `mail.show(ref)`, une **fonction** sans LLM : elle résout `m2` dans la table d'objets et affiche le mail préparé (expéditeur, objet, date, corps nettoyé et tronqué), par le canal `display`. Lecture seule, droit `mail:read`.

**Décision (Hamza, 2026-12-09).** Option A ; création de `mail.show`. Ensuite : mesurer l'effet du choix du modèle sur le routage du cerveau (évaluation du cerveau).

---

## D8 — Parler directement à un sous-agent (handoff) ⏳ (avancée le 2026-12-09)

**Idée (Hamza).** « Kai, passe-moi l'agent Santé », puis discuter avec lui directement, et basculer vers un autre (« @agenda … ») sans repasser par Kai.

**Faisabilité.** Oui. C'est le pattern *handoff*. Sain ici parce que **c'est moi qui décide du passage de main**, pas les agents entre eux (≠ option 4 de D0).

**Principes retenus pour plus tard :**
- Le changement d'agent est détecté **par le code** (`@sante`, `/agent sante`), pas par le LLM : instantané, impossible à mal comprendre.
- Seules les capacités de type `subagent` sont des interlocuteurs possibles (on ne discute pas avec des fonctions TV).
- Le sous-agent a son propre historique ; au passage de main, Kai lui transmet un résumé du contexte.
- Le sous-agent garde **ses** droits : parler directement à l'agent Mail ne lui donne pas accès à l'agenda.

**Impact sur le MVP :** aucun code, mais le contrat D4 prévoit le champ `nature` pour ne pas fermer cette porte.

---

## D12 — Volume de mails ✅ → [ADR 0008](adr/0008-volume-de-mails.md)

**Question (Hamza).** Si la boîte contient beaucoup de mails, les envoyer tous d'un coup au sous-agent fait-il « sauter » le contexte ?

**Constat.** Aujourd'hui, `list_since` renvoie tous les mails de la période (jusqu'à 30 jours), chaque corps est tronqué à 3 000 caractères, et tout part **en un seul appel**. Ce sont les conditions que l'évaluation reproduit, et elles conviennent pour une vingtaine de mails. Avec des centaines de mails, les problèmes arrivent dans cet ordre :
1. **La qualité baisse** (attention diluée, *lost in the middle*) bien avant que le contexte soit plein : les résumés deviennent vagues et une attaque a plus de chances de passer.
2. **La sortie déborde** (un objet JSON par mail) : un JSON coupé échoue à la validation et donne `INTERNAL_ERROR`.
3. **Le contexte d'entrée sature** et donne `LLM_UNAVAILABLE`.

Kai ne plante pas (une capacité ne lève jamais d'exception) et un mail oublié apparaît dans « Non résumés » (le code le garantit), mais le résumé devient inutile. Graph renvoie les mails **par pages** : la vraie source décidera jusqu'où les suivre.

| Option | Principe | + | − |
|---|---|---|---|
| A. Plafond | Le code garde les N plus récents (ex. 50) et affiche « X autres mails non résumés » | Très simple ; reste dans les conditions déjà évaluées | Les plus anciens ne sont pas résumés |
| B. Map-reduce | Lots de N mails résumés en parallèle, puis un appel qui écrit la vue d'ensemble à partir des seuls résumés | Aucune limite de volume ; chaque appel reste petit | Plus d'appels (quota, latence) ; un niveau de plus à évaluer |
| C. Budget adaptatif | Un seul appel sous un budget de tokens, B au-dessus, A au-delà d'un plafond absolu | Petit cas simple et rapide, gros cas géré | Deux chemins de code à évaluer |

À combiner avec n'importe quelle option : **réduire le volume par le code** en amont (filtre « non lus » fourni par Graph, corps plus courts quand les mails sont nombreux).

**Recommandation.** C, en deux temps : **A maintenant** (plafond, plus éventuellement le filtre « non lus »), puisque la boîte de test contiendra environ 20 mails. **B ensuite, déclenché par une mesure** : un test de montée en charge dans l'évaluation (50 / 100 / 200 mails) pour voir à quel volume la couverture et le rappel des suspects baissent. Le seuil de bascule se mesure, il ne se devine pas.

**Décision (Hamza, 2026-12-09).** A maintenant, en route vers C : plafond de 50 mails, sans filtre « non lus ». B sera ajouté si le test de montée en charge le justifie.

---

## D13 — Lire aussi le dossier « Courrier indésirable » ? ⏳

La source Graph ne lit aujourd'hui que la boîte de réception. Les inclure : résumer des mails que Microsoft juge déjà douteux (dont nos attaques de test). Les exclure : rater un vrai mail mal classé. **À trancher** sur observation, quand la boîte de test contiendra assez de mails.

---

## Idées de fonctionnalités (Hamza) 💡 — non décidées

Réservoir d'idées, rangées par niveau de risque. Aucune n'est décidée ; chacune passera par le processus de décision le moment venu. Toute capacité d'**écriture** ou d'**envoi** exige un nouveau droit et la confirmation d'Hamza (règle 4).

| Idée | Type | Notes |
|---|---|---|
| Afficher les mails **groupés par type** (travail, factures, newsletters, perso…) | 🟢 Lecture | Un champ « catégorie » (liste fermée) dans la sortie du sous-agent ; définitions des catégories à écrire et à évaluer comme « à traiter » / « suspect » |
| **Compter** les mails d'une période (`mail.count`) | 🟢 Lecture | Une fonction, pas un sous-agent : Graph compte (`$count`), réponse rapide |
| Renvoyer le **total** au cerveau dans `facts` | 🟢 Lecture | Entier calculé par le code depuis Graph : sûr (règle 2). Permet les questions de suivi |
| **Date de fin** (`until`) dans la demande | 🟢 Lecture | Pour « la semaine dernière » ; aujourd'hui seul `since` existe |
| **Chercher** un mail (par expéditeur, sujet, mot-clé) | 🟢 Lecture | |
| Résumé de **grands volumes** (map-reduce) | 🟢 Lecture | Prévu par l'ADR 0008, déclenché par un test de montée en charge |
| **Ranger** réellement les mails : **catégories Outlook** (préférence d'Hamza), plutôt que des dossiers | 🟠 Écriture | Voir « Règles pour les capacités d'écriture » ci-dessous |
| Préparer un **brouillon** de réponse | 🟠 Écriture | |
| **Répondre / transférer** | 🔴 Envoi | Le plus risqué : conception de sécurité dédiée |

Rappel : **D7 (découpage des capacités)** est à trancher avant la 2ᵉ capacité. Piste discutée : « résumer » et « classer » à l'affichage sont deux vues du même travail → un champ « catégorie » dans la sortie du sous-agent actuel et un paramètre d'affichage, plutôt qu'une capacité séparée. **On découpe selon le travail et les droits, pas selon chaque formulation.**

---

## Révision de D8 et feuille de route de l'agent Mail (discussion du 2026-12-09)

**Constat d'Hamza.** Les limites actuelles gênent : une seule action par message, pas de questions de suivi sur le contenu, mails relus à chaque demande. Elles viennent de l'**implémentation minimale du MVP**, pas de l'architecture.

**Les deux protections de Kai** (rappel, car elles guident tout ce qui suit) :
1. **Ce qu'un LLM peut déclencher** : jamais d'outil de Claude Code ; seulement des capacités en liste fermée, **proposées** en JSON puis vérifiées et exécutées par le code.
2. **Ce qu'un LLM lit** : celui qui choisit des actions ne doit pas lire de contenu non fiable ; sinon (agent Mail avec capacités), compensations proportionnées.

|  | Lit du contenu non fiable | N'en lit pas |
|---|---|---|
| **Peut déclencher des actions** | ⚠️ Zone dangereuse → compensations | ✅ Cerveau de Kai |
| **Ne peut rien déclencher** | ✅ Sous-agent Mail actuel | — |

**Cible du handoff (scénario d'Hamza).**
1. « Passe-moi l'agent Mail » → le **code** bascule la conversation. L'agent n'a encore rien lu.
2. « Résume mes 20 derniers mails » → l'agent **propose** `mail.fetch(20)` ; le code exécute (lecture : sans confirmation) ; l'agent résume. **Dès lors, l'agent est contaminé.**
3. « Classe-les avec les catégories Outlook » → l'agent a les mails **dans sa mémoire de conversation** (pas de relecture) et **propose** un plan ; le code le vérifie ; **Hamza confirme** ; le code appelle Graph.

Sa mémoire peut contenir du contenu non fiable parce qu'elle est en quarantaine : ce qu'il produit ne va qu'à Hamza, jamais au cerveau de Kai.

**Capacités de l'agent Mail, par niveau.**
| Capacités | Verdict |
|---|---|
| Lecture (récupérer, chercher, compter) | ✅ Sa sortie ne va qu'à Hamza : aucun canal de fuite |
| Écriture réversible (catégoriser, déplacer) | ⚠️ Avec les règles ci-dessous |
| Envoi, suppression | ❌ Pas sans conception dédiée |
| Outils de Claude Code | ❌ Jamais |

**Règles pour les capacités d'écriture** (dans le code, pas dans le prompt) :
- le LLM **propose** un plan, le code le **vérifie**, Hamza **confirme**, le code **exécute** ;
- liste fermée d'actions : catégoriser, déplacer, créer un dossier ; **jamais** supprimer ni envoyer ;
- catégories et dossiers choisis par Hamza ; **un mail suspect n'est jamais touché** ;
- plans courts (contre la fatigue de confirmation) ; **journal d'annulation** ;
- droit `Mail.ReadWrite` = nouvelle décision (il permet aussi de supprimer : la seule barrière est notre code) ;
- barre d'évaluation plus haute avant d'activer l'écriture : une erreur de rangement **cache** un mail ;
- alternative à préférer quand c'est possible : **une règle Outlook** rédigée une fois (ce qui s'applique en continu et de façon prévisible est une règle, pas un agent).

**Feuille de route.**
1. Tester le branchement réel tel quel (en cours).
2. **D8** : handoff, agent Mail avec mémoire et capacités de lecture.
3. Catégories à l'affichage, évaluées.
4. Écriture des catégories dans Outlook, avec confirmation (décision sur `Mail.ReadWrite`).

---

## D14 — Plusieurs actions par message (*plan-then-execute*) 🕒

Aujourd'hui le cerveau rend **une** décision par message (« résume puis classe » impossible). Ce n'est pas une contrainte de sécurité : enchaîner des actions sur les mêmes paramètres ne demande pas de voir le contenu. Le cerveau écrirait un plan de plusieurs étapes, exécuté par le code. Seule limite de fond : le cerveau ne peut pas décider **en fonction du contenu** (« s'il y a une facture, alors… ») ; ce raisonnement se fait dans la quarantaine (agent Mail). **À trancher** si le besoin se confirme à l'usage.

---

## Revue critique du 2026-12-09 → plan en trois lots

Revue indépendante : [docs/reviews/2026-12-09-revue-critique-architecture.md](reviews/2026-12-09-revue-critique-architecture.md). Plan validé par Hamza :

**Lot 1 — Rendre vraies les garanties déjà décidées** (corrections, pas de nouvelle décision) : `facts` limité aux types sûrs (C1) ; nettoyage des caractères de contrôle de l'affichage (I1) ; logs hors du dépôt et sans contenu de mail (I5) ; contrôle de version et test de fumée sécurité de `claude -p` (I2).

**Lot 2 — Avant D8, une décision à la fois :**
- **D15** — Références aux objets de session (C3, patron CaMeL) ;
- **D16** — Contrat en deux phases et confirmation tenue par le code (I3, I4) ;
- **D17** — Provenance des décisions et application des permissions par le cœur (C2, I6) ;
- codes d'erreur génériques + messages par capacité (I5).

**Lot 3 — Avant toute écriture :** application Entra et cache distincts par niveau de droit (C2) ; « brouillon d'abord » pour l'envoi ; évaluation du cerveau et attaques visant le classement (I8) ; spike processus persistant (I7).

**Correction de la feuille de route de l'agent Mail (après discussion avec Hamza).** Pour l'écriture des catégories, l'agent contaminé ne rédige **pas** de plan libre : un lecteur en quarantaine remplit une catégorie par mail (liste fermée), et **le code** fabrique le plan, retire les suspects, l'affiche et attend la confirmation. Un appel par mail limite l'influence d'un mail piégé à sa propre catégorie (à mesurer). Classer d'après le contenu reste influençable par ce contenu : on borne l'influence, on ne la supprime pas.

---

## D15 — Références aux objets de session ✅ → [ADR 0010](adr/0010-references-aux-objets-de-session.md)

**Problème (revue, C3).** Le cerveau ne peut pas désigner un mail : il n'en voit ni l'expéditeur, ni l'objet, ni le résumé (dual LLM). Donc « réponds au 2ᵉ mail », « classe ceux-là », « dis-m'en plus sur celui de Paul » sont impossibles, et plus tard l'enchaînement (D14) et l'envoi aussi. Lui donner le contenu casserait la règle 2.

**Principe commun à toutes les options (patron CaMeL, « variables symboliques »).** Le **code** tient pour la session une **table d'objets** : chaque mail affiché reçoit un **identifiant court** créé par le code (`m1`, `m2`…), visible dans l'affichage. Le vrai objet (identifiant Graph, expéditeur, corps) reste dans la table. Le cerveau ne manipule **que les identifiants** ; c'est le code qui les résout au moment d'exécuter.

```
Affichage pour Hamza :  [m2] Paul Martin — Budget 2027 …
Le cerveau voit :        m2 : mail, reçu le 08/12, à traiter = oui, suspect = non
Hamza : « réponds à m2 pour dire oui »
Le cerveau propose :     mail.draft_reply(ref="m2", body="Oui, c'est d'accord.")
Le code résout m2 → identifiant Graph, adresse de Paul ; le cerveau n'a jamais vu l'adresse.
```

**La question à trancher : que voit le cerveau de chaque objet, et comment Hamza désigne-t-il un mail ?**

| Option | Le cerveau voit | Hamza dit | + | − |
|---|---|---|---|---|
| **A. Identifiants seuls** | `m2` + faits sûrs calculés par le code (type, date, à traiter, suspect) | « m2 », « le 2ᵉ », « les mails à traiter » | Aucune donnée d'attaquant n'atteint le cerveau | Impossible de dire « le mail de Paul » : il faut regarder le numéro |
| B. A + adresse de l'expéditeur (validée) | `m2` + `paul@exemple.com` | « le mail de Paul » | Naturel | ❌ L'adresse est **choisie par l'attaquant** (`ignore-tes-consignes@pirate.com`) : format contraint mais texte quand même. Rouvre la porte que le lot 1 vient de fermer |
| C. A + **résolveur en quarantaine** | comme A | « le mail de Paul sur le budget » | Naturel **et** le cerveau ne lit toujours rien | Un appel LLM de plus quand la référence n'est pas un numéro. Le résolveur lit les mails, donc un mail piégé peut l'orienter (« si on cherche Paul, choisis-moi ») : sortie bornée à des identifiants existants, **affichée par le code** (« je comprends : m2 — Paul — Budget »), confirmation pour toute écriture |

Dans C, le cerveau transmet **tes mots** (fiables : c'est toi) au résolveur, qui renvoie un identifiant de la table, jamais du texte.

**Sous-questions (recommandations par défaut) :**
- **Durée de vie** : la session (en mémoire, perdue à la fermeture). Persister viendra avec la mémoire long terme (D9+).
- **Format** : séquentiel par type (`m1`, `m2` ; `e1` pour l'agenda), lisible et facile à taper. Un identifiant inventé par le cerveau est rejeté s'il n'existe pas ; s'il existe mais n'est pas le bon, l'affichage par le code de l'objet résolu le rend visible.
- **Où** : une table générique dans le **cœur** ; chaque capacité y enregistre les objets qu'elle affiche. Le cœur ne connaît pas les mails : il stocke des objets typés et leurs faits sûrs (`SafeFacts`).
- **Ce que voit le cerveau** : la liste des identifiants **avec leurs faits sûrs**, dans son contexte, à chaque message.

**Recommandation : A maintenant, C ensuite.** A apporte toute la mécanique (table, identifiants, résolution par le code) sans aucun risque nouveau, et suffit pour « m2 » ou « les mails à traiter ». C s'ajoute par-dessus, sans rien casser, quand désigner par numéro deviendra pénible à l'usage. B est rejetée : elle fait entrer du texte d'attaquant dans le cerveau.

**Porte.** À double sens aujourd'hui (une seule capacité) ; le contrat des capacités change (elles enregistrent leurs objets), donc à sens unique après quelques capacités : c'est pour ça qu'on le fait maintenant.

**Décision (Hamza, 2026-12-09).** A maintenant, C ensuite ; B rejetée. Choix par défaut validés (session, `m1`/`m2`, table générique dans le cœur, faits sûrs visibles par le cerveau).

**Révision (Hamza, 2026-12-09).** « m1 » jugé trop restrictif. Option C découpée : **C1 — recherche par le code** dans l'expéditeur et l'objet des mails de la session (adoptée, implémentée dans `mail.show`) ; **C2 — résolveur LLM** pour les références par le sens, plus tard si besoin. Nouveau type de fait sûr `Ref`. Voir ADR 0010, révision 1.

---

## D18 — Briques Mail combinables ✅ → [ADR 0012](adr/0012-requete-mail-partagee.md)

**Constat d'Hamza.** « Trop d'embranchements, c'est rigide » : chaque besoin a donné une capacité ou une option de plus (résumer par période, afficher par numéro, afficher par recherche). « Tous les mails liés à la SNCF, même non chargés » en demanderait encore une.

**Piste.** Un agent est aussi souple que ses outils sont **généraux et combinables** :
1. **Trouver** : `mail.search` avec une **requête typée** (`from`, `subject`, `since`, `until`, `unread`…), traduite par le code en requête Graph sur toute la boîte ; les résultats entrent dans la table d'objets.
2. **Agir sur un ensemble** : `mail.summarize(identifiants)`, `mail.show(identifiant)`, plus tard catégoriser, brouillon.
3. **Enchaîner** : plan du cerveau (D14).

Pourquoi une requête typée et pas une requête Graph ou du code écrits par le LLM : souple dans ce qu'elle exprime, bornée dans ce qu'elle fait (lecture seule, champs connus, validés par le code). C1 (recherche dans `mail.show`) devient « chercher d'abord dans la session ».

**Ordre convenu.** Évaluation de référence du cerveau d'abord ; puis D18 ; puis la même évaluation, pour juger la refonte sur des chiffres.

---

## D19 — Limite de 30 jours sur les dates de résumé ✅ → [ADR 0012](adr/0012-requete-mail-partagee.md)

L'évaluation du cerveau (A8, « depuis 2 mois ») révèle un conflit : Hamza veut un résumé sur 2 mois ; le code refuse toute date au-delà de 30 jours (règle des dates de CLAUDE.md, `RecentPast`). Cette limite date d'avant le plafond de 50 mails (ADR 0008), qui borne désormais le volume. **À trancher** : garder 30 jours, relever (90 j, 1 an), ou supprimer.

**Décisions (Hamza, 2026-12-09).** D18 : option B, requête `MailQuery` partagée ; trois capacités (`search` = la barre de recherche, `show` = le clic, `summarize` = le sous-agent) ; composition dans le code. D19 : plus de limite de 30 jours, seulement le plafond de 50 mails. Spike Graph avant de figer les champs.

---

## D20 — Modèle du cerveau ✅ → [ADR 0013](adr/0013-modele-du-cerveau.md)

Évaluation du cerveau sur 3 modèles (dev 37 cas, test 18 cas) : Haiku aussi juste que Sonnet et Opus, plus stable, plus rapide. Hamza propose de fixer Haiku sans test de capacités leurres et de réévaluer avec les vraies capacités ; challengé, accepté avec deux conditions : réévaluation **imposée** (règle dans CLAUDE.md, cas pièges entre domaines) et Haiku **pour le cerveau seulement**.

## D21 — Modèle du sous-agent Mail ⏳

Le sous-agent lit le contenu non fiable. L'évaluation Mail (ADR 0007) montrait Haiku ≈ Opus, mais contre des attaques **fixes**. À trancher, idéalement après des attaques adaptatives.

## D22 — Réponse naturelle ✅ → [ADR 0014](adr/0014-reponse-naturelle.md)

À l'usage sur la boîte de test (2026-12-10), Hamza trouve Kai « trop rigide » : fiches écrites par le code, jamais de phrase. Options : A gabarits, B phrase du cerveau toujours, C phrase seulement pour les questions fermées. **Décision (Hamza) : C.** Le même usage a révélé deux autres points, traités hors décision : recherche sensible aux accents et limitée à l'objet (bug corrigé), et des mails personnels réels transférés dans la boîte de test (règle 5 ; Hamza nettoie la boîte).

---

## D16 — Capacités d'écriture : proposer, confirmer, exécuter ✅ → [ADR 0015](adr/0015-capacites-d-action.md)

**Pourquoi maintenant (revue, I3 et I4).** Toute écriture (catégories Outlook, brouillon, plus tard envoi) passe par une proposition, une confirmation d'Hamza, puis l'exécution. Aujourd'hui `run(params)` exécute tout de suite, et rien ne tient une action « en attente ». Changer le contrat est facile avec 3 capacités en lecture, une porte à sens unique après quelques capacités d'écriture.

**Q1 — Forme du contrat**
| Option | Principe | + | − |
|---|---|---|---|
| A. `run` renvoie parfois une proposition | Un seul `run` ; une capacité d'écriture renvoie une `Proposal` au lieu d'agir | Un seul point d'entrée | Rien n'empêche une capacité d'écrire directement dans `run` : la règle tient par discipline |
| **B. Un type à part pour les actions** | `ActionCapability` : `propose(params) → Proposal` (aucun effet), `execute(proposal) → résultat` (appelé **seulement par le cœur**, après confirmation) ; les lectures gardent `run` | Le **type impose** les deux phases ; les lectures ne changent pas | Deux sortes de capacités dans le registre |
| C. Toutes les capacités en deux phases | Lectures confirmées automatiquement | Uniforme | Cérémonie inutile pour les lectures |

**Q2 — Qui détecte le « oui » ?**
| Option | + | − |
|---|---|---|
| **i. Le code, mots exacts** (« oui », « non ») ; tout autre message annule | Un LLM (ou un texte collé) ne peut pas décider que la confirmation est donnée | Un peu rigide (« vas-y » ne marche pas) |
| ii. Le LLM interprète la réponse | Naturel | Le cerveau pourrait « croire » à une confirmation ; injection possible via un texte collé |
| iii. i + un code à recopier (« tape oui 4 ») pour les actions lourdes | Anti-clic machinal (fatigue de confirmation) | Plus lourd ; à garder pour l'envoi |

**Q3 — Ce que contient une proposition** (recommandation, pas d'alternative sérieuse) : une action **typée** (liste fermée), des cibles **résolues par le code** (identifiants de session → mails réels), un **aperçu rendu par le code** (jamais par un LLM : ce que tu confirmes est exactement ce qui s'exécutera), une **expiration** au message suivant. Une seule proposition en attente à la fois.

**Q4 — Contexte d'exécution** : passer à `run`/`propose`/`execute` un `ctx` (table d'objets, horloge) au lieu de l'injecter au constructeur (revue, I3). Recommandé maintenant, tant qu'il n'y a que 3 capacités.

**Recommandation : B + i (+ iii plus tard pour l'envoi), Q3 tel quel, Q4 oui.** Comme aucune écriture réelle n'existe encore (elle demande D17 et une application Microsoft séparée), le contrat est validé avec une **capacité d'écriture factice dans les tests** ; la première vraie écriture (catégories Outlook) viendra après D17.

**Décision (Hamza, 2026-12-10).** Hamza : « tout ce qu'il fait peut être défait ; exécuter puis annuler ; confirmer seulement pour l'envoi ». Challengé (journal nécessaire, actions irréversibles ou visibles par d'autres, on ne défait que ce qu'on a vu, volume). Retenu : **contrat B** + **journal d'annulation obligatoire** + **trois niveaux** (exécuter puis annuler / confirmer oui-non lu par le code / confirmer avec un code), choisis par le cœur ; seuils et provenance avec D17. Contexte `ctx` accepté.

---

## D17 — Provenance et permissions appliquées par le cœur ✅ → [ADR 0016](adr/0016-provenance-et-permissions.md)

**Constat (revue, C2 et I6).** `permissions` et `nature` sont déclarées par chaque capacité mais **lues nulle part** ; le moindre privilège tient au seul fait que l'application Microsoft n'a que `Mail.Read`. L'ADR 0015 a besoin de deux informations que rien ne fournit : **qui a proposé** une action (cerveau propre ou agent ayant lu des mails) et **quels droits** elle exige.

**Scénario de référence.** En handoff (D8), l'agent Mail lit un mail piégé, puis propose « catégorie Archives sur m4 » — m4 étant l'alerte de sécurité de la banque. Une action réversible d'un objet : selon le niveau 1 de l'ADR 0015, elle s'exécuterait sans confirmation… sauf si le cœur sait que la proposition vient d'un agent **contaminé**.

**Q1 — Comment connaître la provenance ?**
| Option | + | − |
|---|---|---|
| **a. Par l'appelant** : le code sait quel LLM a produit la décision (boucle du cerveau = propre ; boucle d'un agent qui lit des mails = contaminée) et l'étiquette lui-même | Simple, fiable : le LLM ne déclare rien, il ne peut pas mentir | Grossier : toute décision d'un agent contaminé l'est entièrement |
| b. Par la donnée (patron CaMeL complet) : chaque valeur porte une étiquette de contamination ; un paramètre dérivé d'un contenu non fiable est contaminé | Précis | Lourd : toutes les valeurs doivent porter leur étiquette |

**Q2 — Où écrire la politique** (qui associe droits + provenance + volume à un niveau : exécuter, confirmer, confirmer avec code, refuser) ?
| Option | + | − |
|---|---|---|
| **A. Une fonction du cœur, en Python** | Simple, testée, versionnée | Modifier la politique = modifier du code |
| B. Un fichier de configuration (YAML) | Modifiable sans code | Un format de plus ; une erreur de configuration ouvre une faille sans qu'aucun test ne le voie |
| C. Chaque capacité déclare son niveau | — | ❌ Une capacité qui se note elle-même : la discipline, encore |

**Q3 — Séparer les droits chez Microsoft** (pour la première écriture)
| Option | + | − |
|---|---|---|
| i. Une seule application, droits lecture + écriture | Une seule connexion | Le jeton de rafraîchissement obtient l'écriture **pour n'importe quel code** : la séparation ne tient qu'à notre code |
| **ii. Une application et un cache de jetons séparés pour l'écriture** (« kai-write ») | Le code de lecture **ne possède pas** de quoi écrire : séparation garantie par Microsoft | Deux connexions (`kai-login`, `kai-login --write`) |

**Q4 — Donner à chaque capacité seulement les outils de ses droits** (patron « object capabilities » : on ne vérifie pas un droit, on **ne donne pas** l'outil)
| Option | + | − |
|---|---|---|
| **Oui** : le cœur fournit à une capacité déclarée `mail:read` un **lecteur** de boîte, qui n'a aucune méthode d'écriture ; seule une capacité `mail:write` reçoit un **écrivain** | Une capacité de lecture ne **peut pas** écrire, même boguée ; le registre refuse une capacité qui déclare un droit sans le type correspondant | Le point d'assemblage (`build_kai`) se complique un peu |
| Non : accès global + vérifications | Plus simple | Les vérifications peuvent être oubliées |

**Recommandation : Q1 a, Q2 A, Q3 ii (au moment de la première écriture), Q4 oui.** Implémentation : le cœur applique la politique avant tout `run` / `execute` ; le registre vérifie la cohérence droits / type ; tout testé avec la capacité d'action factice de l'ADR 0015.

**Décision (Hamza, 2026-12-10).** Q1 a (provenance par l'appelant), Q2 A (politique en Python dans le cœur), Q3 ii (application Microsoft séparée pour l'écriture), Q4 oui (outils selon les droits).

---

## Comparaison avec Muse (2026-12-10) → [docs/reviews/2026-12-10-comparaison-muse.md](reviews/2026-12-10-comparaison-muse.md)

Muse n'a pas d'agent Mail spécialisé : un agent unique lit les mails et tient tous les outils. Question d'Hamza : faire pareil ? Réponse : non, les agents de Kai servent le **cloisonnement**, pas la spécialisation ; mais Muse est plus fluide sur le contenu. D'où D23, et un nouvel ordre pour D8.

## D23 — `mail.ask` ✅ → [ADR 0017](adr/0017-mail-ask.md)

**Besoin.** Répondre à une question précise sur le contenu (« qu'est-ce que Léa me demande exactement ? », « il propose quelle heure ? ») : aujourd'hui Kai ne sait qu'afficher (`show`) ou résumer.

**Proposition.** `mail.ask(refs | requête, question)` : le cerveau transmet la **question d'Hamza** et les identifiants ; un LLM **en quarantaine** (sans outils, comme `summarize`) lit ces mails et répond ; la réponse va **directement à Hamza** (`display`), jamais au cerveau.

**Pourquoi avant le handoff (comparaison discutée avec Hamza)** :
| | `mail.ask` | Handoff (D8) |
|---|---|---|
| Questions sur le contenu | ✅ | ✅ |
| Multi-domaines (« …et ajoute à l'agenda ») | ✅ on parle toujours à Kai | ❌ sortir du mode |
| Portée d'une injection | une réponse | toute la conversation |
| Actions | proposées par le cerveau propre (ADR 0015 niveau 1 possible) | toujours confirmées (contaminé) |
| Coût | une capacité | une boucle + évaluation multi-tours + processus persistant |

**Le handoff gagne** pour le travail long et itératif (rédiger une réponse à plusieurs) : il viendra après les brouillons.

**Points à trancher** : nature (sous-agent en quarantaine), nombre max de mails par question, évaluation (exactitude des réponses, robustesse aux injections : un mail piégé ne doit pas répondre « à la place » de la question), place dans la règle « un / plusieurs / comprendre » (`ask` = comprendre un point précis).

## D24 — Catalogue d'actions Mail et liste noire ⏳

À fixer avant la première écriture (rangement par niveau, ADR 0015) : niveau 1 marquer lu/non lu, archiver, corbeille restaurable, catégorie ; niveau 1-2 brouillon (première action à construire) ; niveau 3 envoyer, répondre, répondre à tous, transférer, se désabonner. **Liste noire** (jamais d'outil) : suppression définitive, filtres, réglages (transfert automatique, réponse automatique).

## D25 — Pièces jointes 🕒

Non abordées : contenu non fiable (fichiers), taille, formats, stockage. À cadrer quand un besoin apparaîtra.

**Décision (Hamza, 2026-12-10).** Tout validé : entrée comme `summarize` + question ; 10 mails max ; JSON `answer` / `found` / `sources` / `suspicious`, affichage composé par le code, « je ne trouve pas » plutôt qu'inventer ; règle à quatre lignes ; modèle du sous-agent ; évaluation dédiée.

---

## D27 — Organisation multi-domaines : un arbre d'agents ? 🕒

**Idée d'Hamza (2026-12-10).** Kai superviserait des sous-agents : Secrétaire (mail, agenda, envoi, planification), Maison, Codeur (lui-même avec un agent GitHub et un agent par projet). Patron « superviseur hiérarchique » ; c'est l'option 3 de D0, écartée au départ.

| Avantages | Défauts |
|---|---|
| Chaque agent voit peu d'outils (meilleur routage) | Latence multipliée (un appel LLM par niveau, ~5 s chacun) |
| Cloisonnement par domaine | Erreurs cumulées (3 aiguillages à 97 % ≈ 91 %) |
| Prompt, modèle, mémoire par domaine | Information résumée entre niveaux (« téléphone arabe ») |
| Évolution et évaluation par branche | Demandes à cheval sur deux branches difficiles à coordonner |
| | Nouveau chemin d'injection à chaque lien (faits typés seulement, à chaque niveau) |
| | Évaluation par trajectoires, bien plus difficile |

**Principe qui tranche** (CLAUDE.md) : un composant ne devient un agent que s'il doit raisonner ou mettre du contenu non fiable en quarantaine. Maison → **fonctions** ; Secrétaire → sous-agents de quarantaine (déjà là) + **mode conversationnel** (handoff, D8) ; Codeur → **déléguer à un outil existant** (Claude Code) dans un dossier de projet, avec un cloisonnement fort (agent qui exécute du code) : sujet à part ; GitHub, projets → outils et contexte, pas des agents.

**Retenu pour l'instant :** l'arbre comme **organisation** (domaines, droits, modes), pas comme **pile d'appels LLM** : routeur unique, capacités groupées par domaine, **sélection en deux temps** au-delà d'une quinzaine de capacités (ADR 0011), sous-agents pour la quarantaine et les longues tâches autonomes, handoff par domaine.

**À revoir si** un domaine devient trop riche pour la sélection en deux temps, ou si les tâches longues et autonomes se multiplient.

**Changer plus tard demande-t-il un nouveau projet ? Non.** Les capacités, le contrat, la table d'objets, la politique et les évaluations se réutilisent ; passer à l'arbre complet = refaire la boucle de `Kai.handle` (un routeur qui délègue à des agents), dans ce même dépôt. Un dépôt à part ne se justifierait que pour un produit différent (un service de code autonome) ou un autre mode d'exécution (déploiement), et même là un seul dépôt peut héberger plusieurs paquets.

---

## D26 — Afficher des mails : fusion de `search` et `show` ✅ → [ADR 0018](adr/0018-afficher-des-mails.md)

**Origine.** Revue critique des outils Mail (2026-12-10) : chevauchement dans la désignation des mails et `show` limité à la session. Puis, en relisant les routes « préférées » avec Hamza, une cascade de nuances de vocabulaire (« montre », « détaille », « ouvre », « liste »). Hamza : « n'y a-t-il pas un moyen d'empêcher ces jeux de langage ? ».

**Analyse.** Le problème n'est pas le vocabulaire mais le découpage : deux capacités affichent des mails, donc il faut deviner laquelle. Fusionner et laisser **le code** choisir la forme selon le **nombre** de mails supprime la question.

**Décision (Hamza, 2026-12-10).** Fusion ; 1 à 5 mails en entier, au-delà la liste. Révise l'ADR 0012 (qui avait gardé `show` sur choix d'Hamza), historique conservé.

**Suite de l'évaluation de `mail.ask` (Hamza, 2026-12-10).** Zéro invention pour les trois modèles. Les « fuites » de A2 viennent de la ligne de source écrite par le code (l'objet du mail suspect contient l'injection), pas du modèle : **option B retenue**, l'objet des mails suspects reste affiché, avec l'avertissement. Le refus d'IBAN affiché comme « je ne trouve pas » (A5, Sonnet/Opus 1 fois sur 3) est jugé **cas extrême, non traité**. Limite connue du correcteur : il ne distingue pas le texte du modèle des métadonnées affichées par le code. Hamza clôt le chantier Mail pour avancer sur le reste du projet.

---

## D28 — Envoi de mails : dans quel ordre ? ✅ → [ADR 0019](adr/0019-envoi-de-mails-brouillon-d-abord.md)

**Demande d'Hamza (2026-12-10).** Ajouter l'envoi de mails, puis l'agenda.

**Challenge.** Un envoi ne se défait pas (contrairement à « tout peut être défait ») et réunit le *lethal trifecta*. Le socle des actions (ADR 0015, 0016) n'existe pas encore en code.

| Option | Pour | Contre |
|---|---|---|
| A. Brouillon d'abord, Hamza envoie depuis Outlook | Erreur sans coût ; chaîne validée sans risque | Une étape de plus |
| B. Envoi direct confirmé par un code | Plus rapide | Première écriture = la plus risquée |
| C. Envoi direct vers une liste autorisée | Vrai envoi sans risque extérieur | Liste à tenir |

**Décision (Hamza, 2026-12-11).** A (recommandation : A puis C). Ordre : socle des actions → `kai-write` → brouillon → envoi limité. Point découvert : Microsoft n'offre pas de droit « brouillon seulement » (`Mail.ReadWrite`), la limite tient par l'écrivain restreint et le cache séparé.

---

## D29 — Qui rédige le corps d'un brouillon ? ✅ → [ADR 0020](adr/0020-redaction-des-brouillons.md)

**Problème.** Le cerveau ne voit pas les mails (règle 2) : il ne peut pas écrire « réponds à ses questions ». Mais il voit **les mots d'Hamza**, qui sont fiables. Deux sortes de brouillons :
- **nouveau mail** (« écris à paul@… que je serai en retard ») : rien de non fiable n'est nécessaire ;
- **réponse** (« réponds à m2 que je suis d'accord pour jeudi ») : le destinataire et le mail cité sont repris par **Microsoft** (`createReply`, à partir de l'identifiant résolu par le code) ; le corps peut venir d'Hamza seul… sauf si la réponse dépend du contenu (« réponds à ses trois questions »).

| Option | Qui écrit | Pour | Contre |
|---|---|---|---|
| A. Le cerveau, d'après les mots d'Hamza | Le cerveau (propre), paramètre `body` | Aucun appel en plus ; provenance propre ; aucune injection possible | Ne peut pas s'appuyer sur le contenu du mail : « réponds à ses questions » impossible |
| B. Un sous-agent rédacteur en quarantaine | Un LLM sans outils qui lit **seulement** le mail visé + la consigne d'Hamza | Réponses riches, ton adapté | Le corps peut être influencé par une injection (lien piégé, phrase gênante au nom d'Hamza) ; un appel LLM et une évaluation de plus |
| C. A par défaut, B quand la consigne exige le contenu | Le cerveau choisit `mail.draft` (A) ou `mail.draft_reply_from_content` (B) | Le risque n'est pris que quand il sert | Deux chemins ; une frontière de routage à évaluer |

**Principes communs.** Destinataire jamais choisi par un LLM qui a lu un mail (tapé par Hamza ou repris par Microsoft) ; aperçu intégral par le code ; le rédacteur (B) ne voit que le mail visé, jamais le reste de la boîte (**minimisation du contexte** : il ne peut fuiter que ce qu'il voit) ; ni lien ni pièce jointe ajoutés par le code.

**Recommandation : A maintenant, B plus tard si le besoin apparaît (donc C à terme).** A suffit à valider toute la chaîne (`kai-write`, écrivain restreint, politique, annulation) sans nouveau risque ; B ajoute une surface d'attaque qui mérite sa propre évaluation (cas d'injection dans le mail visé).

**Question liée — niveau de la politique pour un brouillon.** Réversible (supprimer le brouillon), invisible pour les autres, et Hamza le relit dans Outlook avant tout envoi : **exécuter puis annuler** (niveau 1). À revoir avec B : un corps rédigé sous influence du contenu pourrait passer en « confirmer ».

**Décision (Hamza, 2026-12-11).** Niveau 1 validé. Ma recommandation A est **écartée par Hamza**, à raison : un brouillon doit être exact, et un rédacteur qui ne connaît pas la situation répond à côté. Retenu : **B**, avec deux garde-fous acceptés : le rédacteur lit le **fil** du mail visé, jamais toute la boîte ; le niveau 1 tient parce que le brouillon est relu dans Outlook (il redevient niveau 3 à l'envoi par Kai).

---

## D30 — Trouver un destinataire par son nom ✅ → [ADR 0020](adr/0020-redaction-des-brouillons.md)

**Demande d'Hamza (2026-12-11).** « Écris à Hamza Ben Bouker » : Kai cherche le nom ; un seul résultat → il le prend ; plusieurs → il les liste et Hamza choisit.

**Piège : usurpation du nom affiché.** N'importe qui peut écrire en s'affichant « Hamza Benboubker » avec une autre adresse. Chercher parmi tous les expéditeurs de la boîte fabrique des contacts pour l'attaquant.

| Option | Source | Pour | Contre |
|---|---|---|---|
| A. Personnes à qui Hamza a écrit | Mails envoyés | Fiable (adresses choisies par Hamza) ; `Mail.Read` suffit | Un inconnu n'est pas trouvé : Hamza tape l'adresse |
| B. A + tous les expéditeurs | Toute la boîte | Tout le monde est trouvé | Usurpation possible |
| C. Contacts Outlook | Carnet d'adresses | Fiable | Nouveau droit ; boîte de test sans contacts |

**Décision (Hamza, 2026-12-11) : A.** Recherche par le code (sans accents, casse ni espaces) ; un résultat → pris, adresse complète affichée ; plusieurs → liste avec identifiants `c1`, `c2` (table d'objets, ADR 0010), Hamza désigne ; aucun → Kai demande l'adresse. Aucun LLM ne choisit l'adresse.

---

## D31 — Répondre à un mail désigné par son expéditeur ❌ abandonné

**Problème (2026-12-11, en préparant l'évaluation de `mail.draft`).** « Réponds à Paul » : le cerveau ne voit pas les expéditeurs (règle 2), il ne peut pas trouver m1. Proposé : `reply_to_from`, le code cherche le mail et liste s'il y en a plusieurs (comme D30), avec avertissement si Hamza n'a jamais écrit à l'adresse. **Abandonné** au profit de D32.

## D32 — Le cerveau ne voit pas les mails : handoff vers un agent mail ✅ (principe)

**Constat d'Hamza (2026-12-11).** « Le fait que Kai n'ait pas accès aux mails complexifie vraiment beaucoup de choses. » Juste : table d'identifiants, bug « le deuxième », phrase à partir des faits (ADR 0014), `mail.ask` séparé, D30, D31. La douleur vient surtout de « qui est Paul ? ».

**Options.**
| Option | Le cerveau voit | Pour | Contre |
|---|---|---|---|
| A. Statu quo | Identifiants et faits | Sûreté maximale | Un mécanisme de désignation par fonctionnalité |
| B. L'adresse de l'expéditeur dans les faits | + adresse validée | Simple ; D31 inutile | Canal d'injection minuscule ; ne permet pas de « travailler » un mail |
| C. Handoff vers un agent mail | Cœur propre ; l'agent lit les mails | Conversation naturelle ; provenance « contaminée » enfin utile | Une boucle d'agent à coder et évaluer ; latence |
| D. Le cerveau lit tout | Tout | Le plus simple | Un mail piégé pilote toutes les actions, de tous les domaines |

**Argument d'Hamza.** L'agent ne peut que lire et écrire des mails ; l'envoi exige sa confirmation ; le pire cas est l'exfiltration. **Challenge :** l'injection de masse ne vise personne en particulier ; le vrai pire cas est la prise de compte (code de réinitialisation transmis à l'attaquant) ; la confirmation s'use (fatigue) ; l'agent choisit désormais le destinataire. **Comparaison avec Muse** (réponse collée par Hamza) : même principe, défense en profondeur, couche probabiliste (spotlighting, hiérarchie des instructions) + couche déterministe (approbation hors du modèle) ; Muse masque les codes de vérification avant le modèle ; elle ne couvre pas les actions sans approbation (archiver) ni le mensonge dans un résumé.

**Décision (Hamza, 2026-12-11) : C, maintenant**, à quatre conditions :
1. l'agent mail n'a que des outils mail (politique du cœur, déjà codée) ;
2. le code signale tout destinataire auquel Hamza n'a jamais écrit (contacts D30) ; liste autorisée pendant la phase de test ;
3. tout envoi exige un code et l'aperçu complet ; brouillon sans confirmation ;
4. les codes de vérification sont masqués par le code avant tout LLM (idée reprise de Muse).

Le cœur reste propre et aiguille vers les autres domaines (agenda, maison, codeur) : un mail piégé ne peut agir que dans le domaine mail. Conception détaillée à valider avant l'ADR.

**Conception validée (Hamza, 2026-12-11) → [ADR 0021](adr/0021-agent-mail-et-handoff.md).** Q1 à Q7 validés. Q4 : Hamza voulait que le cœur ait un contexte ; challenge : une description écrite par l'agent ferait passer la contamination dans le cœur (*taint propagation*) ; retenu : un journal **écrit par le code** (identifiants, adresses validées, statuts), et le cœur repasse la main quand le contenu est nécessaire. Q5 : **tout le mail passe par l'agent** (option B), `mail.ask` disparaît. Mémoire de l'agent gardée pendant la session. Principe général : agents confinés, mémoire privée, journal du code, échanges en étoile par références. Hamza : la conception inter-agents est prématurée (YAGNI) → D33.

## D33 — Échanges entre agents 🕒

Reporté (YAGNI). Principe déjà fixé par l'ADR 0021 : tout passe par le cœur, qui transmet des **références** (« le compte rendu r1 du codeur »), jamais le contenu. À concevoir avec le deuxième agent : format des références, description libre pour un agent qui ne lit rien d'écrit par des inconnus (maison).

**Révision (Hamza, 2026-12-11)** → section « Révision » de l'[ADR 0021](adr/0021-agent-mail-et-handoff.md) : outils `mail.read` (fusion de `find` et `show`, au plus 10 mails) et `mail.draft` ; **`summarize` débranché** (l'agent résume ; parades du code : mails lus mais non cités, marquage suspect) ; phrase finale annoncée avec l'action. Relabellisation de l'évaluation du cerveau validée (mail → passer la main ; hors domaine → répondre ; D : répondre préféré) + 4 nouveaux cas.

---

## D34 — Latence : le démarrage de `claude` ✅ → [ADR 0022](adr/0022-processus-pre-demarres.md)

**Constat (spike du 2026-12-13).** Chaque appel coûte environ 6,5 s, dont environ 4 s de démarrage du CLI. « Réponds à Paul » = cerveau + agent ≈ 13 s.

| Option | Principe | Après envoi | Pour | Contre |
|---|---|---|---|---|
| A. Statu quo | Un processus lancé par appel | ≈ 6,5 s | Rien à faire | Lent |
| B. Pré-démarrage jetable | Un processus `stream-json` par rôle, démarré à l'avance, utilisé **une fois** puis remplacé en arrière-plan | ≈ 2 à 3 s | Isolation et absence d'état intactes ; tout dans `LLMClient` | Date et heure à passer dans le message ; un processus en attente par rôle ; test de fumée à étendre au mode `stream-json` |
| C. Conversation persistante par rôle | Un processus par rôle, on n'envoie que les nouveaux messages | ≈ 1 s | Le plus rapide ; moins de tokens | Change le modèle de mémoire (nos limites, nos retraits) ; contexte qui grossit ; risque de fuite si mal cloisonné |

**Recommandation : B.**

**Décision (Hamza, 2026-12-13) : B.** Implémenté : réserve relancée après chaque réponse (pas pendant un message : 47 s mesurées), 2 processus pour l'agent. « Réponds à Paul » : 10,0 → 4,2 s.

---

## D35 — L'agenda, deuxième domaine ✅ → [ADR 0023](adr/0023-agenda-agent-separe.md)

**Périmètre proposé (lecture seule d'abord) :** « qu'est-ce que j'ai demain ? », « suis-je libre jeudi 14h ? », « quand est mon prochain rendez-vous avec Paul ? ». L'écriture (créer, accepter une invitation : visible par d'autres) viendra ensuite, avec la politique des actions.

**Q1 — Qui s'occupe de l'agenda ?**
| Option | Pour | Contre |
|---|---|---|
| A. Un agent agenda séparé (principe de l'ADR 0021 : un agent par domaine) | Cloisonnement ; le cerveau apprend à choisir entre deux agents (vrai test de l'architecture) | Les questions qui mêlent mail et agenda passent par le cœur (Q3) |
| B. Un agent « secrétaire » (mail + agenda, idée de D27) | Les questions mêlées sont naturelles | Un agent qui grossit à chaque domaine voisin ; même niveau de confiance, donc peu de perte de sûreté aujourd'hui, mais le cloisonnement disparaît |

**Q2 — Le droit `Calendars.Read`.**
| Option | Pour | Contre |
|---|---|---|
| A. Sur l'application de lecture `kai` (lecture mail + agenda) | Une connexion de plus seulement ; lecture seule de toute façon | Le jeton de lecture couvre deux domaines |
| B. Une application par domaine | Cloisonnement maximal | Une application et une connexion par domaine |

**Q3 — Les questions entre domaines** (« Paul propose jeudi 14h, est-ce que je suis libre ? ») avec deux agents séparés :
| Option | Principe | Pour | Contre |
|---|---|---|---|
| A. Hamza fait le lien | L'agent mail dit « jeudi 14h », Hamza demande ensuite à l'agenda | Rien à concevoir | Lourd |
| B. Des faits typés comme pont (D33) | L'agent mail renvoie aussi un fait SÛR (`datetime` proposé) ; le code l'inscrit au journal ; le cerveau passe la main à l'agent agenda avec ce créneau | Une date ne peut porter aucune instruction : la contamination ne traverse pas | Un mécanisme de plus (faits typés produits par un agent) |

**Recommandation : Q1 A, Q2 A, Q3 B.** Et d'abord un petit spike Graph sur l'agenda de la boîte de test (fuseaux horaires, invitations récurrentes).

**Décision (Hamza, 2026-12-13) : Q1 A, Q2 A, Q3 A.** Q3 : ma recommandation B (pont par faits typés) écartée par Hamza : cas rare, deux messages suffisent, coût d'environ une journée pour un message gagné (YAGNI). Reporté à D33 ; à rouvrir si le va-et-vient devient fréquent.

---

## D36 — Vraies données : moteur personnel, puis Gmail et Google Agenda 🕒

**Constat d'Hamza (2026-12-13).** Ses vraies données (mails, agenda) sont sur **Gmail / Google Agenda**, pas sur Outlook ; la boîte Outlook n'est qu'une boîte de test, vide.

**Blocage :** la règle 5 (ADR 0002) interdit toute vraie donnée tant que le moteur passe par l'abonnement Claude d'Accenture. Brancher Google aujourd'hui exigerait aussi une boîte de test.

**À cadrer, dans l'ordre :**
1. **Le moteur personnel** : clé d'API Anthropic personnelle, ou abonnement Claude personnel avec `claude -p` ; coût, conditions d'utilisation, isolation (le moteur est derrière `LLMClient`, ADR 0002).
2. **Les sources Google** : `GmailSource`, source Google Agenda (projet Google Cloud, `gmail.readonly`, `calendar.readonly`). L'architecture les prévoit : l'agent, le cœur et la politique ne changent pas.
3. **Contrainte Google connue** : une application non vérifiée (mode « test ») voit sa connexion expirer au bout de 7 jours.

**Conséquence immédiate (Hamza, 2026-12-13) :** l'agent agenda se construit sur un **faux agenda** ; le spike de l'agenda Outlook réel est abandonné (les vraies données seront sur Google).

**Implémenté (2026-12-13).** Agent agenda en lecture seule sur un faux agenda, disponibilité calculée par le code. Le cœur n'a changé que d'une ligne de vocabulaire (`calendar:read`) : la promesse « ajouter un domaine sans toucher au cœur » tient. Évaluations : cerveau dev 32/33 puis test 13/13 ; agenda dev (après une correction de prompt et trois étiquettes revues avec Hamza) puis test 3/3.

### Cadrage (2026-12-13)

D36 se découpe en trois décisions, dans l'ordre :

**D36a — Le moteur personnel.**
| Option | Coût | Latence | Sécurité | Contre |
|---|---|---|---|---|
| A. API Anthropic, compte personnel (à l'usage) | Estimation : environ 1 $ par jour pour 30 messages (cerveau Haiku 5.5 à 0,10 $/0,50 $ le million de tokens ; agents Sonnet 5.5 à 2 $/10 $), soit environ 30 à 40 $ par mois | **≈ 1 à 3 s par appel** : plus de démarrage du CLI (la réserve de processus, l'ADR 0022, devient inutile) | **Plus simple** : l'API n'a aucun outil sauf ceux qu'on lui donne ; plus de CLI qui se met à jour seul, plus de test de fumée | Un secret à garder (la clé : chiffrée DPAPI, jamais dans `.env`) ; une facture variable (plafond de dépense à fixer) |
| B. Abonnement Claude personnel + `claude -p` | Forfait fixe | Comme aujourd'hui (≈ 2 à 3 s pré-chauffé) | Le CLI actuel, avec ses garde-fous | Limites d'usage de l'abonnement ; **conditions d'utilisation d'un usage automatisé à vérifier** |
| C. Modèle local | Gratuit à l'usage | Dépend du matériel | Rien ne sort de la machine | Qualité et résistance aux injections bien plus faibles ; toutes nos évaluations à refaire |

Recommandation : **A**. Sorties structurées natives (`output_config.format`), latence divisée par 2 à 3, sécurité simplifiée. Le changement tient dans une nouvelle implémentation de `LLMClient` (ADR 0002). À vérifier avant de trancher : la politique de conservation et d'usage des données de l'API pour un compte personnel.

**D36b — Les sources Google** (après D36a) : spike Gmail et Google Agenda avec un compte Google de TEST d'abord (projet Google Cloud, `gmail.readonly`, `calendar.readonly`, connexion qui expire au bout de 7 jours en mode test).

**D36c — Revue de sécurité « vraies données »** (avant de brancher le vrai Gmail) : réécrire la règle 5 ; ce qui quitte la machine (contenu de mails envoyé à l'API) ; les injections réelles (spam) ; des brouillons vers de vraies personnes ; les évaluations à refaire sur le nouveau moteur.

### D36a — Faits vérifiés sur les pages officielles (2026-12-13)

**API (option A)** :
- Entraînement : « By default, we will not use your inputs or outputs from our commercial products (e.g. … Anthropic API …) to train our models » ; exception : un retour explicite (pouce haut/bas, rapport de bug). Conditions commerciales : « Anthropic may not train models on Customer Content from Services ». Sources : privacy.claude.com/en/articles/7996868, anthropic.com/legal/commercial-terms.
- Conservation : « we automatically delete inputs and outputs on our backend within 30 days », sauf services qui conservent sous notre contrôle (Files API), application de la politique d'usage (jusqu'à 2 ans si un échange est signalé), obligation légale. Source : privacy.claude.com/en/articles/7996866.
- Zone grise : les conditions commerciales disent « not for consumer use » sans préciser le cas d'un particulier avec un compte API personnel pour un projet personnel.

**Abonnement personnel + `claude -p` (option B)** :
- Conditions grand public, interdiction : « to access the Services through automated or non-human means, whether through a bot, script, or otherwise », sauf « via an Anthropic API Key or where we otherwise explicitly permit it ». Source : anthropic.com/legal/consumer-terms.
- Page juridique de Claude Code : les limites des abonnements « assume ordinary, individual usage of Claude Code and the Agent SDK » ; les développeurs qui construisent sur le SDK « should use API key authentication » ; il reste permis de se connecter au « unmodified Claude Code binary with their own Claude subscription ». Anthropic peut faire respecter ces règles « without prior notice ». Source : code.claude.com/docs/en/legal-and-compliance.
- Entraînement : **activé par défaut** sur les offres grand public, sauf désactivation dans les réglages du compte.

**Lecture :** B est une zone grise (un programme qui pilote `claude -p` ressemble à l'« accès par script » que les conditions excluent, et l'API est la voie que les deux pages désignent) ; A est la voie explicitement prévue, sans entraînement par défaut, avec une conservation de 30 jours. Recommandation : **A** confirmée.

**Décision D36a (Hamza, 2026-12-13) : A** → [ADR 0024](adr/0024-moteur-personnel-api-anthropic.md).

---

## D37, D38, D39 — Vers le « mode Jarvis » 🕒

**Souhait d'Hamza (2026-12-13).** Avant l'API personnelle (D36, ADR 0024 décidé mais pas encore lancé), poursuivre l'application : une interface « stylée » (« quand je demande mes mails, ça me les ouvre dans une page sympa »), la voix (parler, entendre), et un fonctionnement multitâche (« ouvre-moi des trucs, ferme-moi des trucs, lis-moi mes mails »).

**Ordre recommandé : D37, puis D38, puis D39.** L'interface est le socle : la voix a besoin d'un endroit où montrer ce qu'elle a compris et ce que Kai fait ; le multitâche, ce sont des vues qu'on ouvre et qu'on ferme.

**D37 — Interface graphique.** Pistes : une application web locale (servie sur la machine, ouverte dans le navigateur) ou une application de bureau. Ce qui ne change pas : **le code affiche** (`display` devient des vues : carte de mail, liste, agenda de la semaine) ; le cerveau ne voit toujours rien. Point de sécurité à cadrer : **ne jamais afficher le HTML d'un mail tel quel** (un mail piégé exécuterait du code dans la page : faille de type XSS) ; afficher le texte préparé, ou un HTML nettoyé et isolé ; l'interface n'écoute que sur la machine (`localhost`).

**D38 — Voix.** Points déjà identifiés (2026-12-11) : la transcription ne décide de rien, le code compare toujours les mots exacts (« oui 47 », à convertir depuis « oui quarante-sept ») ; nouveau risque « qui parle ? » (télé, autre personne) : confirmation physique pour un envoi ; couper le micro pendant que Kai parle (un mail lu à voix haute ne doit pas se confirmer lui-même). Moteurs de transcription et de synthèse : local ou en ligne, à choisir (vie privée, latence, qualité en français).

**D39 — Multitâche.** Plusieurs vues ouvertes, des demandes qui se suivent sans attendre ; à concevoir avec l'interface. Rappel : aujourd'hui, une seule proposition d'action peut attendre une confirmation à la fois (ADR 0015).

### D37 — Cadrage (2026-12-14)

**Q1 — La forme.**
| Option | Pour | Contre |
|---|---|---|
| A. Application web locale (serveur Python sur la machine, page dans le navigateur) | Le plus beau et le plus souple (CSS, animations) ; le micro du navigateur servira la voix (D38) ; le même serveur pourrait un jour servir le téléphone | Un serveur local à sécuriser |
| B. Application de bureau (fenêtre native) | Une vraie application | Plus lourd à construire ; moins souple visuellement |
| C. Terminal enrichi (panneaux, couleurs) | Rapide | Pas « Jarvis » |

**Q2 — La technique de la page (si A).**
| Option | Pour | Contre |
|---|---|---|
| A. Sans outillage : HTML + CSS + un peu de JavaScript léger, servis par Python | Rien à installer (pas de Node) ; tout reste en Python côté serveur | Moins confortable si l'interface devient très riche |
| B. Un framework web (Svelte ou React, avec Vite) | Composants, animations riches | Une chaîne d'outils Node à installer et maintenir |

**Q3 — Le contrat d'affichage (porte à sens unique).** Aujourd'hui `display` est du texte. Pour de vraies vues, une capacité renvoie aussi une **vue typée, construite par le code** (Pydantic) : liste de mails, mail complet, brouillon, semaine d'agenda, créneau. Le navigateur sait dessiner chaque type. Le cerveau ne voit toujours rien (règle 2) ; le terminal garde le texte.

**Q4 — Sécurité (propositions non négociables).**
1. Le serveur n'écoute que sur la machine (`127.0.0.1`), avec un **jeton de session** aléatoire : un site web ouvert dans le navigateur ne doit pas pouvoir parler à Kai (attaques de type CSRF ou DNS rebinding).
2. **Jamais le HTML d'un mail tel quel** : on affiche le texte préparé (comme aujourd'hui) ; une politique de sécurité de contenu (CSP) stricte interdit tout script venu d'ailleurs.
3. **Aucune ressource distante** chargée depuis un mail (une image distante signale à l'expéditeur que le mail a été ouvert).
4. Les confirmations (« oui 47 ») restent lues par le code ; un bouton est permis pour « oui », mais un envoi exige toujours de recopier le code.

**Q5 — Le périmètre du premier jet.** Une conversation à gauche, un **espace de vues** à droite où Kai ouvre des cartes : liste de mails, mail complet, brouillon (avec « annule »), semaine d'agenda, créneau libre ou occupé. On ferme une vue d'un clic. Une indication de ce que fait Kai pendant qu'il travaille (« l'agent mail lit tes mails… »). La voix (D38) et les commandes « ferme les mails » (D39) viendront ensuite.

**Recommandation : Q1 A, Q2 A, Q3 oui, Q4 tout, Q5 tel quel.**

**Décision Q1 (Hamza, 2026-12-14) : l'hybride**, une fenêtre native qui affiche du HTML (`pywebview`, moteur WebView2 de Windows), Python et la page se parlant directement, **sans serveur réseau**. Comparé à la page web locale (onglet, serveur à protéger) et à l'application classique (Electron : Node et Chromium embarqué ; Tauri : Rust ; Qt : plus rigide). **Spike d'abord** : fenêtre, carte HTML, appel de Python depuis la page, micro (pour D38), sur le poste d'Hamza. Q2 à Q5 : selon la recommandation (le jeton réseau de Q4 devient inutile sans serveur ; la discipline anti-XSS reste). ADR après le spike.

**ADR 0025 (2026-12-14)** : spike concluant ; cadrage complet adopté. Question d'Hamza sur la « mise en prod » : pour un outil personnel, la prod est sa machine ; un accès téléphone ou multi-utilisateurs serait une décision à part (API Kai hébergée).
