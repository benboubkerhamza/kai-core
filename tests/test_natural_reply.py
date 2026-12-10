"""Réponse naturelle aux questions fermées, à partir des faits seulement (ADR 0014)."""

from datetime import datetime, timedelta

from kai.capabilities.mail.models import Email
from kai.capabilities.mail.search import MailSearch
from kai.core.kai import Kai, Role
from kai.core.objects import ObjectStore
from kai.core.registry import CapabilityRegistry
from kai.llm.base import LLMError
from tests.fakes import FakeLLM
from tests.test_mail_capability import ListSource

NOW = datetime.now().astimezone()
CANARY = "CONTENU-DE-MAIL-4711"
TODAY = NOW.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()


def kai_with(llm: FakeLLM, mails: list[Email]) -> Kai:
    store = ObjectStore()
    registry = CapabilityRegistry()
    registry.register(MailSearch(ListSource(mails), store))
    return Kai(llm, registry, objects=store)


def search_today(then_answer: bool) -> dict[str, object]:
    return {
        "action": "call_capability",
        "capability": "mail.search",
        "params": {"since": TODAY},
        "then_answer": then_answer,
    }


HOSTILE = Email(
    id="x",
    sender=f"{CANARY} <p@exemple.com>",
    subject=CANARY,
    received_at=NOW - timedelta(minutes=5),
    body=CANARY,
)


def test_closed_question_gets_a_phrase_then_the_unchanged_card() -> None:
    llm = FakeLLM([search_today(True), {"answer": "Oui, un seul mail aujourd'hui."}])
    reply = kai_with(llm, [HOSTILE]).handle("est-ce que j'ai reçu des mails aujourd'hui ?")

    phrase, card = reply.text.split("\n\n", 1)
    assert phrase == "Oui, un seul mail aujourd'hui."
    assert card.startswith("Mails depuis le")  # la fiche du code, inchangée


def test_the_phrase_is_built_from_facts_never_from_the_display() -> None:
    """Invariant : le second appel voit les faits (matches, refs), jamais le contenu."""
    llm = FakeLLM([search_today(True), {"answer": "Oui."}])
    kai_with(llm, [HOSTILE]).handle("est-ce que j'ai reçu des mails aujourd'hui ?")

    phrase_call = llm.calls[1]
    assert '"matches":1' in phrase_call.prompt
    assert CANARY not in phrase_call.prompt and CANARY not in phrase_call.system


def test_no_phrase_when_not_a_closed_question() -> None:
    llm = FakeLLM([search_today(False)])
    reply = kai_with(llm, [HOSTILE]).handle("liste mes mails d'aujourd'hui")
    assert len(llm.calls) == 1
    assert reply.text.startswith("Mails depuis le")


def test_phrase_failure_falls_back_to_the_card() -> None:
    llm = FakeLLM([search_today(True), LLMError("indisponible")])
    reply = kai_with(llm, []).handle("est-ce que j'ai des mails aujourd'hui ?")
    assert reply.error is None and reply.text.startswith("Mails depuis le")


def test_phrase_is_remembered_as_kai_speaking() -> None:
    llm = FakeLLM([search_today(True), {"answer": "Non, rien aujourd'hui."}])
    kai = kai_with(llm, [])
    kai.handle("est-ce que j'ai des mails aujourd'hui ?")
    assert kai.history[-1].role is Role.KAI and kai.history[-1].text == "Non, rien aujourd'hui."
