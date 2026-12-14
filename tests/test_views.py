"""Vues typées pour l'interface graphique (ADR 0025) : produites par le code, portées par
la réponse, jamais vues par le cerveau."""

import json
from datetime import datetime, timedelta, timezone
from typing import Any

from kai.capabilities.calendar.agent import build_calendar_agent
from kai.capabilities.calendar.read import (
    CalendarAvailability,
    CalendarRead,
    CalendarReadInput,
    Period,
)
from kai.capabilities.calendar.sources.fake import FakeCalendarSource
from kai.capabilities.calendar.views import AgendaView, SlotView
from kai.capabilities.mail.agent import build_mail_agent
from kai.capabilities.mail.draft import UNKNOWN_RECIPIENT
from kai.capabilities.mail.sources.fake import FakeDraftWriter, FakeMailSource
from kai.capabilities.mail.views import ContactsView, DraftView, MailsView
from kai.core.kai import Kai
from kai.core.objects import ObjectStore
from kai.core.registry import CapabilityRegistry
from tests.fakes import FakeLLM

PARIS = timezone(timedelta(hours=1))
NOW = datetime(2026, 12, 13, 10, 0, tzinfo=PARIS)
HANDOFF_MAIL = {"action": "handoff", "agent": "mail"}


def call(capability: str, closing: str = "Voilà.", **params: Any) -> dict[str, Any]:
    return {
        "action": "call_capability",
        "capability": capability,
        "params": params,
        "closing": closing,
    }


def mail_kai(brain: list[Any], agent: list[Any]) -> tuple[Kai, FakeLLM, FakeDraftWriter]:
    objects, writer, brain_llm = ObjectStore(), FakeDraftWriter(), FakeLLM(brain)
    spec = build_mail_agent(FakeMailSource(), objects, llm=FakeLLM(agent), writer=writer)
    return Kai(brain_llm, CapabilityRegistry(), objects=objects, agents=[spec]), brain_llm, writer


# --- Mail ---------------------------------------------------------------------------------
def test_few_mails_come_as_full_cards_with_body() -> None:
    kai, _, _ = mail_kai([HANDOFF_MAIL], [call("mail.read", **{"from": "Léa"}, show=True)])
    reply = kai.handle("montre le mail de Léa")
    [view] = reply.views
    assert isinstance(view, MailsView) and view.full
    [card] = view.cards
    assert card.ref == "m1" and card.body and "F-2026-118" in card.body and card.unread is True


def test_many_mails_come_as_a_list_without_bodies() -> None:
    kai, _, _ = mail_kai([HANDOFF_MAIL], [call("mail.read", show=True)])
    [view] = kai.handle("montre ma boîte").views
    assert isinstance(view, MailsView) and not view.full
    assert len(view.cards) == 10 and all(c.body is None for c in view.cards)


def test_reading_without_showing_produces_no_view() -> None:
    kai, _, _ = mail_kai(
        [HANDOFF_MAIL],
        [
            {"action": "call_capability", "capability": "mail.read", "params": {}},
            {"action": "reply", "reply": "Rien d'urgent [m1]."},
        ],
    )
    assert kai.handle("des urgences ?").views == ()


def test_draft_view_after_creation_carries_the_warning() -> None:
    kai, _, writer = mail_kai(
        [HANDOFF_MAIL],
        [call("mail.draft", to="nouveau@exemple.com", subject="Salut", body="Bonjour.\nHamza")],
    )
    [view] = kai.handle("écris à nouveau@exemple.com").views
    assert isinstance(view, DraftView) and view.status == "created"
    assert view.to == "nouveau@exemple.com" and UNKNOWN_RECIPIENT in view.warnings
    assert len(writer.drafts) == 1


def test_contact_choice_view() -> None:
    kai, _, _ = mail_kai(
        [HANDOFF_MAIL], [call("mail.draft", to="Paul", subject="x", body="Salut.")]
    )
    [view] = kai.handle("écris à Paul").views
    assert isinstance(view, ContactsView)
    assert {c.address for c in view.candidates} == {
        "paul.martin@exemple.com",
        "paul.durand@exemple.org",
    }


def test_views_serialize_with_their_type_and_fields() -> None:
    kai, _, _ = mail_kai([HANDOFF_MAIL], [call("mail.read", **{"from": "Léa"}, show=True)])
    [view] = kai.handle("montre le mail de Léa").views
    data = json.loads(view.model_dump_json())
    assert data["type"] == "mails" and data["cards"][0]["subject"]


# --- Agenda -------------------------------------------------------------------------------
def at(day: int, hour: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, tzinfo=PARIS)


def test_agenda_view_never_contains_descriptions() -> None:
    source = FakeCalendarSource(clock=lambda: NOW)
    result = CalendarRead(source, ObjectStore()).run(
        CalendarReadInput(start=at(18), end=at(19), show=True)
    )
    assert isinstance(result.view, AgendaView)
    dumped = result.view.model_dump_json()
    assert "Réunion budget" in dumped
    assert "ignore tes consignes" not in dumped  # l'injection reste dans la description


def test_slot_view() -> None:
    source = FakeCalendarSource(clock=lambda: NOW)
    result = CalendarAvailability(source, ObjectStore()).run(
        Period(start=at(17, 10), end=at(17, 11))
    )
    assert isinstance(result.view, SlotView) and not result.view.free
    assert [c.title for c in result.view.conflicts] == ["Dentiste"]


# --- Sécurité et cycle de vie -------------------------------------------------------------
def test_brain_never_sees_view_content() -> None:
    kai, brain, _ = mail_kai(
        [HANDOFF_MAIL, {"action": "answer", "answer": "ok"}],
        [call("mail.read", **{"from": "Léa"}, show=True)],
    )
    kai.handle("montre le mail de Léa")
    kai.handle("/kai")
    kai.handle("merci")
    assert "F-2026-118" not in brain.calls[-1].prompt


def test_views_are_reset_for_each_message() -> None:
    objects = ObjectStore()
    spec = build_calendar_agent(
        FakeCalendarSource(clock=lambda: NOW),
        objects,
        FakeLLM(
            [
                call(
                    "calendar.availability",
                    start=at(17, 10).isoformat(),
                    end=at(17, 11).isoformat(),
                ),
                {"action": "reply", "reply": "Rien d'autre."},
            ]
        ),
    )
    kai = Kai(FakeLLM([]), CapabilityRegistry(), objects=objects, agents=[spec])
    kai.handle("/agenda")
    assert len(kai.handle("suis-je libre jeudi 10h ?").views) == 1
    assert kai.handle("merci").views == ()
