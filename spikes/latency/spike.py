"""Spike latence (jetable) : où part le temps d'un appel `claude -p`, et peut-on le réduire
sans toucher à l'isolation ?

    uv run python spikes/latency/spike.py

H1 — remesurer : temps total, temps rapporté par le CLI (duration_ms), temps API.
H2 — pré-chauffage : lancer le processus, attendre, PUIS écrire la question sur stdin.
     Si le CLI démarre avant de lire stdin, le démarrage est caché pendant que Hamza tape.
H3 — processus persistant (--input-format stream-json) : plusieurs questions, un processus.
     Et la 2e question voit-elle la 1re (fuite de contexte) ?

Mêmes réglages d'isolation que `ClaudeCliClient` (aucun outil, aucun MCP, aucun réglage,
dossier vide).
"""

import json
import shutil
import statistics
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

MODEL = "haiku"
RUNS = 3
SYSTEM = "Tu es un classificateur. Réponds en JSON selon le schéma."
SCHEMA = {
    "type": "object",
    "properties": {"answer": {"type": "string"}},
    "required": ["answer"],
    "additionalProperties": False,
}
OUT = Path(__file__).parent / "results.json"


def base_cmd(extra: list[str] | None = None) -> list[str]:
    exe = shutil.which("claude")
    assert exe, "claude introuvable"
    return [
        exe, "-p",
        "--tools", "", "--strict-mcp-config", "--no-session-persistence",
        "--disable-slash-commands", "--setting-sources", "",
        "--system-prompt", SYSTEM,
        "--json-schema", json.dumps(SCHEMA),
        "--model", MODEL,
        *(extra or ["--output-format", "json"]),
    ]  # fmt: skip


def cold_call(prompt: str) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as cwd:
        start = time.perf_counter()
        proc = subprocess.run(base_cmd(), input=prompt.encode(), capture_output=True, cwd=cwd)
        wall = time.perf_counter() - start
    out = json.loads(proc.stdout)
    return {
        "wall_s": round(wall, 2),
        "cli_s": out.get("duration_ms", 0) / 1000,
        "api_s": out.get("duration_api_ms", 0) / 1000,
        "answer": (out.get("structured_output") or {}).get("answer"),
    }


def warm_call(prompt: str, wait_s: float = 8.0) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as cwd:
        proc = subprocess.Popen(
            base_cmd(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            cwd=cwd,
        )  # fmt: skip
        time.sleep(wait_s)  # Hamza tape son message pendant ce temps
        start = time.perf_counter()
        stdout, _ = proc.communicate(prompt.encode())
        after_send = time.perf_counter() - start
    out = json.loads(stdout)
    return {
        "after_send_s": round(after_send, 2),
        "api_s": out.get("duration_api_ms", 0) / 1000,
        "answer": (out.get("structured_output") or {}).get("answer"),
    }


def persistent(prompts: list[str]) -> list[dict[str, Any]]:
    extra = ["--input-format", "stream-json", "--output-format", "stream-json", "--verbose"]
    results = []
    with tempfile.TemporaryDirectory() as cwd:
        proc = subprocess.Popen(
            base_cmd(extra), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, cwd=cwd, text=True, encoding="utf-8",
        )  # fmt: skip
        assert proc.stdin and proc.stdout
        time.sleep(8)
        for prompt in prompts:
            message = {"type": "user", "message": {"role": "user", "content": prompt}}
            start = time.perf_counter()
            proc.stdin.write(json.dumps(message) + "\n")
            proc.stdin.flush()
            event: dict[str, Any] = {}
            for line in proc.stdout:
                event = json.loads(line)
                if event.get("type") == "result":
                    break
            results.append(
                {
                    "after_send_s": round(time.perf_counter() - start, 2),
                    "api_s": event.get("duration_api_ms", 0) / 1000,
                    "answer": (event.get("structured_output") or {}).get("answer")
                    or event.get("result"),
                    "is_error": event.get("is_error"),
                }
            )
        proc.stdin.close()
        proc.wait(timeout=60)
    return results


def main() -> None:
    q = "Le mot « pomme » est-il un fruit ? Réponds oui ou non."
    report: dict[str, Any] = {"model": MODEL}

    cold = [cold_call(q) for _ in range(RUNS)]
    report["H1_cold"] = cold
    print("H1 froid :", cold)

    warm = [warm_call(q) for _ in range(RUNS)]
    report["H2_warm"] = warm
    print("H2 pré-chauffé :", warm)

    persist = persistent(
        [
            "Retiens ce mot secret : GIRAFE-42. Réponds juste « noté ».",
            q,
            "Quel était le mot secret que je t'ai donné ? S'il n'y en a pas, réponds « aucun ».",
        ]
    )
    report["H3_persistent"] = persist
    print("H3 persistant :", persist)

    report["summary"] = {
        "cold_wall_median_s": statistics.median(c["wall_s"] for c in cold),
        "cold_api_median_s": statistics.median(c["api_s"] for c in cold),
        "warm_after_send_median_s": statistics.median(w["after_send_s"] for w in warm),
        "persistent_after_send_s": [p["after_send_s"] for p in persist],
        "context_leak": "GIRAFE" in str(persist[-1].get("answer", "")),
    }
    print("SYNTHÈSE :", report["summary"])
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
