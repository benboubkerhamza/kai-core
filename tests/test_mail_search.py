"""`mail.search` et `mail.summarize` par requête ou par identifiants (ADR 0012)."""

from datetime import datetime, timedelta

import pytest
from pydantic import ValidationError

from kai.capabilities.mail.capability import MailSummarize
from kai.capabilities.mail.models import Email, MailAuthError, MailFacts
from kai.capabilities.mail.query import MailQuery, MailSummarizeInput
from kai.capabilities.mail.search import DEFAULT_LIMIT, MailSearch
from kai.core.contract import ErrorCode, Nature
from kai.core.kai import Kai
from kai.core.objects import ObjectStore
from kai.core.registry import CapabilityRegistry
from tests.fakes import FakeLLM
from tests.test_mail_capability import ListSource, item

NOW = datetime.now().astimezone()
CANARY = "CONTENU-NON-FIABLE-9090"


def mail(id_: str, sender: str, subject: str, hours_ago: float, is_read: bool) -> Email:
    return Email(
        id=id_,
        sender=sender,
        subject=subject,
        received_at=NOW - timedelta(hours=hours_ago),
        body=f"corps {CANARY}",
        is_read=is_read,
    )


BOX = [
    mail("g1", "SNCF Connect <noreply@sncf.exemple>", "Votre billet", 2, False),
    mail("g2", "Léa Dubois <lea@exemple.com>", "Facture", 5, True),
    mail("g3", "SNCF Connect <noreply@sncf.exemple>", "Retard", 24 * 45, True),
]


# --- mail.search ------------------------------------------------------------------------------
def test_search_is_a_function_that_lists_and_numbers() -> None:
    store = ObjectStore()
    result = MailSearch(ListSource(BOX), store).run(MailQuery.model_validate({"from": "sncf"}))

    assert MailSearch.nature is Nature.FUNCTION
    assert result.display.startswith("Mails de « sncf » : 2 mail(s).")
    assert "[m1]" in result.display and "· non lu" in result.display
    assert CANARY not in result.display  # une liste : jamais le corps
    assert result.facts is not None
    assert result.facts.model_dump() == {"matches": 2, "refs": ["m1", "m2"], "truncated": False}
    obj = store.get("m2")
    assert obj is not None and obj.payload.id == "g3"  # depuis 45 jours : plus de limite à 30


def test_search_without_limit_is_capped_and_says_so() -> None:
    many = [mail(f"x{i}", "a@b", "s", i, True) for i in range(DEFAULT_LIMIT + 5)]
    result = MailSearch(ListSource(many), ObjectStore()).run(MailQuery())
    assert result.facts is not None and result.facts.model_dump()["truncated"] is True
    assert f"Seuls les {DEFAULT_LIMIT} plus récents" in result.display


def test_search_with_no_result() -> None:
    result = MailSearch(ListSource(BOX), ObjectStore()).run(MailQuery(subject="introuvable"))
    assert result.ok and "aucun mail" in result.display


def test_search_maps_source_errors_to_codes() -> None:
    source = ListSource(error=MailAuthError("expiré"))
    assert MailSearch(source, ObjectStore()).run(MailQuery()).error is ErrorCode.AUTH_EXPIRED


def test_listing_keeps_what_a_summary_learned() -> None:
    """Lister à nouveau un mail résumé ne doit pas effacer « à traiter » / « suspect »."""
    store = ObjectStore()
    llm = FakeLLM([{"overview": "Vue.", "items": [item("g1", needs_action=True)]}])
    MailSummarize(ListSource(BOX[:1]), llm, objects=store).run(MailSummarizeInput())
    MailSearch(ListSource(BOX), store).run(MailQuery())
    facts = store.get("m1")
    assert facts is not None and isinstance(facts.facts, MailFacts)
    assert facts.facts.needs_action is True and facts.facts.summarized is True
    assert facts.facts.unread is True


# --- mail.summarize : requête OU identifiants ---------------------------------------------
def test_summarize_input_is_refs_or_query_not_both() -> None:
    MailSummarizeInput(refs=["m1", "m2"])
    MailSummarizeInput.model_validate({"from": "SNCF", "unread": True})
    with pytest.raises(ValidationError):
        MailSummarizeInput.model_validate({"refs": ["m1"], "from": "SNCF"})
    with pytest.raises(ValidationError):
        MailSummarizeInput(refs=["pas un identifiant"])


def test_summarize_with_a_query_filters_at_the_source() -> None:
    llm = FakeLLM([{"overview": "Vue.", "items": [item("g1")]}])
    query = MailSummarizeInput.model_validate({"from": "SNCF", "unread": True})
    display = MailSummarize(ListSource(BOX), llm, objects=ObjectStore()).run(query).display
    assert display.startswith("Mails de « SNCF », non lus : 1 mail(s).")
    assert 'id="g1"' in llm.calls[0].prompt and 'id="g2"' not in llm.calls[0].prompt


def test_summarize_refs_reuses_listed_mails_without_reading_the_box_again() -> None:
    """« tous les mails de la SNCF », puis « résume-les » : search, puis summarize(refs)."""
    store = ObjectStore()
    since = (NOW - timedelta(days=60)).isoformat()
    llm = FakeLLM(
        [
            {"action": "call_capability", "capability": "mail.search",
             "params": {"from": "SNCF", "since": since}},
            {"action": "call_capability", "capability": "mail.summarize",
             "params": {"refs": ["m1", "m2"]}},
            {"overview": "Vue.", "items": [item("g1"), item("g3")]},
        ]
    )  # fmt: skip
    source = ListSource(BOX)
    registry = CapabilityRegistry()
    registry.register(MailSearch(source, store))
    registry.register(MailSummarize(source, llm, objects=store))
    kai = Kai(llm, registry, objects=store)

    kai.handle("tous les mails de la SNCF depuis 2 mois")
    source.error = RuntimeError("la boîte ne doit pas être relue")
    reply = kai.handle("résume-les")

    assert reply.error is None and reply.text.startswith("Mails m1, m2 : 2 mail(s).")
    assert all(CANARY not in c.prompt for c in (llm.calls[0], llm.calls[1]))


def test_summarize_unknown_ref_is_not_found() -> None:
    capability = MailSummarize(ListSource(BOX), FakeLLM([]), objects=ObjectStore())
    assert capability.run(MailSummarizeInput(refs=["m9"])).error is ErrorCode.NOT_FOUND
