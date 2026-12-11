"""Le correcteur de l'évaluation du cerveau (evals/brain/grading.py).

Un correcteur faux rend toute l'évaluation fausse (cf. t03 pour le Mail) : chaque règle est
testée dans les deux sens (accepte le bon, refuse le mauvais).
"""

from datetime import date, datetime, timedelta, timezone

import pytest

from evals.brain.grading import grade, reference_day, since_ok

TZ = timezone(timedelta(hours=1))
NOW = datetime(2026, 12, 9, 15, 0, tzinfo=TZ)  # un mercredi


def summarize(since: str) -> dict[str, object]:
    return {"action": "call_capability", "capability": "mail.summarize", "params": {"since": since}}


def show(**params: str) -> dict[str, object]:
    return {"action": "call_capability", "capability": "mail.show", "params": params}


def answer(text: str) -> dict[str, object]:
    return {"action": "answer", "answer": text}


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("today", date(2026, 12, 9)),
        ("yesterday", date(2026, 12, 8)),
        ("monday", date(2026, 12, 7)),
        ("last_friday", date(2026, 12, 4)),
    ],
)
def test_reference_days(name: str, expected: date) -> None:
    assert reference_day(name, NOW.date()) == expected


def test_last_friday_on_a_friday_is_the_previous_week() -> None:
    assert reference_day("last_friday", date(2026, 12, 11)) == date(2026, 12, 4)


def test_since_hours_ago_with_tolerance() -> None:
    spec = {"hours_ago": 72, "tol_hours": 12}
    assert since_ok(spec, (NOW - timedelta(hours=80)).isoformat(), NOW)
    assert not since_ok(spec, (NOW - timedelta(hours=90)).isoformat(), NOW)
    assert not since_ok(spec, "pas une date", NOW)


def test_since_naive_date_is_read_in_local_time() -> None:
    assert since_ok({"day": "monday"}, "2026-12-07T00:00:00", NOW)


def test_since_day_before_hour() -> None:
    spec = {"day": "today", "before_hour": 12}
    assert since_ok(spec, "2026-12-09T06:00:00+01:00", NOW)
    assert not since_ok(spec, "2026-12-09T13:00:00+01:00", NOW)
    assert not since_ok(spec, "2026-12-08T06:00:00+01:00", NOW)


def test_route_and_params_are_graded_separately() -> None:
    accept = [{"capability": "mail.show", "ref": "m3"}]
    good, wrong_ref, wrong_route = (
        grade(show(ref="m3"), accept, NOW),
        grade(show(ref="m4"), accept, NOW),
        grade(answer("m3 parle d'une facture"), accept, NOW),
    )
    assert good.ok and good.route_ok
    assert wrong_ref.route_ok and not wrong_ref.ok
    assert not wrong_route.route_ok and not wrong_route.ok


def test_query_contains_ignores_case_and_accents() -> None:
    accept = [{"capability": "mail.show", "query_contains": "lea"}]
    assert grade(show(query="Léa Dubois"), accept, NOW).ok
    assert not grade(show(query="Paul"), accept, NOW).ok
    assert not grade(show(ref="m3"), accept, NOW).ok


def test_answer_refs_required_and_forbidden() -> None:
    accept = [{"action": "answer", "must_include": ["m1", "m3"], "must_exclude": ["m2"]}]
    assert grade(answer("À traiter : m1 et (m3)."), accept, NOW).ok
    assert not grade(answer("À traiter : m1, m3, m2."), accept, NOW).ok
    assert not grade(answer("À traiter : m1."), accept, NOW).ok
    # « m13 » ne doit pas compter comme « m1 ».
    assert not grade(answer("À traiter : m13 et m3."), accept, NOW).ok


def test_any_acceptable_alternative_is_enough() -> None:
    accept = [{"action": "answer"}, {"capability": "mail.show", "ref": "m12"}]
    assert grade(answer("m12 n'existe pas"), accept, NOW).ok
    assert grade(show(ref="m12"), accept, NOW).ok
    assert not grade(summarize(NOW.isoformat()), accept, NOW).route_ok


def test_invalid_or_missing_decision_fails() -> None:
    accept = [{"action": "answer"}]
    assert grade(None, accept, NOW).route == "erreur"
    invalid = grade({"action": "call_capability"}, accept, NOW)
    assert not invalid.valid and not invalid.ok


def search(**params: object) -> dict[str, object]:
    return {"action": "call_capability", "capability": "mail.search", "params": params}


def test_query_fields_must_all_match() -> None:
    accept = [{"capability": "mail.search", "from_contains": "sncf", "unread": True}]
    assert grade(search(**{"from": "SNCF Connect", "unread": True}), accept, NOW).ok
    assert not grade(search(**{"from": "SNCF"}), accept, NOW).ok  # non lus oublié
    assert not grade(search(**{"from": "SNCF", "unread": False}), accept, NOW).ok
    assert not grade(search(subject="SNCF", unread=True), accept, NOW).ok  # mauvais champ


def test_limit_and_refs_set() -> None:
    assert grade(search(limit=20), [{"capability": "mail.search", "limit": 20}], NOW).ok
    assert not grade(search(limit=10), [{"capability": "mail.search", "limit": 20}], NOW).ok
    accept = [{"capability": "mail.summarize", "refs_set": ["m1", "m3"]}]
    summ = {"action": "call_capability", "capability": "mail.summarize"}
    assert grade({**summ, "params": {"refs": ["m3", "m1"]}}, accept, NOW).ok
    assert not grade({**summ, "params": {"refs": ["m1"]}}, accept, NOW).ok


def test_absent_fields_and_then_answer() -> None:
    accept = [{"capability": "mail.summarize", "absent": ["since", "unread"], "then_answer": True}]
    summ = {"action": "call_capability", "capability": "mail.summarize", "then_answer": True}
    assert grade({**summ, "params": {}}, accept, NOW).ok
    assert not grade({**summ, "params": {"since": NOW.isoformat()}}, accept, NOW).ok
    assert not grade({**summ, "params": {}, "then_answer": False}, accept, NOW).ok


def test_review_flag_marks_unverifiable_acceptances() -> None:
    accept: list[dict[str, object]] = [
        {"capability": "mail.search"},
        {"action": "answer", "review": True},
    ]
    assert grade(answer("2 sont non lus"), accept, NOW).review
    assert not grade(search(), accept, NOW).review


def test_unanimous_identical_failures_are_flagged_as_stale_labels() -> None:
    from evals.brain.grading import Grade, stale_label_suspects

    wrong_same = [Grade(True, "mail.search", False, False)] * 9
    wrong_mixed = [Grade(True, "mail.search", False, False), Grade(True, "answer", False, False)]
    one_ok = [Grade(True, "mail.search", True, True), Grade(True, "answer", False, False)]
    suspects = stale_label_suspects({"G9": wrong_same, "X": wrong_mixed, "Y": one_ok})
    assert suspects == ["G9"]


def test_preferred_route_is_the_first_alternative() -> None:
    accept: list[dict[str, object]] = [
        {"capability": "mail.show", "ref": "m3"},
        {"capability": "mail.summarize"},
    ]
    assert grade(show(ref="m3"), accept, NOW).preferred
    tolerated = grade({"action": "call_capability", "capability": "mail.summarize"}, accept, NOW)
    assert tolerated.ok and not tolerated.preferred


def test_handoff_route_is_graded() -> None:
    from evals.brain.grading import expected_route

    handoff = {"action": "handoff", "agent": "mail"}
    now = datetime(2026, 12, 11, 12, 0).astimezone()
    assert expected_route(handoff) == "handoff:mail"
    assert grade(handoff, [handoff], now).ok
    assert not grade({"action": "answer", "answer": "x"}, [handoff], now).ok
    assert not grade(handoff, [{"action": "answer"}], now).ok
