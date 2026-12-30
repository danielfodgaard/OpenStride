"""What the metrics are built on: telling a change from chance, reading reps out of a recording, every number there is, pain."""
import random
from datetime import date, timedelta

import pytest

from app import metrics, mirror, pain, quality, signals, stats, workspace
from app.models import DatedSession
from tests.test_cli import run_cli

TODAY = date(2026, 11, 25)


# --- chance -----------------------------------------------------------------------------------
def test_a_change_counts_only_when_it_is_larger_than_the_numbers_vary_by_themselves():
    noisy, steady = [340, 360, 335, 355, 350], [346, 347, 345, 346, 347]
    assert not stats.moved([(noisy, [v + 8 for v in noisy])])["real"]
    shift = stats.moved([(steady, [v + 8 for v in steady])])
    assert shift["real"] and shift["change"] == pytest.approx(-8) and shift["cases"] == [5, 5]
    assert not stats.moved([(steady, [v + 8 for v in steady])], smallest=10)["real"]
    assert stats.moved([([340], [350])]) is None and stats.moved([(steady, [])]) is None


def test_like_is_compared_with_like():
    cool, hot = [340, 341, 342], [370, 371, 372]
    assert stats.moved([(cool, cool), (hot, hot * 3)])["change"] == 0  # more hot runs before is not getting faster


def test_the_more_things_are_compared_the_larger_a_difference_has_to_be():
    draw = random.Random(4)
    cases = [{f"x{k}": draw.random() for k in range(80)} | {"told": (0 if i < 5 else 1) + draw.random() / 4} for i in range(20)]
    alone = stats.apart(cases, set(range(5)), ["x0"], (4, 8)) + stats.apart(cases, set(range(5)), ["told"], (4, 8))
    among = {f["name"]: f for f in stats.apart(cases, set(range(5)), [*(f"x{k}" for k in range(80)), "told"], (4, 8))}
    assert among["told"]["separation"] == -1 and among["told"]["chance"] >= alone[1]["chance"] and among["told"]["chance"] <= 0.05
    assert sum(f["chance"] <= stats.CHANCE for f in among.values()) <= 2
    assert stats.apart(cases, set(range(3)), ["told"], (4, 8)) == [] and stats.apart([{"a": 1}] * 20, set(range(5)), ["a"], (4, 8)) == []


# --- quality from the recording ---------------------------------------------------------------
def session(repeat, km, pace):
    return DatedSession.model_validate({"id": "s1", "day": "Tue", "date": "2026-11-24", "type": "intervals", "modality": "run", "title": "Reps",
                                        "steps": [{"repeat": repeat, "distance_km": km, "target_pace": pace}]})


def ran(parts, auto_km=1.0):
    """A run of (km, seconds per km), second by second, with the watch's automatic laps."""
    metres, laps, last = [0.0], [], 0
    for km, pace in parts:
        for _ in range(round(km * pace)):
            metres.append(metres[-1] + 1000 / pace)
            if metres[-1] - metres[last] >= auto_km * 1000:
                laps.append({"distance_km": (metres[-1] - metres[last]) / 1000, "moving_time_s": len(metres) - 1 - last})
                last = len(metres) - 1
    laps.append({"distance_km": (metres[-1] - metres[last]) / 1000, "moving_time_s": len(metres) - 1 - last})
    return {"distance_km": metres[-1] / 1000, "intervals": laps}, {"columns": {"time_s": list(range(len(metres))), "distance_m": metres}}


REPS = [(2.3, 345), *[(0.4, 235), (0.4, 400)] * 8, (2, 345)]


def test_automatic_laps_do_not_make_a_good_session_look_bad():
    planned = session(8, 0.4, "3:55/km")
    record, recording = ran(REPS)
    assert quality.delivery(planned, record, 311)["delivered_pct"] < 40  # what the laps alone would say
    found, why = quality.measure(planned, record, 311, lambda: recording)
    assert found["from"] == "recording" and found["delivered_pct"] >= 97 and abs(found["pace_gap_pct"]) < 2 and why == ""
    short, recording = ran([(2.3, 345), *[(0.4, 235), (0.4, 400)] * 4, (4, 345)])
    assert 47 <= quality.measure(planned, short, 311, lambda: recording)[0]["delivered_pct"] <= 53


def test_without_a_recording_nothing_is_claimed():
    planned, (record, _) = session(8, 0.4, "3:55/km"), ran(REPS)
    assert quality.measure(planned, record, 311, lambda: None) == (None, "no recording yet")
    found, why = quality.measure(planned, record, 311, lambda: {"columns": {"time_s": [], "distance_m": []}})
    assert found is None and "no usable recording" in why
    assert quality.measure(session(1, 8, "6:00/km"), record, 311, lambda: None) == (None, "")  # nothing hard was planned


def test_a_lap_for_each_rep_is_used_as_it_is():
    laps = [{"distance_km": km, "moving_time_s": round(km * pace)} for km, pace in REPS]
    found, _ = quality.measure(session(8, 0.4, "3:55/km"), {"distance_km": 10.7, "intervals": laps}, 311, lambda: pytest.fail("the recording is not needed"))
    assert found["from"] == "laps" and found["delivered_pct"] == 100
    tempo, _ = ran([(2, 345), (5, 277), (2, 345)])
    assert quality.measure(session(1, 5, "4:37/km"), tempo, 311, lambda: None)[0]["delivered_pct"] >= 97  # long enough for 1 km laps to show it


def test_the_server_fetches_the_recordings_it_needs_and_asks_once_a_day(demo_ws, monkeypatch):
    asked = []
    monkeypatch.setattr(metrics, "run_table", lambda *a: [{"key": "a", "unmeasured": "no recording yet"}, {"key": "b", "unmeasured": ""}, {"key": "c", "unmeasured": "no recording yet"}])

    def streams(key):
        asked.append(key)
        if key == "a":
            raise mirror.NotFound("gone")

    monkeypatch.setattr(mirror, "streams", streams)
    assert metrics.fetch_recordings() == 1 and asked == ["c", "a"]
    metrics.fetch_recordings()
    assert asked == ["c", "a", "c"]


# --- the checks -------------------------------------------------------------------------------
def easy(day, pace=345, temp=12.0, **more):
    return {"key": day.isoformat(), "date": day.isoformat(), "kind": "easy", "easy_pace_s": pace, "temp_c": temp, "temp_from": "weather" if temp is not None else "",
            "quality": None, "unmeasured": "", "rpe": None, "feel": None} | more


def block(now, then):
    return [easy(TODAY - timedelta(days=3 * i + 1), **v) for i, v in enumerate(now)] + [easy(TODAY - timedelta(days=29 + 3 * i), **v) for i, v in enumerate(then)]


def test_heat_and_noise_are_not_a_change_in_fitness():
    hr = {"easy": 140}
    paces = [340, 352, 346, 338, 355, 344]
    noise = metrics.easy_pace_check(block([{"pace": p + 6} for p in paces], [{"pace": p} for p in paces]), hr, TODAY)
    assert noise["state"] == "ok" and "within what runs differ by themselves" in noise["text"]
    real = metrics.easy_pace_check(block([{"pace": p - 25} for p in paces], [{"pace": p} for p in paces]), hr, TODAY)
    assert real["state"] == "look" and real["change_s"] == -25 and real["now_s"] == real["before_s"] - 25 and "faster" in real["text"]
    hot = metrics.easy_pace_check(block([{"pace": p + 25, "temp": 28.0} for p in paces], [{"pace": p} for p in paces]), hr, TODAY)
    assert hot["state"] == "unknown" and "same weather" in hot["text"]
    blind = metrics.easy_pace_check(block([{"pace": p, "temp": None} for p in paces], [{"pace": p, "temp": None} for p in paces]), hr, TODAY)
    assert blind["state"] == "ok" and "known for 0 of 12" in blind["text"]


def test_rpe_creeping_up_is_seen_and_a_better_feel_is_not_a_warning():
    now, then = [{"rpe": r, "feel": 1} for r in (5, 6, 5, 5)], [{"rpe": r, "feel": 3} for r in (3, 3, 4, 3, 3, 4, 3, 3)]
    runs = [easy(TODAY - timedelta(days=3 * i + 1), **v) for i, v in enumerate(now)] + [easy(TODAY - timedelta(days=15 + 5 * i), **v) for i, v in enumerate(then)]
    effort, feel = metrics.felt_checks(runs, TODAY)
    assert effort["state"] == "look" and effort["change"] == 2.0 and "higher" in effort["text"]
    assert feel["state"] == "ok" and "better" in feel["text"]
    assert [c["state"] for c in metrics.felt_checks(runs[:4], TODAY)] == ["unknown", "unknown"]


# --- every number there is --------------------------------------------------------------------
def test_numbers_are_found_whatever_they_are_called_and_wherever_they_are():
    reply = {"data": [{"calendarDate": "2026-11-24", "userId": 7, "overall": {"score": 81}, "startTimestampGMT": 1, "sleepStartTimestampLocal": 1764023400000,
                       "ready": True, "curve": [{"t": 1, "level": 5}]}, {"calendarDate": "2026-11-25", "overall": {"score": 64}}]}
    found = signals.flatten(reply, "sleep")
    assert found["2026-11-24"]["sleep.data.overall.score"] == 81 and found["2026-11-25"] == {"sleep.data.overall.score": 64}
    assert set(found["2026-11-24"]) == {"sleep.data.overall.score", "sleep.data.sleepStartHour"} and 0 <= found["2026-11-24"]["sleep.data.sleepStartHour"] < 36
    nested = signals.flatten([{"sleepNeed": {"calendarDate": "2026-11-23", "baseline": 480}, "awake": 3}], "sleep")
    assert nested["2026-11-23"] == {"sleep.sleepNeed.baseline": 480, "sleep.awake": 3}


def test_what_the_session_itself_changed_is_not_said_to_come_before_it():
    days = {"2026-11-24": {"steps": 9000, "sleepScore": 50}, "2026-11-25": {"steps": 21000, "sleepScore": 80}}
    assert signals.before(days, "2026-11-25", "2026-11-24") == {"sleepScore (that morning)": 80, "steps (the day before)": 9000}


def test_a_number_that_only_repeats_a_named_one_is_left_out():
    days = {f"2026-11-{d}": {"sleep_h": h, "source.sleepSecs": h * 3600, "source.spO2": o} for d, h, o in ((21, 7, 96), (22, 6.5, 95), (23, 8, 97))}
    assert set(signals.without_echoes(days, ("sleep_h",))["2026-11-21"]) == {"source.spO2"}


def test_any_daily_number_is_held_against_its_usual_range():
    draw = random.Random(2)
    daily = {(TODAY - timedelta(days=i)).isoformat(): {"garmin.a": 50 + draw.gauss(0, 3) - (20 if i < 7 else 0), "garmin.b": 50 + draw.gauss(0, 3)} for i in range(100)}
    table = {f["signal"]: f for f in metrics.signal_table(daily, TODAY)}
    assert table["garmin.a"]["state"] == "below" and table["garmin.b"]["state"] == "usual"
    found = metrics.signals_check(list(table.values()))
    assert found["state"] == "look" and found["outside"] == ["garmin.a"] and "1 of 2" in found["text"]
    young = {day: v for day, v in daily.items() if day > (TODAY - timedelta(days=20)).isoformat()}
    assert metrics.signals_check(metrics.signal_table(young, TODAY))["state"] == "unknown"


# --- pain -------------------------------------------------------------------------------------
def test_pain_is_followed_by_place_until_it_is_gone(ws):
    assert metrics.pain_check(TODAY)["state"] == "unknown"
    run_cli("pain", "2", "--where", "Left calf", "--date", "2026-11-22")
    assert metrics.pain_check(TODAY)["state"] == "ok"
    run_cli("pain", "4", "--where", "left  calf", "--date", "2026-11-23", "--note", "from 5 km on")
    found = metrics.pain_check(TODAY)
    assert found["state"] == "look" and found["worst"] == 4 and found["places"] == ["left calf"] and "2, 4" in found["text"]
    run_cli("pain", "0")
    assert metrics.pain_check(TODAY)["state"] == "ok" and "0 of 10" in metrics.pain_check(TODAY)["text"]
    assert metrics.pain_check(TODAY + timedelta(days=20))["state"] == "unknown"  # nobody has asked since
    assert "Say where" in run_cli("pain", "3", expect=1)[1] and "0 (none) to 10" in run_cli("pain", "11", "--where", "knee", expect=1)[1]
    pain.path().write_text(pain.path().read_text() + "not a line\n")
    assert len(pain.entries()) == 3 and not workspace.changed(["plan"])


@pytest.mark.parametrize("scores, seen", [([3], False), ([1, 3], True), ([4], True), ([2, 2, 2], True), ([2, 1], False), ([5, 1], False)])
def test_which_pain_is_worth_a_closer_look(ws, scores, seen):
    for i, score in enumerate(scores):
        pain.log(score, "knee", f"2026-11-{20 + i}")
    assert pain.worrying(pain.places(TODAY)[0]) is seen
