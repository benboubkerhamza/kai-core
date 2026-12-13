"""Faux agenda (ADR 0023, D36) : des événements inventés, aux dates RELATIVES à aujourd'hui,
pour que l'agenda reste toujours à jour (comme `hours_ago` dans la fausse boîte mail).

Format d'une entrée : `day` = « +1 » (dans N jours), « next:thursday » (le prochain jeudi,
jamais aujourd'hui), « every:monday » (chaque lundi : récurrent) ; ou `date` = « 12-25 »
(chaque année). `time` et `minutes`, ou `all_day`. Plusieurs calendriers, comme une vraie
boîte (les jours fériés à part : premier enseignement du spike Graph).
"""

import json
from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from importlib.resources import files
from pathlib import Path
from typing import Any

from kai.capabilities.calendar.models import Event

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def _local_now() -> datetime:
    return datetime.now().astimezone()


class FakeCalendarSource:
    def __init__(
        self, fixture: Path | None = None, *, clock: Callable[[], datetime] = _local_now
    ) -> None:
        if fixture is None:
            text = files(__package__).joinpath("fake_calendar.json").read_text(encoding="utf-8")
        else:
            text = fixture.read_text(encoding="utf-8")
        self._entries: list[dict[str, Any]] = json.loads(text)
        self._clock = clock

    def events(self, start: datetime, end: datetime) -> list[Event]:
        now = self._clock()
        tz = now.tzinfo
        found: list[Event] = []
        day = start.astimezone(tz).date() - timedelta(days=1)
        last = end.astimezone(tz).date()
        while day <= last:
            for entry in self._entries:
                if _occurs(entry, day, now.date()):
                    event = _occurrence(entry, day, tz)
                    if event.start < end and event.end > start:
                        found.append(event)
            day += timedelta(days=1)
        return sorted(found, key=lambda e: (e.start, e.subject))


def _occurs(entry: dict[str, Any], day: date, today: date) -> bool:
    if "date" in entry:
        month, dom = (int(x) for x in entry["date"].split("-"))
        return (day.month, day.day) == (month, dom)
    spec: str = entry["day"]
    if spec.startswith("+"):
        return day == today + timedelta(days=int(spec[1:]))
    kind, weekday = spec.split(":")
    if day.weekday() != WEEKDAYS.index(weekday):
        return False
    if kind == "every":
        return True
    # « next » : la prochaine occurrence, strictement après aujourd'hui.
    return today < day <= today + timedelta(days=7)


def _occurrence(entry: dict[str, Any], day: date, tz: Any) -> Event:
    if entry.get("all_day"):
        start = datetime.combine(day, time(0, 0), tz)
        end = start + timedelta(days=1)
    else:
        hour, minute = (int(x) for x in entry["time"].split(":"))
        start = datetime.combine(day, time(hour, minute), tz)
        end = start + timedelta(minutes=int(entry["minutes"]))
    return Event(
        id=f"{entry['id']}@{day.isoformat()}",
        subject=entry["subject"],
        start=start,
        end=end,
        all_day=bool(entry.get("all_day")),
        location=entry.get("location"),
        organizer=entry.get("organizer"),
        attendees=tuple(entry.get("attendees", [])),
        body=entry.get("body", ""),
        calendar=entry.get("calendar", "Calendrier"),
        show_as=entry.get("show_as", "busy"),
    )
