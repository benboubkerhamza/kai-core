"""La boucle de Kai (ADR 0004, 0005) : le cerveau décide, le code valide et exécute.

Distinction clé :
- le PROGRAMME Kai (cette classe) : historique, validation, exécution, affichage ;
- le CERVEAU de Kai (l'appel LLM) : ne fait que produire une décision JSON.

Invariant de sécurité : le cerveau ne reçoit JAMAIS `CapabilityResult.display`, ni aucun
contenu dérivé d'une source non fiable. Il ne voit que les messages d'Hamza, ses propres
réponses, et des traces rédigées par le code.

Passage de main (ADR 0021) : le cerveau peut confier la conversation à un agent de domaine
(« mode »). L'agent a sa propre mémoire ; le cerveau ne reçoit de lui que le journal écrit
par le code. Les actions de tous passent par la même politique, ici.
"""

import json
import logging
import re
import secrets
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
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
from kai.core.agents import (
    MAX_AGENT_STEPS,
    AgentAction,
    AgentDecision,
    AgentMemory,
    AgentRole,
    AgentSpec,
    agent_decision_schema,
    agent_system_prompt,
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
    View,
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
USER_CONTEXT = 10  # messages d'Hamza prêtés à une action (vérification des liens)
STEP_LIMIT = "(Je me suis arrêté là : trop d'étapes pour un seul message. Précise ta demande.)"
NO_SUCH_HANDLER = "Je ne sais pas traiter cette demande."
BACK_TO_KAI = "Retour à Kai."
AGENT_INSTRUCTION = "Décide de ta prochaine étape pour le DERNIER message d'Hamza."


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
    agent: str | None = None  # agent de domaine qui a traité le message (ADR 0021)
    agent_steps: list[dict[str, Any]] = field(default_factory=list)  # ses décisions brutes
    phrase: bool = False
    timings: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class Reply:
    """Ce que l'interface affiche à Hamza."""

    text: str
    capability: str | None = None
    error: ErrorCode | None = None
    agent: str | None = None  # l'agent qui a répondu (l'interface l'affiche)
    # Vues produites pendant ce message, dans l'ordre (ADR 0025) : pour l'interface
    # graphique seulement ; jamais vues par le cerveau.
    views: tuple[View, ...] = ()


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
        agents: Sequence[AgentSpec] = (),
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
        # Agents de domaine (ADR 0021) : chacun sa mémoire privée, gardée pendant la session.
        self._agents = {agent.name: agent for agent in agents}
        self._memories = {agent.name: AgentMemory() for agent in agents}
        self._mode: str | None = None  # agent qui écoute Hamza ; None = le cerveau
        self._session_events: list[str] = []  # journal du code pendant le mode
        self._session_messages = 0
        self._executed = False  # la dernière action proposée a-t-elle été exécutée ?
        self._views: list[View] = []  # vues du message en cours (ADR 0025)

    @property
    def history(self) -> tuple[Turn, ...]:
        return tuple(self._history)

    @property
    def mode(self) -> str | None:
        """Qui écoute Hamza : le nom d'un agent, ou None pour le cerveau de Kai."""
        return self._mode

    def agent_memory(self, name: str) -> tuple[Any, ...]:
        return self._memories[name].turns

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
                schema=decision_schema(self._registry.names(), list(self._agents)),
            )
        finally:
            self.last_trace.timings["cerveau"] = time.perf_counter() - start
        self.last_trace.decision = raw
        return raw

    def handle(self, message: str) -> Reply:
        self._views = []
        reply = self._handle(message)
        return replace(reply, views=tuple(self._views))

    def _show(self, view: View | None) -> None:
        if view is not None:
            self._views.append(view)

    def _handle(self, message: str) -> Reply:
        # ADR 0015 : les réponses à une action (« oui », « oui 47 », « annule ») sont lues
        # par le CODE, avant le cerveau. Une proposition expire au message suivant.
        if self._pending is not None:
            pending, self._pending = self._pending, None
            name = pending.capability.name
            owner = pending.owner
            if pending.is_confirmed_by(message):
                self.last_trace = TurnTrace(handled_by_code="confirmation", capability=name)
                self._note_user(owner, message)
                return self._execute(pending.capability, pending.proposal, owner)
            self._log(owner, f"action {name} annulée : Hamza ne l'a pas confirmée.")
            if is_cancel(message) or is_confirm_attempt(message):
                self.last_trace = TurnTrace(handled_by_code="annulation", capability=name)
                self._note_user(owner, message)
                return Reply(WRONG_CODE if is_confirm_attempt(message) else CANCELLED, name)
            reply = self._route(message)
            return Reply(f"{CANCELLED}\n\n{reply.text}", reply.capability, reply.error, reply.agent)
        if is_undo(message):
            self.last_trace = TurnTrace(handled_by_code="annuler la dernière action")
            self._note_user(self._mode, message)
            return self._undo()
        return self._route(message)

    def _route(self, message: str) -> Reply:
        """Commandes lues par le CODE (`/kai`, `/mail`…), puis l'agent qui écoute, sinon le
        cerveau."""
        command = message.strip().lower()
        if command == "/kai":
            self.last_trace = TurnTrace(handled_by_code="retour à Kai")
            self._leave_mode()
            return Reply(BACK_TO_KAI)
        if command.startswith("/") and command[1:] in self._agents:
            self.last_trace = TurnTrace(handled_by_code=f"passage à l'agent {command[1:]}")
            self._enter_mode(command[1:])
            return Reply(
                f"Agent {command[1:]} à l'écoute. (/kai pour revenir à Kai.)", agent=command[1:]
            )
        if self._mode is not None:
            self.last_trace = TurnTrace()  # une trace par message (mode /debug)
            return self._agent_turn(self._agents[self._mode], message)
        return self._handle_with_brain(message)

    def _handle_with_brain(self, message: str, *, allow_handoff: bool = True) -> Reply:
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

        if decision.action is Action.HANDOFF:
            agent = self._agents.get(decision.agent or "")
            if agent is None or not allow_handoff:
                # Agent inconnu, ou l'agent vient de rendre la main pour ce message : pas de
                # ping-pong.
                logger.warning("passage de main refusé : %r", decision.agent)
                return self._fail(None, ErrorCode.INTERNAL_ERROR)
            logger.info("décision : passage de main à l'agent %s", agent.name)
            self._enter_mode(agent.name)
            return self._agent_turn(agent, message)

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
            return self._propose(capability, params, None)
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
        self._show(result.view)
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
    def _context(self, owner: str | None = None) -> ActionContext:
        if owner is None:
            said = [t.text for t in self._history if t.role is Role.USER]
        else:
            said = [t.text for t in self._memories[owner].turns if t.role is AgentRole.USER]
        return ActionContext(
            objects=self._objects, now=self._clock(), user_messages=tuple(said[-USER_CONTEXT:])
        )

    def _propose(
        self, capability: ActionCapability[Any], params: BaseModel, owner: str | None
    ) -> Reply:
        """`owner` : l'agent qui demande l'action, ou None pour le cerveau."""
        name = capability.name
        start = time.perf_counter()
        try:
            proposed = capability.propose(params, self._context(owner))
        except Exception as exc:
            logger.error("l'action %s a levé %s (propose)", name, describe_exception(exc))
            proposed = CapabilityResult(display="", error=ErrorCode.INTERNAL_ERROR)
        self.last_trace.timings["préparation"] = time.perf_counter() - start
        if isinstance(proposed, CapabilityResult):
            self._show(proposed.view)
            # Rien à proposer (erreur, ou information comme « lequel ? ») : traité comme
            # une lecture. Rien n'a été fait.
            self.last_trace.error = proposed.error.value if proposed.error else None
            # Les paramètres d'un agent contaminé ne vont jamais au cerveau.
            shown = (
                params.model_dump(mode="json", by_alias=True, exclude_none=True)
                if owner is None
                else None
            )
            self._log(
                owner,
                self._trace(name, shown, proposed) + " Aucune action n'a été faite.",
                observation=proposed.display if proposed.ok else None,
            )
            if proposed.error is not None:
                return Reply(ERROR_MESSAGES[proposed.error], name, proposed.error)
            return Reply(sanitize_display(proposed.display), name)

        verdict = policy(
            capability.permissions,
            allowed=self._allowed_for(owner),
            provenance=self._provenance(owner),
            action=ActionProfile(
                irreversible=capability.irreversible,
                visible_to_others=capability.visible_to_others,
                count=proposed.count,
                touches_suspicious=proposed.touches_suspicious,
                creates_only=capability.creates_only,
            ),
        )
        self.last_trace.verdict = verdict.value
        logger.info("action %s : %s (%d objet(s))", name, verdict.value, proposed.count)
        if verdict is Verdict.REFUSE:
            self._log(owner, f"action {name} refusée par la politique du cœur.")
            return Reply(ERROR_MESSAGES[ErrorCode.NOT_ALLOWED], name, ErrorCode.NOT_ALLOWED)
        if verdict is Verdict.EXECUTE:
            return self._execute(capability, proposed, owner)

        self._show(proposed.view)  # l'aperçu de l'action qui attend une confirmation
        code = self._code_generator() if verdict is Verdict.CONFIRM_WITH_CODE else None
        pending = PendingAction(capability, proposed, verdict, code, owner)
        self._pending = pending
        # Trace : identifiants et nombres seulement, jamais l'aperçu.
        self._log(
            owner,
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

    def _execute(
        self, capability: ActionCapability[Any], proposal: Proposal, owner: str | None
    ) -> Reply:
        """Seul endroit où une action s'exécute : après la politique, et la confirmation
        d'Hamza si elle l'exige."""
        name = capability.name
        start = time.perf_counter()
        try:
            outcome = capability.execute(proposal, self._context(owner))
        except Exception as exc:
            logger.error("l'action %s a levé %s (execute)", name, describe_exception(exc))
            outcome = ActionOutcome(CapabilityResult(display="", error=ErrorCode.INTERNAL_ERROR))
        self.last_trace.timings["exécution"] = time.perf_counter() - start
        result = outcome.result
        self._show(result.view)
        undoable = result.ok and not capability.irreversible and outcome.undo_record is not None
        if undoable:
            self._journal.push(JournalEntry(capability, outcome.undo_record, owner))
        logger.info("action %s exécutée : %s", name, result.error or "succès")

        status = "succès" if result.ok else f"échec, code {result.error}"
        trace = f"action {name} exécutée ({status}), cibles {json.dumps(list(proposal.targets))}."
        if result.facts is not None:
            trace += f" Faits : {result.facts.model_dump_json()}"
        if undoable:
            trace += " Hamza peut la défaire en écrivant « annule »."
        self._log(owner, trace, observation=result.display if result.ok else None)

        if result.error is not None:
            self.last_trace.error = result.error.value
            return Reply(ERROR_MESSAGES[result.error], name, result.error)
        self._executed = True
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
            result = entry.capability.undo(entry.record, self._context(entry.owner))
        except Exception as exc:
            logger.error("l'action %s a levé %s (undo)", name, describe_exception(exc))
            result = CapabilityResult(display="", error=ErrorCode.INTERNAL_ERROR)
        status = "succès" if result.ok else f"échec, code {result.error}"
        self._log(entry.owner, f"dernière action {name} annulée ({status}).")
        if result.error is not None:
            return Reply(ERROR_MESSAGES[result.error], name, result.error)
        return Reply(sanitize_display(result.display), name)

    # --- Agents de domaine (ADR 0021) ----------------------------------------------------
    def _provenance(self, owner: str | None) -> Provenance:
        return Provenance.CLEAN if owner is None else self._agents[owner].provenance

    def _allowed_for(self, owner: str | None) -> frozenset[Permission]:
        return self._allowed if owner is None else self._allowed & self._agents[owner].allowed

    def _log(self, owner: str | None, line: str, observation: str | None = None) -> None:
        """Trace écrite par le CODE, rangée chez celui qui a agi.

        - le cerveau : dans son historique ;
        - un agent : dans SA mémoire (avec ce qu'il doit lire du résultat), et la ligne
          seule (sans contenu) au journal de session, que le cerveau recevra en fin de mode.
        """
        if owner is None:
            self._remember(Role.TRACE, line)
            return
        memory = self._memories[owner]
        memory.add(AgentRole.SYSTEM, line)
        if observation:
            memory.add(AgentRole.OBSERVATION, observation)
        if self._mode == owner:
            self._session_events.append(line)
        else:  # ex. « annule » après la fin du mode : le cerveau l'apprend tout de suite
            self._remember(Role.TRACE, f"[agent {owner}] {line}")

    def _note_user(self, owner: str | None, message: str) -> None:
        if owner is None:
            self._remember(Role.USER, message)
        else:
            self._memories[owner].add(AgentRole.USER, message)

    def _enter_mode(self, name: str) -> None:
        if self._mode == name:
            return
        self._leave_mode()
        self._mode = name
        self._session_events = []
        self._session_messages = 0
        self._remember(
            Role.TRACE,
            f"Kai a passé la main à l'agent {name} : il traite les messages d'Hamza jusqu'à "
            "ce qu'il rende la main.",
        )

    def _leave_mode(self) -> None:
        """Fin du mode : le cerveau reçoit le JOURNAL DU CODE, jamais le texte de l'agent."""
        if self._mode is None:
            return
        events = " ; ".join(self._session_events) or "aucune action"
        self._remember(
            Role.TRACE,
            f"Session de l'agent {self._mode} terminée ({self._session_messages} message(s) "
            f"d'Hamza). Journal du code : {events}. Tu ne connais pas le contenu de ces "
            "échanges : pour une question sur leur contenu, repasse la main à l'agent.",
        )
        self._mode = None
        self._session_events = []

    def _agent_turn(self, agent: AgentSpec, message: str) -> Reply:
        """Un message d'Hamza traité par un agent : au plus MAX_AGENT_STEPS décisions, chacune
        validée par le code, soumise à la politique (provenance de l'agent) puis exécutée."""
        memory = self._memories[agent.name]
        memory.add(AgentRole.USER, message)
        self._session_messages += 1
        self.last_trace.agent = agent.name
        outputs: list[str] = []
        unseen: list[str] = []  # lus par l'agent sans qu'Hamza les voie, pendant ce tour
        executed: set[str] = set()  # capacités réussies pendant ce tour
        capability_name: str | None = None
        schema = agent_decision_schema(
            agent.registry.names(), can_flag=agent.mark_suspicious is not None
        )
        for _ in range(MAX_AGENT_STEPS):
            start = time.perf_counter()
            try:
                raw = agent.llm.complete_json(
                    system=agent_system_prompt(agent),
                    prompt=f"{self._now_line()}{memory.transcript()}\n\n{AGENT_INSTRUCTION}",
                    schema=schema,
                )
            except LLMError as exc:
                logger.warning("agent %s indisponible : %s", agent.name, exc)
                outputs.append(ERROR_MESSAGES[ErrorCode.LLM_UNAVAILABLE])
                break
            finally:
                step = len(self.last_trace.agent_steps) + 1
                self.last_trace.timings[f"agent {step}"] = time.perf_counter() - start
            self.last_trace.agent_steps.append(raw)
            try:
                decision = AgentDecision.model_validate(raw)
            except ValidationError:
                logger.warning("décision de l'agent %s invalide, rejetée", agent.name)
                memory.add(
                    AgentRole.SYSTEM,
                    "ta décision était invalide, le code l'a rejetée : closing seulement avec "
                    "call_capability, reply seulement avec l'action reply ; une action n'existe "
                    "que si tu appelles sa capacité.",
                )
                continue

            if decision.action is AgentAction.REPLY:
                outputs += self._agent_reply(
                    agent, decision.reply or "", decision, unseen, executed
                )
                break
            if decision.action is AgentAction.HAND_BACK:
                logger.info("l'agent %s rend la main", agent.name)
                memory.add(AgentRole.SYSTEM, "tu as rendu la main au cerveau de Kai.")
                self._leave_mode()
                reply = self._handle_with_brain(message, allow_handoff=False)
                outputs.append(reply.text)
                return Reply("\n\n".join(outputs), reply.capability, reply.error)

            capability_name = decision.capability
            shown, succeeded, read = self._agent_call(agent, decision)
            unseen += read
            if succeeded and decision.capability:
                executed.add(decision.capability)
            if shown:
                outputs.append(shown)
            if self._pending is not None:
                break  # une confirmation attend Hamza : le tour s'arrête là
            if decision.closing is not None:
                # Phrase de fin annoncée avec l'action : affichée seulement si elle a réussi.
                if succeeded and decision.closing.strip():
                    outputs += self._agent_reply(agent, decision.closing, decision, [], executed)
                break
        else:
            outputs.append(STEP_LIMIT)
        return Reply("\n\n".join(o for o in outputs if o), capability_name, agent=agent.name)

    def _agent_reply(
        self,
        agent: AgentSpec,
        reply: str,
        decision: AgentDecision,
        unseen: list[str],
        executed: set[str],
    ) -> list[str]:
        """La réponse d'un agent, passée par le code : masquages, objets marqués suspects,
        objets lus en coulisse mais non cités (« aucun mail oublié »), actions annoncées
        mais jamais exécutées."""
        text = reply.strip()
        self._memories[agent.name].add(AgentRole.AGENT, text)
        lines = [sanitize_display(agent.render_reply(text))]
        if decision.suspicious and agent.mark_suspicious is not None:
            known = [r for r in decision.suspicious if self._objects.get(r) is not None]
            warning = agent.mark_suspicious(self._objects, known) if known else None
            if warning:
                lines.append(warning)
                self._log(agent.name, f"objets marqués suspects : {json.dumps(known)}.")
        missing = [r for r in dict.fromkeys(unseen) if not re.search(rf"\b{r}\b", text)]
        if missing:
            lines.append(f"(Lus mais non cités : {', '.join(missing)}.)")
        for capability, claim in agent.action_claims.items():
            if capability not in executed and claim.pattern.search(text):
                lines.append(claim.warning)
                logger.warning("l'agent %s annonce %s sans l'avoir fait", agent.name, capability)
                self._memories[agent.name].add(
                    AgentRole.SYSTEM,
                    f"le code a signalé à Hamza que {capability} n'a PAS été exécutée : tu l'as "
                    "annoncée sans l'appeler.",
                )
        return lines

    def _agent_call(self, agent: AgentSpec, decision: AgentDecision) -> tuple[str, bool, list[str]]:
        """Une capacité demandée par un agent. Renvoie ce qui s'affiche à Hamza, si elle a
        réussi (pour une action : exécutée), et les objets lus sans qu'Hamza les voie."""
        memory = self._memories[agent.name]
        capability = agent.registry.get(decision.capability or "")
        if capability is None:
            memory.add(AgentRole.SYSTEM, f"capacité inconnue : {decision.capability!r}.")
            return "", False, []
        try:
            params = capability.input_model.model_validate(decision.params)
        except ValidationError as exc:
            errors = "; ".join(f"{'.'.join(map(str, e['loc']))} : {e['msg']}" for e in exc.errors())
            memory.add(AgentRole.SYSTEM, f"paramètres refusés pour {capability.name} : {errors}")
            return "", False, []
        if isinstance(capability, ActionCapability):
            self._executed = False
            text = self._propose(capability, params, agent.name).text
            return text, self._executed, []
        if not isinstance(capability, Capability):
            return ERROR_MESSAGES[ErrorCode.INTERNAL_ERROR], False, []
        verdict = policy(
            capability.permissions,
            allowed=self._allowed_for(agent.name),
            provenance=agent.provenance,
            action=None,
        )
        if verdict is not Verdict.EXECUTE:
            self._log(agent.name, f"capacité {capability.name} refusée par la politique du cœur.")
            return ERROR_MESSAGES[ErrorCode.NOT_ALLOWED], False, []
        result = self._run(capability, params)
        self._show(result.view)
        observation = result.agent_view if result.agent_view is not None else result.display
        self._log(
            agent.name,
            self._trace(capability.name, None, result),
            observation=observation if result.ok else None,
        )
        if result.error is not None:
            return ERROR_MESSAGES[result.error], False, []
        return sanitize_display(result.display), True, list(result.unseen_refs)

    def _fail(self, capability: str | None, error: ErrorCode) -> Reply:
        self._remember(Role.TRACE, f"échec du traitement : code {error.value}")
        return Reply(ERROR_MESSAGES[error], capability, error)

    @staticmethod
    def _trace(name: str, params: dict[str, Any] | None, result: CapabilityResult) -> str:
        status = "succès" if result.ok else f"échec, code {result.error}"
        shown = f", paramètres {json.dumps(params)}" if params is not None else ""
        trace = (
            f"capacité {name} exécutée ({status}){shown}. "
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
        return (
            f"{self._now_line()}{objects_block}<historique>\n{lines}\n</historique>\n\n"
            f"{instruction}"
        )

    def _now_line(self) -> str:
        return f"Date et heure actuelles : {self._clock().isoformat(timespec='minutes')}.\n\n"

    def _system_prompt(self) -> str:
        # Aucune donnée qui change d'un appel à l'autre ici (ni date ni heure) : le prompt
        # système est figé au lancement du processus pré-démarré (D34).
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
            "La date et l'heure actuelles sont données au début du message.\n\n"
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
            f"{self._agents_prompt()}"
            "- « le premier », « le deuxième », « le dernier » : position dans la DERNIÈRE liste "
            "affichée, donnée par les faits de la dernière trace (`displayed` pour un résumé, "
            "`refs` pour une recherche), jamais par l'ordre des numéros."
        )

    def _agents_prompt(self) -> str:
        if not self._agents:
            return ""
        lines = "".join(
            f"  - {agent.name} : {agent.description}\n" for agent in self._agents.values()
        )
        return (
            "- Agents de domaine : pour une demande de leur domaine, action=handoff avec "
            "agent=<nom> ; l'agent traitera ce message et les suivants.\n" + lines
        )
