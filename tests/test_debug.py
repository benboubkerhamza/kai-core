"""Mode /debug : montrer ce que le cerveau a vu, sans jamais montrer de contenu de mail."""

from kai.capabilities.mail.ask import MailAsk
from kai.core.kai import Kai
from kai.core.objects import ObjectStore
from kai.core.registry import CapabilityRegistry
from kai.interfaces.cli import render_trace
from tests.fakes import FakeLLM
from tests.test_mail_ask import LEA, answer
from tests.test_mail_capability import ListSource

CANARY = "CONTENU-NE-DOIT-PAS-APPARAITRE-8080"


def test_trace_shows_what_the_brain_saw_and_decided_without_mail_content() -> None:
    store = ObjectStore()
    decision = {
        "action": "call_capability",
        "capability": "mail.ask",
        "params": {"from": "Léa", "question": "qu'est-ce que Léa me demande ?"},
    }
    llm = FakeLLM([decision, answer(answer=f"Elle demande {CANARY}")])
    registry = CapabilityRegistry()
    registry.register(MailAsk(ListSource([LEA]), llm, store))
    kai = Kai(llm, registry, objects=store)

    kai.handle("qu'est-ce que Léa me demande ?")
    trace = kai.last_trace
    shown = render_trace(trace)

    assert "[Hamza] qu'est-ce que Léa me demande ?" in shown  # ce que le cerveau a vu
    assert '"capability": "mail.ask"' in shown  # sa décision
    assert "mail.ask (subagent)" in shown and "APPELS AU LLM : 2" in shown
    assert set(trace.timings) == {"cerveau", "capacité"}
    assert CANARY not in shown  # la réponse du sous-agent ne passe pas par le cerveau


def test_trace_of_a_direct_answer() -> None:
    kai = Kai(FakeLLM([{"action": "answer", "answer": "Bonjour !"}]), CapabilityRegistry())
    kai.handle("bonjour")
    shown = render_trace(kai.last_trace)
    assert "Bonjour !" in shown and "LE CODE" not in shown
