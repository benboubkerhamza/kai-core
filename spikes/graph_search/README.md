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
- **Accents — tranché à l'usage (2026-12-10)** : `contains` de Graph est **sensible aux accents** (« noel » ne trouve pas « Noël »), alors que la fausse source ne l'était pas. **Décision d'implémentation** : Graph ne filtre plus que les dates et le lu/non lu ; le texte (expéditeur, objet, **contenu**) est cherché par notre code, avec la même fonction que la fausse source.
- **Apostrophes / injection OData** : sans objet depuis ce changement — aucune valeur écrite par le LLM n'entre dans la requête Graph.
- **Type de compte** : `contains` sur l'expéditeur est réputé refusé sur certains comptes professionnels (Exchange Online). Résultat valable pour un compte **perso** : à revoir si Kai change de type de boîte.
