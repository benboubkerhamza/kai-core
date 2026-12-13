"""Modèles du domaine agenda (ADR 0023).

Un événement contient du texte écrit par d'AUTRES (titre, description, lieu d'une invitation
reçue) : il est NON FIABLE, comme un mail.
"""

from datetime import datetime
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict

from kai.core.contract import SafeFacts


class Event(BaseModel):
    """Une OCCURRENCE d'événement (les récurrences sont déjà dépliées par la source)."""

    model_config = ConfigDict(frozen=True)

    id: str  # unique par occurrence
    subject: str
    start: datetime  # avec fuseau
    end: datetime
    all_day: bool = False
    location: str | None = None
    organizer: str | None = None
    attendees: tuple[str, ...] = ()
    body: str = ""
    calendar: str = "Calendrier"
    show_as: Literal["busy", "free"] = "busy"  # une journée d'anniversaire ne bloque rien


class CalendarSource(Protocol):
    """D'où viennent les événements : faux agenda, plus tard Google Agenda (D36)."""

    def events(self, start: datetime, end: datetime) -> list[Event]:
        """Les occurrences qui chevauchent [start, end[, triées par début, tous calendriers."""
        ...


class CalendarSourceError(Exception):
    """L'agenda est indisponible."""


class EventFacts(SafeFacts):
    """Ce que le cerveau sait d'un événement (`e2`) : aucun texte."""

    start: datetime
    end: datetime
    all_day: bool
    busy: bool
    suspicious: bool | None = None
