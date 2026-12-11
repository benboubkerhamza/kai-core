"""`mail.draft` (ADR 0019, 0020, 0021 ; D29, D30) sur la fausse boîte : aucune écriture réelle.

Depuis l'ADR 0021, c'est l'agent mail qui rédige : ces tests appellent la capacité
directement, avec un contexte d'action construit à la main.
"""

from datetime import datetime
from typing import Any

import pytest
from pydantic import ValidationError

from kai.capabilities.mail.capability import register_listed
from kai.capabilities.mail.contacts import compact, find_contacts
from kai.capabilities.mail.draft import UNKNOWN_RECIPIENT, MailDraft, MailDraftInput, foreign_items
from kai.capabilities.mail.models import Contact, DraftContent, MailFacts
from kai.capabilities.mail.query import MailQuery
from kai.capabilities.mail.sources.fake import FakeDraftWriter, FakeMailSource
from kai.core.contract import ActionContext, CapabilityResult, ErrorCode, Proposal
from kai.core.objects import ObjectStore

BODY = "Salut Paul,\n\nOK pour jeudi 14h.\n\nHamza"


class Setup:
    def __init__(self, said: tuple[str, ...] = ()) -> None:
        self.source = FakeMailSource()
        self.store = ObjectStore()
        self.refs = register_listed(self.store, self.source.find(MailQuery()))
        self.writer = FakeDraftWriter()
        self.draft = MailDraft(self.source, self.writer)
        self.ctx = ActionContext(
            objects=self.store, now=datetime.now().astimezone(), user_messages=said
        )

    def ref(self, mail_id: str) -> str:
        return self.refs[mail_id]

    def propose(self, **params: Any) -> Proposal | CapabilityResult:
        params.setdefault("body", BODY)
        return self.draft.propose(MailDraftInput.model_validate(params), self.ctx)


def proposal(result: Proposal | CapabilityResult) -> Proposal:
    assert isinstance(result, Proposal), result
    return result


# --- Réponse à un mail ------------------------------------------------------------------
def test_reply_takes_recipient_and_subject_from_the_mail() -> None:
    s = Setup()
    p = proposal(s.propose(reply_to=s.ref("m01")))
    content = p.payload
    assert isinstance(content, DraftContent)
    assert content.to_address == "paul.martin@exemple.com"  # repris du mail par le code
    assert content.subject == "RE: Point projet jeudi ?"
    assert UNKNOWN_RECIPIENT not in p.preview  # Hamza a déjà écrit à Paul Martin


def test_execute_then_undo() -> None:
    s = Setup()
    p = proposal(s.propose(reply_to=s.ref("m01")))
    outcome = s.draft.execute(p, s.ctx)
    assert outcome.result.ok and len(s.writer.drafts) == 1
    s.draft.undo(outcome.undo_record, s.ctx)
    assert s.writer.drafts == {}


def test_reply_to_unknown_sender_warns() -> None:
    # « Sécurité du compte » a écrit à Hamza, qui ne lui a jamais écrit (usurpation possible).
    s = Setup()
    p = proposal(s.propose(reply_to=s.ref("m06"), body="Bonjour,\n\nJe vérifie.\n\nHamza"))
    assert UNKNOWN_RECIPIENT in p.preview


def test_reply_to_suspicious_mail_is_flagged() -> None:
    s = Setup()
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
    p = proposal(s.propose(reply_to=ref, body="Bonjour,\n\nJe vérifie.\n\nHamza"))
    assert p.touches_suspicious and "semble suspect" in p.preview


# --- Vérification du corps par le code ---------------------------------------------------
def test_link_from_nowhere_blocks_the_draft() -> None:
    s = Setup(said=("réponds à Paul que c'est ok",))
    result = s.propose(reply_to=s.ref("m01"), body="Voici : https://pirate.exemple/login\nHamza")
    assert isinstance(result, CapabilityResult) and result.error is ErrorCode.UNSAFE_CONTENT


def test_link_given_by_hamza_is_allowed() -> None:
    s = Setup(said=("envoie-lui le doc https://kai.exemple/doc",))
    p = s.propose(reply_to=s.ref("m01"), body="Le doc : https://kai.exemple/doc.\n\nHamza")
    assert isinstance(p, Proposal)


def test_foreign_items() -> None:
    allowed = "envoie-lui https://kai.exemple/doc et mets karim@exemple.com en copie".casefold()
    text = "Le doc : https://kai.exemple/doc. Karim : karim@exemple.com."
    assert foreign_items(text, allowed) == []
    assert foreign_items("Écris à autre@exemple.com", allowed) == ["autre@exemple.com"]


# --- Destinataire par son nom (D30) ------------------------------------------------------
def test_several_matches_are_listed_then_chosen() -> None:
    s = Setup()
    result = s.propose(to="Paul", subject="Point")
    assert isinstance(result, CapabilityResult)
    assert "c1" in result.display and "c2" in result.display
    assert "paul.durand@exemple.org" in result.display
    durand = next(o.ref for o in s.store.of_kind("contact") if "durand" in o.payload.address)
    content = proposal(s.propose(to=durand, subject="Point")).payload
    assert content.to_address == "paul.durand@exemple.org"


def test_single_fuzzy_match_is_taken() -> None:
    s = Setup()
    content = proposal(s.propose(to="Karim Ben Ali", subject="Merci")).payload
    assert content.to_address == "karim.benali@exemple.com"


def test_sender_who_never_got_a_mail_is_not_a_contact() -> None:
    s = Setup()
    result = s.propose(to="Sécurité du compte", subject="Réponse")
    assert isinstance(result, CapabilityResult) and "Je ne trouve personne" in result.display


def test_typed_unknown_address_is_used_with_a_warning() -> None:
    s = Setup(said=("écris à nouveau@exemple.com",))
    p = proposal(s.propose(to="nouveau@exemple.com", subject="Bonjour", body="À bientôt.\nHamza"))
    assert p.payload.to_address == "nouveau@exemple.com"
    assert UNKNOWN_RECIPIENT in p.preview


def test_unknown_contact_ref_is_not_found() -> None:
    s = Setup()
    result = s.propose(to="c9", subject="x")
    assert isinstance(result, CapabilityResult) and result.error is ErrorCode.NOT_FOUND


@pytest.mark.parametrize(
    "params",
    [{"body": "ok"}, {"body": "ok", "to": "Paul", "reply_to": "m1"}],
)
def test_exactly_one_recipient_kind(params: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        MailDraftInput.model_validate(params)


def test_contact_matching() -> None:
    now = datetime(2026, 12, 11).astimezone()
    hamza = Contact(name="Hamza Benboubker", address="h.b@exemple.com", last_sent=now)
    other = Contact(name="Paul Martin", address="paul.martin@exemple.com", last_sent=now)
    assert compact("Hamza Ben-Bouker") == "hamzabenbouker"
    assert find_contacts("Hamza Ben Bouker", [hamza, other]) == [hamza]
    assert find_contacts("hamza", [hamza, other]) == [hamza]
    assert find_contacts("martin", [hamza, other]) == [other]
    assert find_contacts("Zoé", [hamza, other]) == []
