"""Chat dans le terminal (ADR 0006) et point d'assemblage de Kai.

`build_kai` est le SEUL endroit qui connaît les implémentations concrètes (moteur, sources,
capacités). Ajouter une capacité = une ligne ici, le cœur ne change pas.
"""

import io
import json
import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from kai.capabilities.calendar.agent import build_calendar_agent
from kai.capabilities.calendar.sources.fake import FakeCalendarSource
from kai.capabilities.mail.agent import build_mail_agent
from kai.capabilities.mail.models import DraftWriter
from kai.capabilities.mail.read import MailReader
from kai.capabilities.mail.sources.fake import FakeDraftWriter, FakeMailSource
from kai.core.kai import Kai, TurnTrace
from kai.core.objects import ObjectStore
from kai.core.registry import CapabilityRegistry
from kai.core.safety import sanitize_display
from kai.llm.claude_cli import ClaudeCliClient, cli_version, version_warning

EXIT_WORDS = {"quit", "exit", "q", "bye"}


def build_mail_source() -> MailReader:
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


def build_graph_writer() -> DraftWriter | None:
    """Brouillons dans la vraie boîte de TEST : application « kai-write » distincte, cache
    distinct (ADR 0016 Q3, ADR 0019). Sans elle, l'agent mail lit seulement."""
    from kai.capabilities.mail.sources.graph_auth import (
        WRITE_SCOPES,
        MsalTokenProvider,
        build_app,
        default_cache_path,
        write_client_id,
    )
    from kai.capabilities.mail.sources.graph_write import GraphDraftWriter

    client_id = write_client_id()
    if client_id is None:
        print("Brouillons désactivés : KAI_GRAPH_WRITE_CLIENT_ID absent (voir .env.example).\n")
        return None
    provider = MsalTokenProvider(
        build_app(client_id, default_cache_path(write=True)), scopes=WRITE_SCOPES
    )
    if not provider.is_logged_in():
        print(
            "Brouillons : pas encore connecté à kai-write : lance « uv run kai-login --write ».\n"
        )
    return GraphDraftWriter(provider)


def build_kai() -> tuple[Kai, list[ClaudeCliClient]]:
    """Kai, et les clients LLM dont il faut relancer la réserve après chaque réponse (D34)."""
    # Un modèle par rôle (ADR 0013, 0021) : Haiku pour le cerveau, qui ne fait qu'aiguiller ;
    # Sonnet pour l'agent mail, qui agit (évaluation : Haiku annonçait des brouillons jamais
    # créés ; décision d'Hamza du 2026-12-11).
    # D34 : processus pré-démarrés (1 pour le cerveau, 2 pour l'agent, qui enchaîne lire
    # puis écrire dans le même message).
    brain = ClaudeCliClient(model=os.environ.get("KAI_BRAIN_MODEL") or "haiku", warm=1)
    agent = ClaudeCliClient(model=os.environ.get("KAI_AGENT_MODEL") or "sonnet", warm=2)
    objects = ObjectStore()  # table de la session, partagée entre Kai et les capacités
    source = build_mail_source()
    # Brouillons : sur la fausse boîte seulement, avec un écrivain en mémoire, tant que
    # l'application d'écriture « kai-write » n'est pas branchée (ADR 0019).
    writer = FakeDraftWriter() if isinstance(source, FakeMailSource) else build_graph_writer()
    mail_agent = build_mail_agent(source, objects, llm=agent, writer=writer)
    # Agenda (ADR 0023) : faux agenda en attendant les vraies sources (D36). Son propre
    # client, un seul processus en réserve (un appel par message le plus souvent).
    agenda_llm = ClaudeCliClient(model=os.environ.get("KAI_AGENT_MODEL") or "sonnet", warm=1)
    agenda_agent = build_calendar_agent(FakeCalendarSource(), objects, agenda_llm)
    # ADR 0021, Q5 : le cerveau n'a plus de capacité mail ; il passe la main à l'agent.
    agents = [mail_agent, agenda_agent]
    return Kai(brain, CapabilityRegistry(), objects=objects, agents=agents), [
        brain,
        agent,
        agenda_llm,
    ]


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


DIM, RESET = "\x1b[2m", "\x1b[0m"


def render_trace(trace: TurnTrace) -> str:
    """Mode /debug : ce que le cerveau a vu, ce qu'il a décidé, ce que le code a fait.

    Sûr par construction : le cerveau ne reçoit jamais le contenu des mails (règle 2), donc
    ce qu'il a vu peut être montré tel quel.
    """
    if trace.handled_by_code:
        lines = [
            "┄┄┄ debug ┄┄┄",
            f"LU PAR LE CODE, SANS LE CERVEAU : {trace.handled_by_code}"
            + (f" ({trace.capability})" if trace.capability else ""),
            "APPELS AU LLM : 0",
            "┄┄┄┄┄┄┄┄┄┄┄┄┄",
        ]
        return DIM + "\n".join(lines) + RESET
    decision = json.dumps(trace.decision, ensure_ascii=False) if trace.decision else "(aucune)"
    if trace.brain_prompt:
        lines = [
            "┄┄┄ debug ┄┄┄",
            "CE QUE LE CERVEAU A VU (identifiants et faits, jamais le contenu des mails) :",
            sanitize_display(trace.brain_prompt),
            "",
            f"SA DÉCISION : {sanitize_display(decision)}",
        ]
    else:
        lines = ["┄┄┄ debug ┄┄┄", "LE CERVEAU N'A PAS ÉTÉ APPELÉ (un agent écoutait)."]
    if trace.agent:
        # Les décisions d'un agent peuvent contenir du contenu de mail : elles ne sont
        # montrées qu'à Hamza, jamais au cerveau.
        lines.append(f"AGENT {trace.agent} : {len(trace.agent_steps)} étape(s)")
        lines += [
            f"  {i}. {sanitize_display(json.dumps(step, ensure_ascii=False))}"
            for i, step in enumerate(trace.agent_steps, 1)
        ]
    if trace.capability and not trace.agent:
        subagent = trace.nature == "subagent"
        calls = 1 + subagent + trace.phrase
        detail = (
            "cerveau"
            + (" + sous-agent" if subagent else "")
            + (" + phrase" if trace.phrase else "")
        )
        params = json.dumps(trace.params, ensure_ascii=False)
        error = f", erreur {trace.error}" if trace.error else ""
        lines += [
            f"LE CODE : {trace.capability} ({trace.nature}), paramètres validés {params}{error}",
            f"APPELS AU LLM : {calls} ({detail})",
        ]
        if trace.verdict:
            lines.append(f"POLITIQUE DU CŒUR : {trace.verdict}")
    timings = " · ".join(f"{name} {seconds:.1f} s" for name, seconds in trace.timings.items())
    lines += [f"DURÉES : {timings}", "┄┄┄┄┄┄┄┄┄┄┄┄┄"]
    return DIM + "\n".join(lines) + RESET


def main() -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    if isinstance(sys.stdin, io.TextIOWrapper) and not sys.stdin.isatty():
        sys.stdin.reconfigure(encoding="utf-8")  # texte envoyé par un tube (tests, scripts)
    load_dotenv()  # configuration NON secrète uniquement (ADR 0009)
    log_file = _setup_logging()
    kai, warm_clients = build_kai()

    print("Kai — Knowledge Adaptive Intelligence")
    source = os.environ.get("KAI_MAIL_SOURCE", "fake")
    print(f"Boîte mail : DONNÉES DE TEST (source : {source}). Tape « quit » pour sortir.")
    print(f"Logs : {log_file} · « /debug » : voir ce que voit le cerveau")
    warning = version_warning(cli_version())
    if warning:
        print(warning)
    print()

    debug = False
    while True:
        try:
            listener = "" if kai.mode is None else f" (agent {kai.mode})"
            message = input(f"toi{listener} > ").strip()
        except EOFError, KeyboardInterrupt:
            print()
            break
        if not message:
            continue
        if message.lower() in EXIT_WORDS:
            break
        if message.lower() == "/debug":
            debug = not debug
            print(f"Mode transparence {'activé' if debug else 'désactivé'}.\n")
            continue
        print("Kai réfléchit…", flush=True)
        reply = kai.handle(message)
        if debug:
            print(render_trace(kai.last_trace))
        speaker = f"Kai·{reply.agent}" if reply.agent else "Kai"
        print(f"\n{speaker} > {reply.text}\n", flush=True)
        # D34 : les processus de réserve démarrent pendant qu'Hamza lit, pas avant.
        for client in warm_clients:
            client.refill()


if __name__ == "__main__":
    main()
