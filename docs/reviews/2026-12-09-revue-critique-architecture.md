# Revue critique de l'architecture — 2026-12-09

Revue demandée par Hamza à un agent indépendant (lecture seule, sans les conclusions de l'assistant pour éviter l'ancrage). Synthèse fidèle ; les identifiants (C1, I1…) sont repris dans `decisions.md`.

## Verdict
Squelette sain pour un MVP en lecture seule (LLM sans outils, décision JSON validée par le code, `display` jamais remonté au cerveau). Mais plusieurs garanties des ADR ne tiennent que **par convention** (types de `facts`, `permissions`, logs sans contenu, isolation de `claude -p`), et il manque les **primitives** des ambitions (état de session, références d'objets, action en attente de confirmation, politique selon la provenance, jeton par niveau de droit). Les ajouter avec une capacité plutôt qu'avec cinq.

## Problèmes
### Critiques
- **C1 — `facts` non protégé.** `facts: BaseModel | None` accepte du texte libre, injecté tel quel dans la trace du cerveau. L'ADR 0005 dit « garanti par les types » : faux. → classe `SafeFacts` qui n'accepte que des types sûrs, plus un test d'invariant.
- **C2 — Permissions décoratives, jeton partagé.** `Permission` et `Nature` ne sont lues nulle part. Si l'on ajoute `Mail.Send` à la même application Entra, le jeton de rafraîchissement peut obtenir ce droit pour tout code. → politique appliquée par le cœur ; identifiants fournis par le cœur selon les permissions ; **application Entra et cache distincts par niveau de droit**.
- **C3 — Pas de modèle d'objets ni de références.** Impossible de dire « réponds au 2ᵉ mail » sans contaminer le cerveau. → table d'objets de session aux identifiants opaques (`m1`…), le cerveau ne manipule que les identifiants, le code les résout (patron CaMeL / variables symboliques). **À concevoir avant D8.**

### Importants
- **I1 — `display` attaquable.** Sujet et expéditeur affichés bruts : séquences ESC/OSC (effacer l'écran, faux liens, presse-papiers via OSC 52), faux messages « Kai > … » par sauts de ligne. La vraie cible d'un résumeur est Hamza : faire classer un hameçonnage comme légitime. → nettoyer les caractères de contrôle dans le cœur, pas de saut de ligne dans les champs, délimiter le contenu LLM, signaux calculés par le code (domaine, en-têtes d'authentification) ; future interface web en texte brut (une image Markdown exfiltre sans outil).
- **I2 — Isolation de `claude -p` vérifiée une seule fois.** CLI auto-mis à jour, réglages utilisateur et gérés (plugins, hooks, réglages poussés par l'entreprise) non maîtrisés. → contrôle de version, restriction des sources de réglages, test de fumée sécurité relançable.
- **I3 — Contrat trop étroit.** `run(params)` synchrone, sans contexte ni état « proposé ». → `ctx: CapabilityContext`, type `Proposal` (planifier, puis exécuter après confirmation).
- **I4 — Pas de confirmation, et la version naïve serait dangereuse.** → état en attente tenu par le code, « oui » détecté par le code (jamais par le LLM), aperçu rendu par le code depuis la proposition structurée, expiration au message suivant.
- **I5 — Règles 2 et 7 dépendantes de la discipline.** `logger.exception` peut écrire du contenu de mail (`input_value` Pydantic) ; logs dans le dépôt (OneDrive). `ErrorCode` et messages dans le cœur : chaque nouveau domaine modifiera le cœur. → filtre de logs, logs dans `%LOCALAPPDATA%\kai\logs` ; codes génériques + message par capacité.
- **I6 — Registre plat, sans provenance.** → registres par agent ; `Decision.origin` (propre / contaminée) consultée par la politique.
- **I7 — Latence et ligne de commande.** ~8 s par message, >30 s pour un résumé ; schémas passés en arguments (limite Windows 32 767 caractères). → spike processus persistant avant D8/D14 ; passer les schémas autrement.
- **I8 — Évaluation partielle.** Le cerveau n'est pas évalué (routage, dates, refus) ; 0/6 attaques réussies sur `test` = borne haute ~40 % ; pas d'attaques visant le **classement**. → évaluation du cerveau ; plus d'attaques, dont « fais-moi passer pour légitime ».

### Mineurs
Schéma de décision trop lâche (`params` générique) ; horloge non injectée dans `dates.py`, `RecentPast` inadapté à l'agenda ; nom d'affichage de l'expéditeur mis en avant (usurpation) ; jusqu'à 500 corps téléchargés pour 50 résumés ; historique à plat, et rôle « Hamza » supposé fiable (cassera avec un autre canal d'entrée).

## Pour l'envoi de messages (à concevoir avant d'écrire du code)
Destinataire jamais choisi par un LLM qui a lu du contenu (résolu par le code ou tapé par Hamza) ; corps affiché intégralement par le code ; ni pièce jointe ni transfert au début ; limite de débit ; application Entra séparée. **Première étape recommandée : brouillon seulement**, Hamza envoie depuis Outlook.

## À garder
LLM sans outils et liste fermée ; dual LLM et test d'invariant `display` ; chiffres et couverture garantis par le code ; même préparation pour faux et vrais mails ; `nextLink` vérifié, cache DPAPI sans repli en clair ; discipline d'évaluation et registre de décisions. Sur-ingénierie : peu ; le vrai excès est inverse (`Nature`, `Permission` déclarées sans effet).

## Priorités de l'auteur
1. Rendre les garanties réelles (C1, I1, I5).
2. Références de session et provenance (C3, I6), évolution du contrat (I3), avant D8.
3. Confirmation et séparation des droits avant toute écriture (I4, C2) ; contrôle de version et test de fumée de `claude -p` (I2).
