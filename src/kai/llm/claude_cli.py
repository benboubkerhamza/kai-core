"""Moteur LLM : Claude Code en mode headless (`claude -p`), ADR 0002.

Réglages validés par le spike (spikes/claude_headless/README.md) :
aucun outil, aucun serveur MCP, aucune session enregistrée, aucun réglage utilisateur, projet
ou local (hooks, plugins, CLAUDE.md global), exécution dans un dossier vide.

L'isolation repose sur un CLI qui se met à jour seul : elle est revérifiée par
`evals/security/smoke_claude_cli.py`, à relancer après chaque mise à jour, puis la version
validée est ajoutée à `VALIDATED_VERSIONS`.
"""

import json
import logging
import re
import shutil
import subprocess
import tempfile
from typing import Any

from kai.llm.base import LLMError

logger = logging.getLogger(__name__)

# Versions du CLI dont l'isolation a été vérifiée par le test de fumée sécurité.
VALIDATED_VERSIONS = frozenset({"2.1.339"})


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
            "--setting-sources", "",     # ni réglages utilisateur/projet/local (hooks, plugins)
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


def cli_version(executable: str = "claude") -> str | None:
    """Version installée du CLI, ou None si introuvable."""
    path = shutil.which(executable)
    if path is None:
        return None
    try:
        proc = subprocess.run(  # noqa: S603 (arguments fixes)
            [path, "--version"], capture_output=True, timeout=30, check=False
        )
    except OSError, subprocess.TimeoutExpired:
        return None
    match = re.search(r"\d+\.\d+\.\d+", proc.stdout.decode("utf-8", "replace"))
    return match.group(0) if match else None


def version_warning(version: str | None) -> str | None:
    """Message d'avertissement si l'isolation n'a pas été vérifiée pour cette version."""
    if version in VALIDATED_VERSIONS:
        return None
    return (
        f"Attention : version de claude {version or 'inconnue'} non vérifiée "
        f"(vérifiées : {', '.join(sorted(VALIDATED_VERSIONS))}). Lance "
        "« uv run python -m evals.security.smoke_claude_cli » avant de faire confiance à Kai."
    )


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
