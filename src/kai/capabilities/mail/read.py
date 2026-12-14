"""Capacité `mail.read` : l'agent mail lit des mails, et Hamza les voit s'il le faut (ADR 0021).

Une FONCTION, outil de l'agent mail seulement. Fusion de `find` et `show` (révision de
l'ADR 0021) : la même recherche ; une seule question pour l'agent, « Hamza doit-il les
voir ? » (`show`).
- L'agent lit au plus 10 mails, les plus récents (`agent_view`, jamais vu du cerveau).
- `show=true` : le CODE affiche les mails tels quels (1 à 5 en entier, au-delà la liste :
  règle de l'ADR 0018), sans que l'agent les recopie.
- `show=false` : une ligne de transparence (« l'agent a lu m1, m4 ») ; les mails lus sont
  signalés au cœur (`unseen_refs`), qui vérifie que la réponse de l'agent les cite.

Le contenu a déjà traversé la préparation (texte caché retiré, codes de vérification
masqués) ; l'agent le reçoit délimité comme donnée.
"""

import logging
from typing import ClassVar, Protocol, Self

from pydantic import Field, model_validator

from kai.capabilities.mail.capability import keep_most_recent, mails_from_session, register_listed
from kai.capabilities.mail.models import (
    DraftContextSource,
    Email,
    MailAuthError,
    MailFacts,
    MailSource,
    MailSourceError,
)
from kai.capabilities.mail.query import MailSelection, describe
from kai.capabilities.mail.show import FULL_LIMIT, LIST_LIMIT, render_full, render_list
from kai.capabilities.mail.views import MailCard, MailsView
from kai.core.contract import (
    Capability,
    CapabilityResult,
    ErrorCode,
    Nature,
    Permission,
    Ref,
    SafeFacts,
)
from kai.core.objects import ObjectStore
from kai.core.safety import describe_exception

logger = logging.getLogger(__name__)

MAX_READ = 10  # mails lus par l'agent par appel (contexte, tokens ; choix d'Hamza)
MAX_WITH_THREAD = 20  # avec les fils de conversation


class MailReader(MailSource, DraftContextSource, Protocol):
    """Une source qui sait chercher, lire un fil et lister les personnes à qui Hamza a écrit."""


class MailReadInput(MailSelection):
    NON_QUERY_FIELDS: ClassVar[frozenset[str]] = frozenset(
        {"refs", "show", "with_thread", "position"}
    )

    position: int | None = Field(
        default=None,
        ge=1,
        le=50,
        description="« Le deuxième », « le dernier de la liste » : la position dans la DERNIÈRE "
        "liste AFFICHÉE par le code (2). Le code retrouve le mail. Exclusif avec refs et la "
        "requête.",
    )

    @model_validator(mode="after")
    def _position_alone(self) -> Self:
        if self.position is not None and (
            self.refs or self.as_query().model_dump(exclude_none=True)
        ):
            raise ValueError("position seule : ni identifiants ni requête")
        return self

    show: bool = Field(
        default=False,
        description="True si Hamza veut VOIR les mails (« montre », « affiche », « liste ») : "
        "le code les affiche lui-même. False pour les lire toi-même (question, résumé, "
        "préparer une réponse).",
    )
    with_thread: bool = Field(
        default=False,
        description="True pour lire aussi toute la conversation (y compris les mails envoyés "
        "par Hamza) : utile avant de rédiger une réponse.",
    )


class MailReadFacts(SafeFacts):
    """Pour le journal du cerveau : combien, lesquels (dans l'ordre affiché), affichés ou non."""

    matches: int
    refs: list[Ref]
    shown: bool
    truncated: bool  # plus de mails que l'agent n'en a lu


class MailRead(Capability[MailReadInput]):
    name = "mail.read"
    description = (
        "Lire des mails (toi), et les afficher à Hamza s'il veut les voir (show=true). Par "
        "identifiants (refs) ou par une requête (période, expéditeur `from`, objet, texte, non "
        "lus, nombre). Tu lis au plus 10 mails, les plus récents. with_thread=true ajoute la "
        "conversation complète (utile avant de répondre)."
    )
    nature = Nature.FUNCTION
    permissions = frozenset({Permission.MAIL_READ})
    input_model = MailReadInput

    def __init__(self, source: MailReader, objects: ObjectStore) -> None:
        self._source = source
        self._objects = objects

    def run(self, params: MailReadInput) -> CapabilityResult:
        try:
            return self._run(params)
        except MailAuthError:
            return CapabilityResult(display="", error=ErrorCode.AUTH_EXPIRED)
        except MailSourceError:
            return CapabilityResult(display="", error=ErrorCode.SOURCE_UNAVAILABLE)
        except Exception as exc:
            logger.error("erreur imprévue dans %s : %s", self.name, describe_exception(exc))
            return CapabilityResult(display="", error=ErrorCode.INTERNAL_ERROR)

    def _run(self, params: MailReadInput) -> CapabilityResult:
        if params.position is not None:
            ref = self._objects.at_position(params.position)
            if ref is None:
                return CapabilityResult(display="", error=ErrorCode.NOT_FOUND)
            params = params.model_copy(update={"refs": [ref], "position": None})
        if params.refs:
            found = mails_from_session(self._objects, params.refs)
            if found is None:
                return CapabilityResult(display="", error=ErrorCode.NOT_FOUND)
            label = "Mails " + ", ".join(params.refs)
        else:
            query = params.as_query()
            if query.limit is None:
                query = query.model_copy(update={"limit": LIST_LIMIT})
            found = self._source.find(query)
            label = describe(params.as_query())

        # Numéros dans l'ordre d'AFFICHAGE (« le deuxième »), puis ce que lit l'agent.
        refs = register_listed(self._objects, found)
        read, skipped = keep_most_recent(found, MAX_READ)
        if params.with_thread:
            read = with_threads(self._source, read)
            refs |= register_listed(self._objects, [m for m in read if m.id not in refs])
        ordered = sorted(read, key=lambda m: m.received_at)
        read_refs = [refs[m.id] for m in ordered]

        view = None
        if params.show and found:
            self._objects.set_displayed([refs[m.id] for m in found])
            full = len(found) <= FULL_LIMIT
            view = MailsView(
                title=label,
                cards=[mail_card(self._objects, refs[m.id], m, full) for m in found],
                full=full,
                truncated=len(found) >= LIST_LIMIT,
            )
            display = (
                render_full(label, found, refs)
                if full
                else render_list(label, found, refs, truncated=len(found) >= LIST_LIMIT)
            )
        elif read:
            display = f"(L'agent mail a lu {len(read)} mail(s) : {', '.join(read_refs)}.)"
        else:
            display = f"{label} : aucun mail."
        facts = MailReadFacts(
            matches=len(found),
            refs=[Ref(refs[m.id]) for m in found] if params.show else [Ref(r) for r in read_refs],
            shown=params.show,
            truncated=skipped > 0,
        )
        return CapabilityResult(
            display=display,
            facts=facts,
            agent_view=render_for_agent(self._objects, label, ordered, refs, skipped),
            # Ce qu'Hamza n'a pas vu en entier : la réponse de l'agent doit le citer.
            unseen_refs=() if params.show else tuple(read_refs),
            view=view,
        )


def mail_card(objects: ObjectStore, ref: str, mail: Email, full: bool) -> MailCard:
    obj = objects.get(ref)
    facts = obj.facts if obj and isinstance(obj.facts, MailFacts) else None
    return MailCard(
        ref=ref,
        sender=mail.sender,
        subject=mail.subject,
        received_at=mail.received_at,
        body=mail.body if full else None,
        unread=None if mail.is_read is None else not mail.is_read,
        to_handle=facts.needs_action if facts else None,
        suspicious=facts.suspicious if facts else None,
    )


def with_threads(source: MailReader, mails: list[Email]) -> list[Email]:
    """Les mails et leurs conversations, sans doublon, plafonnés."""
    by_id = {mail.id: mail for mail in mails}
    for mail in mails:
        for other in source.thread(mail):
            by_id.setdefault(other.id, other)
    return sorted(by_id.values(), key=lambda m: m.received_at, reverse=True)[:MAX_WITH_THREAD]


def render_for_agent(
    objects: ObjectStore,
    label: str,
    mails: list[Email],
    refs: dict[str, str],
    skipped: int,
) -> str:
    """Ce que lit l'agent : identifiant, en-têtes, faits connus, corps (déjà préparé)."""
    if not mails:
        return f"{label} : aucun mail."
    blocks = [f"{label} : {len(mails)} mail(s), du plus ancien au plus récent."]
    if skipped:
        blocks.append(
            f"({skipped} plus ancien(s) non lu(s) par toi : dis-le à Hamza et propose de "
            "préciser la demande.)"
        )
    for mail in mails:
        ref = refs[mail.id]
        obj = objects.get(ref)
        facts = obj.facts if obj and isinstance(obj.facts, MailFacts) else None
        flags = []
        if mail.is_read is False:
            flags.append("non lu")
        if facts and facts.suspicious:
            flags.append("MARQUÉ SUSPECT par un résumé précédent")
        blocks.append(
            f"[{ref}] De : {mail.sender}\n"
            f"Reçu le : {mail.received_at:%d/%m/%Y %H:%M}"
            + (f" ({', '.join(flags)})" if flags else "")
            + f"\nObjet : {mail.subject}\n\n{mail.body}"
        )
    return "\n\n---\n\n".join(blocks)
