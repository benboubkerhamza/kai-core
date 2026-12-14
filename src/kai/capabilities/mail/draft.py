"""Capacité `mail.draft` : préparer un brouillon (ADR 0019, 0020, 0021 ; D29, D30).

Un outil de l'AGENT MAIL (ADR 0021) : l'agent, qui a lu le fil, fournit l'objet et le corps.
`propose` résout le destinataire (par le CODE) et vérifie le corps ; `execute` écrit le
brouillon ; `undo` le supprime. Rien n'est jamais envoyé : Hamza relit le brouillon dans
Outlook et l'envoie lui-même. Le brouillon « crée seulement » : la politique l'exécute sans
confirmation, même demandé par un agent contaminé.

Sûreté, par le code :
- destinataire : repris du mail auquel on répond, choisi par Hamza dans une liste (`c2`),
  trouvé parmi les personnes à qui il a écrit, ou adresse donnée ; **avertissement** si
  Hamza n'a jamais écrit à cette adresse (usurpation, exfiltration) ;
- le corps ne peut contenir ni lien ni adresse absents des messages d'Hamza et du fil ;
- l'écrivain ne sait que créer et supprimer un brouillon.
"""

import logging
import re
from datetime import datetime
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from kai.capabilities.mail.contacts import MAX_CANDIDATES, find_contacts, is_address
from kai.capabilities.mail.models import (
    Contact,
    DraftContent,
    DraftContextSource,
    DraftWriter,
    Email,
    MailAuthError,
    MailFacts,
    MailSourceError,
)
from kai.capabilities.mail.views import ContactCard, ContactsView, DraftView
from kai.core.contract import (
    REF_PATTERN,
    ActionCapability,
    ActionContext,
    ActionOutcome,
    CapabilityResult,
    ErrorCode,
    Nature,
    Permission,
    Proposal,
    Ref,
    SafeFacts,
)
from kai.core.objects import ObjectStore
from kai.core.safety import describe_exception, single_line

logger = logging.getLogger(__name__)

MAX_THREAD = 10  # mails du fil pris en compte (vérification des liens)
UNKNOWN_RECIPIENT = (
    "⚠️ Tu n'as jamais écrit à cette adresse : vérifie qu'elle est bien la bonne avant d'envoyer."
)


class MailDraftInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body: str = Field(
        min_length=1,
        max_length=5000,
        description="Le corps complet du mail, prêt à être relu par Hamza, signé « Hamza ».",
    )
    subject: str | None = Field(
        default=None,
        max_length=200,
        description="Objet d'un NOUVEAU mail (ignoré pour une réponse).",
    )
    reply_to: Ref | None = Field(
        default=None, description="Pour RÉPONDRE à un mail : son identifiant (m2)."
    )
    to: str | None = Field(
        default=None,
        max_length=200,
        description="Pour un NOUVEAU mail : le nom de la personne tel qu'Hamza l'a dit, "
        "l'adresse qu'il a tapée, ou un identifiant de contact (c2).",
    )

    @model_validator(mode="after")
    def _one_recipient(self) -> Self:
        if (self.reply_to is None) == (not self.to or not self.to.strip()):
            raise ValueError("indiquer soit reply_to (réponse), soit to (nouveau mail)")
        return self


class ContactFacts(SafeFacts):
    """Ce que le cerveau sait d'un contact (`c2`) : rien qui ressemble à un nom."""

    last_sent: datetime


class ContactChoiceFacts(SafeFacts):
    """Recherche de destinataire sans résultat unique : aucun brouillon n'est préparé."""

    candidates: list[Ref]


class MailDraftFacts(SafeFacts):
    created: bool
    suspicious: bool


class MailDraft(ActionCapability[MailDraftInput]):
    name = "mail.draft"
    description = (
        "Pour PRÉPARER un mail (jamais envoyé) : crée un BROUILLON dans Outlook, qu'Hamza "
        "relira et enverra lui-même. Soit une réponse à un mail (reply_to : son identifiant, "
        "lu avant avec mail.find), soit un nouveau mail (to : le nom dit par Hamza, l'adresse "
        "qu'il a donnée, ou un contact c2 ; subject). body : le corps complet, que tu "
        "rédiges. Si plusieurs personnes portent ce nom, le code les liste (c1, c2…) et "
        "Hamza choisit."
    )
    nature = Nature.SUBAGENT
    permissions = frozenset({Permission.MAIL_READ, Permission.MAIL_WRITE})
    input_model = MailDraftInput
    creates_only = True  # un brouillon ne touche à rien d'existant (ADR 0021, Q6)

    def __init__(self, source: DraftContextSource, writer: DraftWriter) -> None:
        self._source = source
        self._writer = writer

    # --- Préparer (aucun effet) ----------------------------------------------------------
    def propose(self, params: MailDraftInput, ctx: ActionContext) -> Proposal | CapabilityResult:
        try:
            return self._propose(params, ctx)
        except MailAuthError:
            return _error(ErrorCode.AUTH_EXPIRED)
        except MailSourceError:
            return _error(ErrorCode.SOURCE_UNAVAILABLE)
        except Exception as exc:
            logger.error("erreur imprévue dans %s : %s", self.name, describe_exception(exc))
            return _error(ErrorCode.INTERNAL_ERROR)

    def _propose(self, params: MailDraftInput, ctx: ActionContext) -> Proposal | CapabilityResult:
        thread: list[Email] = []
        reply_to_id: str | None = None
        known_suspicious = False
        targets: tuple[Ref, ...] = ()

        if params.reply_to is not None:
            obj = ctx.objects.get(params.reply_to)
            if obj is None or obj.kind != "mail" or not isinstance(obj.payload, Email):
                return _error(ErrorCode.NOT_FOUND)
            mail = obj.payload
            if not mail.sender_address:
                return _error(ErrorCode.NOT_FOUND)
            # Destinataire repris du mail par le CODE (Graph le remplira avec createReply).
            recipient = Contact(
                name=display_name(mail.sender),
                address=mail.sender_address,
                last_sent=mail.received_at,
            )
            thread = conversation(self._source, mail)
            reply_to_id = mail.id
            known_suspicious = isinstance(obj.facts, MailFacts) and bool(obj.facts.suspicious)
            targets = (params.reply_to,)
        else:
            resolved = self._resolve(params.to or "", ctx)
            if isinstance(resolved, CapabilityResult):
                return resolved
            recipient, targets = resolved

        if reply_to_id:
            subject = reply_subject(thread[-1].subject)
        else:
            subject = single_line(params.subject or "") or "(sans objet)"
        content = DraftContent(
            to_name=recipient.name,
            to_address=recipient.address,
            subject=subject,
            body=params.body.strip(),
            reply_to_id=reply_to_id,
        )

        allowed = allowed_text(ctx.user_messages, thread, recipient)
        foreign = foreign_items(f"{content.subject}\n{content.body}", allowed)
        if foreign:
            # Pas le contenu dans les logs (règle 7) : seulement le nombre.
            logger.warning("brouillon bloqué : %d lien(s) ou adresse(s) inconnus", len(foreign))
            return _error(ErrorCode.UNSAFE_CONTENT)

        known = {c.address.casefold() for c in self._source.sent_contacts()}
        unknown = recipient.address.casefold() not in known
        return Proposal(
            preview=render_preview(content, params.reply_to, known_suspicious, unknown),
            targets=targets,
            count=1,
            touches_suspicious=known_suspicious,
            payload=content,
            view=DraftView(
                status="proposed",
                to=recipient_line(content),
                subject=content.subject,
                body=content.body,
                reply_to=params.reply_to,
                warnings=draft_warnings(known_suspicious, unknown),
            ),
        )

    def _resolve(
        self, to: str, ctx: ActionContext
    ) -> tuple[Contact, tuple[Ref, ...]] | CapabilityResult:
        """Le destinataire d'un nouveau mail, trouvé par le CODE (D30)."""
        wanted = to.strip()
        if re.fullmatch(REF_PATTERN, wanted):
            obj = ctx.objects.get(wanted)
            if obj is None or obj.kind != "contact" or not isinstance(obj.payload, Contact):
                return _error(ErrorCode.NOT_FOUND)
            return obj.payload, (Ref(wanted),)
        if is_address(wanted):
            return Contact(name=wanted, address=wanted, last_sent=ctx.now), ()

        candidates = find_contacts(wanted, self._source.sent_contacts())
        if len(candidates) == 1:
            return candidates[0], ()
        if not candidates:
            return CapabilityResult(
                display=f"Je ne trouve personne qui corresponde à « {single_line(wanted)} » "
                "parmi les personnes à qui tu as déjà écrit. Donne-moi son adresse e-mail.",
                facts=ContactChoiceFacts(candidates=[]),
            )
        return render_candidates(ctx.objects, wanted, candidates)

    # --- Exécuter (appelé par le cœur seulement) -----------------------------------------
    def execute(self, proposal: Proposal, ctx: ActionContext) -> ActionOutcome:
        content = proposal.payload
        if not isinstance(content, DraftContent):
            return ActionOutcome(_error(ErrorCode.INTERNAL_ERROR))
        try:
            draft_id = self._writer.create_draft(content)
        except MailAuthError:
            return ActionOutcome(_error(ErrorCode.AUTH_EXPIRED))
        except MailSourceError:
            return ActionOutcome(_error(ErrorCode.SOURCE_UNAVAILABLE))
        except Exception as exc:
            logger.error("erreur imprévue dans %s : %s", self.name, describe_exception(exc))
            return ActionOutcome(_error(ErrorCode.INTERNAL_ERROR))
        display = (
            "Brouillon créé dans Outlook (dossier Brouillons). Relis-le, puis envoie-le "
            f"toi-même.\n\n{proposal.preview}"
        )
        facts = MailDraftFacts(created=True, suspicious=proposal.touches_suspicious)
        view = (
            proposal.view.model_copy(update={"status": "created"})
            if isinstance(proposal.view, DraftView)
            else None
        )
        return ActionOutcome(
            CapabilityResult(display=display, facts=facts, view=view), undo_record=draft_id
        )

    def undo(self, record: Any, ctx: ActionContext) -> CapabilityResult:
        try:
            self._writer.delete_draft(str(record))
        except MailAuthError:
            return _error(ErrorCode.AUTH_EXPIRED)
        except MailSourceError:
            return _error(ErrorCode.SOURCE_UNAVAILABLE)
        except Exception as exc:
            logger.error("erreur imprévue dans %s : %s", self.name, describe_exception(exc))
            return _error(ErrorCode.INTERNAL_ERROR)
        return CapabilityResult(display="Brouillon supprimé.")


def _error(code: ErrorCode) -> CapabilityResult:
    return CapabilityResult(display="", error=code)


# --- Contexte du rédacteur ---------------------------------------------------------------
def conversation(source: DraftContextSource, mail: Email) -> list[Email]:
    """Le fil du mail visé, du plus ancien au plus récent, plafonné ; le mail visé en
    dernier s'il est le plus récent. Jamais le reste de la boîte."""
    mails = {m.id: m for m in source.thread(mail)}
    mails[mail.id] = mail
    ordered = sorted(mails.values(), key=lambda m: m.received_at)
    return ordered[-MAX_THREAD:]


# --- Vérifications par le CODE -----------------------------------------------------------
_LINK = re.compile(r"(?:https?://|www\.)[^\s<>\"')\]]+", re.IGNORECASE)
_ADDRESS = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def allowed_text(said: tuple[str, ...], thread: list[Email], recipient: Contact) -> str:
    """Ce qui peut légitimement apparaître dans le brouillon : ce qu'Hamza a écrit, le fil,
    l'adresse du destinataire."""
    parts = [*said, recipient.address]
    for mail in thread:
        parts += [mail.sender, mail.subject, mail.body]
    return "\n".join(parts).casefold()


def foreign_items(text: str, allowed: str) -> list[str]:
    """Liens et adresses du brouillon absents des messages d'Hamza et du fil."""
    found = [m.rstrip(".,;:!?") for m in [*_LINK.findall(text), *_ADDRESS.findall(text)]]
    return [item for item in found if item.casefold() not in allowed]


# --- Rendu (fait par le CODE) ------------------------------------------------------------
def display_name(sender: str) -> str:
    """« Paul Martin <paul@…> » → « Paul Martin »."""
    name = re.sub(r"\s*<[^>]*>\s*$", "", sender).strip()
    return name or sender


def reply_subject(subject: str) -> str:
    clean = single_line(subject)
    return clean if re.match(r"^(re|ré|tr|fw|fwd)\s*:", clean, re.IGNORECASE) else f"RE: {clean}"


def recipient_line(content: DraftContent) -> str:
    name, address = single_line(content.to_name), single_line(content.to_address)
    return address if name.casefold() == address.casefold() else f"{name} <{address}>"


def render_preview(
    content: DraftContent, reply_to: Ref | None, suspicious: bool, unknown_recipient: bool
) -> str:
    lines = [f"À : {recipient_line(content)}", f"Objet : {single_line(content.subject)}"]
    if reply_to:
        lines.append(f"(en réponse à {reply_to})")
    lines += ["─" * 40, content.body, "─" * 40]
    lines += draft_warnings(suspicious, unknown_recipient)
    return "\n".join(lines)


SUSPICIOUS_REPLY = (
    "⚠️ Le mail auquel tu réponds semble suspect : relis ce brouillon avec attention "
    "et vérifie l'expéditeur par un autre moyen."
)


def draft_warnings(suspicious: bool, unknown_recipient: bool) -> list[str]:
    warnings = []
    if unknown_recipient:
        warnings.append(UNKNOWN_RECIPIENT)
    if suspicious:
        warnings.append(SUSPICIOUS_REPLY)
    return warnings


def render_candidates(
    objects: ObjectStore, wanted: str, candidates: list[Contact]
) -> CapabilityResult:
    shown = candidates[:MAX_CANDIDATES]
    refs = [
        Ref(
            objects.register(
                kind="contact",
                prefix="c",
                key=contact.address.casefold(),
                payload=contact,
                facts=ContactFacts(last_sent=contact.last_sent),
            )
        )
        for contact in shown
    ]
    lines = [
        f"Plusieurs personnes correspondent à « {single_line(wanted)} » parmi celles à qui "
        "tu as écrit. Laquelle ?"
    ]
    lines += [
        f"  {ref}  {single_line(c.name)} <{single_line(c.address)}> · dernier mail le "
        f"{c.last_sent:%d/%m/%Y}"
        for ref, c in zip(refs, shown, strict=True)
    ]
    if len(candidates) > len(shown):
        lines.append(f"(et {len(candidates) - len(shown)} autre(s) : précise le nom)")
    view = ContactsView(
        title=lines[0],
        candidates=[
            ContactCard(ref=ref, name=c.name, address=c.address, last_sent=c.last_sent)
            for ref, c in zip(refs, shown, strict=True)
        ],
    )
    return CapabilityResult(
        display="\n".join(lines), facts=ContactChoiceFacts(candidates=refs), view=view
    )
