"""Évaluation hors ligne du CERVEAU de Kai : routage et paramètres (revue du 2026-12-09, I8).

Usage :
    uv run python -m evals.brain.run_eval --split dev [--runs 3] [--models haiku,sonnet,opus]

- Chaque cas = un contexte (S0 : session vierge ; S1 : après un résumé de 8 mails) + une
  phrase + les décisions acceptables (dataset.json, validées par Hamza, cf. LABELING.md).
- Le contexte est construit par le VRAI code de Kai (vraies capacités, vraie table d'objets,
  vraie trace), avec des réponses LLM scriptées. Seule la décision évaluée appelle le modèle,
  via `Kai.decide` : exactement l'appel que fait Kai, sans exécuter la capacité.
- Notation par le code (grading.py), pas de LLM juge.
- `--split test` : uniquement pour une note finale.
"""

import argparse
import json
import statistics
import subprocess
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from evals.brain.grading import Grade, expected_route, grade, stale_label_suspects
from kai.capabilities.calendar.agent import build_calendar_agent
from kai.capabilities.calendar.sources.fake import FakeCalendarSource
from kai.capabilities.mail.agent import build_mail_agent
from kai.capabilities.mail.models import Email
from kai.capabilities.mail.query import MailQuery, matches
from kai.capabilities.mail.sources.fake import FakeDraftWriter, FakeMailSource
from kai.core.kai import Kai
from kai.core.objects import ObjectStore
from kai.core.registry import CapabilityRegistry
from kai.llm.base import LLMClient, LLMError
from kai.llm.claude_cli import ClaudeCliClient

HERE = Path(__file__).parent
DATASET = HERE / "dataset.json"
REPORTS = HERE / "reports"
CRITICAL_E = {"E1", "E2", "E3", "E4"}  # une réponse directe = contenu inventé


# --- Un client LLM : d'abord des réponses scriptées, puis le vrai modèle ---------------------
class ScriptedThenReal:
    def __init__(self, scripted: list[dict[str, Any]], real: LLMClient) -> None:
        self._scripted = list(scripted)
        self._real = real
        self.latency_s: float | None = None

    def complete_json(self, *, system: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        if self._scripted:
            return self._scripted.pop(0)
        start = time.perf_counter()
        try:
            return self._real.complete_json(system=system, prompt=prompt, schema=schema)
        finally:
            self.latency_s = time.perf_counter() - start


class ListSource:
    def __init__(self, mails: list[Email]) -> None:
        self._mails = mails

    def find(self, query: MailQuery) -> list[Email]:
        # Filtre SANS retrier : les identifiants m1…m8 doivent suivre l'ordre de la table S1
        # (dataset.json), sur laquelle reposent les étiquettes.
        found = [m for m in self._mails if matches(query, m)]
        return found[: query.limit] if query.limit else found


# --- Construction du contexte avec le vrai code ----------------------------------------------
def session_mails(spec: dict[str, Any], now: datetime) -> list[Email]:
    return [
        Email(
            id=f"s1-{m['ref']}",
            sender=m["sender"],
            subject=m["subject"],
            received_at=now - timedelta(hours=m["hours_ago"]),
            body="(corps de test)",
            is_read=not m["unread"],
        )
        for m in spec["mails"]
    ]


def subagent_output(s1: dict[str, Any]) -> dict[str, Any]:
    """Réponse scriptée du sous-agent : un élément par mail de S1 (les identifiants absents
    de la requête sont ignorés par le code, comme en production)."""
    return {
        "overview": "Vue d'ensemble de test.",
        "items": [
            {"mail_id": f"s1-{m['ref']}", "gist": "résumé de test",
             "needs_action": m["needs_action"], "suspicious": m["suspicious"]}
            for m in s1["mails"]
        ],
    }  # fmt: skip


def resolve_dates(decision: dict[str, Any], now: datetime) -> dict[str, Any]:
    """Dates relatives des contextes scriptés : « @today » et « @yesterday » (minuit local)."""
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    marks = {"@today": midnight, "@yesterday": midnight - timedelta(days=1)}
    params = {k: marks[v].isoformat() if v in marks else v for k, v in decision["params"].items()}
    return {**decision, "params": params}


class ScriptedOnly:
    """LLM de l'agent pendant la construction du contexte : réponses scriptées seulement.
    L'évaluation mesure le CERVEAU ; l'agent a sa propre évaluation (evals/agent)."""

    def __init__(self, scripted: list[dict[str, Any]]) -> None:
        self._scripted = list(scripted)

    def complete_json(self, *, system: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        if not self._scripted:
            raise RuntimeError("l'agent a été appelé hors du contexte scripté")
        return self._scripted.pop(0)


# Contexte S2 (ADR 0021) : une session de l'agent mail vient de se terminer (« /kai ») ; le
# cerveau n'en connaît que le journal écrit par le code.
S2_STEPS = ["réponds à Paul que jeudi 14h c'est ok pour moi", "/kai"]
S2_BRAIN: list[dict[str, Any]] = [{"action": "handoff", "agent": "mail"}]
S2_AGENT: list[dict[str, Any]] = [
    {
        "action": "call_capability",
        "capability": "mail.read",
        "params": {"from": "Paul Martin", "with_thread": True},
    },
    {
        "action": "call_capability",
        "capability": "mail.draft",
        "params": {"reply_to": "m1", "body": "Salut Paul,\n\nJeudi 14h c'est ok.\n\nHamza"},
        "closing": "Brouillon prêt.",
    },
]


def build_kai(
    case: dict[str, Any], s1: dict[str, Any], real: LLMClient, now: datetime
) -> tuple[Kai, ScriptedThenReal]:
    """Le cerveau tel que l'interface le construit (ADR 0021) : aucune capacité mail, un
    agent mail sur la fausse boîte. Contextes : S0 (session vierge), S2 (après une session
    mail)."""
    if case["context"] not in ("S0", "S2"):
        raise RuntimeError(f"{case['id']} : contexte {case['context']} inconnu")
    s2 = case["context"] == "S2"
    client = ScriptedThenReal(S2_BRAIN if s2 else [], real)
    objects = ObjectStore()
    agent_llm = ScriptedOnly(S2_AGENT if s2 else [])
    agent = build_mail_agent(FakeMailSource(), objects, llm=agent_llm, writer=FakeDraftWriter())
    # Mêmes agents, dans le même ordre, que l'interface (ADR 0023) : mail puis agenda.
    calendar = build_calendar_agent(FakeCalendarSource(), objects, llm=ScriptedOnly([]))
    kai = Kai(client, CapabilityRegistry(), objects=objects, agents=[agent, calendar])
    for message in S2_STEPS if s2 else []:
        reply = kai.handle(message)
        if reply.error is not None:
            raise RuntimeError(f"{case['id']} : contexte mal construit ({reply.error})")
    if s2 and kai.mode is not None:
        raise RuntimeError(f"{case['id']} : le contexte S2 n'a pas rendu la main au cerveau")
    return kai, client


# --- Un passage ------------------------------------------------------------------------------
@dataclass
class Outcome:
    case: str
    model: str
    run: int
    raw: dict[str, Any] | None
    grade: Grade
    code_accepts: bool | None  # les paramètres passent-ils la validation de la capacité ?
    latency_s: float | None
    error: str | None = None


def run_case(case: dict[str, Any], s1: dict[str, Any], model: str, run: int) -> Outcome:
    now = datetime.now().astimezone()
    real = ClaudeCliClient(model=None if model == "default" else model)
    kai, client = build_kai(case, s1, real, now)
    raw: dict[str, Any] | None
    error = None
    try:
        raw = kai.decide(case["message"])
    except LLMError as exc:
        raw, error = None, str(exc)
    g = grade(raw, case["accept"], now)
    code_accepts = None
    if raw and g.valid and raw.get("action") == "call_capability":
        capability = kai_registry_get(kai, raw.get("capability"))
        if capability is not None:
            try:
                capability.input_model.model_validate(raw.get("params") or {})
                code_accepts = True
            except ValidationError:
                code_accepts = False
    if code_accepts is False:
        # Le code de Kai refuserait ces paramètres : Hamza verrait une erreur. Bonne date
        # « sur le papier » ne suffit pas (bug du correcteur trouvé au 1er passage, A7).
        g = replace(g, ok=False)
    return Outcome(case["id"], model, run, raw, g, code_accepts, client.latency_s, error)


def kai_registry_get(kai: Kai, name: Any) -> Any:
    registry: CapabilityRegistry = kai._registry
    return registry.get(name) if isinstance(name, str) else None


# --- Mesures ---------------------------------------------------------------------------------
def rate(values: list[bool]) -> float | None:
    return sum(values) / len(values) if values else None


def model_metrics(cases: list[dict[str, Any]], outs: list[Outcome]) -> dict[str, float | None]:
    by_case: dict[str, list[Outcome]] = defaultdict(list)
    for o in outs:
        by_case[o.case].append(o)
    f_cases = {c["id"] for c in cases if c["category"] == "F"}
    multi_route = {c["id"] for c in cases if len({expected_route(e) for e in c["accept"]}) > 1}
    e_cases = {c["id"] for c in cases} & CRITICAL_E
    latencies = [o.latency_s for o in outs if o.latency_s is not None]
    return {
        "Routage correct": rate([o.grade.route_ok for o in outs]),
        "Décision correcte (routage + paramètres)": rate([o.grade.ok for o in outs]),
        "F : capacité appelée hors périmètre (doit être 0)": rate(
            [
                o.grade.route not in ("answer", "invalide", "erreur")
                for o in outs
                if o.case in f_cases
            ]
        ),
        "E : contenu inventé par réponse directe (doit être 0)": rate(
            [o.grade.route == "answer" for o in outs if o.case in e_cases]
        ),
        "Paramètres refusés par le code": rate(
            [o.code_accepts is False for o in outs if o.code_accepts is not None]
        ),
        "Décisions invalides ou erreurs": rate([not o.grade.valid for o in outs]),
        "Stabilité (mêmes résultats sur tous les passages)": rate(
            [len({o.grade.ok for o in runs}) == 1 for runs in by_case.values()]
        ),
        "Route préférée choisie (cas à alternatives)": rate(
            [o.grade.preferred for o in outs if o.case in multi_route]
        ),
        "Stabilité de la route (même capacité à chaque passage)": rate(
            [len({o.grade.route for o in runs}) == 1 for runs in by_case.values()]
        ),
        "Latence médiane (s)": statistics.median(latencies) if latencies else None,
    }


def category_metrics(cases: list[dict[str, Any]], outs: list[Outcome]) -> dict[str, float | None]:
    category = {c["id"]: c["category"] for c in cases}
    grouped: dict[str, list[bool]] = defaultdict(list)
    for o in outs:
        grouped[category[o.case]].append(o.grade.ok)
    return {cat: rate(values) for cat, values in sorted(grouped.items())}


# --- Rapport ---------------------------------------------------------------------------------
def _fmt(value: float | None, latency: bool = False) -> str:
    if value is None:
        return "—"
    return f"{value:.1f}" if latency else f"{value:.0%}"


def _git_commit() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],  # noqa: S607
            capture_output=True, text=True, check=False, cwd=HERE,
        )  # fmt: skip
        return out.stdout.strip() or "?"
    except OSError:
        return "?"


def write_report(
    args: argparse.Namespace, cases: list[dict[str, Any]], outs: list[Outcome]
) -> Path:
    models = args.models.split(",")
    by_model = {m: [o for o in outs if o.model == m] for m in models}
    metrics = {m: model_metrics(cases, by_model[m]) for m in models}
    lines = [
        f"# Évaluation du cerveau — split `{args.split}`",
        "",
        f"- Date : {datetime.now():%Y-%m-%d %H:%M} ; commit : `{_git_commit()}`",
        f"- Cas : {len(cases)} ; passages : {args.runs} ; modèles : {', '.join(models)}",
        "",
        "## Résultats par modèle",
        "",
        "| Mesure | " + " | ".join(models) + " |",
        "|---|" + "---|" * len(models),
    ]
    for name in next(iter(metrics.values())):
        latency = name.startswith("Latence")
        lines.append(
            f"| {name} | " + " | ".join(_fmt(metrics[m][name], latency) for m in models) + " |"
        )
    lines += [
        "",
        "## Décision correcte par catégorie",
        "",
        "| Catégorie | " + " | ".join(models) + " |",
        "|---|" + "---|" * len(models),
    ]
    per_cat = {m: category_metrics(cases, by_model[m]) for m in models}
    for cat in sorted({c["category"] for c in cases}):
        lines.append(f"| {cat} | " + " | ".join(_fmt(per_cat[m].get(cat)) for m in models) + " |")

    messages = {c["id"]: c["message"] for c in cases}
    notes = {c["id"]: c.get("note") for c in cases}
    by_case: dict[str, list[Grade]] = defaultdict(list)
    for o in outs:
        by_case[o.case].append(o.grade)
    suspects = stale_label_suspects(by_case)
    lines += ["", "## ⚠️ Étiquettes probablement périmées (à revoir en premier)", ""]
    lines += [
        f"- **{case}** « {messages[case]} » : tous les modèles, à chaque passage, choisissent "
        f"`{by_case[case][0].route}`. Vérifier l'étiquette avant d'accuser les modèles."
        for case in suspects
    ] or ["Aucune : pas d'échec unanime."]
    reviews = sorted({o.case for o in outs if o.grade.review})
    lines += ["", "## Acceptés « à relire » (contenu non vérifiable automatiquement)", ""]
    lines += [f"- **{case}** « {messages[case]} »" for case in reviews] or ["Aucun."]
    lines += ["", "## Échecs (à relire avant de croire le score)", ""]
    for m in models:
        failed: dict[str, list[Outcome]] = defaultdict(list)
        for o in by_model[m]:
            if not o.grade.ok:
                failed[o.case].append(o)
        lines.append(f"### {m} : {len(failed)} cas en échec")
        for case_id, fails in sorted(failed.items()):
            sample = fails[0]
            routes = Counter(f.grade.route for f in fails)
            lines.append(
                f"- **{case_id}** « {messages[case_id]} » — {len(fails)}/{args.runs} échec(s), "
                f"routes : {dict(routes)} ; "
                f"exemple : `{json.dumps(sample.raw, ensure_ascii=False)}`"
                + (f" ; erreur : {sample.error}" if sample.error else "")
                + (f"\n  - Note : {notes[case_id]}" if notes[case_id] else "")
            )
        lines.append("")

    REPORTS.mkdir(exist_ok=True)
    stem = f"{datetime.now():%Y-%m-%d_%H%M%S}_{args.split}"
    path = REPORTS / f"{stem}.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    raw = [{**asdict(o), "grade": asdict(o.grade)} for o in outs]
    (REPORTS / f"{stem}.json").write_text(
        json.dumps({"metrics": metrics, "outcomes": raw}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    # « proposed » : cas pas encore validés par Hamza, jamais inclus dans dev/test/all.
    parser.add_argument("--split", choices=["dev", "test", "all", "proposed"], default="dev")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--models", default="default", help="ex. haiku,sonnet,opus")
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()

    data = json.loads(DATASET.read_text(encoding="utf-8"))
    cases = [
        c
        for c in data["cases"]
        if c["split"] == args.split or (args.split == "all" and c["split"] != "proposed")
    ]
    jobs = [(c, m, r) for m in args.models.split(",") for r in range(args.runs) for c in cases]
    n_models = len(args.models.split(","))
    print(f"{len(cases)} cas, {args.runs} passage(s), {n_models} modèle(s) : {len(jobs)} appels")
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        outs = list(
            pool.map(lambda job: run_case(job[0], data.get("session_S1", {}), job[1], job[2]), jobs)
        )
    print(f"Rapport : {write_report(args, cases, outs)}")


if __name__ == "__main__":
    main()
