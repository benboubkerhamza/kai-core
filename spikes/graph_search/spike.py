"""Spike : que sait combiner la recherche Microsoft Graph sur un compte Outlook PERSO ?

Décide comment traduire `MailQuery` (ADR 0012) : quels champs filtrer chez Graph, lesquels
filtrer dans notre code. Restrictions connues de Graph à vérifier sur NOTRE type de compte :
- `$search` (plein texte, KQL) ne se combine pas avec `$filter` ni avec `$orderby` ;
- avec `$filter` + `$orderby`, les propriétés triées doivent apparaître dans le filtre ;
- filtrer sur l'expéditeur : égalité exacte d'adresse seulement ? `contains` refusé ?

Prérequis : `uv run kai-login` déjà fait (le spike réutilise le jeton chiffré, sans
nouvelle connexion), et une dizaine de mails variés dans la boîte de test (plusieurs
expéditeurs, certains lus, d'autres non).

Lancer :  uv run python spikes/graph_search/spike.py

Règle 7 : aucun contenu de mail affiché ni écrit. Les valeurs de test (un domaine
d'expéditeur, un mot d'objet) sont prises dans la boîte mais jamais affichées ; on n'affiche
que des statuts HTTP, des codes d'erreur Graph et des nombres de résultats.
"""

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from kai.capabilities.mail.sources.graph_auth import MsalTokenProvider, build_app

GRAPH = "https://graph.microsoft.com/v1.0/me/mailFolders/inbox/messages"
SELECT = "id,receivedDateTime,isRead,from,subject"
RESULTS = Path(__file__).with_name("results.json")


def get(token: str, params: dict[str, str]) -> tuple[int, dict[str, Any]]:
    url = f"{GRAPH}?{urllib.parse.urlencode(params, quote_via=urllib.parse.quote)}"
    request = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310
            return response.status, json.load(response)
    except urllib.error.HTTPError as exc:
        try:
            body = json.load(exc)
        except ValueError:
            body = {}
        return exc.code, body


def probes(domain: str, word: str, name: str, since: str) -> list[tuple[str, dict[str, str]]]:
    """(nom, paramètres). `domain` et `word` viennent de la boîte, jamais affichés."""
    base = {"$select": SELECT, "$top": "50"}
    return [
        ("01 date + tri", {**base, "$filter": f"receivedDateTime ge {since}",
                           "$orderby": "receivedDateTime desc"}),
        ("02 non lus seuls (sans tri)", {**base, "$filter": "isRead eq false"}),
        ("03 non lus + date + tri (date d'abord)", {**base,
            "$filter": f"receivedDateTime ge {since} and isRead eq false",
            "$orderby": "receivedDateTime desc"}),
        ("04 non lus + date + tri (non lus d'abord)", {**base,
            "$filter": f"isRead eq false and receivedDateTime ge {since}",
            "$orderby": "receivedDateTime desc"}),
        ("05 expéditeur : égalité exacte d'adresse", {**base,
            "$filter": f"from/emailAddress/address eq 'noreply@{domain}'"}),
        ("06 expéditeur : contains(adresse)", {**base,
            "$filter": f"contains(from/emailAddress/address, '{domain}')"}),
        ("07 expéditeur : startswith(nom)", {**base,
            "$filter": f"startswith(from/emailAddress/name, '{domain[:3]}')"}),
        ("08 objet : contains(subject)", {**base, "$filter": f"contains(subject, '{word}')"}),
        ("09 $search from:", {**base, "$search": f'"from:{domain}"'}),
        ("10 $search subject:", {**base, "$search": f'"subject:{word}"'}),
        ("11 $search mot libre", {**base, "$search": f'"{word}"'}),
        ("12 $search + $filter date", {**base, "$search": f'"from:{domain}"',
                                        "$filter": f"receivedDateTime ge {since}"}),
        ("13 $search + $orderby", {**base, "$search": f'"from:{domain}"',
                                   "$orderby": "receivedDateTime desc"}),
        ("14 $search KQL avec date", {**base,
            "$search": f'"from:{domain} AND received>={since[:10]}"'}),
        ("15 $search KQL isread:false", {**base, "$search": f'"from:{domain} AND isread:false"'}),
        ("16 $count avec filtre date", {**base, "$filter": f"receivedDateTime ge {since}",
                                        "$count": "true"}),
        # Toute la MailQuery dans un seul $filter, avec tri : si ça passe, pas besoin de $search.
        ("17 date+non lus+contains(adr)+tri", {**base,
            "$filter": f"receivedDateTime ge {since} and isRead eq false and "
                       f"contains(from/emailAddress/address, '{domain}')",
            "$orderby": "receivedDateTime desc"}),
        ("18 date+contains(adr)+contains(objet)+tri", {**base,
            "$filter": f"receivedDateTime ge {since} and "
                       f"contains(from/emailAddress/address, '{domain}') and "
                       f"contains(subject, '{word}')",
            "$orderby": "receivedDateTime desc"}),
        ("19 contains(nom) (1er mot du nom)", {**base,
            "$filter": f"contains(from/emailAddress/name, '{name}')"}),
        ("20 contains(nom) OU contains(adr)", {**base,
            "$filter": f"(contains(from/emailAddress/name, '{name}') or "
                       f"contains(from/emailAddress/address, '{name}'))"}),
        ("21 contains(adr) en MAJUSCULES (casse ?)", {**base,
            "$filter": f"contains(from/emailAddress/address, '{domain.upper()}')"}),
        ("22 contains(objet) en MAJUSCULES (casse ?)", {**base,
            "$filter": f"contains(subject, '{word.upper()}')"}),
    ]  # fmt: skip


def sample_values(token: str) -> tuple[str, str, str]:
    """Un domaine d'expéditeur et un mot d'objet présents dans la boîte (non affichés)."""
    status, data = get(token, {"$select": SELECT, "$top": "50"})
    messages = data.get("value", []) if status == 200 else []
    if not messages:
        sys.exit(f"Boîte vide ou illisible (HTTP {status}) : ajoute une dizaine de mails.")
    first = messages[0]
    sender = (first.get("from") or {}).get("emailAddress") or {}
    address = sender.get("address") or "x@x"
    names = [w for w in (sender.get("name") or "").split() if len(w) >= 3 and w.isalpha()]
    words = [w for w in (first.get("subject") or "").split() if len(w) >= 4 and w.isalpha()]
    return address.split("@")[-1], (words[0] if words else "mail"), (names[0] if names else "x")


def main() -> None:
    load_dotenv()
    client_id = os.environ.get("KAI_GRAPH_CLIENT_ID")
    if not client_id:
        sys.exit("KAI_GRAPH_CLIENT_ID manquant (.env).")
    provider = MsalTokenProvider(build_app(client_id))
    if not provider.is_logged_in():
        sys.exit("Pas connecté : lance d'abord « uv run kai-login ».")
    token = provider()

    domain, word, name = sample_values(token)
    since = (datetime.now(UTC) - timedelta(days=60)).strftime("%Y-%m-%dT%H:%M:%SZ")
    results = []
    print(f"{'Sonde':<45} {'HTTP':>4} {'nb':>4}  page suiv.  erreur Graph")
    for probe, params in probes(domain, word, name, since):
        status, data = get(token, params)
        count = len(data.get("value", [])) if status == 200 else None
        error = (data.get("error") or {}).get("code") if status != 200 else None
        has_next = "@odata.nextLink" in data
        total = data.get("@odata.count")
        print(
            f"{probe:<45} {status:>4} {count if count is not None else '—':>4}  "
            f"{'oui' if has_next else 'non':<10}  {error or ''}"
            + (f" (total annoncé : {total})" if total is not None else "")
        )
        results.append({"probe": probe, "status": status, "count": count, "error": error,
                        "next": has_next, "total": total})  # fmt: skip
    RESULTS.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nRésultats (sans contenu de mail) : {RESULTS}")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
