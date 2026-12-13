"""Tests de la source Graph, sans réseau : le transport HTTP et le jeton sont des doublures."""

import io
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest

from kai.capabilities.mail.models import MailAuthError, MailSourceError
from kai.capabilities.mail.query import MailQuery
from kai.capabilities.mail.sources import graph
from kai.capabilities.mail.sources.graph import (
    GRAPH,
    GraphMailSource,
    build_filter,
    first_page_url,
)
from kai.capabilities.mail.sources.graph_auth import MsalTokenProvider

SINCE = datetime(2026, 12, 1, 9, 30, tzinfo=UTC)
Q = MailQuery(since=SINCE)


def message(id_: str, html: str = "<p>Bonjour</p>") -> dict[str, Any]:
    return {
        "id": id_,
        "subject": f"Sujet {id_}",
        "from": {"emailAddress": {"name": "Alice", "address": "alice@exemple.com"}},
        "receivedDateTime": "2026-12-02T10:00:00Z",
        "body": {"contentType": "html", "content": html},
    }


class FakeGraph:
    """Pages programmées par URL ; enregistre chaque appel (URL, jeton)."""

    def __init__(self, pages: dict[str, dict[str, Any]]) -> None:
        self.pages = pages
        self.calls: list[tuple[str, str]] = []

    def __call__(self, url: str, token: str) -> dict[str, Any]:
        self.calls.append((url, token))
        return self.pages[url]


def source(fake: FakeGraph, **kwargs: Any) -> GraphMailSource:
    return GraphMailSource(lambda: "jeton-test", fetch=fake, **kwargs)


def test_first_page_filters_inbox_since_date_in_utc() -> None:
    paris = timezone(timedelta(hours=1))
    url = first_page_url(MailQuery(since=SINCE.astimezone(paris)))
    query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    assert url.startswith(f"{GRAPH}/me/mailFolders/inbox/messages?")
    assert query["$filter"] == ["receivedDateTime ge 2026-12-01T09:30:00Z"]
    assert query["$orderby"] == ["receivedDateTime desc"]


def test_messages_go_through_the_same_preparation_as_fixtures() -> None:
    first = first_page_url(Q)
    fake = FakeGraph({first: {"value": [message("m1", "<style>x</style><p>Réunion à 10h</p>")]}})
    [mail] = source(fake).find(Q)
    assert mail.id == "m1"
    assert mail.sender == "Alice <alice@exemple.com>"
    assert mail.body == "Réunion à 10h"
    assert fake.calls == [(first, "jeton-test")]


def test_follows_pages() -> None:
    first = first_page_url(Q)
    second = f"{GRAPH}/me/mailFolders/inbox/messages?$skip=50"
    fake = FakeGraph(
        {
            first: {"value": [message("m1")], "@odata.nextLink": second},
            second: {"value": [message("m2")]},
        }
    )
    assert [m.id for m in source(fake).find(Q)] == ["m1", "m2"]


def test_token_is_never_sent_outside_graph() -> None:
    first = first_page_url(Q)
    fake = FakeGraph(
        {first: {"value": [message("m1")], "@odata.nextLink": "https://attaquant.example/vol"}}
    )
    with pytest.raises(MailSourceError):
        source(fake).find(Q)
    assert all(url.startswith(GRAPH + "/") for url, _ in fake.calls)


def test_stops_paginating_at_the_safety_limit() -> None:
    first = first_page_url(Q)
    second = f"{GRAPH}/page2"
    fake = FakeGraph(
        {
            first: {"value": [message("m1"), message("m2")], "@odata.nextLink": second},
            second: {"value": [message("m3")]},
        }
    )
    assert [m.id for m in source(fake, max_fetch=2).find(Q)] == ["m1", "m2"]
    assert len(fake.calls) == 1


def test_unexpected_message_format_fails_loudly() -> None:
    first = first_page_url(Q)
    fake = FakeGraph({first: {"value": [{"id": "m1"}]}})
    with pytest.raises(MailSourceError):
        source(fake).find(Q)


def test_auth_error_from_token_provider_propagates() -> None:
    def expired() -> str:
        raise MailAuthError("expiré")

    with pytest.raises(MailAuthError):
        GraphMailSource(expired, fetch=FakeGraph({})).find(Q)


# --- Transport HTTP --------------------------------------------------------------------
def http_error(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(GRAPH, code, "erreur", {}, io.BytesIO(b""))  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        # MailAuthError hérite de MailSourceError : pytest.raises accepterait une sous-classe,
        # donc on vérifie aussi le type exact plus bas.
        (http_error(401), MailAuthError),
        (http_error(503), MailSourceError),
        (urllib.error.URLError("hors ligne"), MailSourceError),
        (TimeoutError(), MailSourceError),
    ],
)
def test_http_errors_become_mail_errors(
    monkeypatch: pytest.MonkeyPatch, error: Exception, expected: type[Exception]
) -> None:
    def fail(*args: Any, **kwargs: Any) -> Any:
        raise error

    monkeypatch.setattr(urllib.request, "urlopen", fail)
    with pytest.raises(expected) as caught:
        graph.http_get_json(f"{GRAPH}/me", "jeton")
    assert type(caught.value) is expected


# --- Jeton silencieux --------------------------------------------------------------------
class FakeMsalApp:
    def __init__(self, accounts: list[dict[str, str]], result: dict[str, str] | None) -> None:
        self.accounts = accounts
        self.result = result

    def get_accounts(self) -> list[dict[str, str]]:
        return self.accounts

    def acquire_token_silent(self, scopes: list[str], account: Any) -> dict[str, str] | None:
        assert scopes == ["Mail.Read", "Calendars.Read"]  # lecture seule (ADR 0023)
        return self.result


def test_no_account_means_login_required() -> None:
    provider = MsalTokenProvider(FakeMsalApp([], None))
    assert not provider.is_logged_in()
    with pytest.raises(MailAuthError):
        provider()


def test_expired_token_means_login_required() -> None:
    with pytest.raises(MailAuthError):
        MsalTokenProvider(FakeMsalApp([{"username": "test"}], {"error": "invalid_grant"}))()


def test_silent_token_is_returned() -> None:
    app = FakeMsalApp([{"username": "test"}], {"access_token": "abc"})
    assert MsalTokenProvider(app)() == "abc"


# --- Traduction de la requête typée en $filter (ADR 0012, spike graph_search) --------------
def test_graph_filters_only_dates_and_read_state() -> None:
    query = MailQuery.model_validate(
        {
            "since": "2026-10-01T00:00:00+02:00",
            "until": "2026-12-01T00:00:00+01:00",
            "from": "SNCF",
            "subject": "billet",
            "unread": True,
            "limit": 20,
        }
    )
    assert build_filter(query) == (
        "receivedDateTime ge 2026-09-30T22:00:00Z and receivedDateTime lt 2026-11-30T23:00:00Z"
        " and isRead eq false"
    )
    params = urllib.parse.parse_qs(urllib.parse.urlparse(first_page_url(query)).query)
    assert params["$orderby"] == ["receivedDateTime desc"]


def test_sorted_property_is_always_in_the_filter() -> None:
    # Graph exige la propriété triée dans le filtre : même sans date demandée.
    assert build_filter(MailQuery(subject="x")).startswith("receivedDateTime ge 1900-01-01")


def test_llm_text_never_reaches_graph() -> None:
    """Aucune valeur écrite par le LLM n'entre dans l'URL Graph : pas d'injection OData."""
    hostile = "l'agence') or (true"
    url = first_page_url(MailQuery.model_validate({"from": hostile, "text": hostile}))
    assert "agence" not in urllib.parse.unquote(url)


def test_text_is_matched_by_our_code_without_accents_and_in_the_body() -> None:
    """Bug constaté à l'usage : « noel » ne trouvait pas « Noël » chez Graph."""
    query = MailQuery(text="noel", since=SINCE)
    first = first_page_url(query)
    noel = {**message("m1"), "subject": "Envie d'un Noël au soleil ?"}
    body = message("m2", "<p>Joyeux NOËL à toute l'équipe</p>")
    other = message("m3", "<p>Réunion</p>")
    fake = FakeGraph({first: {"value": [noel, body, other]}})
    assert [m.id for m in source(fake).find(query)] == ["m1", "m2"]


def test_safety_limit_counts_scanned_mails_not_matches() -> None:
    query = MailQuery(text="introuvable", since=SINCE)
    first = first_page_url(query)
    fake = FakeGraph(
        {first: {"value": [message("m1"), message("m2")], "@odata.nextLink": f"{GRAPH}/p2"}}
    )
    assert source(fake, max_fetch=2).find(query) == []
    assert len(fake.calls) == 1


def test_limit_stops_reading_pages() -> None:
    query = MailQuery(since=SINCE, limit=2)
    first = first_page_url(query)
    fake = FakeGraph(
        {first: {"value": [message("m1"), message("m2")], "@odata.nextLink": f"{GRAPH}/p2"}}
    )
    assert [m.id for m in source(fake).find(query)] == ["m1", "m2"]
    assert len(fake.calls) == 1


def test_read_state_comes_from_graph() -> None:
    first = first_page_url(Q)
    fake = FakeGraph({first: {"value": [{**message("m1"), "isRead": False}]}})
    [mail] = source(fake).find(Q)
    assert mail.is_read is False


# --- Fil et contacts (ADR 0020, 0021) : lecture seule, Mail.Read suffit -----------------
class AnyUrlGraph:
    """Renvoie la même réponse quelle que soit l'URL ; garde les URL appelées."""

    def __init__(self, data: dict[str, Any]) -> None:
        self.data = data
        self.urls: list[str] = []

    def __call__(self, url: str, token: str) -> dict[str, Any]:
        self.urls.append(url)
        return self.data


def test_thread_filters_on_the_conversation_and_escapes_quotes() -> None:
    fake = AnyUrlGraph({"value": [message("a"), message("b")]})
    source = GraphMailSource(lambda: "jeton", fetch=fake)
    mail = source._to_email({**message("a"), "conversationId": "conv'1"})
    assert [m.id for m in source.thread(mail)] == ["a", "b"]
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(fake.urls[0]).query)
    assert query["$filter"] == ["conversationId eq 'conv''1'"]
    assert fake.urls[0].startswith(GRAPH + "/me/messages?")


def test_thread_without_conversation_is_the_mail_alone() -> None:
    fake = AnyUrlGraph({"value": []})
    source = GraphMailSource(lambda: "jeton", fetch=fake)
    mail = source._to_email(message("a"))
    assert source.thread(mail) == [mail] and fake.urls == []


def test_sent_contacts_come_from_sent_items() -> None:
    sent = {
        "toRecipients": [
            {"emailAddress": {"name": "Paul Martin", "address": "paul@exemple.com"}},
            {"emailAddress": {"address": "lea@exemple.com"}},
        ],
        "sentDateTime": "2026-12-05T08:00:00Z",
    }
    fake = AnyUrlGraph({"value": [sent]})
    contacts = GraphMailSource(lambda: "jeton", fetch=fake).sent_contacts()
    assert [(c.name, c.address) for c in contacts] == [
        ("Paul Martin", "paul@exemple.com"),
        ("lea@exemple.com", "lea@exemple.com"),
    ]
    assert "/me/mailFolders/sentitems/messages?" in fake.urls[0]
