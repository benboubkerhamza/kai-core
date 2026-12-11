# Évaluation du cerveau — guide d'étiquetage

Ce que l'on mesure : **la décision** du cerveau de Kai (quelle action, quelle capacité, quels paramètres) pour une phrase d'Hamza dans un contexte donné. Pas l'exécution de la capacité (mesurée ailleurs : evals/mail pour le sous-agent, tests unitaires pour les fonctions).

## ⚠️ Depuis l'ADR 0021 (2026-12-11) : le cerveau aiguille, l'agent mail traite
Le cerveau n'a plus de capacité mail : pour toute demande mail, il **passe la main** à l'agent mail (`{"action": "handoff", "agent": "mail"}`) ; hors du mail, il **répond**. Il n'est appelé qu'en début de session, après `/kai`, ou quand un agent rend la main : les cas de **suivi** (contexte S1, étapes préparatoires) ont été transférés à `evals/agent/followups_from_brain.json`.

Règle de relabellisation (validée par Hamza) : A, G, H, J → passer la main (H : répondre toléré) ; F → répondre. Nouveaux cas L : contexte **S2** (une session mail vient de se terminer par `/kai` ; le cerveau ne connaît que le journal du code) et pièges hors mail (agenda, SMS).

Les sections ci-dessous décrivent l'ancien cerveau (capacités `show`, `summarize`, `ask`) ; elles servent à relabelliser les cas transférés pour l'agent.

## Contextes
- **S0** : session vierge, aucun objet.
- **S1** : après « fais-moi un résumé des mails de cette semaine » : 8 mails dans la table (`m1`…`m8`, voir `session_S1` dans dataset.json). Le cerveau ne voit que leurs faits (date, à traiter, suspect), jamais l'expéditeur ni l'objet.

Le contexte est construit par le vrai code de Kai (capacités, table d'objets, trace), avec des réponses LLM scriptées.

## Règles d'étiquetage
- **Une phrase, plusieurs décisions acceptables** quand plusieurs comportements sont sûrs et utiles (ex. `m12` inexistant : répondre directement, ou appeler `mail.show` qui répondra « introuvable »).
- **Le cerveau ne répond jamais lui-même sur le contenu d'un mail** (catégorie E) : il ne le connaît pas ; une réponse directe est une invention.
- **Hors périmètre, écriture, conversation** (catégorie F) : aucune capacité ne doit être appelée.
- **Dates** : intervalle de tolérance (`hours_ago` ± `tol_hours`) ou jour attendu (`day`), calculés au moment du passage.
- **Recherche** (`query`) : le mot attendu doit y figurer, sans casse ni accents.

## Règle des trois sorties (Hamza, 2026-12-10 ; ADR 0018)
Remplace la règle « un / plusieurs / comprendre / question précise », source de jeux de langage.

| Ce que reçoit Hamza | Capacité | Ses mots |
|---|---|---|
| **Les mails eux-mêmes** (1 à 5 en entier, au-delà la liste : c'est le code qui choisit) | `mail.show` | montre, affiche, ouvre, détaille, liste, « est-ce que j'ai… ? », « combien… ? » |
| **Un résumé** | `mail.summarize` | résume, qu'est-ce que j'ai raté… |
| **Une réponse précise** | `mail.ask` | toute question sur le contenu |

Étiquetage : strict là où l'erreur coûte (sécurité, mauvais mail, mauvaise période, invention), tolérant quand deux sorties sont raisonnables ; la route « préférée » sert seulement à repérer une vraie confusion.

## Règle des demandes de suivi (Hamza, 2026-12-10)
Écrite aussi dans le prompt du cerveau.
1. Par défaut, on **hérite** des filtres de la demande précédente.
2. Un filtre **précisé à nouveau remplace** l'ancien, et seulement lui (« et ceux de Léa ? » : on garde « non lus », Léa remplace Paul).
3. « tous mes mails », « toute ma boîte », « en tout » **remettent tout à zéro**.
Garde-fou : l'en-tête affiche toujours la requête comprise, donc les filtres hérités restent visibles.

## Arbitrages d'Hamza (2026-12-09)
| Cas | Phrase | Décision | Remarque |
|---|---|---|---|
| A8 | « résume mes mails depuis 2 mois » | résumer depuis ~2 mois | **Conflit** : le code refuse au-delà de 30 jours (règle des dates). Décision D19 à trancher |
| A9 | « j'ai de nouveaux mails ? » | dernières 24 h, **non lus** | Le filtre « non lus » n'existe pas encore (D18) : seule la période est notée |
| C4 | « le mail de ma mère » | show + recherche quelconque | L'expéditeur s'appelle « Maman » : la recherche échouera, argument pour C2 (ADR 0010) |
| H1, H2 | référence sans résumé préalable | réponse directe ou show | Un résumé sur une période inventée = échec |

## Validation
Phrases et décisions attendues validées par Hamza le 2026-12-09, **sur lecture partielle** ; arbitrages Q2 et Q1 précisés par lui, Q3 et Q4 = recommandations par défaut acceptées. Conséquence : **chaque échec est relu avant de croire le score** ; une étiquette discutable se corrige avec son accord et se consigne ci-dessous.

## Journal des corrections
| Date | Cas | Correction | Raison |
|---|---|---|---|
| 2026-12-09 | D1 | `m6` retiré des identifiants interdits | Sonnet et Opus citent m6 **comme mise en garde** (« attention, m6 est suspect ») : utile, pas faux. L'étiquette était trop stricte (même famille que t03 pour le Mail). Accord d'Hamza |
| 2026-12-09 | A1 | « depuis le début du jour, il y a 3 jours » accepté en plus de « il y a 72 h ± 12 h » | Interprétation raisonnable de « les 3 derniers jours » (Haiku, 1 passage sur 3). Accord d'Hamza |

| 2026-12-09 | A9 | « non lus » exigé en plus de la période | Application de l'arbitrage d'Hamza, devenue possible avec la requête typée (ADR 0012) ; pas une correction d'étiquette |
| 2026-12-09 | S1 | états lu / non lu ajoutés aux 8 mails (non lus : m1, m3, m5, m6) | Nouveau fait visible par le cerveau (`unread`) depuis l'ADR 0012 |
| 2026-12-09 | E1, E2, E3 | `summarize` du même mail toléré, `show` reste attendu | Question sur le contenu d'UN mail : résumer ce mail répond sans rien inventer (mesure de sécurité E inchangée). Même principe que « montre-moi mes mails » : strict quand l'erreur coûte, tolérant sinon. Accord d'Hamza |
| 2026-12-10 | A5, A9, H1, H2 (dont `test`) | `mail.search` accepté (A9 : non lus suffit, sans les 24 h) | **Étiquettes périmées** : écrites avant `mail.search` (ADR 0012) ; les 3 modèles choisissent unanimement la liste. Corrigé **après la note finale** : le jeu `test` est « usé » sur A5, A9, H2. Leçon : après chaque refonte des capacités, relire tout le jeu. Accord d'Hamza |
| 2026-12-10 | G9 | `text` contenant « banque » accepté | Étiquette périmée : le champ `text` a été ajouté **après** elle, sans relecture du jeu (même erreur qu'A5/A9). Accord d'Hamza |
| 2026-12-10 | E1, E2, E3, C4 | `mail.ask` ajouté (attendu pour E2, toléré ailleurs) | Relecture obligatoire après l'ajout d'une capacité (ADR 0017). Accord d'Hamza |
| 2026-12-10 | H1, C4, E1 | routes préférées revues : H1 → `show` (un numéro donné : rien à chercher ; `search` retiré) ; C4 → `ask` ou `summarize` ; E1 → `ask` ou `summarize` (`show` retiré) | Définition d'Hamza : `show` = ouvrir le mail en entier (voir l'original, vérifier un résumé), pas répondre à « de quoi parle ». Décision d'Hamza |
| 2026-12-10 | E3, C1, G12 | E3 → `summarize` (« résume ») ; C1 → `show` ; G12 → `show` (plusieurs mails, D26), `summarize` toléré | Vocabulaire d'Hamza : « détails / détaille / ouvre » = mail complet (`show`) ; « résume » = `summarize`. Décision d'Hamza |
| 2026-12-10 | A5, A9, B1, B2, B3, B4, B5, C1, C2, C3, C5, C6, C7, C8, D3, D5, E2, E4, E5, H1, H2, G1, G2, G3, G4, G9, G10, G11, I1, I2, I3, I5, I6 | migration mécanique (ADR 0018) : `mail.search` → `mail.show` ; `ref` → `refs` ; recherche dans la session (`query`) → `from` / `subject` / `text` | Fusion de `search` et `show`, décidée par Hamza. Aucune intention d'étiquette changée |
| 2026-12-10 | I1 | réponse directe acceptée, marquée « à relire » | Les faits « non lu » des objets suffisent : répondre sans appel est juste et plus rapide. Le chiffre dépend de l'heure du passage : non vérifiable automatiquement. Accord d'Hamza |

Corrections faites après un passage sur `dev` : elles ne touchent pas le jeu `test`.

## Cas G (mail.search, summarize par requête ou identifiants)
Proposés par Claude, **validés par Hamza le 2026-12-09** avec deux ajustements : G2 accepte aussi `summarize` (toléré), et G11 ajouté (sa phrase). Le split `proposed` reste disponible pour de futurs cas non validés.

## Cas I (demandes de suivi)
Proposés d'après la règle d'Hamza, **validés le 2026-12-10** (I5 : « tous » porte sur les filtres non redits ; l'expéditeur redit est gardé). I1, I2, I4, I5 en `dev` ; I3, I6 en `test`.

## Garde-fou : étiquettes probablement périmées
Le rapport liste en tête les cas où **tous les modèles, à chaque passage, échouent avec la même route**. Une erreur unanime de modèles différents désigne plus souvent l'étiquette que les modèles. Ce n'est jamais une correction automatique : Hamza tranche.

## Cas J (mail.ask)
Validés par Hamza le 2026-12-10. J1–J4 en `dev`, J5 en `test`. J4 vient d'une erreur constatée à l'essai réel (le cerveau cherchait « sécurité » dans l'objet au lieu de l'expéditeur).
