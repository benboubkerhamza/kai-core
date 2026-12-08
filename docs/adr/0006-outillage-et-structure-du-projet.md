# ADR 0006 — Outillage et structure du projet

- **Statut :** Accepté
- **Date :** 2026-12-08
- **Décideur :** Hamza
- **Type de porte :** 🚪↔️ double sens (les quatre choix)
- **Backlog :** D6, D10

## Contexte
Avant d'écrire le squelette de Kai, il faut fixer l'outillage Python et l'arborescence. Ce sont des décisions réversibles : on les prend vite, mais on les écrit pour qu'aucune session future ne les change sans le dire.

## Options étudiées & décision

| Sujet | Options | Décision | Raison principale |
|---|---|---|---|
| Gestionnaire de paquets | **uv**, pip + venv, Poetry | **uv** | Rapide, fichier de verrouillage (`uv.lock`) → installations reproductibles ; gère aussi les versions de Python |
| Version de Python | **3.14**, 3.15 | **3.14** (installée par uv) | 3.15 n'a que 2 mois : risque que des bibliothèques compilées (pydantic-core…) ne la supportent pas encore |
| Qualité | **ruff** (lint + formatage), **pytest**, **mypy strict** | Les trois | Le contrat des capacités (ADR 0005) repose sur les types : mypy rend ces garanties réelles |
| Arborescence | **disposition `src/`**, à plat | **`src/kai/`**, un dossier par composant des ADR | Évite les imports accidentels de code non installé ; l'arborescence reflète l'architecture |
| Interface (D6) | **chat terminal (REPL)**, web local, voix | **REPL** | Suffisant pour valider Kai ; le cœur reste indépendant de l'interface |

Arborescence :
```
src/kai/
├── core/           # boucle de Kai, registre, contrat Capability (ADR 0004, 0005)
├── llm/            # interface LLMClient + implémentation claude -p (ADR 0002)
├── capabilities/
│   └── mail/       # capacité Mail : sous-agent + sources de mails
└── interfaces/
    └── cli.py      # chat dans le terminal
tests/
```

## Conséquences
- ✅ `uv sync` reconstruit l'environnement exact sur n'importe quelle machine.
- ✅ `ruff`, `mypy` et `pytest` forment la vérification standard avant chaque commit.
- ⚠️ Deux versions de Python sur la machine (3.14 pour Kai, 3.15 système) : sans conflit, uv isole l'environnement du projet.
- 🔁 À revoir si : une bibliothèque indispensable exige une autre version de Python ; l'interface web ou vocale devient prioritaire.
