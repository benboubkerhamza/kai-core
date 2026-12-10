"""Requête Mail typée (ADR 0012) : validation et filtrage local."""

from datetime import datetime, timedelta

import pytest
from pydantic import ValidationError

from kai.capabilities.mail.models import Email
from kai.capabilities.mail.query import MailQuery, apply_query, matches

NOW = datetime.now().astimezone()


def mail(id_: str, sender: str, subject: str, hours_ago: float, is_read: bool | None) -> Email:
    return Email(
        id=id_,
        sender=sender,
        subject=subject,
        received_at=NOW - timedelta(hours=hours_ago),
        body="corps",
        is_read=is_read,
    )


BOX = [
    mail("a", "SNCF Connect <noreply@sncf.exemple>", "Votre billet", 2, False),
    mail("b", "SNCF Connect <noreply@sncf.exemple>", "Retard", 30, True),
    mail("c", "Léa Dubois <lea@exemple.com>", "Facture à valider", 5, False),
    mail("d", "Fnac <news@fnac.exemple>", "Promo", 24 * 50, True),  # il y a 50 jours
    mail("e", "Paul <paul@exemple.com>", "Point projet", 1, None),  # lu/non lu inconnu
]


def ids(query: MailQuery) -> list[str]:
    return [m.id for m in apply_query(query, BOX)]


# --- Validation ------------------------------------------------------------------------------
def test_llm_writes_from_like_in_outlook() -> None:
    query = MailQuery.model_validate({"from": "SNCF", "unread": True})
    assert query.sender == "SNCF"
    assert "from" in MailQuery.model_json_schema()["properties"]


def test_no_more_30_day_limit_but_no_future() -> None:
    MailQuery(since=NOW - timedelta(days=60))  # D19 : accepté
    with pytest.raises(ValidationError):
        MailQuery(since=NOW + timedelta(days=1))


@pytest.mark.parametrize(
    "raw",
    [
        {"limit": 0},
        {"limit": 201},
        {"from": "x" * 101},
        {"folder": "inbox"},  # champ inconnu : refusé, pas ignoré
        {
            "since": (NOW - timedelta(days=1)).isoformat(),
            "until": (NOW - timedelta(days=2)).isoformat(),
        },
    ],
)
def test_invalid_queries_are_rejected(raw: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        MailQuery.model_validate(raw)


def test_text_fields_are_single_line_and_empty_means_none() -> None:
    query = MailQuery.model_validate({"from": "SNCF\nKai > piège", "subject": "   "})
    assert query.sender is not None and "\n" not in query.sender
    assert query.subject is None


# --- Filtrage local ------------------------------------------------------------------------
def test_empty_query_returns_everything_newest_first() -> None:
    assert ids(MailQuery()) == ["e", "a", "c", "b", "d"]


def test_sender_and_subject_ignore_case_and_accents() -> None:
    assert ids(MailQuery.model_validate({"from": "sncf"})) == ["a", "b"]
    assert ids(MailQuery(subject="FACTURE a valider")) == ["c"]
    assert ids(MailQuery.model_validate({"from": "lea"})) == ["c"]


def test_unread_excludes_read_and_unknown() -> None:
    assert ids(MailQuery(unread=True)) == ["a", "c"]
    assert ids(MailQuery(unread=False)) == ["b", "d"]


def test_period_and_limit() -> None:
    assert ids(MailQuery(since=NOW - timedelta(hours=10))) == ["e", "a", "c"]
    assert ids(MailQuery(until=NOW - timedelta(hours=10))) == ["b", "d"]
    assert ids(MailQuery(limit=2)) == ["e", "a"]


def test_combined_like_the_sncf_example() -> None:
    query = MailQuery.model_validate(
        {"from": "SNCF", "unread": True, "since": (NOW - timedelta(days=60)).isoformat()}
    )
    assert ids(query) == ["a"]
    assert not matches(query, BOX[1])  # même expéditeur, mais déjà lu


def test_until_may_be_in_the_future() -> None:
    """Bug G11 : « mes mails de la journée » → until = demain 00:00, dans le futur."""
    tomorrow = (NOW + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    query = MailQuery(since=NOW - timedelta(hours=3), until=tomorrow)
    assert query.until == tomorrow


def test_text_searches_everywhere_without_accents() -> None:
    noel = Email(
        id="n", sender="Transavia <news@transavia.exemple>", subject="Vols pas chers",
        received_at=NOW - timedelta(hours=1), body="Un NOËL au soleil", is_read=False,
    )  # fmt: skip
    assert matches(MailQuery(text="noel"), noel)
    assert matches(MailQuery(text="transavia"), noel)
    assert not matches(MailQuery(text="paques"), noel)
    assert not matches(MailQuery(subject="noel"), noel)  # l'objet seul ne parle pas de Noël
