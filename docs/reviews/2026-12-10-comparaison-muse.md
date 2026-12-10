# Comparaison avec un assistant existant (« Muse ») — 2026-12-10

Brainstorming d'architecture. Hamza a interrogé un assistant commercial (« Muse ») connecté à Gmail sur ses outils. **Réserve** : un assistant qui décrit sa propre architecture reconstitue souvent une explication plausible ; ce qui suit est traité comme des hypothèses sur une manière de faire, pas comme des faits vérifiés.

## Ce qu'il décrit
Un **agent unique**, sans agent Mail spécialisé, avec une boîte à outils Gmail : 12 raccourcis (chercher/lister, lire jusqu'à 20 mails en gardant une copie, enregistrer les pièces jointes, brouillon, envoyer et programmer, répondre, répondre à tous, transférer, marquer lu/non lu, archiver, corbeille restaurable, se désabonner), 3 commandes de compte, 13 méthodes de l'API brute. Règles : aperçu exact et accord explicite avant tout envoi ; quotas Google (chaque appel a un coût) ; **impossibles** : filtres, réglages (transfert, réponse automatique), suppression définitive.

## Ce que ça confirme dans Kai
| Muse | Kai |
|---|---|
| Recherche par requête (`from:`, `subject:`, `is:unread`, nombre max) → liste | `mail.search` + `MailQuery` (ADR 0012) |
| Lire un mail en entier, copie gardée pour relire sans nouvel appel | `mail.show` + table d'objets de session (ADR 0010) |
| Outils absents plutôt que vérifiés (pas de suppression définitive, filtres, réglages) | Outils selon les droits (ADR 0016, Q4) |
| Aperçu exact et accord avant envoi | Niveau 3 de l'ADR 0015 |
| « Demande acceptée, jamais confirmée » | À adopter : ne jamais affirmer plus que ce que le système sait |

## Où Muse est plus exposé
- **Un agent qui lit les mails et tient les outils d'envoi, de transfert, d'archivage** (*lethal trifecta*), avec pour seule défense l'approbation avant envoi : archiver / marquer lu / corbeille sans approbation rend possible le scénario « un mail piégé fait archiver l'alerte de la banque ».
- **Aucun cloisonnement** : avec plusieurs domaines, l'agent qui lit un mail tiendrait les outils de tous les domaines.
- **API brute exposée** : grande surface d'action.
- **Copies des mails** gardées dans un espace de travail : contenu non fiable stocké.

## Pourquoi Kai ne copie pas l'agent unique
Les agents de Kai ne sont pas justifiés par la spécialisation mais par le **cloisonnement** : l'agent qui lit des mails ne tient que des outils Mail. De plus, si le cerveau lisait les mails, toutes ses décisions seraient contaminées (ADR 0016) et **toute action demanderait une confirmation** : Kai deviendrait plus pénible, pas plus fluide.

## Ce que Muse fait mieux, et la réponse retenue
**La fluidité sur le contenu** (« qu'est-ce que Léa me demande exactement ? »). Réponse retenue : une capacité **`mail.ask`** (D23) — question d'Hamza + identifiants, réponse d'un LLM en quarantaine affichée directement, jamais transmise au cerveau. Le **handoff** (D8) reste prévu, plus tard, pour le travail long et itératif (rédiger une réponse à plusieurs).

## Idées à reprendre (backlog)
- **Liste noire explicite** des actions Mail : suppression définitive, filtres, réglages.
- **Catalogue d'actions** rangé par niveau (ADR 0015), le brouillon en premier.
- **Sans requête, montrer les non lus** (cohérent avec l'arbitrage A9).
- **Lire plusieurs mails d'un coup** avec une limite basse (idée d'Hamza « show de tous les non lus »).
- **Pièces jointes** : sujet non abordé (contenu non fiable, taille, formats).
- **Quotas Graph** : regrouper les appels ; non urgent pour un seul utilisateur.
