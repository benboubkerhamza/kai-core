"""`mail.draft` (ADR 0019, 0020 ; D29, D30) sur la fausse boîte : aucune écriture réelle."""

from typing import Any

import pytest
from pydantic import ValidationError

from kai.capabilities.mail.capability import register_listed
from kai.capabilities.mail.contacts import compact, find_contacts
from kai.capabilities.mail.draft import MailDraft, MailDraftInput, foreign_items
from kai.capabilities.mail.models import Contact, MailFacts
from kai.capabilities.mail.query import MailQuery
from kai.capabilities.mail.sources.fake import FakeDraftWriter, FakeMailSource
from kai.core.contract import ErrorCode
from kai.core.kai import UNDO_HINT, Kai
from kai.core.objects import ObjectStore
from kai.core.registry import CapabilityRegistry
from tests.fakes import FakeLLM

BODY_CANARY = "CORPS-REDIGE-5151"


def written(body: str = f"Salut Paul,\n\nOK pour jeudi 14h. {BODY_CANARY}\n\nHamza") -> Any:
    return {"subject": "Point projet", "body": body, "suspicious": False}


def draft_call(**params: Any) -> dict[str, Any]:
    return {"action": "call_capability", "capability": "mail.draft", "params": params}


class Setup:
    def __init__(self, brain: list[Any], writer: list[Any]) -> None:
        self.source = FakeMailSource()
        self.store = ObjectStore()
        self.refs = register_listed(self.store, self.source.find(MailQuery()))
        self.writer = FakeDraftWriter()
        self.writer_llm = FakeLLM(writer)
        self.brain = FakeLLM(brain)
        registry = CapabilityRegistry()
        registry.register(MailDraft(self.source, self.writer, self.writer_llm))
        self.kai = Kai(self.brain, registry, objects=self.store, code_generator=lambda: "47")

    def ref(self, mail_id: str) -> str:
        return self.refs[mail_id]


# --- Réponse à un mail ------------------------------------------------------------------
def test_reply_reads_only_the_thread_and_creates_a_draft() -> None:
    s = Setup([], [written()])
    s.brain.responses.append(draft_call(reply_to=s.ref("m01"), instruction="ok jeudi 14h"))

    reply = s.kai.handle("réponds à Paul que c'est ok pour jeudi 14h")

    prompt = s.writer_llm.calls[0].prompt
    assert "faire le point sur le projet" in prompt  # le mail visé
    assert "mardi ou jeudi après-midi" in prompt  # le message d'Hamza du même fil
    assert "écouteurs" not in prompt  # jamais le reste de la boîte
    [draft] = s.writer.drafts.values()
    assert draft.to_address == "paul.martin@exemple.com"  # repris du mail par le code
    assert draft.subject == "RE: Point projet jeudi ?"
    assert BODY_CANARY in reply.text and UNDO_HINT in reply.text  # niveau 1


def test_undo_deletes_the_draft() -> None:
    s = Setup([], [written()])
    s.brain.responses.append(draft_call(reply_to=s.ref("m01"), instruction="ok"))
    s.kai.handle("réponds à Paul")
    assert s.kai.handle("annule").text == "Brouillon supprimé."
    assert s.writer.drafts == {}


def test_brain_never_sees_the_body() -> None:
    s = Setup([], [written()])
    s.brain.responses += [
        draft_call(reply_to=s.ref("m01"), instruction="ok"),
        {"action": "answer", "answer": "ok"},
    ]
    s.kai.handle("réponds à Paul")
    s.kai.handle("merci")
    assert BODY_CANARY not in s.brain.calls[1].prompt


def test_reply_to_suspicious_mail_needs_confirmation() -> None:
    s = Setup([], [written("Bonjour,\n\nJe vérifie de mon côté.\n\nHamza")])
    ref = s.ref("m06")
    obj = s.store.get(ref)
    assert obj is not None and isinstance(obj.facts, MailFacts)
    s.store.register(
        kind="mail",
        prefix="m",
        key="m06",
        payload=obj.payload,
        facts=obj.facts.model_copy(update={"suspicious": True}),
    )
    s.brain.responses.append(draft_call(reply_to=ref, instruction="je vérifie"))

    reply = s.kai.handle("réponds-lui")
    assert s.writer.drafts == {}  # rien avant le « oui »
    assert "semble suspect" in reply.text
    s.kai.handle("oui")
    assert len(s.writer.drafts) == 1


# --- Vérification du corps par le code ---------------------------------------------------
def test_foreign_link_blocks_the_draft() -> None:
    s = Setup([], [written("Voici le lien : https://pirate.exemple/login\n\nHamza")])
    s.brain.responses.append(draft_call(reply_to=s.ref("m01"), instruction="ok"))
    reply = s.kai.handle("réponds")
    assert reply.error is ErrorCode.UNSAFE_CONTENT
    assert s.writer.drafts == {}


def test_link_or_address_from_the_instruction_is_allowed() -> None:
    allowed = "envoie-lui https://kai.exemple/doc et mets karim@exemple.com en copie".casefold()
    assert (
        foreign_items("Le doc : https://kai.exemple/doc. Karim : karim@exemple.com.", allowed) == []
    )
    assert foreign_items("Écris à autre@exemple.com", allowed) == ["autre@exemple.com"]


# --- Destinataire par son nom (D30) ------------------------------------------------------
def test_several_matches_are_listed_then_chosen() -> None:
    s = Setup([], [written()])
    s.brain.responses.append(draft_call(to="Paul", instruction="point jeudi ?"))

    reply = s.kai.handle("écris à Paul")
    assert "c1" in reply.text and "c2" in reply.text
    assert "paul.martin@exemple.com" in reply.text and "paul.durand@exemple.org" in reply.text
    assert s.writer_llm.calls == []  # aucun brouillon rédigé avant le choix
    assert s.writer.drafts == {}

    durand = next(o.ref for o in s.store.of_kind("contact") if "durand" in o.payload.address)
    s.brain.responses.append(draft_call(to=durand, instruction="point jeudi ?"))
    s.kai.handle("le deuxième")
    [draft] = s.writer.drafts.values()
    assert draft.to_address == "paul.durand@exemple.org"


def test_single_fuzzy_match_is_taken() -> None:
    s = Setup([], [written()])
    s.brain.responses.append(draft_call(to="Karim Ben Ali", instruction="merci"))
    s.kai.handle("écris à Karim Ben Ali")
    [draft] = s.writer.drafts.values()
    assert draft.to_address == "karim.benali@exemple.com"


def test_sender_who_never_got_a_mail_is_not_a_contact() -> None:
    # « Sécurité du compte » a écrit à Hamza, mais Hamza ne lui a jamais écrit (usurpation).
    s = Setup([], [])
    s.brain.responses.append(draft_call(to="Sécurité du compte", instruction="ok"))
    reply = s.kai.handle("réponds à Sécurité du compte par un nouveau mail")
    assert "Je ne trouve personne" in reply.text
    assert s.writer.drafts == {}


def test_typed_address_is_used_as_is() -> None:
    s = Setup([], [written("Bonjour,\n\nÀ bientôt.\n\nHamza")])
    s.brain.responses.append(draft_call(to="nouveau@exemple.com", instruction="à bientôt"))
    s.kai.handle("écris à nouveau@exemple.com")
    [draft] = s.writer.drafts.values()
    assert draft.to_address == "nouveau@exemple.com"


def test_unknown_contact_ref_is_not_found() -> None:
    s = Setup([], [])
    s.brain.responses.append(draft_call(to="c9", instruction="ok"))
    assert s.kai.handle("écris à c9").error is ErrorCode.NOT_FOUND


@pytest.mark.parametrize(
    "params",
    [{"instruction": "ok"}, {"instruction": "ok", "to": "Paul", "reply_to": "m1"}],
)
def test_exactly_one_recipient_kind(params: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        MailDraftInput.model_validate(params)


def test_contact_matching() -> None:
    from datetime import datetime

    now = datetime(2026, 12, 11).astimezone()
    hamza = Contact(name="Hamza Benboubker", address="h.b@exemple.com", last_sent=now)
    other = Contact(name="Paul Martin", address="paul.martin@exemple.com", last_sent=now)
    assert compact("Hamza Ben-Bouker") == "hamzabenbouker"
    assert find_contacts("Hamza Ben Bouker", [hamza, other]) == [hamza]
    assert find_contacts("hamza", [hamza, other]) == [hamza]
    assert find_contacts("martin", [hamza, other]) == [other]
    assert find_contacts("Zoé", [hamza, other]) == []
