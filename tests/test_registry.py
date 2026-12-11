import pytest
from pydantic import BaseModel

from kai.core.contract import (
    ActionCapability,
    ActionContext,
    ActionOutcome,
    Capability,
    CapabilityResult,
    ErrorCode,
    Nature,
    Permission,
    Proposal,
)
from kai.core.decision import decision_schema
from kai.core.registry import CapabilityRegistry, RegistryError


class NoInput(BaseModel):
    pass


def make_capability(name: str, description: str = "Fait quelque chose.") -> Capability[NoInput]:
    class Dummy(Capability[NoInput]):
        input_model = NoInput

        def run(self, params: NoInput) -> CapabilityResult:
            return CapabilityResult(display="ok")

    Dummy.name = name
    Dummy.description = description
    Dummy.nature = Nature.FUNCTION
    Dummy.permissions = frozenset({Permission.MAIL_READ})
    return Dummy()


def test_register_and_get() -> None:
    registry = CapabilityRegistry()
    capability = make_capability("tv.power")
    registry.register(capability)
    assert registry.get("tv.power") is capability
    assert registry.names() == ["tv.power"]


@pytest.mark.parametrize("name", ["tv", "TV.power", "tv.", ".power", "tv power", "tv-power"])
def test_invalid_names_are_rejected(name: str) -> None:
    with pytest.raises(RegistryError, match="nom invalide"):
        CapabilityRegistry().register(make_capability(name))


def test_duplicate_is_rejected() -> None:
    registry = CapabilityRegistry()
    registry.register(make_capability("tv.power"))
    with pytest.raises(RegistryError, match="déjà"):
        registry.register(make_capability("tv.power"))


def test_empty_description_is_rejected() -> None:
    with pytest.raises(RegistryError, match="description"):
        CapabilityRegistry().register(make_capability("tv.power", description="  "))


def test_mutable_permissions_are_rejected() -> None:
    capability = make_capability("tv.power")
    type(capability).permissions = {Permission.MAIL_READ}  # type: ignore[assignment]
    with pytest.raises(RegistryError, match="frozenset"):
        CapabilityRegistry().register(capability)


def test_decision_schema_lists_exactly_the_registered_capabilities() -> None:
    schema = decision_schema(["mail.summarize", "tv.power"])
    assert schema["properties"]["capability"]["enum"] == ["mail.summarize", "tv.power"]


def test_decision_schema_without_capabilities_only_allows_answers() -> None:
    schema = decision_schema([])
    assert schema["properties"]["action"]["enum"] == ["answer"]
    assert "capability" not in schema["properties"]


# --- Droits cohérents avec la forme (ADR 0016, Q4) ---------------------------------------
class _Action(ActionCapability[NoInput]):
    name = "test.act"
    description = "Agit."
    nature = Nature.FUNCTION
    permissions = frozenset({Permission.MAIL_WRITE})
    input_model = NoInput

    def propose(self, params: NoInput, ctx: ActionContext) -> Proposal | ErrorCode:
        return Proposal(preview="", count=1)

    def execute(self, proposal: Proposal, ctx: ActionContext) -> ActionOutcome:
        return ActionOutcome(CapabilityResult(display="ok"))


def test_reversible_action_without_undo_is_rejected() -> None:
    with pytest.raises(RegistryError, match="undo"):
        CapabilityRegistry().register(_Action())


def test_irreversible_action_without_undo_is_accepted() -> None:
    class Irreversible(_Action):
        irreversible = True

    CapabilityRegistry().register(Irreversible())


def test_action_without_write_right_is_rejected() -> None:
    class ReadOnly(_Action):
        irreversible = True
        permissions = frozenset({Permission.MAIL_READ})

    with pytest.raises(RegistryError, match="droit d'écriture"):
        CapabilityRegistry().register(ReadOnly())


def test_read_capability_with_write_right_is_rejected() -> None:
    capability = make_capability("mail.peek")
    type(capability).permissions = frozenset({Permission.MAIL_READ, Permission.MAIL_WRITE})
    with pytest.raises(RegistryError, match="lecture ne peut pas"):
        CapabilityRegistry().register(capability)
