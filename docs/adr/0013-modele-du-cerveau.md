# ADR 0013 — Haiku pour le cerveau de Kai, réévalué à chaque nouvelle capacité

- **Statut :** Accepté
- **Date :** 2026-12-10
- **Décideur :** Hamza
- **Type de porte :** 🚪↔️ (un réglage, `KAI_BRAIN_MODEL`)
- **Backlog :** D20

## Contexte
Le cerveau est appelé **à chaque message** ; jusqu'ici le cerveau et le sous-agent Mail partageaient le modèle par défaut (`KAI_MODEL`). L'évaluation du cerveau (evals/brain, notation par le code) a été passée sur trois modèles :

| Passage | Haiku | Sonnet | Opus |
|---|---|---|---|
| `dev`, 37 cas, règle « un / plusieurs / comprendre » | **100 %**, stabilité 100 %, 5,8 s | 99 % | 94 % (délais dépassés, sur-réflexion) |
| `test`, 18 cas jamais vus (avant correction d'étiquettes périmées) | 89 %, stabilité 100 %, 4,5 s | 89 % | 85 % |

Les échecs sur `test` venaient tous d'étiquettes antérieures à `mail.search`, sur lesquelles les trois modèles faisaient le même choix (corrigées, voir evals/brain/LABELING.md). Avec 3 capacités Mail, **aucun bénéfice mesuré** des gros modèles ; le premier levier a été la clarté des descriptions (règle « un / plusieurs / comprendre »), pas la taille du modèle.

## Options étudiées
### Option A — Haiku pour le cerveau, maintenant
- \+ Aussi juste que les gros modèles, le plus stable, le plus rapide.
- \+ Le cerveau ne lit jamais de contenu non fiable (dual LLM) : la robustesse aux injections, point fort attendu des gros modèles, y compte peu.
- − Avec beaucoup plus de capacités, un petit modèle peut se dégrader plus vite (hypothèse d'Hamza).

### Option B — Mesurer d'abord avec des capacités leurres (~15)
- \+ Teste l'hypothèse avant de décider.
- − Mesure de fausses descriptions, inventées aujourd'hui ; coût sans usage réel.

### Option C — Garder le modèle par défaut
- − Plus lent, moins stable sur ce jeu, sans bénéfice mesuré.

## Décision
**Option A, pour le cerveau seulement** (`KAI_BRAIN_MODEL`, défaut `haiku`). Le sous-agent Mail garde le modèle par défaut (`KAI_MAIL_MODEL`, vide = défaut) : c'est lui qui lit les mails piégés, et son évaluation n'a couvert que des attaques fixes, pas adaptatives. Son modèle sera une décision à part.

Condition (challenge accepté) : la réévaluation est **imposée par une règle**, pas laissée à la mémoire. Toute nouvelle capacité relance l'évaluation du cerveau avant commit, avec des cas pour cette capacité **et** des cas pièges entre domaines (règle ajoutée à CLAUDE.md).

## Conséquences
- Positives : latence et stabilité du cerveau améliorées ; décision réversible en une ligne de `.env`.
- Négatives / dettes acceptées : l'hypothèse « Haiku décroche avec beaucoup de capacités » n'est pas testée ; le jeu `dev` sature (100 %), il doit grandir avec chaque capacité pour rester capable de voir une dégradation.
- Ce qui devra être revu, et quand : à chaque nouvelle capacité (évaluation du cerveau obligatoire).

## À revoir si
- L'évaluation du cerveau, après l'ajout d'une capacité, montre une baisse de Haiku par rapport à un plus gros modèle (en particulier sur les cas pièges entre domaines).
- Le cerveau doit un jour lire du contenu non fiable (il ne doit pas : règle 2) ou planifier plusieurs étapes (D14), tâche plus difficile.
- La sélection en deux temps (ADR 0011) est construite : réévaluer, le choix devenant plus simple à chaque étape.
