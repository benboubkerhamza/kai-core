"""Moteur LLM : Claude Code en mode headless (`claude -p`), ADR 0002.

Réglages validés par le spike (spikes/claude_headless/README.md) :
aucun outil, aucun serveur MCP, aucune session enregistrée, exécution dans un dossier vide.
"""

import json
import logging
import shutil
import subprocess
import tempfile
from typing import Any

from kai.llm.base import LLMError

logger = logging.getLogger(__name__)


class ClaudeCliClient:
    def __init__(
        self, *, model: str | None = None, timeout_s: float = 180, executable: str = "claude"
    ) -> None:
        self._model = model
        self._timeout_s = timeout_s
        self._executable = executable

    def build_command(self, *, system: str, schema: dict[str, Any]) -> list[str]:
        executable = shutil.which(self._executable)
        if executable is None:
            raise LLMError(f"exécutable {self._executable!r} introuvable dans le PATH")
        cmd = [
            executable,
            "-p",
            "--tools", "",               # AUCUN outil intégré (Bash, Read, Edit…) — ADR 0004
            "--strict-mcp-config",       # AUCUN serveur MCP
            "--no-session-persistence",
            "--disable-slash-commands",
            "--system-prompt", system,
            "--output-format", "json",
            "--json-schema", json.dumps(schema),
        ]  # fmt: skip
        if self._model:
            cmd += ["--model", self._model]
        return cmd

    def complete_json(self, *, system: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        cmd = self.build_command(system=system, schema=schema)
        # Dossier vide : ni CLAUDE.md ni fichier du projet à portée du modèle.
        with tempfile.TemporaryDirectory(prefix="kai-llm-") as cwd:
            try:
                # Arguments fixes construits par le code ; le texte utilisateur passe par stdin.
                proc = subprocess.run(  # noqa: S603
                    cmd,
                    input=prompt.encode("utf-8"),
                    capture_output=True,
                    cwd=cwd,
                    timeout=self._timeout_s,
                    check=False,
                )
            except subprocess.TimeoutExpired as exc:
                raise LLMError(f"délai dépassé ({self._timeout_s:.0f} s)") from exc
            except OSError as exc:
                raise LLMError(f"lancement impossible : {exc}") from exc

        if proc.returncode != 0:
            stderr = proc.stderr.decode("utf-8", "replace")[:300]
            raise LLMError(f"claude a échoué (code {proc.returncode}) : {stderr}")
        return parse_output(proc.stdout)


def parse_output(stdout: bytes) -> dict[str, Any]:
    try:
        out = json.loads(stdout.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LLMError("sortie de claude illisible") from exc
    if not isinstance(out, dict):
        raise LLMError("sortie de claude inattendue")
    if out.get("is_error"):
        raise LLMError(f"claude a signalé une erreur : {out.get('subtype')}")
    structured = out.get("structured_output")
    if not isinstance(structured, dict):
        raise LLMError("aucune sortie structurée")
    logger.debug(
        "appel LLM : %s ms (API %s ms)", out.get("duration_ms"), out.get("duration_api_ms")
    )
    return structured
