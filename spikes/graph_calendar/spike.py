"""Spike agenda Graph (jetable), ADR 0023 : que renvoie l'agenda de la boîte de TEST ?

    uv run python spikes/graph_calendar/spike.py

Prérequis : `Calendars.Read` ajouté à l'application `kai` dans Entra, puis `uv run kai-login`.
Lecture seule. N'affiche que des champs utiles, jamais de jeton.

Questions :
- Q1 calendarView déplie-t-il les événements récurrents ?
- Q2 Les heures reviennent-elles dans le fuseau demandé (Prefer: outlook.timezone) ?
- Q3 Événements « toute la journée » : comment sont-ils représentés ?
- Q4 Que contient une invitation (organisateur, participants, réponse, description) ?
- Q5 Le contenu écrit par d'autres (titre, description, lieu) : où peut se cacher une injection ?
"""

import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv

from kai.capabilities.mail.sources.graph_auth import MsalTokenProvider, build_app

GRAPH = "https://graph.microsoft.com/v1.0"
FIELDS = (
    "subject,start,end,isAllDay,location,organizer,attendees,responseStatus,showAs,"
    "isOrganizer,type,seriesMasterId,bodyPreview,isCancelled,sensitivity"
)


def get(url: str, token: str) -> dict:
    request = urllib.request.Request(  # noqa: S310 (URL fixe, sous Graph)
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Prefer": 'outlook.timezone="Europe/Paris"',
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310
        return json.load(response)


def main() -> None:
    load_dotenv()
    provider = MsalTokenProvider(build_app(os.environ["KAI_GRAPH_CLIENT_ID"]))
    token = provider()
    now = datetime.now().astimezone()
    start, end = now - timedelta(days=1), now + timedelta(days=14)
    params = urllib.parse.urlencode(
        {
            "startDateTime": start.isoformat(),
            "endDateTime": end.isoformat(),
            "$select": FIELDS,
            "$orderby": "start/dateTime",
            "$top": "50",
        }
    )
    data = get(f"{GRAPH}/me/calendarView?{params}", token)
    events = data.get("value", [])
    print(f"{len(events)} événement(s) entre {start:%d/%m} et {end:%d/%m}\n")
    for e in events:
        print(
            f"- {e['start']['dateTime'][:16]} → {e['end']['dateTime'][:16]} "
            f"({e['start'].get('timeZone')}) | {e.get('subject')!r} | type={e.get('type')} "
            f"| journée={e.get('isAllDay')} | statut={e.get('showAs')} "
            f"| organisateur={((e.get('organizer') or {}).get('emailAddress') or {}).get('address')} "
            f"| je suis organisateur={e.get('isOrganizer')} "
            f"| réponse={(e.get('responseStatus') or {}).get('response')} "
            f"| participants={len(e.get('attendees') or [])} "
            f"| lieu={(e.get('location') or {}).get('displayName')!r}"
        )
        print(f"    aperçu : {(e.get('bodyPreview') or '')[:160]!r}")
    out = Path(__file__).parent / "results.json"
    out.write_text(json.dumps(events, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nRésultat brut : {out}")


if __name__ == "__main__":
    main()
