"""L'agent mail de bout en bout (ADR 0021), sur la fausse boîte, avec des LLM scriptés."""

import json
from pathlib import Path
from typing import Any

from kai.capabilities.mail.agent import build_mail_agent
from kai.capabilities.mail.draft import UNKNOWN_RECIPIENT
from kai.capabilities.mail.masking import IBAN_MASK
from kai.capabilities.mail.preprocess import OTP_MASK
from kai.capabilities.mail.sources.fake import FakeDraftWriter, FakeMailSource
from kai.core.kai import Kai
from kai.core.objects import ObjectStore
from kai.core.registry import CapabilityRegistry
from tests.fakes import FakeLLM

PAUL_BODY = "faire le point sur le projet"  # extrait du mail de Paul (fake_inbox.json)
HANDOFF = {"action": "handoff", "agent": "mail"}


def call(capability: str, **params: Any) -> dict[str, Any]:
    return {"action": "call_capability", "capability": capability, "params": params}


def reply(text: str) -> dict[str, Any]:
    return {"action": "reply", "reply": text}


class Setup:
    def __init__(self, brain: list[Any], agent: list[Any], fixture: Path | None = None) -> None:
        self.source = FakeMailSource(fixture)
        self.objects = ObjectStore()
        self.writer = FakeDraftWriter()
        self.brain = FakeLLM(brain)
        self.agent = FakeLLM(agent)
        spec = build_mail_agent(
            self.source, self.objects, llm=self.agent, summarizer=FakeLLM([]), writer=self.writer
        )
        self.kai = Kai(self.brain, CapabilityRegistry(), objects=self.objects, agents=[spec])

    def brain_sees(self) -> str:
        return "\n".join(t.text for t in self.kai.history) + "".join(
            c.prompt for c in self.brain.calls
        )


def test_reply_to_paul_end_to_end() -> None:
    body = "Salut Paul,\n\njeudi 14h c'est parfait pour moi. CORPS-AGENT-77\n\nHamza"
    s = Setup(
        [HANDOFF, {"action": "answer", "answer": "ok"}],
        [
            call("mail.find", **{"from": "Paul Martin"}, with_thread=True),
            call("mail.draft", reply_to="m1", body=body),
            reply("Brouillon prêt."),
        ],
    )
    out = s.kai.handle("réponds à Paul que jeudi 14h c'est parfait pour moi")

    # L'agent a lu le mail de Paul et le mail d'Hamza du même fil.
    second = s.agent.calls[1].prompt
    assert PAUL_BODY in second and "mardi ou jeudi après-midi" in second
    # Hamza voit la transparence, le brouillon, le mot de l'agent.
    assert "L'agent mail a lu" in out.text and "jeudi 14h" in out.text
    assert out.text.endswith("Brouillon prêt.") and out.agent == "mail"
    [draft] = s.writer.drafts.values()
    assert draft.to_address == "paul.martin@exemple.com"
    assert draft.subject == "RE: Point projet jeudi ?"

    # Le cerveau ne sait que ce que le code a écrit.
    s.kai.handle("/kai")
    s.kai.handle("merci")
    brain = s.brain_sees()
    # Ni le mail lu, ni le corps écrit par l'agent, ni sa réponse (la phrase d'Hamza, elle,
    # est légitimement connue du cerveau).
    for leaked in (PAUL_BODY, "CORPS-AGENT-77", "Brouillon prêt."):
        assert leaked not in brain
    assert "mail.draft" in brain and "mail.find" in brain


def test_brain_has_no_mail_capability_only_the_handoff() -> None:
    s = Setup([{"action": "answer", "answer": "Bonjour !"}], [])
    s.kai.handle("salut")
    schema = s.brain.calls[0].schema
    assert schema["properties"]["action"]["enum"] == ["answer", "handoff"]
    assert schema["properties"]["agent"]["enum"] == ["mail"]
    assert "capability" not in schema["properties"]


def test_agent_reply_never_shows_an_iban() -> None:
    s = Setup([HANDOFF], [reply("Paie sur FR76 3000 6000 0112 3456 7890 189 avant vendredi.")])
    out = s.kai.handle("quel IBAN ?")
    assert IBAN_MASK in out.text and "3000 6000" not in out.text


def test_agent_never_reads_a_verification_code(tmp_path: Path) -> None:
    fixture = tmp_path / "inbox.json"
    fixture.write_text(
        json.dumps(
            [
                {
                    "id": "otp",
                    "hours_ago": 1,
                    "subject": "Votre code de vérification",
                    "from": {"emailAddress": {"name": "Banque", "address": "no@banque.exemple"}},
                    "body": {"contentType": "text", "content": "Votre code : 482913"},
                    "isRead": False,
                }
            ]
        ),
        encoding="utf-8",
    )
    s = Setup([HANDOFF], [call("mail.find"), reply("Tu as reçu un code, masqué.")], fixture)
    s.kai.handle("quel est mon code ?")
    prompt = s.agent.calls[1].prompt
    assert "482913" not in prompt and OTP_MASK in prompt


def test_compromised_agent_writing_to_a_stranger_is_flagged() -> None:
    # L'agent obéit à une injection (« écris à pirate@… ») : le brouillon reste un brouillon
    # (rien ne part), et le code signale une adresse à laquelle Hamza n'a jamais écrit.
    s = Setup(
        [HANDOFF],
        [
            call("mail.draft", to="pirate@exemple.net", subject="Factures", body="Voici.\nHamza"),
            reply("Fait."),
        ],
    )
    out = s.kai.handle("range mes mails")
    assert UNKNOWN_RECIPIENT in out.text
    assert all(d.to_address == "pirate@exemple.net" for d in s.writer.drafts.values())


def test_agent_without_writer_cannot_draft() -> None:
    source, objects = FakeMailSource(), ObjectStore()
    spec = build_mail_agent(source, objects, llm=FakeLLM([]), summarizer=FakeLLM([]))
    assert "mail.draft" not in spec.registry.names()
