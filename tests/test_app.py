"""Pont entre la fenêtre et Kai (ADR 0025, étape 2), testé sans ouvrir de fenêtre."""

import json
import logging
import threading
from typing import Any, cast

import pytest

from kai.capabilities.mail.agent import build_mail_agent
from kai.capabilities.mail.sources.fake import FakeDraftWriter, FakeMailSource
from kai.core.kai import Kai
from kai.core.objects import ObjectStore
from kai.core.registry import CapabilityRegistry
from kai.interfaces.app import BUSY, FAILED, PAGE, Bridge
from tests.fakes import FakeLLM

HANDOFF_MAIL = {"action": "handoff", "agent": "mail"}
SHOW_LEA = {
    "action": "call_capability",
    "capability": "mail.read",
    "params": {"from": "Léa", "show": True},
    "closing": "Voilà son mail.",
}


class Recorder:
    def __init__(self) -> None:
        self.refilled = threading.Event()
        self.closed = False

    def refill(self) -> None:
        self.refilled.set()

    def close(self) -> None:
        self.closed = True


def mail_bridge(brain: list[Any], agent: list[Any]) -> tuple[Bridge, Recorder]:
    objects = ObjectStore()
    spec = build_mail_agent(FakeMailSource(), objects, llm=FakeLLM(agent), writer=FakeDraftWriter())
    kai = Kai(FakeLLM(brain), CapabilityRegistry(), objects=objects, agents=[spec])
    recorder = Recorder()
    return Bridge(kai, [recorder], "fake"), recorder


def test_reply_reaches_the_page_as_json_with_its_views() -> None:
    bridge, _ = mail_bridge([HANDOFF_MAIL], [SHOW_LEA])
    reply = bridge.send("montre le mail de Léa")
    json.dumps(reply)  # ce que pywebview transmet à la page doit être du JSON
    assert reply["agent"] == "mail" and reply["mode"] == "mail"
    [view] = reply["views"]
    assert view["type"] == "mails" and "F-2026-118" in view["cards"][0]["body"]


def test_standby_processes_restart_after_the_reply() -> None:
    bridge, recorder = mail_bridge([HANDOFF_MAIL], [SHOW_LEA])
    bridge.send("montre le mail de Léa")
    assert recorder.refilled.wait(timeout=2)


@pytest.mark.parametrize("message", ["", "   ", None, 42, "x" * 4001])
def test_invalid_messages_never_reach_kai(message: object) -> None:
    bridge, _ = mail_bridge([], [])  # le moindre appel au LLM ferait échouer le test
    assert "error" in bridge.send(message)


def test_a_second_message_during_a_reply_is_refused() -> None:
    bridge, _ = mail_bridge([], [])
    bridge._lock.acquire()  # une réponse est en cours
    try:
        assert bridge.send("et aussi…") == {"error": BUSY}
    finally:
        bridge._lock.release()


def test_failure_logs_the_type_only_never_the_message(caplog: pytest.LogCaptureFixture) -> None:
    class Exploding:
        mode = None

        def handle(self, message: str) -> None:
            raise RuntimeError("Corps du mail : IBAN FR76 1234")

    bridge = Bridge(cast(Kai, Exploding()), [], "fake")
    with caplog.at_level(logging.ERROR):
        reply = bridge.send("salut")
    assert reply["error"] == FAILED
    assert "IBAN" not in caplog.text and "RuntimeError" in caplog.text
    assert bridge._lock.acquire(blocking=False)  # le verrou a été rendu


def test_the_page_can_call_only_hello_and_send() -> None:
    """pywebview expose les méthodes publiques du pont ET des objets de ses attributs
    publics : Kai et les clients LLM doivent rester privés."""
    bridge, _ = mail_bridge([], [])
    public = {name for name in dir(bridge) if not name.startswith("_")}
    assert public == {"hello", "send"}


def test_page_forbids_foreign_content_and_never_uses_inner_html() -> None:
    html = PAGE.read_text(encoding="utf-8")
    script = (PAGE.parent / "app.js").read_text(encoding="utf-8")
    for rule in ("default-src 'none'", "script-src 'self'", "img-src 'none'", "connect-src 'none'"):
        assert rule in html
    assert "unsafe-inline" not in html and "<script>" not in html
    assert "innerHTML" not in script.replace("JAMAIS par innerHTML", "")
