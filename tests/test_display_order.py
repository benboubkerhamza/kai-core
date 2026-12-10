"""Bug « le deuxième » : l'ordre d'affichage et la numérotation doivent concorder.

Avant : le résumé affichait par catégorie (suspects, à traiter, pour info) dans l'ordre où le
LLM rendait ses résumés, alors que les numéros suivaient l'ordre d'arrivée des mails. « Ouvre
le deuxième » désignait alors un autre mail que la deuxième ligne affichée.
"""

import re

from kai.capabilities.mail.capability import MailSummarize
from kai.capabilities.mail.query import MailSummarizeInput
from kai.core.objects import ObjectStore
from tests.fakes import FakeLLM
from tests.test_mail_capability import ListSource, item, mail


def test_numbers_follow_the_displayed_order() -> None:
    mails = [mail("info"), mail("suspect"), mail("action")]  # ordre d'arrivée
    # Le LLM rend ses résumés dans un ordre quelconque.
    llm = FakeLLM(
        [
            {
                "overview": "Vue.",
                "items": [
                    item("action", needs_action=True),
                    item("info"),
                    item("suspect", suspicious=True),
                ],
            }
        ]
    )
    store = ObjectStore()
    result = MailSummarize(ListSource(mails), llm, objects=store).run(MailSummarizeInput())

    shown = re.findall(r"\[(m\d+)\]", result.display)
    assert shown == ["m1", "m2", "m3"]  # la 2ᵉ ligne affichée est bien m2
    ids = [store.get(ref).payload.id for ref in shown]  # type: ignore[union-attr]
    assert ids == ["suspect", "action", "info"]  # suspects, à traiter, pour info
    assert result.facts is not None
    assert result.facts.model_dump()["displayed"] == ["m1", "m2", "m3"]


def test_within_a_group_the_order_is_the_source_not_the_llm() -> None:
    mails = [mail("a"), mail("b"), mail("c")]
    llm = FakeLLM([{"overview": "Vue.", "items": [item("c"), item("a"), item("b")]}])
    store = ObjectStore()
    result = MailSummarize(ListSource(mails), llm, objects=store).run(MailSummarizeInput())
    shown = re.findall(r"\[(m\d+)\]", result.display)
    assert [store.get(r).payload.id for r in shown] == ["a", "b", "c"]  # type: ignore[union-attr]


def test_displayed_order_reaches_the_brain_when_numbers_already_exist() -> None:
    """Un mail déjà numéroté garde son numéro : l'ordre affiché passe alors par `displayed`."""
    store = ObjectStore()
    first = FakeLLM([{"overview": "Vue.", "items": [item("info")]}])
    MailSummarize(ListSource([mail("info")]), first, objects=store).run(MailSummarizeInput())
    second = FakeLLM(
        [{"overview": "Vue.", "items": [item("info"), item("urgent", needs_action=True)]}]
    )
    result = MailSummarize(ListSource([mail("info"), mail("urgent")]), second, objects=store).run(
        MailSummarizeInput()
    )
    assert re.findall(r"\[(m\d+)\]", result.display) == ["m2", "m1"]
    assert result.facts is not None and result.facts.model_dump()["displayed"] == ["m2", "m1"]
