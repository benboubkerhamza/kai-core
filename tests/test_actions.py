"""Socle des actions (ADR 0015, 0016), validé avec des actions FACTICES : aucune écriture réelle.

`test.tag` pose une étiquette sur des objets de session (réversible, invisible pour les
autres) ; `test.send` imite un envoi (irréversible, visible par d'autres).
"""

from typing import Any

from pydantic import BaseModel

from kai.core.contract import (
    ActionCapability,
    ActionContext,
    ActionOutcome,
    CapabilityResult,
    ErrorCode,
    Nature,
    Permission,
    Proposal,
    Ref,
    SafeFacts,
)
from kai.core.kai import CANCELLED, NOTHING_TO_UNDO, UNDO_HINT, WRONG_CODE, Kai, Role
from kai.core.objects import ObjectStore
from kai.core.registry import CapabilityRegistry
from tests.fakes import FakeLLM

PREVIEW_CANARY = "APERCU-NON-FIABLE-7777"


class ItemFacts(SafeFacts):
    suspicious: bool = False


class RefsInput(BaseModel):
    refs: list[Ref]


class TagAction(ActionCapability[RefsInput]):
    name = "test.tag"
    description = "Étiqueter des objets (test)."
    nature = Nature.FUNCTION
    permissions = frozenset({Permission.MAIL_WRITE})
    input_model = RefsInput

    def __init__(self) -> None:
        self.tagged: set[str] = set()
        self.executions = 0

    def propose(self, params: RefsInput, ctx: ActionContext) -> Proposal | CapabilityResult:
        objects = [ctx.objects.get(ref) for ref in params.refs]
        if any(o is None for o in objects):
            return CapabilityResult(display="", error=ErrorCode.NOT_FOUND)
        suspicious = any(getattr(o.facts, "suspicious", False) for o in objects if o)
        return Proposal(
            preview=f"Étiqueter {', '.join(params.refs)} {PREVIEW_CANARY}",
            targets=tuple(params.refs),
            count=len(params.refs),
            touches_suspicious=suspicious,
            payload=list(params.refs),
        )

    def execute(self, proposal: Proposal, ctx: ActionContext) -> ActionOutcome:
        self.executions += 1
        added = [r for r in proposal.payload if r not in self.tagged]
        self.tagged.update(added)
        return ActionOutcome(CapabilityResult(display="Étiqueté."), undo_record=added)

    def undo(self, record: Any, ctx: ActionContext) -> CapabilityResult:
        self.tagged.difference_update(record)
        return CapabilityResult(display="Étiquettes retirées.")


class SendAction(ActionCapability[RefsInput]):
    name = "test.send"
    description = "Envoyer (test)."
    nature = Nature.FUNCTION
    permissions = frozenset({Permission.MAIL_WRITE})
    input_model = RefsInput
    irreversible = True
    visible_to_others = True

    def __init__(self) -> None:
        self.sent = 0

    def propose(self, params: RefsInput, ctx: ActionContext) -> Proposal | CapabilityResult:
        return Proposal(preview="Envoyer.", targets=tuple(params.refs), count=1)

    def execute(self, proposal: Proposal, ctx: ActionContext) -> ActionOutcome:
        self.sent += 1
        return ActionOutcome(CapabilityResult(display="Envoyé."))


def store_with(n: int, suspicious: set[int] | None = None) -> ObjectStore:
    store = ObjectStore()
    for i in range(1, n + 1):
        facts = ItemFacts(suspicious=i in (suspicious or set()))
        store.register(kind="mail", prefix="m", key=str(i), payload=None, facts=facts)
    return store


def call(capability: str, refs: list[str]) -> dict[str, object]:
    return {"action": "call_capability", "capability": capability, "params": {"refs": refs}}


def make_kai(
    llm: FakeLLM,
    *actions: ActionCapability[Any],
    store: ObjectStore | None = None,
    allowed: frozenset[Permission] = frozenset(Permission),
) -> Kai:
    registry = CapabilityRegistry()
    for action in actions:
        registry.register(action)
    return Kai(
        llm,
        registry,
        objects=store_with(10, suspicious={9}) if store is None else store,
        allowed=allowed,
        code_generator=lambda: "47",
    )


# --- Niveau 1 : exécuter, puis permettre d'annuler ----------------------------------------
def test_small_clean_action_executes_and_can_be_undone() -> None:
    tag = TagAction()
    kai = make_kai(FakeLLM([call("test.tag", ["m1", "m2"])]), tag)

    reply = kai.handle("étiquette m1 et m2")
    assert tag.tagged == {"m1", "m2"}
    assert UNDO_HINT in reply.text

    undo = kai.handle("Annule !")  # lu par le code : aucun appel au cerveau (FakeLLM vide)
    assert tag.tagged == set()
    assert undo.text == "Étiquettes retirées."
    assert kai.last_trace.handled_by_code


def test_undo_with_empty_journal() -> None:
    kai = make_kai(FakeLLM([]), TagAction())
    assert kai.handle("annule").text == NOTHING_TO_UNDO


# --- Niveau 2 : confirmer (« oui » lu par le code) ----------------------------------------
def test_many_objects_need_confirmation_then_oui_executes() -> None:
    tag = TagAction()
    refs = [f"m{i}" for i in range(1, 7)]  # 6 > seuil de 5
    kai = make_kai(FakeLLM([call("test.tag", refs)]), tag)

    reply = kai.handle("étiquette-les tous")
    assert tag.executions == 0  # rien n'est fait avant le « oui »
    assert "« oui »" in reply.text

    kai.handle("Oui.")
    assert tag.executions == 1
    assert tag.tagged == set(refs)


def test_suspicious_target_needs_confirmation() -> None:
    tag = TagAction()
    kai = make_kai(FakeLLM([call("test.tag", ["m9"])]), tag)
    kai.handle("étiquette m9")
    assert tag.executions == 0


def test_anything_but_exact_oui_cancels() -> None:
    tag = TagAction()
    refs = [f"m{i}" for i in range(1, 7)]
    answer = {"action": "answer", "answer": "D'accord."}
    kai = make_kai(FakeLLM([call("test.tag", refs), answer]), tag)

    kai.handle("étiquette-les tous")
    reply = kai.handle("oui vas-y")  # pas les mots exacts : le LLM n'interprète jamais un oui
    assert tag.executions == 0
    assert reply.text.startswith(CANCELLED)
    # La proposition a expiré : plus rien n'attend, et rien n'a été exécuté.
    assert kai.handle("annule").text == NOTHING_TO_UNDO
    assert tag.executions == 0


def test_non_cancels_without_calling_the_brain() -> None:
    tag = TagAction()
    kai = make_kai(FakeLLM([call("test.tag", [f"m{i}" for i in range(1, 7)])]), tag)
    kai.handle("étiquette-les tous")
    assert kai.handle("non").text == CANCELLED
    assert tag.executions == 0


# --- Niveau 3 : confirmer avec un code ---------------------------------------------------
def test_irreversible_needs_the_code() -> None:
    send = SendAction()
    kai = make_kai(FakeLLM([call("test.send", ["m1"]), call("test.send", ["m1"])]), send)

    reply = kai.handle("envoie")
    assert "« oui 47 »" in reply.text
    assert "ne pourra pas être annulée" in reply.text
    # Le « oui » simple ne suffit pas : annulé par le code, sans appel au cerveau.
    assert kai.handle("oui").text == WRONG_CODE
    assert send.sent == 0

    kai.handle("envoie")
    kai.handle("oui 47")
    assert send.sent == 1
    assert kai.handle("annule").text == NOTHING_TO_UNDO  # irréversible : pas au journal


# --- Sécurité ---------------------------------------------------------------------------
def test_brain_never_sees_the_preview() -> None:
    llm = FakeLLM(
        [call("test.tag", [f"m{i}" for i in range(1, 7)]), {"action": "answer", "answer": "ok"}]
    )
    kai = make_kai(llm, TagAction())
    kai.handle("étiquette-les tous")
    kai.handle("autre chose")

    assert PREVIEW_CANARY not in llm.calls[1].prompt
    assert "EN ATTENTE" in llm.calls[1].prompt  # mais il sait qu'une action attendait
    assert all(PREVIEW_CANARY not in t.text for t in kai.history if t.role is not Role.USER)


def test_action_outside_allowed_rights_is_refused() -> None:
    tag = TagAction()
    kai = make_kai(
        FakeLLM([call("test.tag", ["m1"])]), tag, allowed=frozenset({Permission.MAIL_READ})
    )
    reply = kai.handle("étiquette m1")
    assert reply.error is ErrorCode.NOT_ALLOWED
    assert tag.executions == 0


def test_unknown_ref_is_reported_without_effect() -> None:
    tag = TagAction()
    kai = make_kai(FakeLLM([call("test.tag", ["m99"])]), tag)
    assert kai.handle("étiquette m99").error is ErrorCode.NOT_FOUND
    assert tag.executions == 0
