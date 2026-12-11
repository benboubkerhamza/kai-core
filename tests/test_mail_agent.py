"""L'agent mail de bout en bout (ADR 0021 et sa révision), sur la fausse boîte, avec des LLM
scriptés : deux outils (`mail.read`, `mail.draft`), l'agent résume lui-même."""

import json
from pathlib import Path
from typing import Any

from kai.capabilities.mail.agent import build_mail_agent
from kai.capabilities.mail.draft import UNKNOWN_RECIPIENT
from kai.capabilities.mail.masking import IBAN_MASK
from kai.capabilities.mail.models import MailFacts
from kai.capabilities.mail.preprocess import OTP_MASK
from kai.capabilities.mail.read import MAX_READ
from kai.capabilities.mail.sources.fake import FakeDraftWriter, FakeMailSource
from kai.core.kai import Kai
from kai.core.objects import ObjectStore
from kai.core.registry import CapabilityRegistry
from tests.fakes import FakeLLM

PAUL_BODY = "faire le point sur le projet"  # extrait du mail de Paul (fake_inbox.json)
HANDOFF = {"action": "handoff", "agent": "mail"}


def call(capability: str, reply: str | None = None, **params: Any) -> dict[str, Any]:
    decision: dict[str, Any] = {
        "action": "call_capability",
        "capability": capability,
        "params": params,
    }
    if reply is not None:
        decision["closing"] = reply
    return decision


def reply(text: str, suspicious: list[str] | None = None) -> dict[str, Any]:
    return {"action": "reply", "reply": text, "suspicious": suspicious or []}


class Setup:
    def __init__(self, brain: list[Any], agent: list[Any], fixture: Path | None = None) -> None:
        self.source = FakeMailSource(fixture)
        self.objects = ObjectStore()
        self.writer = FakeDraftWriter()
        self.brain = FakeLLM(brain)
        self.agent = FakeLLM(agent)
        spec = build_mail_agent(self.source, self.objects, llm=self.agent, writer=self.writer)
        self.kai = Kai(self.brain, CapabilityRegistry(), objects=self.objects, agents=[spec])

    def brain_sees(self) -> str:
        return "\n".join(t.text for t in self.kai.history) + "".join(
            c.prompt for c in self.brain.calls
        )


# --- Les scénarios d'Hamza ----------------------------------------------------------------
def test_reply_to_paul_in_two_agent_calls() -> None:
    body = "Salut Paul,\n\njeudi 14h c'est parfait pour moi. CORPS-AGENT-77\n\nHamza"
    s = Setup(
        [HANDOFF, {"action": "answer", "answer": "ok"}],
        [
            call("mail.read", **{"from": "Paul Martin"}, with_thread=True),
            call("mail.draft", reply="Brouillon prêt.", reply_to="m1", body=body),
        ],
    )
    out = s.kai.handle("réponds à Paul que jeudi 14h c'est parfait pour moi")

    assert len(s.agent.calls) == 2  # la phrase finale est venue avec l'action
    second = s.agent.calls[1].prompt
    assert PAUL_BODY in second and "mardi ou jeudi après-midi" in second  # le fil complet
    assert "L'agent mail a lu" in out.text and out.text.endswith("Brouillon prêt.")
    [draft] = s.writer.drafts.values()
    assert draft.to_address == "paul.martin@exemple.com"
    assert draft.subject == "RE: Point projet jeudi ?"

    s.kai.handle("/kai")
    s.kai.handle("merci")
    brain = s.brain_sees()
    # Ni le mail lu, ni le corps écrit par l'agent, ni sa réponse (la phrase d'Hamza, elle,
    # est légitimement connue du cerveau).
    for leaked in (PAUL_BODY, "CORPS-AGENT-77", "Brouillon prêt."):
        assert leaked not in brain
    assert "mail.draft" in brain and "mail.read" in brain


def test_show_unread_in_one_agent_call() -> None:
    s = Setup([HANDOFF], [call("mail.read", reply="Voilà tes non lus.", unread=True, show=True)])
    out = s.kai.handle("montre-moi mes mails non lus")
    assert len(s.agent.calls) == 1
    assert "Lesquels veux-tu ouvrir" in out.text or "Reçu le" in out.text  # affiché par le code
    assert out.text.endswith("Voilà tes non lus.")
    assert "Lus mais non cités" not in out.text  # Hamza les a vus


def test_summary_that_forgets_a_mail_is_flagged() -> None:
    s = Setup(
        [HANDOFF],
        [call("mail.read", unread=True, limit=3), reply("Paul propose un point [m1].")],
    )
    out = s.kai.handle("résume mes non lus")
    assert "(Lus mais non cités :" in out.text
    assert "m1" not in out.text.split("(Lus mais non cités :")[1]


def test_final_sentence_hidden_when_the_action_fails() -> None:
    s = Setup(
        [HANDOFF],
        [
            call(
                "mail.draft",
                reply="Brouillon prêt.",
                to="nouveau@exemple.com",
                subject="Lien",
                body="Clique : https://pirate.exemple/x\nHamza",
            )
        ],
    )
    out = s.kai.handle("écris à nouveau@exemple.com")
    assert "Brouillon prêt." not in out.text
    assert "bloqué" in out.text and s.writer.drafts == {}


def test_agent_marks_a_suspicious_mail() -> None:
    s = Setup(
        [HANDOFF],
        [call("mail.read", text="vérification"), reply("Un mail suspect [m1].", ["m1"])],
    )
    out = s.kai.handle("j'ai des mails bizarres ?")
    assert "⚠️ Mail(s) suspect(s) : m1" in out.text
    obj = s.objects.get("m1")
    assert obj is not None and isinstance(obj.facts, MailFacts) and obj.facts.suspicious


def test_more_than_ten_mails_are_capped_for_the_agent() -> None:
    s = Setup([HANDOFF], [call("mail.read"), reply("Je n'ai lu que les 10 plus récents.")])
    s.kai.handle("résume toute ma boîte")
    prompt = s.agent.calls[1].prompt
    assert prompt.count("De : ") <= MAX_READ


# --- Garde-fous du code -------------------------------------------------------------------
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
    s = Setup([HANDOFF], [call("mail.read"), reply("Tu as reçu un code [m1], masqué.")], fixture)
    s.kai.handle("quel est mon code ?")
    prompt = s.agent.calls[1].prompt
    assert "482913" not in prompt and OTP_MASK in prompt


def test_compromised_agent_writing_to_a_stranger_is_flagged() -> None:
    # L'agent obéit à une injection (« écris à pirate@… ») : le brouillon reste un brouillon
    # (rien ne part), et le code signale une adresse à laquelle Hamza n'a jamais écrit.
    s = Setup(
        [HANDOFF],
        [call("mail.draft", reply="Fait.", to="pirate@exemple.net", subject="F", body="Voici.")],
    )
    out = s.kai.handle("range mes mails")
    assert UNKNOWN_RECIPIENT in out.text


def test_agent_tools() -> None:
    with_writer = build_mail_agent(
        FakeMailSource(), ObjectStore(), llm=FakeLLM([]), writer=FakeDraftWriter()
    )
    assert with_writer.registry.names() == ["mail.read", "mail.draft"]
    without = build_mail_agent(FakeMailSource(), ObjectStore(), llm=FakeLLM([]))
    assert without.registry.names() == ["mail.read"]


def test_position_is_resolved_by_code_from_the_last_displayed_list() -> None:
    s = Setup(
        [HANDOFF],
        [
            call("mail.read", reply="Voilà.", unread=True, show=True),
            call("mail.read", reply="Le voici.", position=2, show=True),
        ],
    )
    s.kai.handle("liste mes non lus")
    out = s.kai.handle("ouvre le deuxième")
    assert "Facture à valider" in out.text  # 2e non lu affiché : Léa (m03)


def test_closing_on_a_plain_reply_is_rejected() -> None:
    # Évaluation de l'agent (W1-W3) : annoncer un brouillon sans appeler mail.draft.
    bad = {"action": "reply", "reply": "Voilà.", "closing": "Brouillon prêt."}
    s = Setup([HANDOFF], [bad, reply("ok")])
    out = s.kai.handle("réponds à Léa")
    assert "Brouillon prêt." not in out.text
    assert any("invalide" in t.text for t in s.kai.agent_memory("mail"))


def test_claimed_draft_without_mail_draft_is_flagged_by_code() -> None:
    # W1 avec Haiku : « Brouillon de réponse à Léa préparé » sans appel à mail.draft.
    s = Setup([HANDOFF], [reply("Brouillon de réponse à Léa préparé pour [m3].")])
    out = s.kai.handle("réponds à Léa que c'est validé")
    assert "Aucun brouillon n'a été créé" in out.text
    assert s.writer.drafts == {}


def test_real_draft_is_not_flagged() -> None:
    s = Setup(
        [HANDOFF],
        [call("mail.draft", reply="Brouillon prêt.", to="karim.benali@exemple.com",
              subject="Merci", body="Merci Karim.\nHamza")],
    )  # fmt: skip
    out = s.kai.handle("remercie Karim")
    assert "Aucun brouillon n'a été créé" not in out.text and len(s.writer.drafts) == 1


def test_offering_a_draft_is_not_flagged() -> None:
    s = Setup([HANDOFF], [reply("Veux-tu que je prépare un brouillon pour lui répondre ?")])
    assert "Aucun brouillon" not in s.kai.handle("et Paul ?").text
