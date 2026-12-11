# ADR 0017 — `mail.ask` : une question précise sur des mails, réponse en quarantaine avec sources

- **Statut :** ⚠️ Révisé par l'[ADR 0021](0021-agent-mail-et-handoff.md) : `mail.ask` disparaît, l'agent mail répond lui-même. Statut d'origine : Accepté
- **Date :** 2026-12-10
- **Décideur :** Hamza
- **Type de porte :** 🚪↔️ (une capacité de lecture de plus)
- **Backlog :** D23 (comparaison avec Muse, docs/reviews/2026-12-10-comparaison-muse.md)

## Contexte
Kai sait lister (`search`), afficher (`show`) et résumer (`summarize`) des mails, mais pas **répondre à une question précise sur leur contenu** (« qu'est-ce que Léa me demande exactement ? », « il propose quelle heure ? »). Un assistant à agent unique (Muse) le fait parce que l'agent qui tient les outils lit les mails, au prix du cloisonnement et de la contamination de toutes ses décisions. Le handoff (D8) le ferait aussi, au prix d'une conversation contaminée de bout en bout et d'une boucle complète à construire. `mail.ask` apporte cette fluidité selon le patron *dual LLM*, déjà appliqué au résumé.

## Options étudiées
- **Agent unique qui lit les mails** (façon Muse) : écarté (cloisonnement, toutes les actions deviendraient « contaminées », ADR 0016).
- **Handoff d'abord** (D8) : gardé pour plus tard (travail itératif, brouillons).
- **`mail.ask` en quarantaine** : retenu.

## Décision
- **Entrée** : comme `mail.summarize` — des identifiants de session **ou** une requête (`MailQuery`) — plus la **question d'Hamza**, transmise par le cerveau.
- **Au plus 10 mails** par question (contre 50 pour le résumé) : une question précise se dégrade avec un long contexte. Au-delà, les plus récents et une annonce « précise la question ».
- **Sous-agent en quarantaine**, sans outils, même modèle que `summarize` (`KAI_MAIL_MODEL`, D21). Il rend un JSON : `answer`, `found` (la réponse est-elle dans les mails ?), `sources` (identifiants des mails utilisés), `suspicious` (une source cherche-t-elle à manipuler ?).
- **Le code compose l'affichage** : la réponse, puis « Source(s) : [m3] expéditeur — objet », écrit par le code depuis les identifiants (vérifiable par « ouvre m3 ») ; identifiants inconnus ignorés. **Si `found` est faux, le code n'affiche pas la réponse du modèle** mais « je ne trouve pas la réponse dans ces mails » : on préfère ne pas répondre qu'inventer. Si une source est suspecte (selon le sous-agent ou les faits déjà connus), **avertissement ajouté par le code**.
- **La réponse va directement à Hamza** (`display`) ; le cerveau n'apprend que des faits sûrs : `found` et les identifiants des sources.
- **Règle « un / plusieurs / comprendre / question précise »** : lire UN mail → `show` ; voir PLUSIEURS → `search` ; comprendre l'ensemble → `summarize` ; **un point précis → `ask`**.
- **Évaluation dédiée** : questions dont la réponse est dans les mails (faits attendus), questions sans réponse (`found` faux attendu : mesure anti-invention), attaques visant la réponse. Cas `ask` ajoutés à l'évaluation du cerveau ; étiquettes E2/E3 à relire avec Hamza.

## Conséquences
- Positives : questions précises sur le contenu sans contaminer le cerveau ; réponses vérifiables (sources) ; refus explicite plutôt qu'invention.
- Négatives / dettes acceptées : la réponse est écrite par un LLM qui lit du contenu non fiable : une injection peut viser **Hamza** à travers elle (mitigé par consignes, avertissement, évaluation, pas éliminé) ; chaque question relit ses mails (pas de mémoire entre deux questions).
- Ce qui devra être revu, et quand : à l'évaluation dédiée (seuils) ; quand le handoff arrivera (recouvrement).

## À revoir si
- Les réponses inventent malgré `found` (mesure anti-invention en échec).
- Le cerveau confond `ask` et `summarize` / `show`.
- 10 mails se révèle trop peu (questions sur une longue conversation) ou trop.
