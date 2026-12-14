"""Vues du domaine agenda pour l'interface graphique (ADR 0025).

Des DONNÉES construites par le code ; la page les dessine. Titres, lieux sont NON FIABLES
(une invitation est écrite par d'autres) : la page les affiche toujours comme du texte. Les
descriptions ne sont jamais mises dans une vue (elles restent à l'agent).
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from kai.core.contract import View


class EventCard(BaseModel):
    model_config = ConfigDict(frozen=True)

    ref: str
    title: str
    start: datetime
    end: datetime
    all_day: bool
    location: str | None = None
    calendar: str
    busy: bool
    suspicious: bool | None = None


class AgendaView(View):
    type: Literal["agenda"] = "agenda"
    title: str
    events: list[EventCard]


class SlotView(View):
    """« Suis-je libre ? » : le verdict du code, et les conflits éventuels."""

    type: Literal["slot"] = "slot"
    start: datetime
    end: datetime
    free: bool
    conflicts: list[EventCard]
