"""Politique du cœur (ADR 0016) : une règle, un test."""

import pytest

from kai.core.contract import Permission
from kai.core.policy import AUTO_EXECUTE_MAX, ActionProfile, Provenance, Verdict, policy

READ = frozenset({Permission.MAIL_READ})
WRITE = frozenset({Permission.MAIL_WRITE})
ALL = frozenset(Permission)


def action(
    *,
    count: int = 1,
    irreversible: bool = False,
    visible: bool = False,
    suspicious: bool = False,
) -> ActionProfile:
    return ActionProfile(
        irreversible=irreversible,
        visible_to_others=visible,
        count=count,
        touches_suspicious=suspicious,
    )


@pytest.mark.parametrize("provenance", list(Provenance))
def test_read_executes_whatever_the_provenance(provenance: Provenance) -> None:
    assert policy(READ, allowed=ALL, provenance=provenance, action=None) is Verdict.EXECUTE


def test_permission_outside_scope_is_refused() -> None:
    assert policy(WRITE, allowed=READ, provenance=Provenance.CLEAN, action=action()) is (
        Verdict.REFUSE
    )
    assert policy(WRITE, allowed=READ, provenance=Provenance.CLEAN, action=None) is Verdict.REFUSE


def test_read_holding_write_right_is_refused() -> None:
    assert policy(WRITE, allowed=ALL, provenance=Provenance.CLEAN, action=None) is Verdict.REFUSE


def test_action_without_write_right_is_refused() -> None:
    assert policy(READ, allowed=ALL, provenance=Provenance.CLEAN, action=action()) is (
        Verdict.REFUSE
    )


def test_small_clean_reversible_action_executes() -> None:
    verdict = policy(
        WRITE, allowed=ALL, provenance=Provenance.CLEAN, action=action(count=AUTO_EXECUTE_MAX)
    )
    assert verdict is Verdict.EXECUTE


@pytest.mark.parametrize(
    ("provenance", "profile"),
    [
        (Provenance.CLEAN, action(count=AUTO_EXECUTE_MAX + 1)),
        (Provenance.CONTAMINATED, action()),  # scénario de l'alerte bancaire archivée
        (Provenance.CLEAN, action(suspicious=True)),
    ],
)
def test_risky_reversible_action_needs_confirmation(
    provenance: Provenance, profile: ActionProfile
) -> None:
    assert policy(WRITE, allowed=ALL, provenance=provenance, action=profile) is Verdict.CONFIRM


@pytest.mark.parametrize(
    "profile", [action(irreversible=True), action(visible=True), action(visible=True, count=50)]
)
@pytest.mark.parametrize("provenance", list(Provenance))
def test_irreversible_or_visible_needs_a_code(
    provenance: Provenance, profile: ActionProfile
) -> None:
    verdict = policy(WRITE, allowed=ALL, provenance=provenance, action=profile)
    assert verdict is Verdict.CONFIRM_WITH_CODE


def test_contaminated_creates_only_executes_but_modifying_needs_confirmation() -> None:
    def profile(creates_only: bool) -> ActionProfile:
        return ActionProfile(
            irreversible=False,
            visible_to_others=False,
            count=1,
            touches_suspicious=False,
            creates_only=creates_only,
        )

    contaminated = Provenance.CONTAMINATED
    assert policy(WRITE, allowed=ALL, provenance=contaminated, action=profile(True)) is (
        Verdict.EXECUTE
    )
    assert policy(WRITE, allowed=ALL, provenance=contaminated, action=profile(False)) is (
        Verdict.CONFIRM
    )
