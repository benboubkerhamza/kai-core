# ADR 0021 — Agent mail et passage de main : un cœur propre, des agents confinés

- **Statut :** Accepté ; à implémenter
- **Date :** 2026-12-11
- **Décideur :** Hamza
- **Type de porte :** 🚪➡️ pour le principe (ce que le cœur reçoit des agents) ; 🚪↔️ pour le reste
- **Backlog :** D32 (et D8, D31 abandonné, D33 reporté)
- **Révise :** ADR 0017 (`mail.ask` disparaît), ADR 0018 (`show` passe à l'agent), ADR 0020 (le rédacteur devient l'agent)

## Contexte
Le cerveau de Kai ne voit jamais le contenu des mails (règle 2). C'est la défense centrale contre l'injection de prompt, mais elle coûte cher à chaque fonctionnalité : table d'identifiants, bug « le deuxième », phrase à partir des faits (ADR 0014), `mail.ask` séparé, choix entre `show`, `summarize` et `ask`, et en dernier lieu « réponds à Paul » (le cerveau ne sait pas qui est Paul). Constat d'Hamza : « ça complexifie vraiment beaucoup de choses ».

Comparaison avec Muse (un seul agent qui lit et agit) : défense en profondeur, une couche probabiliste (étiquetage des sources, hiérarchie des instructions) et une couche déterministe (approbation hors du modèle) ; les codes de vérification sont masqués avant le modèle.

## Options étudiées
- **A. Statu quo** : sûreté maximale, un mécanisme de désignation par fonctionnalité.
- **B. L'adresse de l'expéditeur dans les faits du cerveau** : simple, mais ne permet pas de travailler un mail.
- **C. Passage de main (*handoff*) vers un agent mail** qui lit le contenu ; le cœur reste propre.
- **D. Le cerveau lit tout** : le plus simple, mais un mail piégé piloterait les actions de tous les domaines.

## Décision
**C.**

### Principe général (porte à sens unique, vaut pour tous les futurs agents)
1. **Chaque agent est confiné** : un domaine, ses seuls outils, sa propre mémoire.
2. **Le cœur ne reçoit jamais de texte écrit par un agent qui a lu du contenu non fiable**, seulement le **journal écrit par le code** : les `facts` des actions exécutées (identifiants, nombres, booléens, adresses validées, statuts).
3. **Les agents ne se parlent pas directement** : tout passe par le cœur (architecture en étoile), qui transmet des **références**, jamais le contenu. Le cœur est le seul endroit où politique, provenance et confirmations s'appliquent.

Reporté à D33 (quand un deuxième agent existera) : les échanges entre agents, et la description libre pour un agent « propre » (qui ne lit rien d'écrit par des inconnus).

### L'agent mail
| Choix | Décision |
|---|---|
| **Q1. Entrée et sortie** | Le cœur passe la main dès qu'une demande touche au mail, ou sur `/mail`. Sortie : `/kai`, ou l'agent rend la main quand la demande sort du domaine. Les commandes sont lues par le code. L'invite indique qui écoute (`Kai ›` / `Kai·mail ›`). |
| **Q2. Étapes** | Au plus **3 étapes** (décisions de l'agent) par message d'Hamza, puis l'agent doit répondre. |
| **Q3. Ce qu'il voit** | La conversation du mode et les mails qu'il a chargés (au plus 20), préparés par le code : texte caché retiré, codes de vérification masqués. Jamais le reste de la boîte. |
| **Q4. Ce que reçoit le cœur** | Un résumé de session **rédigé par le code** (mails consultés, brouillons créés, destinataires validés, suspect rencontré). Si la réponse exige le contenu, le cœur repasse la main plutôt que d'inventer. |
| **Q5. Les capacités** | **Tout le mail passe par l'agent.** Le cœur n'a plus qu'une route mail : passer la main. Outils de l'agent : `show` (le code affiche les mails tels quels), `summarize` (sous-agent de résumé, pour les gros volumes), `draft`, plus tard l'envoi. **`mail.ask` disparaît** : l'agent lit et répond lui-même. Le rédacteur de l'ADR 0020 aussi : l'agent écrit le brouillon. |
| **Q6. Politique (provenance contaminée)** | Action qui **crée seulement** un objet privé (brouillon) : exécuter, « annule » possible. Action qui **modifie un existant** (archiver, marquer lu…) : confirmer. Action **visible par d'autres** (envoi) : code + aperçu complet. |
| **Q7. Modèle** | Haiku pour commencer ; Sonnet si l'évaluation montre qu'il se fait manipuler ou se trompe. |
| **Mémoire** | L'agent garde sa conversation et ses mails chargés pendant toute la session de Kai ; tout est effacé à la fermeture. |

L'agent n'a **aucun outil natif** : comme le cerveau, il renvoie une décision JSON (contrat généré depuis les modèles Pydantic), que le code valide, soumet à la politique puis exécute.

### Les quatre conditions de sûreté (D32)
1. **Outils mail seulement**, imposé par la politique du cœur (droits autorisés de l'agent).
2. **Destinataire inconnu signalé par le code** : « ⚠️ tu n'as jamais écrit à cette adresse » (contacts de D30) ; pendant la phase de test, envoi limité à une liste autorisée (ADR 0019).
3. **Tout envoi exige un code** et l'aperçu complet ; un brouillon, non.
4. **Les codes de vérification sont masqués par le code** avant tout LLM (préparation des mails).

S'y ajoutent les garde-fous existants : liens et adresses absents de la consigne et du fil bloqués dans un brouillon ; IBAN masqués à l'affichage ; avertissement sur les mails suspects.

## Conséquences
- Positives :
  - conversation naturelle sur les mails (« réponds à Paul », « qu'est-ce qu'il proposait ? ») ;
  - le cœur devient un simple aiguilleur, et le routage mail n'a plus qu'une question (« est-ce du mail ? ») : fin des jeux de langage entre `show`, `ask` et `summarize` ;
  - la provenance « contaminée » (ADR 0016) sert enfin ;
  - une injection ne peut agir que dans le domaine mail.
- Négatives / dettes acceptées :
  - un agent qui lit **et** agit : la défense des actions graves repose sur la couche déterministe (politique, code, avertissements) et sur la vigilance d'Hamza, que la fatigue de confirmation peut user ;
  - un agent manipulé peut mentir dans ses réponses (aucune permission ne l'empêche) ;
  - latence : un appel de plus pour les demandes mail (cœur, puis agent) ;
  - l'évaluation du routage mail du cerveau est à refaire ; `evals/ask` cède la place à une évaluation de l'agent.
- À construire, dans l'ordre :
  1. masquage des codes de vérification ;
  2. mode et passage de main dans le cœur, testés avec un agent factice ;
  3. agent mail sur la fausse boîte ;
  4. `evals/agent` (exactitude et attaques, Haiku, scénarios courts), cas validés par Hamza ;
  5. `kai-write` et le premier vrai brouillon.

## À revoir si
- L'évaluation montre qu'une attaque obtient une action grave sans verrou : resserrer la politique (tout confirmer en mode agent).
- La latence des demandes de lecture simples devient pénible : rendre au cœur un raccourci vers `summarize`.
- Un deuxième agent arrive : concevoir D33 (échanges entre agents, description libre pour un agent propre).

## Révision (Hamza, 2026-12-11, en relisant un scénario détaillé)
1. **Outils de l'agent : `mail.read` et `mail.draft`** (plus l'envoi, plus tard).
   - `mail.read` fusionne `find` et `show` (même recherche ; seule différence : Hamza voit-il les mails ?). Paramètre `show` : si vrai, le code affiche les mails tels quels (1 à 5 en entier, au-delà la liste, règle de l'ADR 0018) ; dans tous les cas l'agent les lit. **Au plus 10 mails lus** par l'agent : au-delà, le code le dit et l'agent demande de préciser.
   - **`mail.summarize` débranché** (pas supprimé : porte à double sens). Argument d'Hamza, retenu : il résume rarement plus de 10 mails, 10 mails tiennent dans le contexte, l'agent résume aussi vite, et garde les mails lus pour les questions suivantes. Challenge : on perdait deux garanties du code ; gardées autrement :
     - **mails oubliés** : le code compare les mails lus (sans affichage) aux identifiants cités dans la réponse et ajoute « (Lus mais non cités : m4, m6) » ;
     - **marquage suspect** : la réponse de l'agent peut désigner des mails suspects ; le code les marque (avertissement, et confirmation forcée par la politique pour y répondre).
2. **Phrase finale annoncée avec l'action** : une décision peut appeler une capacité ET donner la phrase de fin ; le code l'affiche seulement si l'action a réussi, puis termine le tour (un appel LLM de moins). L'agent ne relit un mail que si c'est nécessaire.
3. Q5 mis à jour : `mail.ask` et `mail.summarize` ne sont plus utilisés ; leur évaluation (`evals/ask`, `evals/mail`) cède la place à `evals/agent`, avec des cas de résumé.

## Modèle de l'agent : Sonnet (Hamza, 2026-12-11, Q7)
Évaluation de l'agent (`evals/agent`) : Haiku lit, résume et répond très bien (100 % sur ces catégories), mais **annonce des brouillons jamais créés** (action hallucinée : il écrit le compte rendu sans appeler `mail.draft`) et reste instable en écriture (71 % sur dev). Sonnet : 11/11 sur l'écriture et les attaques, un seul appel par brouillon. **L'agent mail passe sur Sonnet** ; le cerveau reste sur Haiku (aiguiller : 100 %). Garde-fou du code ajouté quel que soit le modèle : si l'agent annonce une action qu'il n'a pas appelée pendant le message, le code ajoute « ⚠️ Aucun brouillon n'a été créé ».

