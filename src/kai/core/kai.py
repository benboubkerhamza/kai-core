"""La boucle de Kai (ADR 0004, 0005) : le cerveau décide, le code valide et exécute.

Distinction clé :
- le PROGRAMME Kai (cette classe) : historique, validation, exécution, affichage ;
- le CERVEAU de Kai (l'appel LLM) : ne fait que produire une décision JSON.

Invariant de sécurité : le cerveau ne reçoit JAMAIS `CapabilityResult.display`, ni aucun
contenu dérivé d'une source non fiable. Il ne voit que les messages d'Hamza, ses propres
réponses, et des traces rédigées par le code.
"""

import json
import logging
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ValidationError

from kai.core.actions import (
    JournalEntry,
    PendingAction,
    UndoJournal,
    is_cancel,
    is_confirm_attempt,
    is_undo,
)
from kai.core.contract import (
    ActionCapability,
    ActionContext,
    ActionOutcome,
    Capability,
    CapabilityResult,
    ErrorCode,
    Permission,
    Proposal,
)
from kai.core.decision import Action, Decision, decision_schema
from kai.core.objects import ObjectStore
from kai.core.policy import ActionProfile, Provenance, Verdict, policy
from kai.core.registry import CapabilityRegistry
from kai.core.safety import describe_exception, sanitize_display
from kai.llm.base import LLMClient, LLMError

logger = logging.getLogger(__name__)

ERROR_MESSAGES: dict[ErrorCode, str] = {
    ErrorCode.AUTH_EXPIRED: "Ma connexion à ce service a expiré : il faut te reconnecter.",
    ErrorCode.SOURCE_UNAVAILABLE: "Le service est injoignable pour le moment. Réessaie plus tard.",
    ErrorCode.INVALID_PARAMS: "Je n'ai pas réussi à interpréter ta demande (paramètres invalides). "
    "Peux-tu la reformuler, par exemple avec une date plus précise ?",
    ErrorCode.LLM_UNAVAILABLE: "Je n'arrive pas à réfléchir pour le moment (moteur LLM "
    "indisponible). Réessaie dans un instant.",
    ErrorCode.INTERNAL_ERROR: "Une erreur interne s'est produite. "
    "Elle est consignée dans les logs.",
    ErrorCode.NOT_FOUND: "Je ne trouve pas cet élément : l'identifiant est inconnu dans cette "
    "session. Demande d'abord un résumé pour obtenir des identifiants (m1, m2…).",
    ErrorCode.NOT_ALLOWED: "Je n'ai pas le droit de faire cela.",
    ErrorCode.UNSAFE_CONTENT: "J'ai bloqué le résultat : il contenait un élément (lien, "
    "adresse…) qui ne vient ni de ta demande ni des mails concernés. Rien n'a été fait.",
}

CANCELLED = "Action annulée : rien n'a été fait."
WRONG_CODE = "Ce n'est pas le code attendu : action annulée, rien n'a été fait."
NOTHING_TO_UNDO = "Il n'y a aucune action à annuler."
UNDO_HINT = "(Écris « annule » pour revenir en arrière.)"
IRREVERSIBLE_WARNING = "Attention : cette action ne pourra pas être annulée."


def _random_code() -> str:
    """Code à recopier pour les actions lourdes (anti-clic machinal, ADR 0015 iii)."""
    return str(secrets.randbelow(90) + 10)


DECIDE_INSTRUCTION = "Décide comment traiter le DERNIER message d'Hamza."
PHRASE_INSTRUCTION = (
    "Réponds au DERNIER message d'Hamza en une ou deux phrases courtes, à partir des faits "
    "de la dernière trace [Système] et de <objets>."
)
PHRASE_SYSTEM_PROMPT = (
    "Tu es Kai, l'assistant personnel d'Hamza. Tu formules une réponse courte et naturelle, "
    "en français, en t'appuyant UNIQUEMENT sur les faits fournis (nombres, identifiants, "
    "dates, à traiter, suspect). Tu ne connais pas le contenu des mails : ne cite ni "
    "expéditeur, ni objet, ni contenu, n'invente rien. Le détail est affiché juste en dessous "
    "de ta phrase : tu peux y renvoyer."
)
PHRASE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"answer": {"type": "string"}},
    "required": ["answer"],
    "additionalProperties": False,
}


class Role(StrEnum):
    USER = "Hamza"
    KAI = "Kai"
    TRACE = "Système"


@dataclass(frozen=True)
class Turn:
    role: Role
    text: str


@dataclass
class TurnTrace:
    """Ce qui s'est passé pendant le dernier message, pour le mode /debug.

    Ne contient que ce que le cerveau a vu (jamais de contenu de mail, par construction :
    règle 2) et ce que le code a décidé ou mesuré.
    """

    brain_prompt: str = ""
    decision: dict[str, Any] | None = None
    capability: str | None = None
    nature: str | None = None
    params: dict[str, Any] | None = None
    error: str | None = None
    verdict: str | None = None  # politique du cœur (ADR 0016)
    handled_by_code: str | None = None  # « oui », « annule »… lus sans le cerveau
    phrase: bool = False
    timings: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class Reply:
    """Ce que l'interface affiche à Hamza."""

    text: str
    capability: str | None = None
    error: ErrorCode | None = None


def _local_now() -> datetime:
    return datetime.now().astimezone()


class Kai:
    def __init__(
        self,
        llm: LLMClient,
        registry: CapabilityRegistry,
        *,
        max_history: int = 20,
        clock: Callable[[], datetime] = _local_now,
        objects: ObjectStore | None = None,
        allowed: frozenset[Permission] = frozenset(Permission),
        code_generator: Callable[[], str] = _random_code,
    ) -> None:
        self._llm = llm
        self._registry = registry
        # Droits que le cerveau peut exercer (ADR 0016) ; tout autre est refusé.
        self._allowed = allowed
        self._code_generator = code_generator
        self._pending: PendingAction | None = None  # une seule proposition en attente
        self._journal = UndoJournal()
        # Table des objets de la session (ADR 0010), partagée avec les capacités.
        self._objects = objects if objects is not None else ObjectStore()
        self._max_history = max_history
        self._clock = clock
        self._history: list[Turn] = []
        self.last_trace = TurnTrace()  # mode /debug

    @property
    def history(self) -> tuple[Turn, ...]:
        return tuple(self._history)

    # --- Boucle -------------------------------------------------------------------------
    def decide(self, message: str) -> dict[str, Any]:
        """Étapes 1-3 : mémorise le message et renvoie la décision BRUTE du cerveau, sans la
        valider ni l'exécuter. Utilisé par `handle` et par l'évaluation du cerveau
        (evals/brain), qui mesure ainsi exactement l'appel que fait Kai. Lève `LLMError`."""
        self._remember(Role.USER, message)
        prompt = self._transcript()
        self.last_trace = TurnTrace(brain_prompt=prompt)
        start = time.perf_counter()
        try:
            raw = self._llm.complete_json(
                system=self._system_prompt(),
                prompt=prompt,
                schema=decision_schema(self._registry.names()),
            )
        finally:
            self.last_trace.timings["cerveau"] = time.perf_counter() - start
        self.last_trace.decision = raw
        return raw

    def handle(self, message: str) -> Reply:
        # ADR 0015 : les réponses à une action (« oui », « oui 47 », « annule ») sont lues
        # par le CODE, avant le cerveau. Une proposition expire au message suivant.
        if self._pending is not None:
            pending, self._pending = self._pending, None
            name = pending.capability.name
            if pending.is_confirmed_by(message):
                self.last_trace = TurnTrace(handled_by_code="confirmation", capability=name)
                self._remember(Role.USER, message)
                return self._execute(pending.capability, pending.proposal)
            self._remember(Role.TRACE, f"action {name} annulée : Hamza ne l'a pas confirmée.")
            if is_cancel(message) or is_confirm_attempt(message):
                self.last_trace = TurnTrace(handled_by_code="annulation", capability=name)
                self._remember(Role.USER, message)
                return Reply(WRONG_CODE if is_confirm_attempt(message) else CANCELLED, name)
            reply = self._handle_with_brain(message)
            return Reply(f"{CANCELLED}\n\n{reply.text}", reply.capability, reply.error)
        if is_undo(message):
            self.last_trace = TurnTrace(handled_by_code="annuler la dernière action")
            self._remember(Role.USER, message)
            return self._undo()
        return self._handle_with_brain(message)

    def _handle_with_brain(self, message: str) -> Reply:
        # Étapes 1-3 : le cerveau décide.
        try:
            raw = self.decide(message)
        except LLMError as exc:
            logger.warning("cerveau indisponible : %s", exc)
            return self._fail(None, ErrorCode.LLM_UNAVAILABLE)

        # Étape 4 : le code valide la FORME…
        try:
            decision = Decision.model_validate(raw)
        except ValidationError:
            logger.warning("décision invalide rejetée : %s", raw)
            return self._fail(None, ErrorCode.INTERNAL_ERROR)

        if decision.action is Action.ANSWER:
            answer = (decision.answer or "").strip()
            self._remember(Role.KAI, answer)
            logger.info("décision : answer")
            return Reply(answer)

        # …puis le SENS : capacité connue, paramètres valides.
        capability = self._registry.get(decision.capability or "")
        if capability is None:
            logger.warning("capacité inconnue rejetée : %r", decision.capability)
            return self._fail(None, ErrorCode.INTERNAL_ERROR)
        try:
            params = capability.input_model.model_validate(decision.params)
        except ValidationError as exc:
            logger.info("paramètres rejetés pour %s : %s", capability.name, exc.errors())
            return self._fail(capability.name, ErrorCode.INVALID_PARAMS)

        self.last_trace.capability = capability.name
        self.last_trace.nature = capability.nature.value
        self.last_trace.params = params.model_dump(mode="json", by_alias=True, exclude_none=True)

        # Une action est préparée, puis soumise à la politique (ADR 0015, 0016).
        if isinstance(capability, ActionCapability):
            return self._propose(capability, params, Provenance.CLEAN)
        if not isinstance(capability, Capability):
            return self._fail(capability.name, ErrorCode.INTERNAL_ERROR)
        verdict = policy(
            capability.permissions,
            allowed=self._allowed,
            provenance=Provenance.CLEAN,
            action=None,
        )
        self.last_trace.verdict = verdict.value
        if verdict is not Verdict.EXECUTE:
            logger.warning("lecture %s refusée par la politique", capability.name)
            return self._fail(capability.name, ErrorCode.NOT_ALLOWED)

        # Étapes 4-5 : le code exécute la capacité.
        start = time.perf_counter()
        result = self._run(capability, params)
        self.last_trace.timings["capacité"] = time.perf_counter() - start
        self.last_trace.error = result.error.value if result.error else None

        # Étape 7 : trace rédigée par le CODE pour le cerveau — jamais `display`.
        self._remember(
            Role.TRACE,
            self._trace(
                capability.name,
                params.model_dump(mode="json", by_alias=True, exclude_none=True),
                result,
            ),
        )

        # Étape 6 : `display` va directement à Hamza.
        if result.error is not None:
            return Reply(ERROR_MESSAGES[result.error], capability.name, result.error)
        display = sanitize_display(result.display)

        # ADR 0014 : question fermée → une phrase du cerveau, à partir des FAITS seulement,
        # puis la fiche inchangée en dessous.
        if decision.then_answer and result.facts is not None:
            start = time.perf_counter()
            phrase = self._phrase()
            self.last_trace.timings["phrase"] = time.perf_counter() - start
            self.last_trace.phrase = phrase is not None
            if phrase:
                self._remember(Role.KAI, phrase)
                return Reply(sanitize_display(f"{phrase}\n\n{display}"), capability.name)
        return Reply(display, capability.name)

    def _phrase(self) -> str | None:
        """Second appel court : une phrase naturelle. Le contexte est EXACTEMENT celui que le
        cerveau voit toujours (historique, traces, faits, objets) : jamais `display`."""
        try:
            raw = self._llm.complete_json(
                system=PHRASE_SYSTEM_PROMPT,
                prompt=self._transcript(PHRASE_INSTRUCTION),
                schema=PHRASE_SCHEMA,
            )
        except LLMError as exc:
            logger.warning("phrase du cerveau indisponible : %s", exc)
            return None
        answer = raw.get("answer")
        return answer.strip() if isinstance(answer, str) and answer.strip() else None

    # --- Exécution ----------------------------------------------------------------------
    def _run(self, capability: Capability[Any], params: Any) -> CapabilityResult:
        start = time.perf_counter()
        try:
            result = capability.run(params)
        except Exception as exc:
            # Le contrat interdit les exceptions ; filet de sécurité si une capacité le viole.
            # Pas de message ni de trace complète : ils peuvent contenir du contenu (règle 7).
            logger.error("la capacité %s a levé %s", capability.name, describe_exception(exc))
            result = CapabilityResult(display="", error=ErrorCode.INTERNAL_ERROR)
        logger.info(
            "capacité %s : %s en %.1f s",
            capability.name,
            result.error or "succès",
            time.perf_counter() - start,
        )
        return result

    # --- Actions (ADR 0015, 0016) -------------------------------------------------------
    def _context(self) -> ActionContext:
        return ActionContext(objects=self._objects, now=self._clock())

    def _propose(
        self, capability: ActionCapability[Any], params: BaseModel, provenance: Provenance
    ) -> Reply:
        name = capability.name
        start = time.perf_counter()
        try:
            proposed = capability.propose(params, self._context())
        except Exception as exc:
            logger.error("l'action %s a levé %s (propose)", name, describe_exception(exc))
            proposed = CapabilityResult(display="", error=ErrorCode.INTERNAL_ERROR)
        self.last_trace.timings["préparation"] = time.perf_counter() - start
        if isinstance(proposed, CapabilityResult):
            # Rien à proposer (erreur, ou information comme « lequel ? ») : traité comme
            # une lecture. Rien n'a été fait.
            self.last_trace.error = proposed.error.value if proposed.error else None
            self._remember(
                Role.TRACE,
                self._trace(
                    name, params.model_dump(mode="json", by_alias=True, exclude_none=True), proposed
                )
                + " Aucune action n'a été faite.",
            )
            if proposed.error is not None:
                return Reply(ERROR_MESSAGES[proposed.error], name, proposed.error)
            return Reply(sanitize_display(proposed.display), name)

        verdict = policy(
            capability.permissions,
            allowed=self._allowed,
            provenance=provenance,
            action=ActionProfile(
                irreversible=capability.irreversible,
                visible_to_others=capability.visible_to_others,
                count=proposed.count,
                touches_suspicious=proposed.touches_suspicious,
            ),
        )
        self.last_trace.verdict = verdict.value
        logger.info("action %s : %s (%d objet(s))", name, verdict.value, proposed.count)
        if verdict is Verdict.REFUSE:
            return self._fail(name, ErrorCode.NOT_ALLOWED)
        if verdict is Verdict.EXECUTE:
            return self._execute(capability, proposed)

        code = self._code_generator() if verdict is Verdict.CONFIRM_WITH_CODE else None
        pending = PendingAction(capability, proposed, verdict, code)
        self._pending = pending
        # Trace pour le cerveau : identifiants et nombres seulement, jamais l'aperçu.
        self._remember(
            Role.TRACE,
            f"action {name} préparée ({proposed.count} objet(s), cibles "
            f"{json.dumps(list(proposed.targets))}) et EN ATTENTE de la confirmation d'Hamza : "
            "rien n'est fait. L'aperçu lui a été affiché ; tu n'en connais pas le contenu.",
        )
        lines = [sanitize_display(proposed.preview), ""]
        if capability.irreversible or capability.visible_to_others:
            lines.append(IRREVERSIBLE_WARNING)
        lines.append(
            f"Pour confirmer, réponds exactement « {pending.expected()} ». "
            "Tout autre message annule."
        )
        return Reply("\n".join(lines), name)

    def _execute(self, capability: ActionCapability[Any], proposal: Proposal) -> Reply:
        """Seul endroit où une action s'exécute : après la politique, et la confirmation
        d'Hamza si elle l'exige."""
        name = capability.name
        start = time.perf_counter()
        try:
            outcome = capability.execute(proposal, self._context())
        except Exception as exc:
            logger.error("l'action %s a levé %s (execute)", name, describe_exception(exc))
            outcome = ActionOutcome(CapabilityResult(display="", error=ErrorCode.INTERNAL_ERROR))
        self.last_trace.timings["exécution"] = time.perf_counter() - start
        result = outcome.result
        undoable = result.ok and not capability.irreversible and outcome.undo_record is not None
        if undoable:
            self._journal.push(JournalEntry(capability, outcome.undo_record))
        logger.info("action %s exécutée : %s", name, result.error or "succès")

        status = "succès" if result.ok else f"échec, code {result.error}"
        trace = f"action {name} exécutée ({status}), cibles {json.dumps(list(proposal.targets))}."
        if result.facts is not None:
            trace += f" Faits : {result.facts.model_dump_json()}"
        if undoable:
            trace += " Hamza peut la défaire en écrivant « annule »."
        self._remember(Role.TRACE, trace)

        if result.error is not None:
            self.last_trace.error = result.error.value
            return Reply(ERROR_MESSAGES[result.error], name, result.error)
        display = sanitize_display(result.display)
        return Reply(f"{display}\n\n{UNDO_HINT}" if undoable else display, name)

    def _undo(self) -> Reply:
        entry = self._journal.pop()
        if entry is None:
            self._remember(Role.TRACE, "aucune action à annuler.")
            return Reply(NOTHING_TO_UNDO)
        name = entry.capability.name
        self.last_trace.capability = name
        try:
            result = entry.capability.undo(entry.record, self._context())
        except Exception as exc:
            logger.error("l'action %s a levé %s (undo)", name, describe_exception(exc))
            result = CapabilityResult(display="", error=ErrorCode.INTERNAL_ERROR)
        status = "succès" if result.ok else f"échec, code {result.error}"
        self._remember(Role.TRACE, f"dernière action {name} annulée ({status}).")
        if result.error is not None:
            return Reply(ERROR_MESSAGES[result.error], name, result.error)
        return Reply(sanitize_display(result.display), name)

    def _fail(self, capability: str | None, error: ErrorCode) -> Reply:
        self._remember(Role.TRACE, f"échec du traitement : code {error.value}")
        return Reply(ERROR_MESSAGES[error], capability, error)

    @staticmethod
    def _trace(name: str, params: dict[str, Any], result: CapabilityResult) -> str:
        status = "succès" if result.ok else f"échec, code {result.error}"
        trace = (
            f"capacité {name} exécutée ({status}), paramètres {json.dumps(params)}. "
            "Le résultat a été affiché directement à Hamza ; tu n'en connais pas le contenu."
        )
        if result.facts is not None:
            trace += f" Faits : {result.facts.model_dump_json()}"
        return trace

    # --- Contexte du cerveau ------------------------------------------------------------
    def _remember(self, role: Role, text: str) -> None:
        self._history.append(Turn(role, text))
        del self._history[: -self._max_history]

    def _transcript(self, instruction: str = DECIDE_INSTRUCTION) -> str:
        lines = "\n".join(f"[{turn.role}] {turn.text}" for turn in self._history)
        # Identifiants et faits sûrs seulement : jamais le contenu des objets (ADR 0010).
        objects = self._objects.brain_view()
        objects_block = f"<objets>\n{objects}\n</objets>\n\n" if objects else ""
        return f"{objects_block}<historique>\n{lines}\n</historique>\n\n{instruction}"

    def _system_prompt(self) -> str:
        now = self._clock()
        if len(self._registry):
            capabilities = "\n".join(
                f"- {cap.name} : {cap.description}\n"
                f"  Paramètres (JSON Schema) : {json.dumps(cap.input_model.model_json_schema())}"
                for cap in self._registry
            )
        else:
            capabilities = "(aucune pour le moment)"
        return (
            "Tu es Kai, l'assistant personnel d'Hamza. Ton rôle : décider comment traiter son "
            "dernier message.\n"
            f"Date et heure actuelles : {now.isoformat(timespec='minutes')}.\n\n"
            f"Capacités disponibles :\n{capabilities}\n\n"
            "Règles :\n"
            "- Si une capacité répond à la demande : action=call_capability, avec le nom de la "
            "capacité et des params conformes à son schéma. Les dates sont en ISO 8601 AVEC "
            "fuseau horaire.\n"
            "- Sinon : action=answer, avec une réponse courte en français. Si la demande dépasse "
            "tes capacités, dis-le clairement, sans inventer.\n"
            "- Les résultats des capacités sont affichés directement à Hamza : tu n'en connais "
            "pas le contenu. Ne prétends jamais le connaître.\n"
            "- Les objets affichés à Hamza (mails…) portent un identifiant (m1, m2…). Dans "
            "<objets>, tu vois seulement leur type et des faits (date, à traiter, suspect…), "
            "jamais leur expéditeur, leur objet ni leur contenu. Tu peux t'en servir pour "
            "répondre (« m2 et m5 sont à traiter ») ; ne décris jamais ce que tu ne vois pas.\n"
            "- then_answer=true quand Hamza pose une question fermée ou de comptage (« est-ce "
            "que j'ai… ? », « combien… ? », « est-ce le seul… ? ») : après la capacité, tu "
            "formuleras une phrase courte à partir des faits. Sinon, false.\n"
            "- Demandes de suivi (règle d'Hamza) : par défaut, garde les filtres de la demande "
            "précédente (période, expéditeur, non lus…) ; un filtre précisé à nouveau remplace "
            "l'ancien, et seulement lui ; « tous mes mails », « toute ma boîte », « en tout » "
            "remettent tous les filtres à zéro.\n"
            "- « le premier », « le deuxième », « le dernier » : position dans la DERNIÈRE liste "
            "affichée, donnée par les faits de la dernière trace (`displayed` pour un résumé, "
            "`refs` pour une recherche), jamais par l'ordre des numéros."
        )
