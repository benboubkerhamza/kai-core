"""Chat dans le terminal (ADR 0006) et point d'assemblage de Kai.

`build_kai` est le SEUL endroit qui connaît les implémentations concrètes (moteur, sources,
capacités). Ajouter une capacité = une ligne ici, le cœur ne change pas.
"""

import io
import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from kai.capabilities.mail.ask import MailAsk
from kai.capabilities.mail.capability import MailSummarize
from kai.capabilities.mail.models import MailSource
from kai.capabilities.mail.search import MailSearch
from kai.capabilities.mail.show import MailShow
from kai.capabilities.mail.sources.fake import FakeMailSource
from kai.core.kai import Kai
from kai.core.objects import ObjectStore
from kai.core.registry import CapabilityRegistry
from kai.llm.claude_cli import ClaudeCliClient, cli_version, version_warning

EXIT_WORDS = {"quit", "exit", "q", "bye"}


def build_mail_source() -> MailSource:
    """`KAI_MAIL_SOURCE` = fake (défaut) ou graph (boîte de TEST, ADR 0003)."""
    kind = os.environ.get("KAI_MAIL_SOURCE", "fake")
    if kind == "fake":
        return FakeMailSource()
    if kind == "graph":
        # Import local : la fausse source (tests, évaluation) ne dépend pas de MSAL.
        from kai.capabilities.mail.sources.graph import GraphMailSource
        from kai.capabilities.mail.sources.graph_auth import (
            MsalTokenProvider,
            build_app,
        )

        client_id = os.environ.get("KAI_GRAPH_CLIENT_ID")
        if not client_id:
            sys.exit("KAI_GRAPH_CLIENT_ID manquant (voir .env.example).")
        provider = MsalTokenProvider(build_app(client_id))
        if not provider.is_logged_in():
            print("Pas encore connecté à la boîte de test : lance « uv run kai-login ».\n")
        return GraphMailSource(provider)
    sys.exit(f"KAI_MAIL_SOURCE inconnu : {kind!r} (valeurs : fake, graph).")


def build_kai() -> Kai:
    # Un modèle par rôle (ADR 0013) : Haiku pour le cerveau, qui ne lit jamais de contenu
    # non fiable ; le modèle par défaut pour le sous-agent Mail, qui lit les mails.
    brain = ClaudeCliClient(model=os.environ.get("KAI_BRAIN_MODEL") or "haiku")
    mail = ClaudeCliClient(model=os.environ.get("KAI_MAIL_MODEL") or None)
    registry = CapabilityRegistry()
    objects = ObjectStore()  # table de la session, partagée entre Kai et les capacités
    source = build_mail_source()
    registry.register(MailSearch(source=source, objects=objects))
    registry.register(MailShow(objects=objects))
    registry.register(MailSummarize(source=source, llm=mail, objects=objects))
    registry.register(MailAsk(source=source, llm=mail, objects=objects))
    return Kai(brain, registry, objects=objects)


def _setup_logging() -> Path:
    # Hors du dépôt (synchronisé par OneDrive, lu par les agents de code) : ADR 0009.
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    log_dir = Path(base) / "kai" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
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
    load_dotenv()  # configuration NON secrète uniquement (ADR 0009)
    log_file = _setup_logging()
    kai = build_kai()

    print("Kai — Knowledge Adaptive Intelligence")
    source = os.environ.get("KAI_MAIL_SOURCE", "fake")
    print(f"Boîte mail : DONNÉES DE TEST (source : {source}). Tape « quit » pour sortir.")
    print(f"Logs : {log_file}")
    warning = version_warning(cli_version())
    if warning:
        print(warning)
    print()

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
