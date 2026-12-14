# Kai — Knowledge Adaptive Intelligence

Agent personnel d'Hamza : un agent principal (Kai) avec qui il discute et qui appelle des **capacités** (Mail, Agenda, Santé, TV…). MVP : chat dans le terminal → Kai → capacité Mail (sous-agent) qui résume une boîte Outlook de **test**.

## Mode de travail

L'objectif d'Hamza est **d'apprendre à penser comme un AI engineer** (cadrage, décisions, architecture). Écrire le code n'est pas l'objectif : Claude code, Hamza relit et décide.

- **Hamza tranche toutes les décisions importantes.** Pour chacune : 2–3 options, leurs compromis, une recommandation argumentée. Ne jamais décider à sa place.
- **Expliquer le pourquoi** des choix, nommer les patterns et principes utilisés (ex. « dual LLM », « porte à sens unique »).
- **Challenger Hamza** quand il a tort, en l'expliquant. Il le demande explicitement.
- **Vérifier avant de décider** : une hypothèse incertaine passe par un spike (`spikes/`) avant de devenir un ADR.
- **Git :** commiter **sans demander** aux moments stratégiques (après un ADR, un spike, une étape qui fonctionne), puis le signaler à Hamza (hash + message). Vérifier `git status` avant chaque commit. **Ne jamais pousser (`git push`) sans son accord explicite**, demandé à chaque fois.
- Répondre en français.

### Processus de décision
1. Ajouter la question à [docs/decisions.md](docs/decisions.md) avec type de porte, options, compromis, recommandation.
2. Hamza tranche.
3. Écrire l'ADR dans [docs/adr/](docs/adr/) (modèle : `0000-template.md`), avec la section « À revoir si ».
4. Mettre à jour le statut dans `decisions.md` ; ne jamais effacer l'historique d'une décision rouverte.

Nouvelle information → se demander : change-t-elle la **vision** ? une **décision prise** ? crée-t-elle une **nouvelle décision** ?

## Règles de sécurité — non négociables

Fondées sur [ADR 0004](docs/adr/0004-boucle-de-kai-en-python.md) et [ADR 0005](docs/adr/0005-contrat-des-capacites.md).

1. **Le LLM n'a aucun outil.** `claude -p` est toujours appelé avec `--tools ""` et `--strict-mcp-config`, dans un dossier vide. Il produit une décision JSON ; **le code valide (forme + sens) puis exécute**.
2. **Le cerveau de Kai ne reçoit jamais de contenu non fiable** : ni contenu de mail, ni `CapabilityResult.display`, ni message d'erreur externe, ni texte libre dérivé d'une source. Seulement : traces rédigées par le code, `ErrorCode`, et `facts` aux types sûrs (`int`, `bool`, enums, adresses e-mail validées).
3. **`display` est affiché par le code directement à l'utilisateur.** Pas de reformulation par le cerveau.
4. **Moindre privilège** : chaque capacité déclare ses `permissions`. Lecture : application `kai`, scope `Mail.Read`. Écriture (brouillons seulement, ADR 0019) : application **distincte** `kai-write` (`Mail.ReadWrite`), cache de jetons distinct, `kai-login --write` ; l'écrivain n'expose que « créer / supprimer un brouillon ». Toute nouvelle capacité d'écriture (envoi…) exige une confirmation d'Hamza.
5. **Données de test uniquement** tant que le moteur passe par l'abonnement Claude Enterprise d'Accenture ([ADR 0002](docs/adr/0002-moteur-llm-claude-code-headless.md)). Ne jamais brancher la vraie boîte mail d'Hamza.
6. **Aucun secret dans le code ni dans git** (jetons, identifiants, `.env`). Vérifier le `.gitignore` avant d'ajouter un fichier sensible.
7. **Les logs ne contiennent pas de contenu de mail en clair.**

## Architecture & conventions de code

- **Python**, exécution locale sous Windows.
- **Moteur LLM** derrière une interface `LLMClient` : aucun code n'appelle `claude` directement en dehors de son implémentation. Réglages validés : voir [spikes/claude_headless/README.md](spikes/claude_headless/README.md).
- **Capacité** = une classe `Capability` (contrat : [ADR 0005](docs/adr/0005-contrat-des-capacites.md)) enregistrée auprès de Kai. **Ajouter une capacité ne doit jamais modifier le cœur.**
- **Pydantic** pour tout modèle d'entrée/sortie ; les schémas JSON passés au LLM sont **générés** depuis ces modèles, jamais écrits à la main. La liste des capacités présentée au LLM est **fermée** (`enum` générée depuis le registre).
- **Typage :** enums pour ce qui est stable ou sensible (`Nature`, `Permission`, `ErrorCode`) ; `str` validé pour ce qui grandit (noms de capacités, format `domaine.action`).
- **Dates :** le LLM convertit en ISO 8601 ; le code ajoute le fuseau local, rejette le futur (plus de limite de 30 jours depuis l'[ADR 0012](docs/adr/0012-requete-mail-partagee.md) : le volume est borné par le plafond de 50 mails), et **affiche la période comprise**.
- **Erreurs :** une capacité n'émet jamais d'exception vers Kai ; elle renvoie un `ErrorCode`.
- **Actions** ([ADR 0015](docs/adr/0015-capacites-d-action.md)) : toute capacité qui modifie quelque chose est une `ActionCapability` (préparer sans effet ; exécution **par le cœur seulement**) et sait s'annuler ou se déclare irréversible. Aucune écriture réelle avant une application Microsoft séparée (`kai-write`).
- **Permissions** ([ADR 0016](docs/adr/0016-provenance-et-permissions.md)) : la provenance d'une décision est posée par le code (jamais par le LLM) ; la politique est une fonction du cœur, appliquée avant tout `run`/`execute` ; une capacité reçoit seulement les outils de ses droits (lecteur / écrivain).
- **Un composant ne devient un sous-agent que s'il doit raisonner ou mettre du contenu non fiable en quarantaine.** Sinon, c'est une fonction.
- **Agents de domaine** ([ADR 0021](docs/adr/0021-agent-mail-et-handoff.md)) : le cœur passe la main à un agent confiné (ses seuls outils, sa propre mémoire, provenance « contaminée » s'il lit du contenu non fiable). **Le cœur ne reçoit jamais de texte écrit par un agent contaminé** : seulement le journal écrit par le code (`facts`). Les agents ne se parlent pas directement : tout passe par le cœur, par références. Les agents n'ont pas plus d'outils natifs que le cerveau (décision JSON validée par le code).
- **Outillage** ([ADR 0006](docs/adr/0006-outillage-et-structure-du-projet.md)) : `uv`, Python 3.14, disposition `src/kai/` (`core/`, `llm/`, `capabilities/<domaine>/`, `interfaces/`).
- **Configuration et secrets** ([ADR 0009](docs/adr/0009-configuration-et-secrets.md)) : `.env` (ignoré par git) pour la configuration **non secrète** seulement ; le seul secret (cache de jetons MSAL) est chiffré par DPAPI dans `%LOCALAPPDATA%\kai\`, hors du dépôt. Ne jamais lire ce cache ni y mettre un secret dans `.env`.

## Commandes

```
uv sync                                   # installer / mettre à jour l'environnement
uv run kai                                # lancer le chat
uv run pytest                             # tests (aucun appel LLM réel)
uv run ruff check . && uv run ruff format --check .
uv run mypy                               # vérification des types (strict)
```
Après chaque mise à jour de Claude Code : `uv run python -m evals.security.smoke_claude_cli` (vérifie que `claude -p` ne peut ni lire un fichier ni exécuter une commande) ; si tout passe, un humain ajoute la version à `VALIDATED_VERSIONS`. Logs : `%LOCALAPPDATA%\kai\logs\kai.log`, hors du dépôt.
Lancer les quatre vérifications (pytest, ruff check, ruff format, mypy) avant chaque commit de code.

### Évaluation ([ADR 0007](docs/adr/0007-strategie-d-evaluation.md))
```
uv run python -m evals.mail.run_eval --split dev                  # vrai LLM, consomme du quota
uv run python -m evals.mail.run_eval --split dev --system-prompt-file evals/mail/prompts/X.txt
uv run python -m evals.brain.run_eval --split dev --models haiku,sonnet,opus   # routage du cerveau
```
- Tout changement du prompt du sous-agent, du modèle ou de la préparation des mails se juge **par une évaluation `dev`** avant/après, pas par une impression.
- **`--split test` uniquement pour une note finale**, jamais pendant la mise au point.
- **Toute nouvelle capacité relance l'évaluation du cerveau avant commit** ([ADR 0013](docs/adr/0013-modele-du-cerveau.md)), avec des cas pour cette capacité **et** des cas pièges entre domaines ; si Haiku décroche, revoir le modèle du cerveau (`KAI_BRAIN_MODEL`).
- **Après chaque refonte des capacités, relire tout le jeu d'évaluation** : des étiquettes écrites pour d'anciennes capacités deviennent fausses (leçon A5/A9/H2).
- Un score parfait est suspect : vérifier que l'évaluation sait détecter un système dégradé (ablation).
- Les étiquettes du jeu sont validées par Hamza ; ne pas les modifier pour faire passer un score.

## Où trouver quoi

| Fichier | Contenu |
|---|---|
| [docs/vision.md](docs/vision.md) | Problème, périmètre du MVP, exigences non fonctionnelles, menaces, risques |
| [docs/decisions.md](docs/decisions.md) | Backlog de toutes les décisions et leur statut |
| [docs/adr/](docs/adr/) | Décisions tranchées (0001 architecture, 0002 moteur, 0003 Outlook, 0004 boucle, 0005 contrat, 0006 outillage, 0007 évaluation, 0008 volume de mails, 0009 configuration et secrets, 0010 références aux objets, 0011 granularité des capacités, 0012 requête Mail partagée, 0013 modèle du cerveau, 0014 réponse naturelle, 0015 capacités d'action, 0016 provenance et permissions, 0017 mail.ask, 0018 afficher des mails, 0019 envoi de mails, 0020 rédaction des brouillons, 0021 agent mail et passage de main, 0022 processus pré-démarrés, 0023 agenda, 0024 moteur personnel, 0025 interface hybride) |
| [spikes/](spikes/) | Expériences jetables et leurs rapports |
