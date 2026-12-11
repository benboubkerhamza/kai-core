"""Écrivain Graph (ADR 0019, 0020) : sans réseau, le transport est une doublure."""

from typing import Any

import pytest

from kai.capabilities.mail.models import DraftContent, MailSourceError
from kai.capabilities.mail.sources import graph_auth
from kai.capabilities.mail.sources.graph import GRAPH
from kai.capabilities.mail.sources.graph_write import GraphDraftWriter, http_json


class FakeGraph:
    def __init__(self, responses: list[dict[str, Any]]) -> None:
        self.responses = list(responses)
        self.calls: list[tuple[str, str, dict[str, Any] | None]] = []

    def __call__(
        self, method: str, url: str, token: str, body: dict[str, Any] | None
    ) -> dict[str, Any]:
        assert token == "jeton-ecriture"  # noqa: S105 (doublure de test)
        self.calls.append((method, url, body))
        return self.responses.pop(0)


def content(reply_to: str | None = None) -> DraftContent:
    return DraftContent(
        to_name="Paul Martin",
        to_address="paul.martin@exemple.com",
        subject="RE: Point projet jeudi ?",
        body="Salut Paul,\n\nJeudi 14h c'est parfait.\n\nHamza",
        reply_to_id=reply_to,
    )


def writer(fake: FakeGraph) -> GraphDraftWriter:
    return GraphDraftWriter(lambda: "jeton-ecriture", request=fake)


def to(address: str) -> dict[str, Any]:
    return {"emailAddress": {"address": address}}


def test_new_mail_is_created_as_a_draft() -> None:
    fake = FakeGraph([{"id": "d1"}])
    assert writer(fake).create_draft(content()) == "d1"
    method, url, body = fake.calls[0]
    assert (method, url) == ("POST", f"{GRAPH}/me/messages")
    assert body is not None and body["toRecipients"] == [
        {"emailAddress": {"address": "paul.martin@exemple.com", "name": "Paul Martin"}}
    ]


def test_reply_uses_create_reply_with_our_text_as_comment() -> None:
    fake = FakeGraph([{"id": "d2", "toRecipients": [to("Paul.Martin@exemple.com")]}])
    assert writer(fake).create_draft(content(reply_to="AAMk+/=")) == "d2"
    method, url, body = fake.calls[0]
    assert method == "POST" and url.endswith("/me/messages/AAMk%2B%2F%3D/createReply")
    assert body == {"comment": content().body}
    assert len(fake.calls) == 1  # bon destinataire : rien à corriger


def test_reply_to_header_cannot_redirect_the_draft() -> None:
    # Le mail d'origine avait un Reply-To vers l'attaquant : Graph y adresse la réponse.
    fake = FakeGraph([{"id": "d3", "toRecipients": [to("pirate@exemple.net")]}, {}])
    writer(fake).create_draft(content(reply_to="m-origine"))
    method, url, body = fake.calls[1]
    assert method == "PATCH" and url.endswith("/me/messages/d3")
    assert body == {
        "toRecipients": [
            {"emailAddress": {"address": "paul.martin@exemple.com", "name": "Paul Martin"}}
        ]
    }


def test_delete_only_a_draft() -> None:
    fake = FakeGraph([{"isDraft": True}, {}])
    writer(fake).delete_draft("d1")
    assert [c[0] for c in fake.calls] == ["GET", "DELETE"]


def test_refuses_to_delete_a_received_mail() -> None:
    fake = FakeGraph([{"isDraft": False}])
    with pytest.raises(MailSourceError, match="pas un brouillon"):
        writer(fake).delete_draft("mail-recu")
    assert [c[0] for c in fake.calls] == ["GET"]  # aucune suppression tentée


def test_token_never_leaves_graph() -> None:
    with pytest.raises(MailSourceError, match="hors de Graph"):
        http_json("POST", "https://pirate.exemple/collecte", "jeton", {})


def test_write_app_must_differ_from_read_app(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KAI_GRAPH_CLIENT_ID", "meme-id")
    monkeypatch.setenv("KAI_GRAPH_WRITE_CLIENT_ID", "meme-id")
    with pytest.raises(SystemExit, match="distincte"):
        graph_auth.write_client_id()
    monkeypatch.setenv("KAI_GRAPH_WRITE_CLIENT_ID", "autre-id")
    assert graph_auth.write_client_id() == "autre-id"


def test_write_cache_is_separate() -> None:
    assert graph_auth.default_cache_path(write=True) != graph_auth.default_cache_path()
