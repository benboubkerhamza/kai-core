"""Capacité `mail.find` : l'agent mail LIT des mails sans les afficher (ADR 0021).

Une FONCTION, outil de l'agent mail seulement. Pour répondre à une question sur un contenu
ou préparer une réponse, l'agent doit lire le mail ; Hamza n'a pas besoin de le voir. Le
code affiche une ligne de transparence (« l'agent a lu m1, m4 ») ; le contenu va dans
`agent_view`, que seul l'agent lit (jamais le cerveau).

Le contenu a déjà traversé la préparation (texte caché retiré, codes de vérification
masqués) ; l'agent le reçoit délimité comme donnée.
"""

import logging
from typing import ClassVar, Protocol

from pydantic import Field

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

MAX_FIND = 10  # mails lus par appel (contexte de l'agent, tokens)
MAX_WITH_THREAD = 20  # avec les fils de conversation


class MailReader(MailSource, DraftContextSource, Protocol):
    """Une source qui sait chercher, lire un fil et lister les personnes à qui Hamza a écrit."""


class MailFindInput(MailSelection):
    NON_QUERY_FIELDS: ClassVar[frozenset[str]] = frozenset({"refs", "with_thread"})

    with_thread: bool = Field(
        default=False,
        description="True pour lire aussi toute la conversation (y compris les mails envoyés "
        "par Hamza) : utile avant de rédiger une réponse.",
    )


class MailFindFacts(SafeFacts):
    matches: int
    refs: list[Ref]
    truncated: bool


class MailFind(Capability[MailFindInput]):
    name = "mail.find"
    description = (
        "Pour LIRE toi-même des mails, sans les afficher à Hamza : répondre à une question sur "
        "leur contenu, retrouver le mail auquel répondre. Par identifiants (refs) ou par une "
        "requête (période, expéditeur `from`, objet, texte, non lus, nombre) ; au plus 10, les "
        "plus récents. with_thread=true ajoute la conversation complète."
    )
    nature = Nature.FUNCTION
    permissions = frozenset({Permission.MAIL_READ})
    input_model = MailFindInput

    def __init__(self, source: MailReader, objects: ObjectStore) -> None:
        self._source = source
        self._objects = objects

    def run(self, params: MailFindInput) -> CapabilityResult:
        try:
            return self._run(params)
        except MailAuthError:
            return CapabilityResult(display="", error=ErrorCode.AUTH_EXPIRED)
        except MailSourceError:
            return CapabilityResult(display="", error=ErrorCode.SOURCE_UNAVAILABLE)
        except Exception as exc:
            logger.error("erreur imprévue dans %s : %s", self.name, describe_exception(exc))
            return CapabilityResult(display="", error=ErrorCode.INTERNAL_ERROR)

    def _run(self, params: MailFindInput) -> CapabilityResult:
        if params.refs:
            found = mails_from_session(self._objects, params.refs)
            if found is None:
                return CapabilityResult(display="", error=ErrorCode.NOT_FOUND)
            label = "Mails " + ", ".join(params.refs)
        else:
            query = params.as_query()
            found = self._source.find(query)
            label = describe(query)

        mails, skipped = keep_most_recent(found, MAX_FIND)
        if params.with_thread:
            mails = with_threads(self._source, mails)
        refs = register_listed(self._objects, mails)
        ordered = sorted(mails, key=lambda m: m.received_at)
        shown = [refs[m.id] for m in ordered]
        display = (
            f"(L'agent mail a lu {len(mails)} mail(s) : {', '.join(shown)}.)"
            if mails
            else "(L'agent mail n'a trouvé aucun mail.)"
        )
        view = render_for_agent(self._objects, label, ordered, refs, skipped)
        facts = MailFindFacts(
            matches=len(found), refs=[Ref(r) for r in shown], truncated=skipped > 0
        )
        return CapabilityResult(display=display, facts=facts, agent_view=view)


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
        blocks.append(f"({skipped} plus ancien(s) non lu(s) : précise la requête au besoin.)")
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
