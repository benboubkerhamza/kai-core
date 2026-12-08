import pytest
from pydantic import BaseModel

from kai.core.contract import Capability, CapabilityResult, Nature, Permission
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
