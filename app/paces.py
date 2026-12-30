"""Living paces: what the record says about current fitness, and the plan's paces moved to match.

The plan's paces rest on one race result. This finds newer results in the record, says when they put
the athlete somewhere else, and writes the draft that moves the sessions ahead. Like every change to
the plan it is only a draft: the athlete approves it.
"""
import re
from datetime import date, timedelta

from app import clock, matching, mirror, plan, units
from app.models import Paces, PlanDoc
from app.vdot import compute_paces, format_pace, parse_time, predict_time, speed_for_vo2, vdot, vo2

LOOK_BACK_DAYS = 56  # older than this, a result says little about today
MIN_KM, MIN_S = 3.0, 600  # below this the VDOT formulas, and GPS, are too rough
ALL_OUT = ((12, 0.85), (1000, 0.80))  # share of max heart rate an all-out effort averages at least, by distance in km
HILLY_M_PER_KM = 12
RESULT_STEP, TRAINING_STEP = 0.5, 1.0  # VDOT points that count as a difference: for a race or test, for a stretch of a training run
BIG_STEP = 4.0  # more than this is more likely a wrong distance than a change in fitness
STALE_DAYS = 42
GAIN_PER_WEEK = 0.25  # VDOT points a runner can expect to gain: about 2 in 8 weeks
GOAL_TOO_EASY = 1.0  # VDOT points beyond the goal before it is called too easy
CHECK_DAYS = 21  # new paces have shown whether they fit after three weeks of quality sessions
NAMED = ("easy", "marathon", "threshold", "interval", "repetition")
TEST_NAME = re.compile(r"\b(race(?!\s*pace)|parkrun|time[\s-]?trial|tt|benchmark|test)\b", re.I)
PACE_TEXT = re.compile(r"(\d{1,2}:\d\d)(\s*-\s*(\d{1,2}:\d\d))?")
PACE_WITH_UNIT = re.compile(PACE_TEXT.pattern + r"(?=\s*(?:min)?/km)")


def flagged(record: dict, session) -> bool:
    """Whether the run was meant as a race or a test, by the provider, its name or the plan."""
    if record.get("race") or TEST_NAME.search(record.get("name") or ""):
        return True
    return session is not None and (session.type == "race" or bool(TEST_NAME.search(session.title)))


def stretches(record: dict) -> list[tuple[float, float, float, str]]:
    """(km, seconds, average heart rate, what) for the whole run and every unbroken run of laps. Seconds are elapsed: a rest between reps counts."""
    found = []
    whole = record.get("elapsed_time_s") or record.get("moving_time_s") or 0
    if record.get("distance_km") and whole:
        found.append((record["distance_km"], whole, record.get("avg_hr") or 0, "the whole run"))
    laps = record.get("intervals") or []
    timed = all(lap.get("start_s") is not None and lap.get("end_s") is not None for lap in laps)
    for first in range(len(laps)):
        km = beats = beating = 0.0
        for last in range(first, len(laps) if timed else first + 1):  # without clock times a rest can't be seen, so one lap at a time
            km += laps[last].get("distance_km") or 0
            if laps[last].get("avg_hr"):
                beats += laps[last]["avg_hr"] * (laps[last].get("moving_time_s") or 0)
                beating += laps[last].get("moving_time_s") or 0
            seconds = laps[last]["end_s"] - laps[first]["start_s"] if timed else laps[last].get("moving_time_s") or 0
            found.append((km, seconds, beats / beating if beating else 0, f"lap {first + 1}" if first == last else f"laps {first + 1} to {last + 1}"))
    return found


def best_effort(record: dict) -> dict | None:
    """The stretch of a run worth the most, as a race result would be."""
    efforts = [
        {"distance_km": round(km, 3), "time": units.clock(seconds), "seconds": round(seconds), "vdot": round(vdot(km, seconds / 60), 1), "avg_hr": round(hr) or None, "stretch": what}
        for km, seconds, hr, what in stretches(record) if km >= MIN_KM and seconds >= MIN_S
    ]
    return max(efforts, key=lambda e: e["vdot"], default=None)


def all_out(effort: dict, hr_max: float) -> bool:
    """False only when heart rate shows it was not: a parkrun jogged with a friend says nothing about fitness."""
    if not hr_max or not effort["avg_hr"]:
        return True
    share = next(share for km, share in ALL_OUT if effort["distance_km"] <= km)
    return effort["avg_hr"] >= share * hr_max


def evidence(since: date, today: date, doc: PlanDoc | None) -> list[dict]:
    """Every run after `since` as a result, oldest first. A `result` is a race or test run all out: it says where fitness is.
    Any other run only says fitness is at least that."""
    rows = [r for r in mirror.rows() if r["sport"] == "run" and since.isoformat() < r["date"] <= today.isoformat() and not r.get("partial")]
    found = matching.compute(doc.plan if doc else None, mirror.rows(), matching.overrides(), mirror.event_pairs())
    hr_max = mirror.profile().get("hr_max") or (doc.request.hr_max if doc else 0) or 0
    results = []
    for row in rows:
        record = mirror.load_file(row["key"])
        best = best_effort(record)
        if best is None:
            continue
        session_id = found.by_activity.get(row["key"], "")
        meant = flagged(record, doc.plan.session(session_id) if doc and session_id else None)
        climb = round((record.get("elevation_gain_m") or 0) / record["distance_km"], 1) if record.get("distance_km") else 0
        results.append({"key": row["key"], "date": row["date"], "name": row.get("name") or "", "kind": "result" if meant and all_out(best, hr_max) else "training",
                        "climb_m_per_km": climb} | best)
    return results


def suggestion(current: float, found: list[dict]) -> dict | None:
    """The result the paces should rest on instead, or None when nothing newer says otherwise."""
    results = [e for e in found if e["kind"] == "result"]
    latest = results[-1] if results else None
    later = [e for e in found if latest is None or e["date"] > latest["date"]]
    beyond = (latest["vdot"] if latest else current) + TRAINING_STEP
    better = max((e for e in later if e["kind"] == "training" and e["vdot"] >= beyond), key=lambda e: e["vdot"], default=None)
    chosen = better or latest
    if chosen is None or abs(chosen["vdot"] - current) < (TRAINING_STEP if better else RESULT_STEP):
        return None
    slower = chosen["vdot"] < current
    if slower and chosen["climb_m_per_km"] > HILLY_M_PER_KM:
        return None  # a hilly course explains a slow time
    cautions = []
    if slower:
        cautions.append("It is slower than the plan's paces assume. Ask whether it was all out, and about heat, wind, illness and the days before, before changing anything.")
    if better:
        cautions.append("It was training, not a race: fitness is at least this. Check the recording for a GPS error or a downhill.")
    if abs(chosen["vdot"] - current) > BIG_STEP:
        cautions.append("The step is unusually large. Check the distance first.")
    return chosen | {"direction": "slower" if slower else "faster", "cautions": cautions}


def basis(doc: PlanDoc) -> tuple[date, bool]:
    """The day the paces' race was run, and whether that is known. A plan that doesn't say was built from what came before it."""
    known = doc.request.recent_race_date
    return known or doc.plan.weeks[0].start_date - timedelta(days=1), known is not None


def rejected(chosen: dict) -> bool:
    """The athlete has already turned down paces from this very result."""
    return any(
        p.doc.request.recent_race_time == chosen["time"] and p.doc.request.recent_race_date == date.fromisoformat(chosen["date"])
        for p in plan.proposals("rejected")
    )


def review(today: date | None = None) -> dict:
    """Where the paces come from, what has happened since, and whether they should move."""
    today = today or clock.today()
    doc = plan.load()
    floor = today - timedelta(days=LOOK_BACK_DAYS)
    if doc is None:
        return {"paces": None, "evidence": sorted(evidence(floor, today, None), key=lambda e: -e["vdot"])[:5], "suggestion": None}
    request, current = doc.request, doc.paces.current_vdot
    since, known = basis(doc)
    found = evidence(max(since, floor), today, doc)
    ahead = request.race_date > today
    chosen = suggestion(current, found) if ahead else None
    if chosen:
        new = paces_from(doc, chosen["distance_km"], chosen["time"])
        chosen |= {"paces": new.model_dump(), "predicted_race_time": predicted(doc, new.current_vdot), "rejected_before": rejected(chosen)}
    age, to_race = (today - since).days, (request.race_date - today).days
    return {
        "paces": doc.paces.model_dump(),
        "from": {"distance_km": request.recent_race_distance_km, "time": request.recent_race_time, "date": since.isoformat() if known else None, "age_days": age if known else None},
        "goal_time": request.goal_time, "predicted_race_time": predicted(doc, current), "goal_check": goal_check(doc, today),
        "evidence": sorted(found, key=lambda e: (e["kind"] != "result", -e["vdot"]))[:5],
        "suggestion": chosen,
        # A test close to the race costs more than it tells.
        "benchmark_due": ahead and chosen is None and age >= STALE_DAYS and to_race > 14 and not any(e["kind"] == "result" and e["date"] > (today - timedelta(days=STALE_DAYS)).isoformat() for e in found),
    }


def goal_check(doc: PlanDoc, today: date) -> dict | None:
    """Whether the goal time is within reach by race day, from the fitness the paces rest on. None without a goal time or a race ahead."""
    current, goal, days = doc.paces.current_vdot, doc.paces.goal_vdot, (doc.request.race_date - today).days
    if goal is None or days <= 0:
        return None
    gap, reach = round(goal - current, 1), round(days / 7 * GAIN_PER_WEEK, 1)
    state = "too_easy" if gap <= -GOAL_TOO_EASY else "on_track" if gap <= reach else "behind"
    return {"state": state, "goal_time": doc.request.goal_time, "predicted_now": predicted(doc, current), "gap_vdot": gap, "expected_gain_vdot": reach, "days_to_race": days}


def predicted(doc: PlanDoc, at_vdot: float) -> str:
    return units.clock(predict_time(doc.request.race_distance_km, at_vdot) * 60)


def paces_from(doc: PlanDoc, distance_km: float, time: str) -> Paces:
    return Paces(**compute_paces(distance_km, time, doc.request.race_distance_km, doc.request.goal_time))


class Mover:
    """Turns a pace of the old paces into the same effort at the new ones."""

    def __init__(self, old: Paces, new: Paces):
        self.old, self.new = old, new
        self.named = {getattr(old, name).removesuffix("/km"): getattr(new, name).removesuffix("/km") for name in NAMED}
        self.race = (old.race_pace.removesuffix("/km"), new.race_pace.removesuffix("/km"))

    def one(self, text: str) -> str:
        """A pace that is none of the reference paces keeps its share of VO2max."""
        share = vo2(1000 / parse_time(text)) / self.old.current_vdot
        if not 0.4 <= share <= 1.3:
            return text  # a walk, or not a pace
        return format_pace(1000 / speed_for_vo2(share * self.new.current_vdot)).removesuffix("/km")

    def text(self, text: str, pattern: re.Pattern, at_race_pace: bool) -> str:
        def swap(found: re.Match) -> str:
            given = re.sub(r"\s", "", found.group(0))
            if given == self.race[0] and (at_race_pace or given not in self.named):
                return self.race[1]  # set by the goal, not by fitness
            if given in self.named:
                return self.named[given]
            return "-".join(self.one(part) for part in given.split("-"))

        return pattern.sub(swap, text)

    def session(self, session: dict) -> dict:
        about = " ".join([session["title"], session["description"], *(step["description"] for step in session["steps"])])
        race = bool(re.search(r"\b(race|goal)\b", about, re.I))
        moved = session | {name: self.text(session[name], PACE_WITH_UNIT, race) for name in ("title", "description")}
        moved["target_pace"] = self.text(session["target_pace"], PACE_TEXT, race)
        moved["steps"] = [
            step | {"target_pace": self.text(step["target_pace"], PACE_TEXT, race), "description": self.text(step["description"], PACE_WITH_UNIT, race)}
            for step in session["steps"]
        ]
        return moved


def repace(distance_km: float, time: str, day: date, today: date | None = None) -> dict:
    """The draft that rests the plan on this result: new reference paces, and every run from tomorrow on moved to them."""
    today = today or clock.today()
    doc = plan.load()
    if doc is None:
        raise plan.PlanError("There is no plan yet, so there are no paces to change.")
    if day > today:
        raise plan.PlanError("The result is from a day that hasn't come yet.")
    if parse_time(time) * 60 < MIN_S or distance_km < MIN_KM:
        raise plan.PlanError(f"Paces need a result of at least {MIN_KM:g} km and {MIN_S // 60} minutes.")
    new, done = paces_from(doc, distance_km, time), plan.done_sessions(doc)
    mover = Mover(doc.paces, new)
    weeks, changes, count = [], [], 0
    for week in plan.as_draft(doc, "")["weeks"]:
        dated, changed = {s.id: s for s in doc.plan.week(week["week_number"]).sessions}, []
        for index, session in enumerate(week["sessions"]):
            when = dated[session["id"]].date
            if when <= today or session["id"] in done or session["modality"] != "run" or session["type"] == "race" or session["status"] != "planned":
                continue
            moved = mover.session(session)
            if moved != session:
                week["sessions"][index] = moved
                changed.append(moved)
        if changed:
            weeks.append(week)
            count += len(changed)
            changes.append({"week": week["week_number"], "day": changed[0]["day"], "summary": f"{len(changed)} run{'s' if len(changed) > 1 else ''} at the new paces"})
    direction = "up" if new.current_vdot >= doc.paces.current_vdot else "down"
    return {
        "rationale": f"{distance_km:g} km in {time} on {day:%-d %B} puts your fitness at VDOT {new.current_vdot:g}, {direction} from {doc.paces.current_vdot:g}. "
                     f"The {count} runs from tomorrow on move to the paces that go with it. Distances, days and the race stay as they are.",
        "changes": changes,
        "expected": {
            "result": "The quality sessions come out within 2% of their new target paces, with at least 90% of the planned work done.",
            "check_on": min(today + timedelta(days=CHECK_DAYS), max(doc.request.race_date, today + timedelta(days=1))).isoformat(), "measure": "quality",
        },
        "request": {"recent_race_distance_km": distance_km, "recent_race_time": time, "recent_race_date": day.isoformat()},
        "weeks": weeks,
    }
