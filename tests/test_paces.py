"""Paces that follow the record: what counts as a newer result, and the draft that moves the plan to it."""
import json
from datetime import date, timedelta

import pytest

from app import cards, mirror, paces, plan, providers, triggers, workspace
from app.hub import hub
from app.providers import base
from app.providers.demo import Demo
from tests.conftest import approve
from tests.test_cli import run_cli
from tests.test_triggers import queued  # noqa: F401  (a fixture)

TEST_5K = ("5 km test", 5.0, 1230)  # 20:30, VDOT 48.4 against the plan's 46.5


def lap(km, seconds, start, hr=0):
    return {"type": "lap", "label": "", "start_s": start, "end_s": start + seconds, "distance_km": km, "moving_time_s": seconds, "avg_hr": hr}


def ran(day, name, km, seconds, **fields):
    given = {"moving_time_s": seconds, "elapsed_time_s": seconds, "avg_hr": 172, "intervals": [lap(km, seconds, 0, 172)]} | fields
    return base.activity(
        id=f"x{day}{name}", provider="demo", date=day, start_local=f"{day}T08:00:00", sport="run", name=name, distance_km=km, **given,
        source=json.loads(json.dumps({"name": name, "km": km} | given)),  # a change in any of it is a change in the record
    )


class Extra(Demo):
    def __init__(self, *rows):
        super().__init__()
        self.extra = list(rows)

    def activities(self, oldest, newest):
        return super().activities(oldest, newest) + [r for r in self.extra if oldest.isoformat() <= r["date"] <= newest.isoformat()]


def after(*rows):
    providers.use(Extra(*rows))
    mirror.sync()
    return paces.review()


def test_nothing_new_leaves_the_paces_alone(demo_ws):
    review = paces.review()
    assert review["paces"]["current_vdot"] == 46.5 and review["suggestion"] is None and not review["benchmark_due"]
    assert review["from"] == {"distance_km": 10.0, "time": "44:00", "date": None, "age_days": None}
    assert all(e["kind"] == "training" for e in review["evidence"])


@pytest.mark.parametrize("goal, days, state", [(48.0, 56, "on_track"), (49.0, 56, "behind"), (48.0, 14, "behind"), (46.0, 56, "on_track"), (45.5, 56, "too_easy")])
def test_the_goal_is_held_against_what_can_be_gained_before_the_race(demo_ws, goal, days, state):
    doc = plan.load()  # VDOT 46.5 today, and 2 points to gain in 8 weeks
    doc.paces.goal_vdot = goal
    found = paces.goal_check(doc, doc.request.race_date - timedelta(days=days))
    assert found["state"] == state and found["gap_vdot"] == round(goal - 46.5, 1)


def test_there_is_no_verdict_without_a_goal_time_or_a_race_ahead(demo_ws):
    doc = plan.load()
    assert paces.review()["goal_check"]["goal_time"] == doc.request.goal_time
    assert paces.goal_check(doc, doc.request.race_date) is None
    doc.paces.goal_vdot = None
    assert paces.goal_check(doc, date(2026, 11, 25)) is None


def test_a_faster_test_is_suggested_with_the_paces_it_gives(demo_ws):
    chosen = after(ran("2026-11-24", *TEST_5K))["suggestion"]
    assert (chosen["distance_km"], chosen["time"], chosen["direction"], chosen["kind"]) == (5.0, "20:30", "faster", "result")
    assert chosen["vdot"] == 48.4 and chosen["paces"]["threshold"] < "4:37/km" and chosen["cautions"] == []
    assert chosen["paces"]["race_pace"] == "4:16/km"  # the goal's, which fitness doesn't move


def test_a_slower_test_asks_before_it_counts_and_a_jogged_or_hilly_one_does_not(demo_ws):
    slow = ("5 km test", 5.0, 1380)
    chosen = after(ran("2026-11-24", *slow))["suggestion"]
    assert chosen["direction"] == "slower" and "all out" in chosen["cautions"][0]
    assert after(ran("2026-11-24", *slow, avg_hr=140, intervals=[]))["suggestion"] is None
    assert after(ran("2026-11-24", *slow, elevation_gain_m=100))["suggestion"] is None


def test_training_shows_fitness_is_at_least_that_and_never_less(demo_ws):
    chosen = after(ran("2026-11-24", "Morning run", 5.0, 1230))["suggestion"]
    assert chosen["kind"] == "training" and "at least this" in chosen["cautions"][0]
    assert after(ran("2026-11-24", "Morning run", 5.0, 1310))["suggestion"] is None  # VDOT 45: slower, and only training
    assert after(ran("2026-11-24", "5 km race pace", 5.0, 1380))["suggestion"] is None  # "race pace" is not a race


def test_a_test_with_its_warm_up_in_the_same_recording_is_found_by_its_laps(demo_ws):
    laps = [lap(2, 720, 0, 130), *(lap(1, 246, 720 + i * 246, 175) for i in range(5)), lap(2, 760, 1950, 140)]
    chosen = after(ran("2026-11-24", "Test", 9.0, 2710, avg_hr=150, intervals=laps))["suggestion"]
    assert (chosen["stretch"], chosen["distance_km"], chosen["time"], chosen["kind"], chosen["avg_hr"]) == ("laps 2 to 6", 5, "20:30", "result", 175)


def test_rests_between_reps_are_part_of_the_time(demo_ws):
    laps = [lap(1, 230, i * 410, 175) for i in range(5)]  # three minutes standing after each
    assert after(ran("2026-11-24", "5 x 1 km", 5.0, 1150, elapsed_time_s=1870, intervals=laps))["suggestion"] is None
    for item in laps:  # with no clock times a rest can't be seen, so laps are not joined
        item["start_s"] = item["end_s"] = None
    assert after(ran("2026-11-24", "5 x 1 km", 5.0, 1150, elapsed_time_s=1870, intervals=laps))["suggestion"] is None


def test_a_benchmark_is_due_when_the_result_is_old_and_the_race_is_not_near(demo_ws, monkeypatch):
    monkeypatch.setenv("OPENSTRIDE_TODAY", "2026-12-12")
    assert not paces.review()["benchmark_due"]
    monkeypatch.setenv("OPENSTRIDE_TODAY", "2026-12-14")  # six weeks after the plan began
    assert paces.review()["benchmark_due"]
    monkeypatch.setenv("OPENSTRIDE_TODAY", "2026-12-28")  # thirteen days before the race
    assert not paces.review()["benchmark_due"]


def test_repacing_moves_the_runs_ahead_and_nothing_else(demo_ws):
    before = plan.load()
    draft = paces.repace(5.0, "20:30", date(2026, 11, 24))
    proposal = plan.draft(draft)
    assert plan.load().model_dump() == before.model_dump()  # a draft, like any other
    card = cards.proposal_card(proposal.id)
    assert card["paces"]["before"]["easy"] == "5:11-6:13/km" and card["paces"]["after"] == proposal.doc.paces.model_dump()
    doc = approve(proposal)
    assert doc.paces.current_vdot == 48.4 and doc.request.recent_race_time == "20:30" and doc.request.recent_race_date == date(2026, 11, 24)
    old = {s.id: s for s in before.plan.sessions()}
    named = {getattr(before.paces, n): getattr(doc.paces, n) for n in ("easy", "marathon", "threshold", "interval", "repetition")}
    moved = 0
    for session in doc.plan.sessions():
        was = old[session.id]
        assert (session.date, session.type, session.distance_km, session.duration_min, session.status) == (was.date, was.type, was.distance_km, was.duration_min, was.status)
        if session.date <= date(2026, 11, 25) or session.modality != "run" or session.type == "race":
            assert session == was
        elif was.target_pace in named:
            assert session.target_pace == named[was.target_pace]
            assert all(new.target_pace == named.get(old_step.target_pace, new.target_pace) for old_step, new in zip(was.steps, session.steps))
            moved += 1
    assert moved > 15
    assert paces.review()["from"]["date"] == "2026-11-24"
    assert cards.proposal_card(proposal.id)["paces"]["before"]["easy"] == "5:11-6:13/km"  # still what it changed, once approved


def test_a_pace_with_no_name_keeps_its_effort_and_goal_pace_stays(demo_ws):
    doc = plan.load()
    mover = paces.Mover(doc.paces, paces.paces_from(doc, 5.0, "20:30"))
    session = {"title": "Progression", "description": "Last 3 km at 4:16/km goal pace, jog 2:00 between", "target_pace": "4:50/km",
               "steps": [{"description": "Finish at 4:37/km", "target_pace": "4:16/km"}, {"description": "", "target_pace": "RPE 4"}]}
    moved = mover.session(session)
    assert moved["description"] == session["description"]  # goal pace, and a duration that is no pace
    assert "4:35/km" < moved["target_pace"] < "4:50/km"
    assert moved["steps"][0]["target_pace"] == "4:16/km" and moved["steps"][0]["description"] == f"Finish at {mover.new.threshold}"
    assert moved["steps"][1]["target_pace"] == "RPE 4"


def test_a_result_the_athlete_turned_down_is_not_raised_again(queued):  # noqa: F811
    providers.use(Extra())
    triggers.sync_now(hub)
    providers.use(Extra(ran("2026-11-25", *TEST_5K)))
    triggers.sync_now(hub)
    text = hub.agent.pending[0].text
    assert "review-run" in text and "update-paces skill" in text and "20:30" in text
    key = paces.review()["suggestion"]["key"]
    plan.reject(plan.draft(paces.repace(5.0, "20:30", date(2026, 11, 25))).id, "It was downhill")
    assert paces.review()["suggestion"]["rejected_before"] and triggers.paces_note([key]) == ""


def test_the_commands(demo_ws):
    assert json.loads(run_cli("paces")[0])["suggestion"] is None
    assert "both --race and --time" in run_cli("paces", "--race", "5k", expect=1)[1]
    assert "Nothing in the record" in run_cli("plan", "repace", expect=1)[1]
    path = workspace.root() / "scratch" / "draft.json"
    assert "Wrote" in run_cli("plan", "repace", "--race", "5k", "--time", "20:30", "--date", "2026-11-24", "-o", str(path))[0]
    assert json.loads(run_cli("plan", "validate", "--from", str(path))[0])["valid"]
    after(ran("2026-11-24", *TEST_5K))
    assert json.loads(run_cli("plan", "repace")[0])["request"] == {"recent_race_distance_km": 5.0, "recent_race_time": "20:30", "recent_race_date": "2026-11-24"}
    assert "at least 3 km" in run_cli("plan", "repace", "--race", "1", "--time", "3:30", expect=1)[1]


def test_with_no_plan_the_record_still_offers_a_result(ws):
    review = after(ran("2026-11-24", *TEST_5K))
    assert review["paces"] is None and review["evidence"][0]["time"] == "20:30"
    with pytest.raises(plan.PlanError, match="no plan yet"):
        paces.repace(5.0, "20:30", date(2026, 11, 24))
