"""Outils de l'agent agenda (ADR 0023) : lire des événements, et savoir si un créneau est libre.

Deux FONCTIONS (aucun LLM). Le calcul de disponibilité est fait par le CODE (choix d'Hamza,
D35) : chevauchements partiels, journées entières et récurrences sont de l'arithmétique,
où un LLM se trompe et le code jamais.
"""

import logging
import unicodedata
from datetime import datetime, timedelta
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from kai.capabilities.calendar.models import CalendarSource, CalendarSourceError, Event, EventFacts
from kai.capabilities.calendar.views import AgendaView, EventCard, SlotView
from kai.core.contract import (
    Capability,
    CapabilityResult,
    ErrorCode,
    Nature,
    Permission,
    Ref,
    SafeFacts,
)
from kai.core.dates import UpperBound
from kai.core.objects import ObjectStore
from kai.core.safety import describe_exception, single_line

logger = logging.getLogger(__name__)

MAX_SPAN = timedelta(days=62)
MAX_READ = 30  # événements lus par l'agent par appel
JOURS = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."]


class Period(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start: UpperBound = Field(description="Début de la période (ISO 8601).")
    end: UpperBound = Field(description="Fin de la période (ISO 8601), après le début.")

    @model_validator(mode="after")
    def _coherent(self) -> Self:
        if self.end <= self.start:
            raise ValueError("la fin doit être après le début")
        if self.end - self.start > MAX_SPAN:
            raise ValueError("période trop longue (62 jours au plus)")
        return self


class CalendarReadInput(Period):
    text: str | None = Field(
        default=None,
        max_length=100,
        description="Filtre facultatif : un mot du titre, du lieu, ou un participant (« Paul »).",
    )
    show: bool = Field(
        default=False,
        description="True si Hamza veut VOIR la liste (« montre », « qu'est-ce que j'ai… ») : "
        "le code l'affiche. False pour la lire toi-même.",
    )


class CalendarReadFacts(SafeFacts):
    count: int
    refs: list[Ref]
    shown: bool


class CalendarAvailabilityFacts(SafeFacts):
    free: bool
    conflicts: list[Ref]


def fold(text: str) -> str:
    """Minuscules, sans accents (copie locale : les domaines ne dépendent pas l'un de l'autre)."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


def _matches(event: Event, text: str | None) -> bool:
    if not text:
        return True
    haystack = fold(" ".join([event.subject, event.location or "", event.organizer or "",
                              *event.attendees]))  # fmt: skip
    return fold(text) in haystack


def register_events(objects: ObjectStore, events: list[Event]) -> dict[str, str]:
    refs: dict[str, str] = {}
    for event in events:
        known = objects.by_key("event", event.id)
        previous = known.facts if known and isinstance(known.facts, EventFacts) else None
        facts = EventFacts(
            start=event.start,
            end=event.end,
            all_day=event.all_day,
            busy=event.show_as == "busy",
            suspicious=previous.suspicious if previous else None,
        )
        refs[event.id] = objects.register(
            kind="event", prefix="e", key=event.id, payload=event, facts=facts
        )
    return refs


# --- Rendu (par le CODE) ------------------------------------------------------------------
def when(event: Event) -> str:
    day = f"{JOURS[event.start.weekday()]} {event.start:%d/%m}"
    if event.all_day:
        return f"{day}, toute la journée"
    return f"{day} {event.start:%H:%M}–{event.end:%H:%M}"


def line(ref: str, event: Event) -> str:
    where = f" — {single_line(event.location)}" if event.location else ""
    extra = f" ({single_line(event.calendar)})" if event.calendar != "Calendrier" else ""
    return f"  • [{ref}] {when(event)} — {single_line(event.subject)}{where}{extra}"


def for_agent(ref: str, event: Event, objects: ObjectStore) -> str:
    obj = objects.get(ref)
    flag = (
        " (MARQUÉ SUSPECT)"
        if obj and isinstance(obj.facts, EventFacts) and obj.facts.suspicious
        else ""
    )
    parts = [
        f"[{ref}] {when(event)}{flag} — {event.subject}",
        f"Calendrier : {event.calendar} ; statut : {_status(event)}",
    ]
    if event.location:
        parts.append(f"Lieu : {event.location}")
    if event.organizer:
        parts.append(f"Organisateur : {event.organizer}")
    if event.attendees:
        parts.append(f"Participants : {', '.join(event.attendees)}")
    if event.body:
        parts.append(f"Description :\n{event.body}")
    return "\n".join(parts)


def _status(event: Event) -> str:
    return "occupé" if event.show_as == "busy" else "libre"


def _stamp(moment: datetime) -> str:
    return f"{JOURS[moment.weekday()]} {moment:%d/%m %H:%M}"


def _period(start: datetime, end: datetime) -> str:
    return f"du {_stamp(start)} au {_stamp(end)}"


class CalendarRead(Capability[CalendarReadInput]):
    name = "calendar.read"
    description = (
        "Lire les événements d'une période (start, end), éventuellement filtrés par un mot "
        "(titre, lieu, participant) ; tous les calendriers, jours fériés compris. show=true "
        "si Hamza veut voir la liste : le code l'affiche."
    )
    nature = Nature.FUNCTION
    permissions = frozenset({Permission.CALENDAR_READ})
    input_model = CalendarReadInput

    def __init__(self, source: CalendarSource, objects: ObjectStore) -> None:
        self._source = source
        self._objects = objects

    def run(self, params: CalendarReadInput) -> CapabilityResult:
        try:
            events = [e for e in self._source.events(params.start, params.end)
                      if _matches(e, params.text)]  # fmt: skip
        except CalendarSourceError:
            return CapabilityResult(display="", error=ErrorCode.SOURCE_UNAVAILABLE)
        except Exception as exc:
            logger.error("erreur imprévue dans %s : %s", self.name, describe_exception(exc))
            return CapabilityResult(display="", error=ErrorCode.INTERNAL_ERROR)
        refs = register_events(self._objects, events)
        read = events[:MAX_READ]
        label = f"Agenda {_period(params.start, params.end)}"
        if params.text:
            label += f", « {single_line(params.text)} »"
        if params.show:
            self._objects.set_displayed([refs[e.id] for e in events])
            display = (
                "\n".join(
                    [
                        f"{label} : {len(events)} événement(s).",
                        *(line(refs[e.id], e) for e in events),
                    ]
                )
                if events
                else f"{label} : aucun événement."
            )
        else:
            display = f"(L'agent agenda a lu {len(read)} événement(s).)"
        view = "\n\n".join(for_agent(refs[e.id], e, self._objects) for e in read)
        if len(events) > len(read):
            view += f"\n\n({len(events) - len(read)} autre(s) non lu(s) : précise la période.)"
        facts = CalendarReadFacts(
            count=len(events), refs=[Ref(refs[e.id]) for e in events], shown=params.show
        )
        agenda = (
            AgendaView(
                title=label,
                events=[event_card(self._objects, refs[e.id], e) for e in events],
            )
            if params.show
            else None
        )
        return CapabilityResult(
            display=display,
            facts=facts,
            view=agenda,
            agent_view=f"{label} : {len(events)} événement(s).\n\n{view}" if events else display,
        )


class CalendarAvailability(Capability[Period]):
    name = "calendar.availability"
    description = (
        "Savoir si Hamza est libre sur un créneau (start, end) : le CODE calcule les "
        "chevauchements et liste les conflits. Pour « suis-je libre jeudi 14h ? », prends une "
        "heure si la durée n'est pas précisée."
    )
    nature = Nature.FUNCTION
    permissions = frozenset({Permission.CALENDAR_READ})
    input_model = Period

    def __init__(self, source: CalendarSource, objects: ObjectStore) -> None:
        self._source = source
        self._objects = objects

    def run(self, params: Period) -> CapabilityResult:
        try:
            events = self._source.events(params.start, params.end)
        except CalendarSourceError:
            return CapabilityResult(display="", error=ErrorCode.SOURCE_UNAVAILABLE)
        except Exception as exc:
            logger.error("erreur imprévue dans %s : %s", self.name, describe_exception(exc))
            return CapabilityResult(display="", error=ErrorCode.INTERNAL_ERROR)
        conflicts = availability_conflicts(events, params.start, params.end)
        refs = register_events(self._objects, conflicts)
        slot = _period(params.start, params.end)
        if conflicts:
            display = "\n".join(
                [f"Créneau {slot} : OCCUPÉ.", *(line(refs[e.id], e) for e in conflicts)]
            )
        else:
            display = f"Créneau {slot} : libre."
        facts = CalendarAvailabilityFacts(
            free=not conflicts, conflicts=[Ref(refs[e.id]) for e in conflicts]
        )
        view = SlotView(
            start=params.start,
            end=params.end,
            free=not conflicts,
            conflicts=[event_card(self._objects, refs[e.id], e) for e in conflicts],
        )
        return CapabilityResult(display=display, facts=facts, view=view)


def event_card(objects: ObjectStore, ref: str, event: Event) -> EventCard:
    """La carte d'un événement : jamais sa description (elle reste à l'agent)."""
    obj = objects.get(ref)
    facts = obj.facts if obj and isinstance(obj.facts, EventFacts) else None
    return EventCard(
        ref=ref,
        title=event.subject,
        start=event.start,
        end=event.end,
        all_day=event.all_day,
        location=event.location,
        calendar=event.calendar,
        busy=event.show_as == "busy",
        suspicious=facts.suspicious if facts else None,
    )


def availability_conflicts(events: list[Event], start: datetime, end: datetime) -> list[Event]:
    """Les événements « occupé » qui chevauchent [start, end[ : calcul du CODE."""
    return [e for e in events if e.show_as == "busy" and e.start < end and e.end > start]
