"""Moteur LLM : Claude Code en mode headless (`claude -p`), ADR 0002.

Réglages validés par le spike (spikes/claude_headless/README.md) :
aucun outil, aucun serveur MCP, aucune session enregistrée, aucun réglage utilisateur, projet
ou local (hooks, plugins, CLAUDE.md global), exécution dans un dossier vide.

L'isolation repose sur un CLI qui se met à jour seul : elle est revérifiée par
`evals/security/smoke_claude_cli.py`, à relancer après chaque mise à jour, puis la version
validée est ajoutée à `VALIDATED_VERSIONS`.
"""

import atexit
import contextlib
import hashlib
import json
import logging
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from typing import Any

from kai.llm.base import LLMError

logger = logging.getLogger(__name__)

# Versions du CLI dont l'isolation a été vérifiée par le test de fumée sécurité.
VALIDATED_VERSIONS = frozenset({"2.1.339"})


@dataclass
class _Process:
    """Un processus `claude` à usage UNIQUE, dans son propre dossier vide."""

    popen: subprocess.Popen[bytes]
    cwd: str

    def alive(self) -> bool:
        return self.popen.poll() is None

    def discard(self) -> bool:
        """Arrête et nettoie. Renvoie False (pratique dans un filtre)."""
        if self.alive():
            self.popen.kill()
            with contextlib.suppress(subprocess.TimeoutExpired):
                self.popen.wait(timeout=5)
        shutil.rmtree(self.cwd, ignore_errors=True)
        return False


class ClaudeCliClient:
    """`warm=N` (D34, spike latence) : pour chaque couple (prompt système, schéma), N
    processus attendent déjà, démarrés en arrière-plan ; chacun sert UNE question puis il est
    jeté, et un remplaçant démarre aussitôt. Le démarrage du CLI (plusieurs secondes) a lieu
    pendant qu'Hamza lit et tape. N = 2 pour un agent, qui enchaîne souvent deux appels
    dans le même message (lire, puis écrire) : le 2e trouve aussi un processus démarré.
    Les remplaçants démarrent quand l'interface appelle `refill()`, APRÈS avoir affiché la
    réponse : jamais pendant un message, où ils disputeraient le processeur aux vrais appels
    (mesuré : un message passait de 11 s à 47 s).
    Un processus ne sert jamais deux questions : aucun état partagé entre appels.
    """

    MAX_ROLES = 4  # couples (prompt système, schéma) gardés prêts au plus

    def __init__(
        self,
        *,
        model: str | None = None,
        timeout_s: float = 180,
        executable: str = "claude",
        warm: int = 0,
    ) -> None:
        self._model = model
        self._timeout_s = timeout_s
        self._executable = executable
        self._warm = warm
        self._standby: dict[str, list[_Process]] = {}
        self._roles: dict[str, tuple[str, dict[str, Any]]] = {}  # à garder prêts
        if warm:
            atexit.register(self.close)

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
            # Une question en flux JSON : le processus peut être lancé AVANT de la recevoir
            # (il attend sans limite, contrairement au mode texte qui abandonne après 3 s).
            "--input-format", "stream-json",
            "--output-format", "stream-json",
            "--verbose",                 # exigé par --output-format stream-json
            "--json-schema", json.dumps(schema),
        ]  # fmt: skip
        if self._model:
            cmd += ["--model", self._model]
        return cmd

    def complete_json(self, *, system: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        key = _key(system, schema)
        ready = [p for p in self._standby.get(key, []) if p.alive() or p.discard()]
        # Le plus ancien d'abord : c'est celui qui a eu le plus de temps pour démarrer.
        process = ready.pop(0) if ready else self._spawn(system, schema)
        self._standby[key] = ready
        if self._warm:
            self._remember(key, system, schema)
        try:
            return self._ask(process, prompt)
        finally:
            process.discard()

    def refill(self) -> None:
        """Démarre les processus manquants (à appeler quand la réponse est affichée)."""
        for key, (system, schema) in list(self._roles.items()):
            ready = self._standby.setdefault(key, [])
            try:
                while len(ready) < self._warm:
                    ready.append(self._spawn(system, schema))
            except LLMError as exc:
                logger.warning("pré-démarrage impossible : %s", exc)
                return

    def close(self) -> None:
        """Arrête les processus en attente (fermeture de Kai)."""
        for processes in self._standby.values():
            for process in processes:
                process.discard()
        self._standby.clear()

    # --- interne -----------------------------------------------------------------------
    def _spawn(self, system: str, schema: dict[str, Any]) -> _Process:
        cmd = self.build_command(system=system, schema=schema)
        # Dossier vide : ni CLAUDE.md ni fichier du projet à portée du modèle.
        cwd = tempfile.mkdtemp(prefix="kai-llm-")
        try:
            popen = subprocess.Popen(  # noqa: S603 (arguments fixes construits par le code)
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=cwd,
            )
        except OSError as exc:
            shutil.rmtree(cwd, ignore_errors=True)
            raise LLMError(f"lancement impossible : {exc}") from exc
        return _Process(popen, cwd)

    def _remember(self, key: str, system: str, schema: dict[str, Any]) -> None:
        self._roles.pop(key, None)
        self._roles[key] = (system, schema)  # le plus récent en dernier
        while len(self._roles) > self.MAX_ROLES:  # le rôle le moins récent est libéré
            oldest = next(iter(self._roles))
            del self._roles[oldest]
            for process in self._standby.pop(oldest, []):
                process.discard()

    def _ask(self, process: _Process, prompt: str) -> dict[str, Any]:
        # Le texte (non fiable) passe par stdin, jamais par les arguments. stdin est fermé
        # juste après : le processus répond à cette seule question, puis s'arrête.
        message = {"type": "user", "message": {"role": "user", "content": prompt}}
        try:
            stdout, stderr = process.popen.communicate(
                (json.dumps(message) + "\n").encode("utf-8"), timeout=self._timeout_s
            )
        except subprocess.TimeoutExpired as exc:
            raise LLMError(f"délai dépassé ({self._timeout_s:.0f} s)") from exc
        if process.popen.returncode != 0:
            text = stderr.decode("utf-8", "replace")[:300]
            raise LLMError(f"claude a échoué (code {process.popen.returncode}) : {text}")
        return parse_output(stdout)


def _key(system: str, schema: dict[str, Any]) -> str:
    raw = system + "\x00" + json.dumps(schema, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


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
    """Sortie en flux JSON (une ligne par évènement : on garde l'évènement `result`), ou un
    seul objet JSON."""
    try:
        text = stdout.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise LLMError("sortie de claude illisible") from exc
    out: Any = None
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict) and event.get("type") == "result":
            out = event
    if out is None:
        try:
            out = json.loads(text)
        except json.JSONDecodeError as exc:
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
