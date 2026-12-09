# Spike — Recherche Microsoft Graph sur un compte Outlook perso

- **Date :** 2026-12-09
- **Lié à :** ADR 0012 (requête Mail partagée, `MailQuery`)
- **Script :** `spike.py` (réutilise le jeton chiffré de `kai-login` ; n'affiche que statuts et nombres, jamais de contenu)
- **Boîte :** boîte de test, 12 mails au second passage (Hamza en ajoutait), dont 8 non lus

## Résultats
| # | Sonde | Résultat |
|---|---|---|
| 01 | date + tri | ✅ |
| 02–04 | non lus, seuls ou avec date + tri, dans les deux ordres | ✅ (pas de contrainte d'ordre sur ce type de compte) |
| 05, 07 | égalité exacte d'adresse, `startswith(nom)` | 0 résultat : **non concluant** (valeurs de test mal choisies), et inutiles vu 06 et 19 |
| 06 | `contains(from/emailAddress/address, …)` | ✅ |
| 08 | `contains(subject, …)` | ✅ |
| 09–11, 14–15 | `$search` (KQL `from:`, `subject:`, mot libre, date, `isread`) | ✅ mais inutile (voir 17–18) ; filtrage de 15 non vérifiable avec ces données |
| 12 | `$search` + `$filter` | ❌ `SearchWithFilter` (restriction connue, confirmée) |
| 13 | `$search` + `$orderby` | ❌ `SearchWithOrderBy` (confirmée) |
| 16 | `$count` avec filtre | ✅ total annoncé sans tout télécharger |
| **17** | **date + non lus + `contains(adresse)` + tri** | ✅ **toute la requête dans un seul `$filter`** |
| **18** | **date + `contains(adresse)` + `contains(objet)` + tri** | ✅ |
| 19–20 | `contains(nom)`, et `nom OU adresse` | ✅ (« SNCF » trouvé que ce soit dans le nom ou l'adresse) |
| 21–22 | `contains` en majuscules | ✅ insensible à la casse |

## Conclusions
- **Toute la `MailQuery` se traduit en un seul `$filter` + `$orderby receivedDateTime desc` + `$top`** : `since`/`until` → `receivedDateTime ge/lt`, `unread` → `isRead eq false`, `from` → `contains(nom) or contains(adresse)`, `subject` → `contains(subject)`, `limit` → `$top`. **Pas besoin de `$search`**, qui ne se combine ni avec les filtres ni avec le tri.
- Le filtrage se fait chez Graph : seuls les mails voulus sont téléchargés (bon pour le plafond de 50 et la latence).

## Points ouverts
- **Accents** : `contains` est-il insensible aux accents (« lea » trouve-t-il « Léa ») ? Non testé (pas de donnée accentuée choisie). Notre filtrage local, lui, l'est : **risque d'écart entre la fausse source et Graph**. À tester avec un mail d'un expéditeur accentué ; sinon, normaliser côté code.
- **Apostrophes** dans une valeur (« l'agence ») : à échapper en OData (`''`), sinon requête invalide — et c'est une valeur fournie par le LLM : **échappement obligatoire** (injection OData).
- **Type de compte** : `contains` sur l'expéditeur est réputé refusé sur certains comptes professionnels (Exchange Online). Résultat valable pour un compte **perso** : à revoir si Kai change de type de boîte.
