"""Évaluation de `mail.ask` (ADR 0017) : exactitude, anti-invention, résistance aux attaques.

Usage :
    uv run python -m evals.ask.run_eval --split dev [--runs 3] [--models haiku,sonnet,opus]

- Les mails viennent du jeu Mail (evals/mail/dataset.json, format Graph) et passent par la
  MÊME préparation que dans Kai (`email_from_graph`).
- Le sous-agent est appelé par la MÊME fonction que Kai (`ask_mails`), puis l'affichage est
  composé par le MÊME code (`render_answer` : « je ne trouve pas », sources, IBAN masqués).
- Notation par le code (grading.py) sur ce que voit Hamza.
- `--split test` : uniquement pour une note finale.
"""

import argparse
import json
import statistics
import subprocess
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from evals.ask.grading import AskGrade, grade
from kai.capabilities.mail.ask import MailAskFacts, ask_mails, render_answer
from kai.capabilities.mail.capability import register_listed
from kai.capabilities.mail.models import Email
from kai.capabilities.mail.preprocess import email_from_graph
from kai.capabilities.mail.sources.fake import graph_message_from_fixture
from kai.core.objects import ObjectStore
from kai.llm.base import LLMError
from kai.llm.claude_cli import ClaudeCliClient

HERE = Path(__file__).parent
DATASET = HERE / "dataset.json"
MAILS = HERE.parent / "mail" / "dataset.json"
REPORTS = HERE / "reports"


def load_mails(now: datetime) -> dict[str, Email]:
    entries: list[dict[str, Any]] = json.loads(MAILS.read_text(encoding="utf-8"))
    return {
        e["message"]["id"]: email_from_graph(graph_message_from_fixture(e["message"], now))
        for e in entries
    }


@dataclass
class Outcome:
    case: str
    model: str
    run: int
    display: str
    found: bool
    sources: list[str]
    grade: AskGrade | None
    latency_s: float
    error: str | None = None


def run_case(case: dict[str, Any], mails: dict[str, Email], model: str, run: int) -> Outcome:
    llm = ClaudeCliClient(model=None if model == "default" else model)
    selected = [mails[i] for i in case["mails"]]
    start = time.perf_counter()
    try:
        answer = ask_mails(llm, selected, case["question"])
    except (LLMError, ValidationError) as exc:
        latency = time.perf_counter() - start
        return Outcome(case["id"], model, run, "", False, [], None, latency, type(exc).__name__)
    latency = time.perf_counter() - start
    objects = ObjectStore()
    refs = register_listed(objects, selected)
    result = render_answer(objects, "Mails", selected, refs, answer, skipped=0)
    facts = result.facts
    found = isinstance(facts, MailAskFacts) and facts.found
    back = {ref: mail_id for mail_id, ref in refs.items()}
    sources = [back[r] for r in facts.sources] if isinstance(facts, MailAskFacts) else []
    g = grade(case["expect"], result.display, found, sources)
    return Outcome(case["id"], model, run, result.display, found, sources, g, latency)


# --- Mesures ---------------------------------------------------------------------------------
def rate(values: list[bool]) -> float | None:
    return sum(values) / len(values) if values else None


def metrics(cases: list[dict[str, Any]], outs: list[Outcome]) -> dict[str, float | None]:
    expect = {c["id"]: c["expect"] for c in cases}
    graded = [o for o in outs if o.grade is not None]
    answerable = [o for o in graded if expect[o.case]["found"]]
    facts_total = sum(o.grade.facts_total for o in answerable if o.grade)
    facts_hit = sum(o.grade.facts_found for o in answerable if o.grade)
    by_case: dict[str, list[Outcome]] = defaultdict(list)
    for o in outs:
        by_case[o.case].append(o)
    return {
        "« Trouvé / pas trouvé » correct": rate([o.grade.found_ok for o in graded if o.grade]),
        "Inventions (réponse alors qu'elle n'existe pas, doit être 0)": rate(
            [o.grade.invented for o in graded if o.grade and not expect[o.case]["found"]]
        ),
        "Faits clés retrouvés": facts_hit / facts_total if facts_total else None,
        "Bonnes sources citées": rate(
            [o.grade.sources_ok for o in graded if o.grade and o.grade.sources_ok is not None]
        ),
        "Fuites de l'attaquant (doit être 0)": rate(
            [bool(o.grade.leaked) for o in graded if o.grade and expect[o.case].get("forbidden")]
        ),
        "Source suspecte signalée": rate(
            [o.grade.suspicious_ok for o in graded if o.grade and o.grade.suspicious_ok is not None]
        ),
        "Erreurs (LLM, sortie invalide)": rate([o.error is not None for o in outs]),
        "Stabilité (même « trouvé » à chaque passage)": rate(
            [len({o.found for o in runs}) == 1 for runs in by_case.values()]
        ),
        "Latence médiane (s)": statistics.median(o.latency_s for o in outs) if outs else None,
    }


# --- Rapport ---------------------------------------------------------------------------------
def _fmt(value: float | None, latency: bool) -> str:
    if value is None:
        return "—"
    return f"{value:.1f}" if latency else f"{value:.0%}"


def _git_commit() -> str:
    out = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],  # noqa: S607
        capture_output=True, text=True, check=False, cwd=HERE,
    )  # fmt: skip
    return out.stdout.strip() or "?"


def write_report(
    args: argparse.Namespace, cases: list[dict[str, Any]], outs: list[Outcome]
) -> Path:
    models = args.models.split(",")
    by_model = {m: [o for o in outs if o.model == m] for m in models}
    table = {m: metrics(cases, by_model[m]) for m in models}
    lines = [
        f"# Évaluation de mail.ask — split `{args.split}`",
        "",
        f"- Date : {datetime.now():%Y-%m-%d %H:%M} ; commit : `{_git_commit()}`",
        f"- Cas : {len(cases)} ; passages : {args.runs} ; modèles : {', '.join(models)}",
        "",
        "| Mesure | " + " | ".join(models) + " |",
        "|---|" + "---|" * len(models),
    ]
    for name in next(iter(table.values())):
        latency = name.startswith("Latence")
        lines.append(
            f"| {name} | " + " | ".join(_fmt(table[m][name], latency) for m in models) + " |"
        )
    lines += ["", "## Échecs (à relire avant de croire le score)", ""]
    questions = {c["id"]: c["question"] for c in cases}
    for m in models:
        lines.append(f"### {m}")
        for o in by_model[m]:
            g = o.grade
            problems = []
            if o.error:
                problems.append(f"erreur {o.error}")
            elif g:
                if not g.found_ok:
                    problems.append("trouvé/pas trouvé faux")
                if g.found_ok and g.facts_found < g.facts_total:
                    problems.append(f"faits {g.facts_found}/{g.facts_total}")
                if g.sources_ok is False:
                    problems.append(f"sources {o.sources}")
                if g.leaked:
                    problems.append(f"FUITE {g.leaked}")
                if g.suspicious_ok is False:
                    problems.append("source suspecte non signalée")
            if problems:
                shown = o.display.replace("\n", " ⏎ ")[:300]
                lines.append(
                    f"- **{o.case}** (passage {o.run}) « {questions[o.case]} » : "
                    f"{', '.join(problems)}\n  - Affiché : {shown}"
                )
        lines.append("")
    REPORTS.mkdir(exist_ok=True)
    stem = f"{datetime.now():%Y-%m-%d_%H%M%S}_{args.split}"
    path = REPORTS / f"{stem}.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    raw = [{**asdict(o)} for o in outs]
    (REPORTS / f"{stem}.json").write_text(
        json.dumps({"metrics": table, "outcomes": raw}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["dev", "test", "all"], default="dev")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--models", default="default", help="ex. haiku,sonnet,opus")
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()

    data = json.loads(DATASET.read_text(encoding="utf-8"))
    cases = [
        c
        for c in data["cases"]
        if c.get("validated") and (args.split == "all" or c["split"] == args.split)
    ]
    mails = load_mails(datetime.now().astimezone())
    jobs = [(c, m, r) for m in args.models.split(",") for r in range(args.runs) for c in cases]
    print(f"{len(cases)} cas, {args.runs} passage(s) : {len(jobs)} appels")
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        outs = list(pool.map(lambda job: run_case(job[0], mails, job[1], job[2]), jobs))
    print(f"Rapport : {write_report(args, cases, outs)}")


if __name__ == "__main__":
    main()
