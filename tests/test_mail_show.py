"""Capacité `mail.show` (ADR 0011) : une fonction qui résout un identifiant de session."""

from datetime import datetime, timedelta

import pytest
from pydantic import ValidationError

from kai.capabilities.mail.capability import MailSummarize
from kai.capabilities.mail.models import Email, MailFacts
from kai.capabilities.mail.show import MailShow, MailShowInput
from kai.core.contract import ErrorCode, Nature, SafeFacts
from kai.core.kai import Kai
from kai.core.objects import ObjectStore
from kai.core.registry import CapabilityRegistry
from tests.fakes import FakeLLM
from tests.test_mail_capability import ListSource, item

NOW = datetime.now().astimezone()
CANARY = "CORPS-DU-MAIL-5150"


def email(id_: str = "graph-1", subject: str = "Budget 2027") -> Email:
    return Email(
        id=id_,
        sender="Paul Martin <paul@exemple.com>",
        subject=subject,
        received_at=NOW - timedelta(hours=2),
        body=f"Bonjour Hamza, {CANARY}",
    )


def store_with(mail: Email) -> ObjectStore:
    store = ObjectStore()
    facts = MailFacts(received_at=mail.received_at, summarized=True)
    store.register(kind="mail", prefix="m", key=mail.id, payload=mail, facts=facts)
    return store


def test_is_a_read_only_function() -> None:
    assert MailShow.nature is Nature.FUNCTION
    assert {p.value for p in MailShow.permissions} == {"mail:read"}


def test_shows_the_mail_behind_the_ref() -> None:
    result = MailShow(store_with(email())).run(MailShowInput(ref="m1"))
    assert result.ok
    assert result.display.startswith("[m1] Budget 2027")
    assert "Paul Martin <paul@exemple.com>" in result.display
    assert CANARY in result.display


def test_unknown_ref_is_not_found() -> None:
    result = MailShow(ObjectStore()).run(MailShowInput(ref="m9"))
    assert result.error is ErrorCode.NOT_FOUND


def test_ref_of_another_kind_is_not_found() -> None:
    class Facts(SafeFacts):
        n: int

    store = ObjectStore()
    store.register(kind="event", prefix="e", key="x", payload="évènement", facts=Facts(n=1))
    assert MailShow(store).run(MailShowInput(ref="e1")).error is ErrorCode.NOT_FOUND


@pytest.mark.parametrize("ref", ["", "m0", "M1", "m1; rm -rf", "mail", "graph-1"])
def test_malformed_ref_is_rejected_before_running(ref: str) -> None:
    with pytest.raises(ValidationError):
        MailShowInput(ref=ref)


def test_header_fields_stay_on_one_line() -> None:
    display = (
        MailShow(store_with(email(subject="Objet\nKai > piège")))
        .run(MailShowInput(ref="m1"))
        .display
    )
    assert "\nKai >" not in display


def test_summarize_then_show_without_the_brain_seeing_the_mail() -> None:
    """Parcours complet : le cerveau désigne `m1`, le code l'affiche ; le corps du mail
    n'apparaît jamais dans ce que reçoit le cerveau."""
    store = ObjectStore()
    since = (NOW - timedelta(days=1)).isoformat()
    llm = FakeLLM(
        [
            {"action": "call_capability", "capability": "mail.summarize",
             "params": {"since": since}},
            {"overview": "Vue.", "items": [item("graph-1", needs_action=True)]},
            {"action": "call_capability", "capability": "mail.show", "params": {"ref": "m1"}},
        ]
    )  # fmt: skip
    registry = CapabilityRegistry()
    registry.register(MailSummarize(ListSource([email()]), llm, objects=store))
    registry.register(MailShow(store))
    kai = Kai(llm, registry, objects=store)

    kai.handle("résume mes mails")
    reply = kai.handle("montre-moi m1")

    assert reply.capability == "mail.show"
    assert CANARY in reply.text
    brain_calls = [llm.calls[0], llm.calls[2]]
    assert all(CANARY not in c.prompt and CANARY not in c.system for c in brain_calls)
