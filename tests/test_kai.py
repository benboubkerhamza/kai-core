"""Tests de la boucle de Kai (ADR 0004, 0005), avec un faux moteur LLM."""

from datetime import datetime, timedelta

from pydantic import BaseModel

from kai.core.contract import Capability, CapabilityResult, ErrorCode, Nature, Permission
from kai.core.dates import RecentPast
from kai.core.kai import Kai, Role
from kai.core.registry import CapabilityRegistry
from kai.llm.base import LLMError
from tests.fakes import FakeLLM

CANARY = "CONTENU-NON-FIABLE-4242"


class SinceInput(BaseModel):
    since: RecentPast


class EchoCapability(Capability[SinceInput]):
    """Capacité de test dont le `display` contient un marqueur, comme un résumé de mails."""

    name = "test.echo"
    description = "Capacité de test."
    nature = Nature.SUBAGENT
    permissions = frozenset({Permission.MAIL_READ})
    input_model = SinceInput

    def __init__(self, result: CapabilityResult | None = None, raises: bool = False) -> None:
        self.result = result or CapabilityResult(display=f"Résumé : {CANARY}")
        self.raises = raises
        self.received: list[SinceInput] = []

    def run(self, params: SinceInput) -> CapabilityResult:
        self.received.append(params)
        if self.raises:
            raise RuntimeError("bug")
        return self.result


def make_kai(llm: FakeLLM, capability: Capability[SinceInput] | None = None) -> Kai:
    registry = CapabilityRegistry()
    registry.register(capability or EchoCapability())
    return Kai(llm, registry)


def yesterday() -> str:
    return (datetime.now().astimezone() - timedelta(days=1)).isoformat()


def call(params: dict[str, str] | None = None) -> dict[str, object]:
    return {
        "action": "call_capability",
        "capability": "test.echo",
        "params": params if params is not None else {"since": yesterday()},
    }


# --- Chemin « réponse directe » -------------------------------------------------------------
def test_answer_is_returned_and_remembered() -> None:
    llm = FakeLLM([{"action": "answer", "answer": "Salut Hamza !"}])
    kai = make_kai(llm)

    reply = kai.handle("Salut")

    assert reply.text == "Salut Hamza !"
    assert reply.error is None
    assert [t.role for t in kai.history] == [Role.USER, Role.KAI]


def test_brain_sees_capabilities_and_closed_list() -> None:
    llm = FakeLLM([{"action": "answer", "answer": "ok"}])
    make_kai(llm).handle("Salut")

    call_ = llm.calls[0]
    assert "test.echo" in call_.system
    assert call_.schema["properties"]["capability"]["enum"] == ["test.echo"]


# --- Chemin « capacité » ---------------------------------------------------------------------
def test_capability_display_goes_to_user() -> None:
    llm = FakeLLM([call()])
    capability = EchoCapability()
    kai = make_kai(llm, capability)

    reply = kai.handle("Résume mes mails")

    assert CANARY in reply.text
    assert reply.capability == "test.echo"
    assert len(capability.received) == 1
    assert capability.received[0].since.tzinfo is not None


def test_display_never_reaches_the_brain() -> None:
    """INVARIANT DE SÉCURITÉ (ADR 0005) : le cerveau ne voit jamais `display`."""
    llm = FakeLLM([call(), {"action": "answer", "answer": "De rien."}])
    kai = make_kai(llm)

    kai.handle("Résume mes mails")
    kai.handle("Merci !")

    assert all(CANARY not in t.text for t in kai.history)
    assert all(CANARY not in c.prompt and CANARY not in c.system for c in llm.calls)
    # …mais il sait qu'une capacité a été exécutée, grâce à la trace rédigée par le code.
    assert "test.echo exécutée (succès)" in llm.calls[1].prompt


# --- Validation par le code ------------------------------------------------------------------
def test_unknown_capability_is_rejected() -> None:
    llm = FakeLLM([{"action": "call_capability", "capability": "tv.power", "params": {}}])
    reply = make_kai(llm).handle("Allume la télé")
    assert reply.error is ErrorCode.INTERNAL_ERROR


def test_invalid_params_are_rejected_before_execution() -> None:
    future = (datetime.now().astimezone() + timedelta(days=3)).isoformat()
    capability = EchoCapability()
    reply = make_kai(FakeLLM([call({"since": future})]), capability).handle("Mes mails de demain")

    assert reply.error is ErrorCode.INVALID_PARAMS
    assert capability.received == []


def test_malformed_decision_is_rejected() -> None:
    reply = make_kai(FakeLLM([{"action": "answer"}])).handle("Salut")
    assert reply.error is ErrorCode.INTERNAL_ERROR


def test_llm_failure_becomes_error_code() -> None:
    reply = make_kai(FakeLLM([LLMError("timeout")])).handle("Salut")
    assert reply.error is ErrorCode.LLM_UNAVAILABLE


# --- Erreurs des capacités -------------------------------------------------------------------
def test_capability_error_code_is_explained_without_its_display() -> None:
    failing = EchoCapability(CapabilityResult(display=CANARY, error=ErrorCode.AUTH_EXPIRED))
    reply = make_kai(FakeLLM([call()]), failing).handle("Mes mails")

    assert reply.error is ErrorCode.AUTH_EXPIRED
    assert CANARY not in reply.text
    assert "reconnecter" in reply.text


def test_capability_exception_is_contained() -> None:
    reply = make_kai(FakeLLM([call()]), EchoCapability(raises=True)).handle("Mes mails")
    assert reply.error is ErrorCode.INTERNAL_ERROR


def test_history_is_bounded() -> None:
    llm = FakeLLM([{"action": "answer", "answer": "ok"}] * 30)
    registry = CapabilityRegistry()
    registry.register(EchoCapability())
    kai = Kai(llm, registry, max_history=4)
    for _ in range(10):
        kai.handle("Salut")
    assert len(kai.history) == 4
