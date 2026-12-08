"""Tests de l'implémentation `claude -p` — sans lancer claude.

Ces tests protègent les réglages de sécurité : si quelqu'un retire `--tools ""`, ils échouent.
"""

import json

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
