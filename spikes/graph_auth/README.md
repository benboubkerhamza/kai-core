# Spike — Lire la boîte de test Outlook via Microsoft Graph

- **Date :** 2026-12-09
- **Lié à :** ADR 0003 (boîte de test Outlook, Graph, `Mail.Read`, device code flow)
- **Script :** `spike.py` (aucun contenu de mail affiché, aucun jeton écrit sur disque)

## Questions et résultats

| # | Question | Résultat |
|---|---|---|
| 0 | Un compte Outlook perso peut-il déclarer l'application ? | ❌ **Non.** Le portail Entra répond « le compte n'existe pas dans le client Microsoft Services ». Il faut un annuaire : **compte Azure gratuit créé sur le compte de test** (option A, choisie par Hamza), ce qui crée « Répertoire par défaut » |
| 1 | Device code flow avec un compte perso, sans secret ? | ✅ Jeton obtenu. Application déclarée en « Comptes Microsoft personnels uniquement », flux de clients publics activés, aucun secret, autorité `/consumers` |
| 2 | Le jeton se limite-t-il à `Mail.Read` ? | ⚠️ Non vérifiable dans le jeton : les jetons des comptes perso sont **opaques** (pas un JWT lisible). Le script lit désormais les scopes accordés dans la réponse du serveur, et fait un **test négatif** (l'agenda doit être refusé). À relancer pour confirmer |
| 3 | Les vrais messages se valident-ils avec notre modèle `GraphMessage` ? | ✅ 4/4. Corps **HTML** dans tous les cas (comme nos fixtures) |
| 4 | Pagination, courrier indésirable ? | Pas observable avec 4 mails (pas de `@odata.nextLink`). Indésirables : 0. `$count` fonctionne (total annoncé sans tout télécharger, utile pour le plafond de l'ADR 0008) |

## Observation à suivre : la préparation des corps

| Corps HTML brut | Texte préparé |
|---|---|
| 2 795 car. | 472 car. |
| **51 946 car.** | **614 car.** (−99 %) |
| 3 335 car. | 701 car. |
| 4 197 car. | 1 205 car. |

Un HTML réel est surtout du style, de la mise en page et du suivi : c'est attendu. Mais une perte de 99 % peut aussi cacher un texte utile jeté par erreur (par exemple masqué en CSS d'une manière que `html_to_text` traite mal). **À vérifier à l'œil** sur ces mails de test avant de faire confiance à la préparation.

## Conclusions
- Graph + MSAL en device code flow fonctionne pour la boîte de test, sans secret applicatif.
- Le format de nos fixtures correspond au format réel : les faux mails passent par le même chemin que les vrais.
- L'identifiant d'application n'est pas un secret ; seul le **jeton** (et le jeton de rafraîchissement que MSAL garde en cache) en est un → **D5** à trancher avant la vraie source.
