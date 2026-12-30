"""What a change was meant to lead to, and what came of it."""
import json
from datetime import date

import pytest

from app import cards, metrics, ops, outcomes, plan, triggers, workspace
from app.hub import hub
from tests.conftest import approve, week_draft
from tests.test_cli import run_cli
from tests.test_triggers import queued, settings  # noqa: F401


def draft(**expected):
    found = week_draft(6)
    easy = next(s for s in found["weeks"][0]["sessions"] if s["type"] == "easy")
    easy["distance_km"] -= 1
    found["changes"] = [{"week": 6, "day": easy["day"], "summary": "1 km shorter"}]
    found["expected"] |= expected
    return found


def later(monkeypatch, day):
    monkeypatch.setenv("OPENSTRIDE_TODAY", day)


def test_a_change_says_what_it_should_lead_to_and_when_to_look(demo_ws):
    errors = lambda given: plan.check(given, new=False)[1]
    assert errors(draft()) == []
    assert "`expected` is missing" in errors(draft(result=""))[0] and "`expected` is missing" in errors(draft() | {"expected": None})[0]
    assert "after today" in errors(draft(check_on="2026-11-25"))[0] and "after today" in errors(draft(check_on="2027-06-01"))[0]
    assert "YYYY-MM-DD" in errors(draft(check_on="soon"))[0] and "easy_pace" in errors(draft(measure="vibes"))[0]
    assert plan.as_draft(plan.load(), "", [6])["expected"] == {"result": "", "check_on": "", "measure": ""}  # for the agent to fill


def test_the_athlete_sees_it_and_a_proposal_left_too_long_is_out_of_date(demo_ws, monkeypatch):
    proposal = plan.draft(draft(measure="quality", check_on="2026-12-01"))
    card = cards.proposal_card(proposal.id)
    assert card["expected"] == {"result": "The week still holds every session.", "check_on": "2026-12-01", "measure": "quality"} and card["outcome"] is None
    later(monkeypatch, "2026-12-01")
    with pytest.raises(plan.PlanError):
        approve(proposal)
    assert plan.load_proposal(proposal.id).status == "stale"


def test_two_changes_on_the_same_measure_at_once_get_a_warning(demo_ws):
    approve(plan.draft(draft(measure="quality")))
    second = draft(measure="quality")
    second["weeks"][0]["sessions"][0]["edit_note"] = "x"
    assert any("which of the two" in w for w in plan.check(second, new=False)[2])
    second["expected"]["measure"] = "sleep"
    assert not any("which of the two" in w for w in plan.check(second, new=False)[2])


def test_the_day_comes_and_the_coach_is_asked_once(queued, monkeypatch):  # noqa: F811
    settings(morning_brief=False, week_end=False, nightly_analysis=False, wellness_signal=False, block_review=False)
    proposal = plan.draft(draft(measure="missed_sessions", check_on="2026-12-02"))
    approve(proposal)
    assert not triggers.check_changes(hub, date(2026, 11, 30)) and queued() == []
    later(monkeypatch, "2026-12-02")
    assert triggers.check_changes(hub, date(2026, 12, 2)) and not triggers.check_changes(hub, date(2026, 12, 2))
    origin, text = queued()[-1]
    assert origin == "change_check" and proposal.id in text and "check-change skill" in text
    assert "the day it was approved: " in text and "missed_sessions now: " in text and "The week still holds every session." in text
    assert not triggers.check_changes(hub, date(2026, 12, 3)) and proposal.id in triggers.changes_text()  # still open for the nightly run


def test_a_verdict_closes_it_and_is_on_the_card(demo_ws, monkeypatch):
    proposal = plan.draft(draft(measure="quality", check_on="2026-12-02"))
    with pytest.raises(ops.OpError, match="approved change"):
        ops.plan_outcome("coach", proposal.id, "met", "x")
    approve(proposal)
    waiting = json.loads(run_cli("plan", "checks")[0])
    assert [w["proposal"] for w in waiting] == [proposal.id] and not waiting[0]["due"] and waiting[0]["then"] == waiting[0]["now"]
    for given, problem in (({"verdict": "met"}, "--note"), ({"note": "x"}, "--verdict"), ({"later": "2026-11-20", "note": "x"}, "after today"), ({"verdict": "great", "note": "x"}, "verdict is"), ({"later": "soon", "note": "x"}, "YYYY-MM-DD")):
        with pytest.raises(ops.OpError, match=problem):
            ops.plan_outcome("coach", proposal.id, **given)
    assert ops.plan_outcome("coach", proposal.id, later="2026-12-09", note="Ill for a week")["check_on"] == "2026-12-09"
    ops.plan_outcome("coach", proposal.id, "partly", "Two of three went well.")
    assert cards.proposal_card(proposal.id)["outcome"]["verdict"] == "partly" and outcomes.waiting() == []
    assert workspace.changed(["proposals"]) == [] and workspace.log("proposals")[0]["message"].endswith("partly")


def test_then_is_measured_from_the_record_as_it_stood_that_day(demo_ws):
    before = metrics.compute(date(2026, 11, 12))
    assert max(r["date"] for r in before["runs"]) <= "2026-11-12" and before["summary"]["date"] == "2026-11-12"
