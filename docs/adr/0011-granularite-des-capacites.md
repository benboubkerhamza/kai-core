# ADR 0011 — Une capacité par travail, découpée selon les droits et la nature

- **Statut :** Accepté
- **Date :** 2026-12-09
- **Décideur :** Hamza
- **Type de porte :** 🚪↔️ tôt ; 🚪➡️ quand les capacités se multiplient (le cerveau, les évaluations et la politique de droits s'appuient sur le découpage)
- **Backlog :** D7

## Contexte
La 2ᵉ capacité arrive (`mail.show`, première consommatrice des identifiants de l'ADR 0010). La question initiale de D7 (par domaine ou par appareil) est réglée : les appareils et fournisseurs (Outlook, Gmail, Apple Watch) sont des **sources** d'un domaine. Reste la granularité à l'intérieur d'un domaine.

## Options étudiées
### Option A — Capacités fines, une par travail
- \+ Droits, nature, schéma et évaluation propres à chaque capacité ; condition de la politique de droits par capacité (D17).
- − Liste plus longue pour le cerveau, risque de confusion entre capacités proches.

### Option B — Une capacité par domaine avec un paramètre `action`
- \+ Liste courte.
- − Lecture et écriture dans la même capacité : la politique ne peut plus les distinguer ; schéma en union complexe.

### Option C — Agent de domaine qui choisit ses outils
- \+ Cerveau simple.
- − Un appel de plus par demande ; l'agent qui choisit les outils lit le contenu (zone dangereuse). Relève du handoff (D8).

## Décision
**Option A.** Règle de découpage : **une capacité par travail demandé par Hamza ; on sépare dès que les droits ou la nature diffèrent ; pas de capacité par formulation** (classer à l'affichage reste un champ de `mail.summarize`). Noms `domaine.action`, code partagé dans `capabilities/<domaine>/`.

Première application : **`mail.show(ref)`**, une **fonction** sans LLM, lecture seule (`mail:read`), qui affiche par `display` le mail préparé désigné par son identifiant de session.

## Conséquences
- Positives : chaque capacité reste petite et testable ; une fonction sans LLM répond en quelques millisecondes ; la politique de D17 pourra raisonner par capacité.
- Négatives / dettes acceptées : le cerveau doit maintenant **choisir** entre deux capacités : son routage n'est pas évalué (revue, I8). Hamza veut mesurer l'effet du choix du modèle sur ce routage → **évaluation du cerveau**, à construire.
- Ce qui devra être revu, et quand : au-delà d'une quinzaine de capacités (sélection en deux temps : domaine, puis capacités) ; si l'évaluation montre des confusions entre capacités proches.

## À revoir si
- Le cerveau confond régulièrement deux capacités d'un même domaine.
- La taille du prompt du cerveau (descriptions + schémas) devient un problème de latence ou de limite de ligne de commande (revue, I7).
