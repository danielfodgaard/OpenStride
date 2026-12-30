"""Garmin's numbers kept beside the record: found without naming a field, asked for sparingly, never in the way."""
import json
from datetime import date

import pytest

from app import cards, config, garmin, garmin_record, metrics, mirror, triggers, workspace

TODAY = date(2026, 11, 25)


class Fake:
    """Answers garmin.query as the account would."""

    def __init__(self, monkeypatch, fail=None):
        self.asked, self.fail = [], fail or {}
        monkeypatch.setenv(garmin.KEY_ENV, "fake")
        config.reload()
        monkeypatch.setattr(garmin, "PersonalApi", lambda: self)
        monkeypatch.setattr(garmin, "query", self.query)

    def query(self, name, client=None, **args):
        self.asked.append((name, args))
        status = self.fail.get(name)
        if status == 400 and (date.fromisoformat(args["end_date"]) - date.fromisoformat(args["start_date"])).days < 7:
            status = None
        if status:
            raise garmin.GarminError(f"HTTP {status}", status)
        if name == "activities":
            return {"data": [{"activityId": 11, "startTimeLocal": "2026-11-21 20:00:40", "aerobicTrainingEffect": 3.1, "avgVerticalRatio": 7.9}]}
        if name == "activity":
            return {"data": {"summaryDTO": {"directWorkoutFeel": 75, "directWorkoutRpe": 40}}}
        if name == "body-battery":
            return {"data": {"data": [{"calendarDate": args["end_date"], "charged": 61}]}}
        return {"data": []}


def rate(rpe, feel):
    """What the provider says the athlete gave for every activity."""
    path = mirror.folder() / "index.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    workspace.write_file(path, "".join(json.dumps(r | {"rpe": rpe, "feel": feel}) + "\n" for r in rows))
    for row in rows:
        file = mirror.folder() / f"{row['key']}.json"
        workspace.write_file(file, json.dumps(json.loads(file.read_text()) | {"rpe": rpe, "feel": feel}))
    return next(r["key"] for r in rows if r["date"] == "2026-11-21" and r["sport"] == "run")


@pytest.fixture
def record(demo_ws):
    """A run the provider has no rating for."""
    return rate(None, None)


def test_every_number_is_kept_and_the_watch_s_own_rating_is_read(record, monkeypatch):
    Fake(monkeypatch)
    result = garmin_record.sync(today=TODAY)
    assert result["stopped"] == "" and result["days"] == garmin_record.HISTORY_DAYS
    kept = garmin_record.activities()[record]
    assert kept["aerobicTrainingEffect"] == 3.1 and kept["avgVerticalRatio"] == 7.9
    assert garmin_record.felt(kept) == {"rpe": 4, "feel": 2}
    assert next(d for d in garmin_record.days() if d["date"] == "2026-11-25")["values"] == {"body-battery.data.charged": 61}
    assert workspace.changed(["garmin"]) == []
    assert "garmin.body-battery.data.charged" in {s["signal"] for s in metrics.compute(TODAY)["signals"]}


def test_what_is_known_is_not_asked_for_again(record, monkeypatch):
    fake = Fake(monkeypatch)
    garmin_record.sync(today=TODAY)
    first, fake.asked = len(fake.asked), []
    garmin_record.sync(today=TODAY)
    assert len(fake.asked) < first and all(args.get("start_date", "2026-11-23") >= "2026-11-22" for _, args in fake.asked)
    assert len({args["day"] for name, args in fake.asked if name == "spo2"}) == garmin_record.AGAIN_DAYS + garmin_record.FILL_DAYS
    assert "activity" not in [name for name, _ in fake.asked]  # one look at an activity is enough
    fake.asked = []
    assert garmin_record.try_sync() is None and fake.asked == []  # not every quarter of an hour
    assert garmin_record.try_sync(now=True, fill=False) is not None


def test_a_refusal_stops_the_sync_and_keeps_what_came(record, monkeypatch):
    fake = Fake(monkeypatch, {"stress": 429})
    assert "429" in garmin_record.sync(today=TODAY)["stopped"]
    assert [name for name, _ in fake.asked][-1] == "stress" and record in garmin_record.activities() and garmin_record.days()
    assert "stress" not in garmin_record.days()[-1]["asked"]


def test_one_query_refused_does_not_cost_the_others(record, monkeypatch):
    fake = Fake(monkeypatch, {"sleep": 500, "body-battery": 400, "hrv": 404})
    assert garmin_record.sync(today=TODAY)["stopped"] == ""
    newest = garmin_record.days()[-1]
    assert "sleep" not in newest["asked"] and {"hrv", "body-battery"} <= set(newest["asked"])  # 404 is an answer: nothing there
    assert len(garmin_record.days()[-1]["values"]) == 1 and len([n for n, _ in fake.asked if n == "body-battery"]) > 10  # in weeks, when a month is too much


def test_without_garmin_nothing_happens_and_a_broken_one_is_not_in_the_way(demo_ws, monkeypatch):
    assert garmin_record.try_sync(now=True) is None and not garmin_record.folder().joinpath("activities.jsonl").exists()
    Fake(monkeypatch)
    monkeypatch.setattr(garmin_record, "sync", lambda **_: 1 / 0)
    assert garmin_record.try_sync(now=True) is None


@pytest.mark.parametrize("raw, felt", [({"directWorkoutFeel": 100, "directWorkoutRpe": 90}, {"feel": 1, "rpe": 9}), ({"summaryDTO.workoutFeel": 0}, {"feel": 5}), ({"workout_rpe": 10}, {"rpe": 1}), ({"feelsLike": 20}, {})])
def test_the_rating_in_garmins_scale(raw, felt):
    assert garmin_record.felt(raw) == felt


def test_the_coach_is_told_what_the_watch_already_knows(record, monkeypatch):
    assert "no RPE or feel with it" in triggers.activity_brief([record])
    fake = Fake(monkeypatch)
    garmin_record.sync(today=TODAY)
    assert "RPE 4 of 10 and felt good, given by the athlete" in triggers.activity_brief([record])
    assert cards.activity_card(record)["rpe"] == 4 and cards.activity_card(record)["feel"] == 2
    rate(7, 4)
    assert "RPE 7 of 10 and felt poor" in triggers.activity_brief([record])  # the provider's comes first
    assert [name for name, _ in fake.asked].count("activity") == 1
