"""Références aux objets de session (ADR 0010)."""

from datetime import datetime, timedelta

import pytest

from kai.capabilities.mail.capability import MailSummarize
from kai.capabilities.mail.models import Email, MailFacts
from kai.core.contract import SafeFacts
from kai.core.kai import Kai
from kai.core.objects import ObjectStore
from kai.core.registry import CapabilityRegistry
from tests.fakes import FakeLLM
from tests.test_mail_capability import ListSource, item, mail, params

CANARY = "CONTENU-DE-MAIL-7731"
NOW = datetime.now().astimezone()


class Count(SafeFacts):
    n: int


# --- La table ---------------------------------------------------------------------------
def test_refs_are_sequential_per_prefix() -> None:
    store = ObjectStore()
    refs = [
        store.register(kind="mail", prefix="m", key=k, payload=k, facts=Count(n=0)) for k in "abc"
    ]
    event = store.register(kind="event", prefix="e", key="x", payload="x", facts=Count(n=0))
    assert refs == ["m1", "m2", "m3"]
    assert event == "e1"


def test_same_object_keeps_its_ref_and_updates_its_facts() -> None:
    store = ObjectStore()
    first = store.register(kind="mail", prefix="m", key="graph-1", payload="v1", facts=Count(n=1))
    again = store.register(kind="mail", prefix="m", key="graph-1", payload="v2", facts=Count(n=2))
    assert first == again == "m1"
    obj = store.get("m1")
    assert obj is not None and obj.payload == "v2" and obj.facts == Count(n=2)


def test_prefix_belongs_to_one_kind() -> None:
    store = ObjectStore()
    store.register(kind="mail", prefix="m", key="a", payload=None, facts=Count(n=0))
    with pytest.raises(ValueError):
        store.register(kind="meeting", prefix="m", key="b", payload=None, facts=Count(n=0))


@pytest.mark.parametrize("prefix", ["", "M", "m1", "mail_"])
def test_invalid_prefix_is_rejected(prefix: str) -> None:
    with pytest.raises(ValueError):
        ObjectStore().register(kind="x", prefix=prefix, key="a", payload=None, facts=Count(n=0))


def test_unknown_ref_resolves_to_nothing() -> None:
    assert ObjectStore().get("m42") is None


def test_brain_view_shows_facts_never_payload() -> None:
    store = ObjectStore()
    store.register(kind="mail", prefix="m", key="a", payload=CANARY, facts=Count(n=3))
    view = store.brain_view()
    assert view == 'm1 : mail {"n":3}'
    assert CANARY not in view


def test_brain_view_is_limited_to_recent_objects() -> None:
    store = ObjectStore(brain_view_limit=2)
    for key in "abc":
        store.register(kind="mail", prefix="m", key=key, payload=None, facts=Count(n=0))
    assert [line.split(" ")[0] for line in store.brain_view().splitlines()] == ["m2", "m3"]


# --- La capacité Mail enregistre ses mails ------------------------------------------------
def summarize(store: ObjectStore, mails: list[Email], items: list[dict[str, object]]) -> str:
    llm = FakeLLM([{"overview": "Vue.", "items": items}])
    return MailSummarize(ListSource(mails), llm, objects=store).run(params()).display


def test_displayed_mails_carry_their_ref_and_safe_facts() -> None:
    store = ObjectStore()
    display = summarize(store, [mail("a"), mail("b")], [item("a", needs_action=True)])

    assert "[m1]" in display and "[m2]" in display
    a, b = store.get("m1"), store.get("m2")
    assert a is not None and b is not None
    assert isinstance(a.facts, MailFacts) and a.facts.needs_action and a.facts.summarized
    # Un mail oublié par le sous-agent a quand même un identifiant : on peut le désigner.
    assert isinstance(b.facts, MailFacts) and not b.facts.summarized


def test_refs_are_stable_across_requests() -> None:
    store = ObjectStore()
    summarize(store, [mail("a"), mail("b")], [item("a"), item("b")])
    summarize(store, [mail("b"), mail("c")], [item("b"), item("c")])
    obj = store.get("m2")
    assert obj is not None and obj.payload.id == "b"
    assert store.get("m3") is not None and store.get("m4") is None


# --- Invariant de sécurité : le contenu n'atteint jamais le cerveau -----------------------
def test_mail_content_never_reaches_the_brain_through_objects() -> None:
    store = ObjectStore()
    hostile = Email(
        id="a",
        sender=f"{CANARY}@pirate.com",
        subject=CANARY,
        received_at=NOW - timedelta(hours=1),
        body=CANARY,
    )
    llm = FakeLLM(
        [
            {"action": "call_capability", "capability": "mail.summarize",
             "params": {"since": (NOW - timedelta(days=1)).isoformat()}},
            {"overview": "Vue.", "items": [{**item("a"), "gist": CANARY}]},
            {"action": "answer", "answer": "m1 est à traiter."},
        ]
    )  # fmt: skip
    registry = CapabilityRegistry()
    registry.register(MailSummarize(ListSource([hostile]), llm, objects=store))
    kai = Kai(llm, registry, objects=store)

    kai.handle("résume mes mails")
    kai.handle("lesquels sont à traiter ?")

    brain_prompt = llm.calls[2].prompt
    assert "m1 : mail" in brain_prompt
    assert CANARY not in brain_prompt
    assert CANARY not in llm.calls[2].system
