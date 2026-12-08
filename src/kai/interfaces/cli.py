"""Chat dans le terminal (ADR 0006) et point d'assemblage de Kai.

`build_kai` est le SEUL endroit qui connaît les implémentations concrètes (moteur, sources,
capacités). Ajouter une capacité = une ligne ici, le cœur ne change pas.
"""

import io
import logging
import os
import sys
from pathlib import Path

from kai.capabilities.mail.capability import MailSummarize
from kai.capabilities.mail.sources.fake import FakeMailSource
from kai.core.kai import Kai
from kai.core.registry import CapabilityRegistry
from kai.llm.claude_cli import ClaudeCliClient

EXIT_WORDS = {"quit", "exit", "q", "bye"}


def build_kai() -> Kai:
    llm = ClaudeCliClient(model=os.environ.get("KAI_MODEL"))
    registry = CapabilityRegistry()
    registry.register(MailSummarize(source=FakeMailSource(), llm=llm))
    return Kai(llm, registry)


def _setup_logging() -> Path:
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)
    log_file = log_dir / "kai.log"
    logging.basicConfig(
        filename=log_file,
        encoding="utf-8",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s : %(message)s",
    )
    return log_file


def main() -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    log_file = _setup_logging()
    kai = build_kai()

    print("Kai — Knowledge Adaptive Intelligence")
    print("Boîte mail : DONNÉES DE TEST. Tape « quit » pour sortir.")
    print(f"Logs : {log_file}\n")

    while True:
        try:
            message = input("toi > ").strip()
        except EOFError, KeyboardInterrupt:
            print()
            break
        if not message:
            continue
        if message.lower() in EXIT_WORDS:
            break
        print("Kai réfléchit…", flush=True)
        reply = kai.handle(message)
        print(f"\nKai > {reply.text}\n")


if __name__ == "__main__":
    main()
