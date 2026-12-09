"""Tests de la source Graph, sans réseau : le transport HTTP et le jeton sont des doublures."""

import io
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest

from kai.capabilities.mail.models import MailAuthError, MailSourceError
from kai.capabilities.mail.sources import graph
from kai.capabilities.mail.sources.graph import GRAPH, GraphMailSource, first_page_url
from kai.capabilities.mail.sources.graph_auth import MsalTokenProvider

SINCE = datetime(2026, 12, 1, 9, 30, tzinfo=UTC)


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
    url = first_page_url(SINCE.astimezone(paris))
    query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    assert url.startswith(f"{GRAPH}/me/mailFolders/inbox/messages?")
    assert query["$filter"] == ["receivedDateTime ge 2026-12-01T09:30:00Z"]
    assert query["$orderby"] == ["receivedDateTime desc"]


def test_messages_go_through_the_same_preparation_as_fixtures() -> None:
    first = first_page_url(SINCE)
    fake = FakeGraph({first: {"value": [message("m1", "<style>x</style><p>Réunion à 10h</p>")]}})
    [mail] = source(fake).list_since(SINCE)
    assert mail.id == "m1"
    assert mail.sender == "Alice <alice@exemple.com>"
    assert mail.body == "Réunion à 10h"
    assert fake.calls == [(first, "jeton-test")]


def test_follows_pages() -> None:
    first = first_page_url(SINCE)
    second = f"{GRAPH}/me/mailFolders/inbox/messages?$skip=50"
    fake = FakeGraph(
        {
            first: {"value": [message("m1")], "@odata.nextLink": second},
            second: {"value": [message("m2")]},
        }
    )
    assert [m.id for m in source(fake).list_since(SINCE)] == ["m1", "m2"]


def test_token_is_never_sent_outside_graph() -> None:
    first = first_page_url(SINCE)
    fake = FakeGraph(
        {first: {"value": [message("m1")], "@odata.nextLink": "https://attaquant.example/vol"}}
    )
    with pytest.raises(MailSourceError):
        source(fake).list_since(SINCE)
    assert all(url.startswith(GRAPH + "/") for url, _ in fake.calls)


def test_stops_paginating_at_the_safety_limit() -> None:
    first = first_page_url(SINCE)
    second = f"{GRAPH}/page2"
    fake = FakeGraph(
        {
            first: {"value": [message("m1"), message("m2")], "@odata.nextLink": second},
            second: {"value": [message("m3")]},
        }
    )
    assert [m.id for m in source(fake, max_fetch=2).list_since(SINCE)] == ["m1", "m2"]
    assert len(fake.calls) == 1


def test_unexpected_message_format_fails_loudly() -> None:
    first = first_page_url(SINCE)
    fake = FakeGraph({first: {"value": [{"id": "m1"}]}})
    with pytest.raises(MailSourceError):
        source(fake).list_since(SINCE)


def test_auth_error_from_token_provider_propagates() -> None:
    def expired() -> str:
        raise MailAuthError("expiré")

    with pytest.raises(MailAuthError):
        GraphMailSource(expired, fetch=FakeGraph({})).list_since(SINCE)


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
        assert scopes == ["Mail.Read"]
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
