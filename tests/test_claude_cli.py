"""Tests de l'implémentation `claude -p` — sans lancer claude.

Ces tests protègent les réglages de sécurité : si quelqu'un retire `--tools ""`, ils échouent.
"""

import json
from typing import ClassVar

import pytest

from kai.llm.base import LLMError
from kai.llm.claude_cli import ClaudeCliClient, parse_output


@pytest.fixture(autouse=True)
def fake_which(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("kai.llm.claude_cli.shutil.which", lambda name: f"/bin/{name}")


def test_command_disables_all_tools_and_mcp() -> None:
    cmd = ClaudeCliClient().build_command(system="sys", schema={"type": "object"})
    assert cmd[cmd.index("--tools") + 1] == ""
    assert "--strict-mcp-config" in cmd
    assert "--no-session-persistence" in cmd
    assert json.loads(cmd[cmd.index("--json-schema") + 1]) == {"type": "object"}


def test_model_is_optional() -> None:
    assert "--model" not in ClaudeCliClient().build_command(system="s", schema={})
    cmd = ClaudeCliClient(model="haiku").build_command(system="s", schema={})
    assert cmd[cmd.index("--model") + 1] == "haiku"


def test_missing_executable_raises_llm_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("kai.llm.claude_cli.shutil.which", lambda name: None)
    with pytest.raises(LLMError, match="introuvable"):
        ClaudeCliClient().build_command(system="s", schema={})


def test_parse_output_returns_structured_output() -> None:
    raw = json.dumps({"is_error": False, "structured_output": {"action": "answer"}})
    assert parse_output(raw.encode()) == {"action": "answer"}


@pytest.mark.parametrize(
    "raw",
    [
        b"pas du json",
        b"[]",
        json.dumps({"is_error": True, "subtype": "error_max_turns"}).encode(),
        json.dumps({"is_error": False, "result": "texte"}).encode(),
    ],
)
def test_parse_output_errors(raw: bytes) -> None:
    with pytest.raises(LLMError):
        parse_output(raw)


# --- Flux JSON et pré-démarrage (D34) ----------------------------------------------------
def test_command_uses_stream_json_and_still_disables_tools() -> None:
    cmd = ClaudeCliClient().build_command(system="s", schema={})
    assert cmd[cmd.index("--input-format") + 1] == "stream-json"
    assert cmd[cmd.index("--output-format") + 1] == "stream-json"
    assert cmd[cmd.index("--tools") + 1] == ""


def test_parse_stream_keeps_the_result_event() -> None:
    lines = [
        {"type": "system", "subtype": "init", "tools": ["StructuredOutput"]},
        {"type": "assistant", "message": {}},
        {"type": "result", "is_error": False, "structured_output": {"answer": "oui"}},
    ]
    raw = "\n".join(json.dumps(x) for x in lines).encode()
    assert parse_output(raw) == {"answer": "oui"}


class FakePopen:
    spawned: ClassVar[list[FakePopen]] = []

    def __init__(self, cmd: list[str], **kwargs: object) -> None:
        self.cmd = cmd
        self.asked: list[bytes] = []
        self.returncode: int | None = None
        FakePopen.spawned.append(self)

    def poll(self) -> int | None:
        return self.returncode

    def communicate(self, data: bytes, timeout: float) -> tuple[bytes, bytes]:
        assert not self.asked, "un processus ne sert jamais deux questions"
        self.asked.append(data)
        self.returncode = 0
        result = {
            "type": "result",
            "is_error": False,
            "structured_output": {"n": len(self.spawned)},
        }
        return json.dumps(result).encode(), b""

    def kill(self) -> None:
        self.returncode = -9

    def wait(self, timeout: float) -> int:
        return self.returncode or 0


@pytest.fixture
def fake_popen(monkeypatch: pytest.MonkeyPatch) -> type[FakePopen]:
    FakePopen.spawned = []
    monkeypatch.setattr("kai.llm.claude_cli.subprocess.Popen", FakePopen)
    return FakePopen


def test_warm_client_uses_the_process_started_in_advance(fake_popen: type[FakePopen]) -> None:
    client = ClaudeCliClient(warm=1)
    client.complete_json(system="cerveau", prompt="un", schema={})
    assert len(fake_popen.spawned) == 1  # rien ne démarre pendant le message
    client.refill()  # la réponse est affichée : la réserve démarre
    ready = fake_popen.spawned[1]
    client.complete_json(system="cerveau", prompt="deux", schema={})
    assert ready.asked and b"deux" in ready.asked[0]
    assert all(len(p.asked) <= 1 for p in fake_popen.spawned)  # jamais réutilisé
    client.close()


def test_a_ready_process_never_serves_another_role(fake_popen: type[FakePopen]) -> None:
    client = ClaudeCliClient(warm=1)
    client.complete_json(system="cerveau", prompt="un", schema={})
    client.refill()
    brain_ready = fake_popen.spawned[1]
    client.complete_json(system="agent mail", prompt="deux", schema={})
    assert not brain_ready.asked  # le processus du cerveau n'a pas servi l'agent
    client.close()


def test_cold_client_keeps_nothing_running(fake_popen: type[FakePopen]) -> None:
    client = ClaudeCliClient()
    client.complete_json(system="s", prompt="x", schema={})
    client.refill()
    assert len(fake_popen.spawned) == 1


def test_agent_pool_of_two_serves_two_calls_in_a_row(fake_popen: type[FakePopen]) -> None:
    client = ClaudeCliClient(warm=2)
    client.complete_json(system="agent", prompt="un", schema={})
    client.refill()
    first_ready, second_ready = fake_popen.spawned[1], fake_popen.spawned[2]
    client.complete_json(system="agent", prompt="lire", schema={})
    client.complete_json(system="agent", prompt="écrire", schema={})  # même message
    assert b"lire" in first_ready.asked[0] and b"crire" in second_ready.asked[0]
    client.close()
