"""The daily measures: each worked out on numbers small enough to check by hand."""
import json
from datetime import date, timedelta

from app import metrics, mirror, plan, quality, workspace
from app.hub import hub
from app.models import MEASURES, DatedSession
from tests.conftest import approve
from tests.test_cli import run_cli
from tests.test_triggers import THREE, nightly, settings

EASY_FAST = 311  # 5:11/km


def checks(summary):
    return {c["check"]: c for c in summary["checks"]}


def tempo(*steps):
    return DatedSession(id="s1", day="Tue", date=date(2026, 11, 24), type="tempo", modality="run", title="Tempo", steps=[
        {"repeat": repeat, "distance_km": km, "target_pace": pace} for repeat, km, pace in steps])


def laps(*pairs):
    return {"intervals": [{"distance_km": km, "moving_time_s": seconds} for km, seconds in pairs]}


def test_delivery_is_the_fastest_laps_against_the_planned_hard_steps():
    session = tempo((1, 2, "5:11-6:13/km"), (1, 5, "4:40/km"), (1, 2, "5:11-6:13/km"))
    on_target = quality.delivery(session, laps((2, 690), (5, 1400), (2, 690)), EASY_FAST)
    assert (on_target["done_pct"], on_target["pace_gap_pct"], on_target["delivered_pct"]) == (100, 0.0, 100)
    short = quality.delivery(session, laps((2, 700), (3, 840), (1, 420)), EASY_FAST)
    assert (short["done_km"], short["done_pct"], short["pace_gap_pct"], short["delivered_pct"]) == (3.0, 60, 0.0, 60)
    slow = quality.delivery(session, laps((2, 700), *[(1, 294)] * 5, (2, 700)), EASY_FAST)  # 4:54, 5% slow
    assert (slow["done_pct"], slow["pace_gap_pct"], slow["delivered_pct"]) == (100, 5.0, 95)
    fast = quality.delivery(session, laps((2, 700), (5, 1330), (2, 700)), EASY_FAST)
    assert fast["pace_gap_pct"] == -5.0 and fast["delivered_pct"] == 100  # faster is not more
    walked = quality.delivery(session, laps((2, 700), (5, 1800)), EASY_FAST)
    assert walked["delivered_pct"] == 0 and walked["pace_gap_pct"] is None


def test_delivery_with_two_paces_and_what_cannot_be_measured():
    session = tempo((1, 3, "4:40/km"), (4, 0.4, "4:00/km"))
    both = quality.delivery(session, laps((2, 700), (3, 840), *[(0.4, 96), (0.4, 160)] * 4), EASY_FAST)
    assert both["planned_km"] == 4.6 and both["delivered_pct"] == 100 and both["pace_gap_pct"] == 0.0
    assert quality.delivery(tempo((1, 8, "5:20/km")), laps((4, 1000), (4, 1000)), EASY_FAST) is None  # nothing hard was planned
    assert quality.delivery(session, laps((8, 2400)), EASY_FAST) is None  # one lap can't tell work from warm-up


def test_easy_pace_is_read_at_one_heart_rate():
    hr = {"max": 190, "rest": 50, "easy": 141}
    row = {"avg_hr": 141, "moving_time_s": 3000, "distance_km": 10}
    assert metrics.easy_pace(row, {}, "easy", hr) == 300
    assert metrics.easy_pace(row | {"avg_hr": 150}, {}, "easy", hr) == round(300 * 100 / 91)  # more beats for the pace: slower at 141
    assert metrics.easy_pace(row, {"elevation_gain_m": 200}, "easy", hr) is None
    assert metrics.easy_pace(row, {}, "tempo", hr) is None and metrics.easy_pace(row, {}, "easy", None) is None
    assert metrics.easy_pace(row | {"avg_hr": 180}, {}, "unplanned", hr) is None


def test_the_usual_range_needs_a_baseline_and_leaves_the_last_week_out_of_it():
    day = date(2026, 11, 25)
    values = {day - timedelta(days=i): 60 + (i % 2) * 4 for i in range(7, 40)} | {day - timedelta(days=i): 50 for i in range(7)}
    found = metrics.against_usual(values, day, 2)
    assert found["avg_7d"] == 50 and 61 < found["usual"] < 63 and found["state"] == "below"
    few = {day - timedelta(days=i): 60 for i in range(15)}
    assert metrics.against_usual(few, day, 2)["state"] is None
    assert metrics.against_usual({}, day, 2) is None


def week(start, km, missed_runs=0, missed=None, planned=4, over=True):
    return {"start": start.isoformat(), "over": over, "runs_planned": planned, "run_km": km, "planned_km": km, "missed_runs": missed_runs,
            "missed": missed_runs if missed is None else missed, "skipped": 0, "missed_titles": []}


def test_the_volume_handled_is_what_was_run_in_weeks_with_nothing_missed():
    monday = date(2026, 8, 3)
    km = [(38, 0, 0), (40, 0, 0), (42, 0, 1), (44, 0, 0), (52, 0, 0), (55, 2, 2), (51, 1, 1), (36, 0, 0)]
    weeks = [week(monday + timedelta(weeks=i), volume, runs, everything) for i, (volume, runs, everything) in enumerate(km)]
    weeks.append(week(monday + timedelta(weeks=8), 90, over=False))  # not over yet
    weeks.insert(0, week(monday - timedelta(weeks=1), 70, planned=0))  # no plan that week
    answer = metrics.volume_handled(weeks)
    assert answer["weeks_judged"] == 8 and answer["enough"]
    assert answer["no_run_missed"]["highest"]["km"] == 52 and answer["no_run_missed"]["weeks"] == 6
    assert answer["no_run_missed"]["best_4_weeks"] == {"km_per_week": 44.5, "from": "2026-08-10"}
    assert answer["nothing_missed"]["best_4_weeks"] is None
    assert answer["bands"][-1] == {"km": "50-60", "weeks": 3, "no_run_missed": 1, "nothing_missed": 1}
    assert answer["weeks_without_a_plan"] == {"weeks": 1, "highest_km": 70}
    assert "52 km is the most in a week with no run missed" in metrics.volume_text(answer)
    assert "No finished week" in metrics.volume_text(metrics.volume_handled([]))


def quality_block(count, bad_sleep=5.5):
    """A quality session every third day; the first five are cut short, each after a bad night."""
    start, runs, rows, wellness = date(2026, 6, 1), [], [], []
    for i in range(count * 3 + 10):
        day = start + timedelta(days=i)
        index = (i - 10) // 3 if i >= 10 and (i - 10) % 3 == 0 else None
        bad = index is not None and index < 5
        wellness.append({"date": day.isoformat(), "sleep_h": bad_sleep if bad else 7.5 + (i % 3) * 0.1, "hrv": 60 + i % 5, "resting_hr": 50, "form": 0})
        rows.append({"key": f"r{i}", "date": day.isoformat(), "sport": "run", "distance_km": 8, "load": 60})
        if index is not None:
            got = 50 + index if bad else 98
            runs.append({"key": f"r{i}", "date": day.isoformat(), "start": "18:00", "kind": "tempo", "title": "Tempo", "rpe": None,
                         "quality": {"delivered_pct": got, "pace_gap_pct": 0.0}})
    return runs, rows, metrics.day_table(rows, wellness, date.fromisoformat(rows[-1]["date"])), wellness


def test_what_came_before_the_five_worst_is_set_against_all_the_others():
    answer = metrics.worst_sessions(*quality_block(16))
    assert answer["enough"] and [w["delivered_pct"] for w in answer["worst"]] == [50, 51, 52, 53, 54]
    sleep = next(f for f in answer["compared"] if f["factor"] == "sleep_h")
    assert sleep["worst"] == 5.5 and sleep["others"] >= 7.5 and sleep["cases"] == [5, 11] and sleep["separation"] == -1 and sleep["stands_out"]
    assert "sleep_h" in answer["stands_out"] and "strength_day_before" not in answer["stands_out"] and "start_hour" not in answer["stands_out"]
    assert "days_since_hard" not in answer["worst"][0]["before"] and answer["worst"][1]["before"]["days_since_hard"] == 3
    assert "sleep the night before, hours 5.5 against" in metrics.worst_text(answer)
    none = metrics.worst_sessions(*quality_block(16, bad_sleep=7.6))
    assert "sleep_h" not in none["stands_out"]


def test_few_sessions_are_listed_and_nothing_is_concluded():
    answer = metrics.worst_sessions(*quality_block(6))
    assert not answer["enough"] and len(answer["worst"]) == 3 and answer["stands_out"] == []
    assert "can't be told from chance" in metrics.worst_text(answer)
    assert "too few to rank" in metrics.worst_text(metrics.worst_sessions([], [], [], []))


def test_the_demo_block_measured(demo_ws):
    summary = metrics.refresh()
    found = checks(summary)
    assert set(found) == {"hrv", "resting_hr", "sleep", "easy_pace", "easy_runs", "long_run_drift", "quality", "volume", "longest_run", "missed_sessions", "paces", "pain", "effort", "feel", "other_measures", "run_measures"} == set(MEASURES)
    assert found["volume"]["state"] == "unknown"  # the record is three weeks old: no four weeks to compare with
    assert summary["worst_sessions"]["worst"][0]["title"] == "Tempo 5 km" and summary["worst_sessions"]["worst"][0]["delivered_pct"] == 55
    assert summary["volume_handled"]["no_run_missed"]["highest"]["km"] == 43.4
    assert summary["heart_rate"] == {"max": 188, "rest": 52, "easy": 140}
    weeks = [json.loads(line) for line in (metrics.folder() / "weeks.jsonl").read_text().splitlines()]
    assert [w["plan_week"] for w in weeks] == [1, 2, 3, 4] and [w["over"] for w in weeks] == [True, True, True, False]


def test_it_is_written_by_the_server_and_only_when_something_changed(demo_ws):
    metrics.refresh()
    head = workspace.head()
    metrics.refresh()
    assert workspace.head() == head and workspace.changed(["metrics"]) == []
    assert workspace.tier("metrics/summary.json") == "server"
    (metrics.folder() / "summary.json").write_text("{}")
    assert workspace.enforce() == ["metrics/summary.json"]
    assert json.loads((metrics.folder() / "summary.json").read_text())["date"] == "2026-11-25"


def test_a_correction_in_the_notes_counts_at_once(demo_ws):
    key = next(r["key"] for r in mirror.rows() if r["name"] == "Tempo bad")
    note = workspace.root() / "notes" / key / "match.json"
    note.parent.mkdir(parents=True)
    note.write_text('{"session_id": ""}')
    assert json.loads(run_cli("metrics", "worst")[0])["sessions_measured"] == 3
    assert json.loads(run_cli("metrics", "volume")[0])["weeks_with_a_missed_run"][0]["missed"] == ["Tue Tempo 5 km", "Tue Strength A", "Thu Strength B"]
    assert [r["date"] for r in json.loads(run_cli("metrics", "runs", "--since", "2026-11-20")[0])] == ["2026-11-21", "2026-11-22"]


def test_the_weeks_of_an_earlier_plan_still_count(demo_ws, monkeypatch):
    monkeypatch.setenv("OPENSTRIDE_TODAY", "2026-12-06")
    doc = plan.load()
    request = doc.request.model_dump(mode="json") | {"race_date": "2027-01-10"}
    weeks = plan.as_draft(doc, "")["weeks"][5:]
    for number, item in enumerate(weeks, 1):
        item["week_number"] = number
        for session in item["sessions"]:
            session["id"] = ""
    approve(plan.draft({"rationale": "Starting over.", "request": request, "weeks": weeks}, new=True))
    first, second = metrics.spans()
    assert first.doc.plan.weeks[0].start_date == date(2026, 11, 2) and second.start == date(2026, 12, 7) and first.end <= second.start
    judged = metrics.compute()["summary"]["volume_handled"]
    assert judged["weeks_judged"] >= 3 and judged["no_run_missed"]["highest"]["km"] == 43.4


def test_an_empty_workspace_has_metrics_too(ws):
    summary = metrics.refresh()
    assert all(c["state"] == "unknown" for c in summary["checks"]) and summary["volume_handled"]["weeks_judged"] == 0


def test_the_nightly_run_is_given_the_numbers_and_the_standing_questions(demo_ws):
    settings(week_end=False)
    nightly(lambda request: [("say", "Nothing new.")], THREE)
    prompt = hub.runtime.requests[0].prompt
    assert "Which weekly volume have I handled without missed sessions? 43.4 km" in prompt
    assert "What came before my five worst quality sessions? Lowest share of the planned work: 2026-11-10 Tempo 5 km (55%)" in prompt
    assert (metrics.folder() / "summary.json").exists()


def test_metrics_that_fail_do_not_stop_the_night(demo_ws, monkeypatch):
    settings(week_end=False)

    def broken(today=None):
        raise RuntimeError("no")

    monkeypatch.setattr(metrics, "compute", broken)
    assert nightly(lambda request: [("say", "Nothing new.")], THREE) == [["nightly_analysis"]]
    assert "could not be computed tonight" in hub.runtime.requests[0].prompt
