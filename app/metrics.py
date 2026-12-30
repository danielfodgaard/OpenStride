"""The measures the daily run rests on, worked out by code, the same way every time.

Everything here is derived: from the record, the plans (the running one and, from git, the ones before
it), the food log and the pain log. So it is always computed whole, a change of method changes every day alike, and
nothing in metrics/ is a source of anything. Numbers are given with how many cases they rest on, and are
None where the data can't support them.
"""
import json
import logging
import statistics
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from statistics import NormalDist

from app import clock, garmin_record, matching, mirror, nutrition, pain, paces, plan, providers, signals, stats, units, workspace
from app.models import DAYS, PlanDoc
from app.providers import ProviderError
from app.quality import measure, work

log = logging.getLogger(__name__)

EASY_KINDS = ("easy", "long", "recovery")
HARD_KINDS = ("tempo", "intervals", "long", "race")
EASY_HR_SHARE = 0.65  # of heart-rate reserve: where easy pace is compared
EASY_HR_RANGE = (0.45, 0.80)  # outside this the comparison stretches too far
EASY_MIN_KM, EASY_MIN_S, EASY_MAX_CLIMB = 4, 1200, 15
LONG_S = 75 * 60
BASELINE_DAYS, BASELINE_MIN, RECENT_MIN = 60, 14, 4
SPREADS = 0.75  # a 7-day average this many standard deviations out is seldom chance: its own spread is about 0.4
WORST, ENOUGH_QUALITY = 5, 15  # with fewer, even five that differ in everything could be chance
FACTOR_CASES = (4, 8)  # of the worst and of the others, at least
WARM_C = 20
RECORDINGS_AT_ONCE = 20
SIGNAL_BASELINE, SIGNAL_DAYS, SIGNAL_REACH = 100, 42, 1.25  # days looked back on, readings needed among them, and how much wider than the textbook range
BAND_KM = 10


# --- the plans ---------------------------------------------------------------------------------
@dataclass
class Span:
    """One plan, for the days it was the plan."""

    doc: PlanDoc
    pairs: dict[str, str]
    start: date
    end: date | None  # the first day it no longer held

    def holds(self, day: date) -> bool:
        return self.start <= day and (self.end is None or day < self.end)


def spans() -> list[Span]:
    """Every plan there has been, oldest first, each as it stood when the next one replaced it."""
    doc = plan.load()
    if doc is None:
        return []
    found = [Span(doc, mirror.event_pairs(), doc.plan.weeks[0].start_date, None)]
    for entry in workspace.log("plan/plan.json", limit=2000):
        if not entry["message"].startswith("Plan (new plan"):
            continue
        before = f"{entry['commit']}~1"
        try:
            old = plan.at_version(before)
        except (workspace.GitError, ValueError):  # the first plan has none before it; a very old one may not be readable
            continue
        try:
            pairs = {e["event_id"]: sid for sid, e in json.loads(workspace.show(before, "plan/calendar.json")).items()}
        except (workspace.GitError, ValueError):
            pairs = {}
        replaced = datetime.fromisoformat(entry["at"]).astimezone().date()
        found.append(Span(old, pairs, old.plan.weeks[0].start_date, min(replaced, found[-1].start)))
    return [span for span in reversed(found) if span.end is None or span.start < span.end]


def planned(all_spans: list[Span], rows: list[dict], today: date) -> tuple[list[dict], dict[str, dict]]:
    """Every session whose plan held on its day, with what became of it; and activity key -> its session."""
    corrections, sessions, by_activity = matching.overrides(), [], {}
    for span in all_spans:
        inside = [row for row in rows if span.holds(date.fromisoformat(row["date"]))]
        found = matching.compute(span.doc.plan, inside, corrections, span.pairs)
        for week in span.doc.plan.weeks:
            for session in week.sessions:
                keys = found.by_session.get(session.id, [])
                if not span.holds(session.date) and not keys:
                    continue
                state = session.status if session.status != "planned" else "done" if keys else "missed" if session.date < today else "ahead"
                entry = {"session": session, "date": session.date, "state": state, "keys": keys, "week": week, "paces": span.doc.paces}
                sessions.append(entry)
                by_activity |= dict.fromkeys(keys, entry)
    return sessions, by_activity


# --- each run ----------------------------------------------------------------------------------
def heart(all_spans: list[Span]) -> dict | None:
    """Max and resting heart rate, and the easy heart rate runs are compared at."""
    profile, request = mirror.profile(), all_spans[-1].doc.request if all_spans else None
    top = profile.get("hr_max") or (request.hr_max if request else 0)
    rest = profile.get("hr_rest") or (request.hr_rest if request else 0)
    if not top or not rest or top <= rest:
        return None
    return {"max": top, "rest": rest, "easy": round(rest + EASY_HR_SHARE * (top - rest))}


def first(text: str) -> int | None:
    """The fast end of a pace, in seconds per km."""
    found = units.pace_seconds(text)
    return min(found) if found else None


def easy_pace(row: dict, record: dict, kind: str, hr: dict | None) -> int | None:
    """What the run's pace would have been at the easy heart rate. Speed rises in step with heart-rate reserve."""
    if hr is None or kind not in (*EASY_KINDS, "unplanned") or not row.get("avg_hr") or not row.get("moving_time_s"):
        return None
    share = (row["avg_hr"] - hr["rest"]) / (hr["max"] - hr["rest"])
    km = row.get("distance_km") or 0
    if km < EASY_MIN_KM or row["moving_time_s"] < EASY_MIN_S or not EASY_HR_RANGE[0] <= share <= EASY_HR_RANGE[1] or (record.get("elevation_gain_m") or 0) / km > EASY_MAX_CLIMB:
        return None
    return round(row["moving_time_s"] / km * (row["avg_hr"] - hr["rest"]) / (hr["easy"] - hr["rest"]))


def recording(key: str) -> dict | None:
    """What has been fetched of an activity's recording. Computing never fetches: an agent's shell has no network."""
    path = mirror.folder() / f"{key}.streams.json"
    return json.loads(path.read_text()) if path.exists() else None


def run_table(rows: list[dict], by_activity: dict[str, dict], hr: dict | None, watch: dict[str, dict] | None = None) -> list[dict]:
    table = []
    for row in rows:
        if row["sport"] != "run" or row.get("partial"):
            continue
        record, entry = mirror.load_file(row["key"]), by_activity.get(row["key"])
        session = entry["session"] if entry else None
        kind = session.type if session else "race" if record.get("race") else "unplanned"
        easy_fast = first(entry["paces"].easy) if entry else None
        quality, unmeasured = measure(session, record, easy_fast, lambda key=row["key"]: recording(key)) if session and kind != "race" else (None, "")
        felt = garmin_record.felt((watch or {}).get(row["key"], {}))
        km, seconds = row.get("distance_km") or 0, row.get("moving_time_s") or 0
        easy = session is not None and kind in EASY_KINDS and not work(session, easy_fast or 0)
        limit = (first(session.target_pace) or easy_fast) if easy else None
        table.append({
            "key": row["key"], "date": row["date"], "start": row["start_local"][11:16], "kind": kind, "session_id": session.id if session else "",
            "title": session.title if session else row.get("name") or "", "km": km, "time_s": seconds, "pace_s": round(seconds / km) if km and seconds else None,
            "avg_hr": row.get("avg_hr") or None, "load": row.get("load"),
            "rpe": row.get("rpe") or felt.get("rpe"), "feel": row.get("feel") or felt.get("feel"), "temp_c": record.get("temp_c"), "temp_from": record.get("temp_from") or "",
            "easy_pace_s": easy_pace(row, record, kind, hr), "decoupling_pct": record.get("decoupling"),
            "too_fast": (seconds / km < limit - 5) if limit and km and seconds else None, "quality": quality, "unmeasured": unmeasured,
        })
    return table


# --- each day ----------------------------------------------------------------------------------
def average(values: list, at_least: int = 1) -> float | None:
    known = [v for v in values if v is not None]
    return sum(known) / len(known) if len(known) >= at_least else None


def rounded(value: float | None, digits: int = 1) -> float | None:
    return None if value is None else round(value, digits)


def against_usual(values: dict[date, float], day: date, smallest: float) -> dict | None:
    """The 7-day average up to `day` against the athlete's own range over the 60 days before those seven."""
    recent = average([values.get(day - timedelta(days=i)) for i in range(7)], RECENT_MIN)
    before = [v for i in range(7, 7 + BASELINE_DAYS) if (v := values.get(day - timedelta(days=i))) is not None]
    if len(before) < BASELINE_MIN:
        return {"avg_7d": rounded(recent), "usual": None, "low": None, "high": None, "state": None} if recent is not None else None
    middle, spread = statistics.fmean(before), max(statistics.stdev(before), smallest)
    low, high = middle - SPREADS * spread, middle + SPREADS * spread
    state = None if recent is None else "below" if recent < low else "above" if recent > high else "usual"
    return {"avg_7d": rounded(recent), "usual": rounded(middle), "low": rounded(low), "high": rounded(high), "state": state}


def day_table(rows: list[dict], wellness: list[dict], today: date) -> list[dict]:
    if not rows and not wellness:
        return []
    known = {date.fromisoformat(d["date"]): d for d in wellness}
    km, load = Counter(), Counter()
    for row in rows:
        day = date.fromisoformat(row["date"])
        load[day] += row.get("load") or 0
        if row["sport"] == "run":
            km[day] += row.get("distance_km") or 0
    start = min([*known, *(date.fromisoformat(r["date"]) for r in rows)])
    first_activity = date.fromisoformat(rows[0]["date"]) if rows else today
    values = {name: {day: d[name] for day, d in known.items() if d.get(name)} for name in ("hrv", "resting_hr", "sleep_h")}
    table = []
    for offset in range((today - start).days + 1):
        day = start + timedelta(days=offset)
        week = sum(km[day - timedelta(days=i)] for i in range(7))
        prior = sum(km[day - timedelta(days=i)] for i in range(7, 35)) / 4 if (day - first_activity).days >= 34 else None  # an average over weeks before the record began would be too low
        entry = known.get(day, {})
        table.append({
            "date": day.isoformat(), "hrv": entry.get("hrv"), "resting_hr": entry.get("resting_hr"), "sleep_h": entry.get("sleep_h"), "form": entry.get("form"),
            "hrv_7d": against_usual(values["hrv"], day, 2), "resting_hr_7d": against_usual(values["resting_hr"], day, 1), "sleep_7d": against_usual(values["sleep_h"], day, 0.3),
            "run_km": round(km[day], 1), "load": round(load[day]), "km_7d": round(week, 1), "km_weekly_before": rounded(prior),
        })
    return table


# --- each week ---------------------------------------------------------------------------------
def week_table(rows: list[dict], sessions: list[dict], runs: list[dict], today: date) -> list[dict]:
    dates = [date.fromisoformat(r["date"]) for r in rows if r["sport"] == "run"] + [s["date"] for s in sessions if s["date"] <= today]
    if not dates:
        return []
    monday = min(dates) - timedelta(days=min(dates).weekday())
    table = []
    while monday <= today:
        end = monday + timedelta(days=6)
        within = lambda day: monday <= day <= end
        did = [r for r in rows if within(date.fromisoformat(r["date"]))]
        ran = [r for r in did if r["sport"] == "run"]
        due = [s for s in sessions if within(s["date"])]
        asked = [s for s in due if s["state"] != "skipped"]
        missed = [s for s in due if s["state"] == "missed"]
        hard = [r["quality"]["delivered_pct"] for r in runs if r["quality"] and within(date.fromisoformat(r["date"]))]
        table.append({
            "start": monday.isoformat(), "over": end < today, "plan_week": due[0]["week"].week_number if due else None, "phase": due[0]["week"].phase if due else None,
            "run_km": round(sum(r.get("distance_km") or 0 for r in ran), 1), "runs": len(ran), "longest_km": round(max((r.get("distance_km") or 0 for r in ran), default=0), 1),
            "load": round(sum(r.get("load") or 0 for r in did)),
            "planned_km": round(sum(s["session"].distance_km for s in asked if s["session"].modality == "run"), 1) if due else None,
            "sessions_planned": len(asked), "runs_planned": sum(s["session"].modality == "run" for s in asked),
            "missed": len(missed), "missed_runs": sum(s["session"].modality == "run" for s in missed), "skipped": len(due) - len(asked),
            "missed_titles": [f"{s['session'].day} {s['session'].title}" for s in missed], "quality_delivered_pct": rounded(average(hard), 0),
        })
        monday += timedelta(days=7)
    return table


# --- the standing questions --------------------------------------------------------------------
def volume_handled(weeks: list[dict]) -> dict:
    """Which weekly volume have I handled without missed sessions? The volume is what was run, not what was planned.
    A session the athlete chose to skip is not a miss; it is counted beside."""
    judged = [w for w in weeks if w["over"] and w["runs_planned"]]

    def best(field: str) -> dict:
        clean = [w for w in judged if not w[field]]
        blocks = [
            four for four in (judged[i:i + 4] for i in range(len(judged) - 3)) if not any(w[field] for w in four)
            and date.fromisoformat(four[3]["start"]) - date.fromisoformat(four[0]["start"]) == timedelta(days=21)
        ]
        top, block = max(clean, key=lambda w: w["run_km"], default=None), max(blocks, key=lambda four: sum(w["run_km"] for w in four), default=None)
        return {
            "weeks": len(clean), "highest": {"km": top["run_km"], "week_of": top["start"], "skipped": top["skipped"]} if top else None,
            "best_4_weeks": {"km_per_week": round(sum(w["run_km"] for w in block) / 4, 1), "from": block[0]["start"]} if block else None,
        }

    bands = []
    for low in sorted({int(w["run_km"] // BAND_KM) * BAND_KM for w in judged}):
        inside = [w for w in judged if low <= w["run_km"] < low + BAND_KM]
        bands.append({"km": f"{low}-{low + BAND_KM}", "weeks": len(inside), "no_run_missed": sum(not w["missed_runs"] for w in inside), "nothing_missed": sum(not w["missed"] for w in inside)})
    before = [w["run_km"] for w in weeks if w["over"] and not w["runs_planned"]]
    return {
        "question": "Which weekly volume have I handled without missed sessions?",
        "weeks_judged": len(judged), "no_run_missed": best("missed_runs"), "nothing_missed": best("missed"), "bands": bands,
        "weeks_with_a_missed_run": [{"week_of": w["start"], "km": w["run_km"], "planned_km": w["planned_km"], "missed": w["missed_titles"]} for w in judged if w["missed_runs"]][-8:],
        "weeks_without_a_plan": {"weeks": len(before), "highest_km": max(before)} if before else None,
        "enough": len(judged) >= 6,
    }


FACTORS = {
    "sleep_h": "sleep the night before, hours", "sleep_3_nights_h": "sleep over the three nights before, hours",
    "hrv_vs_usual_pct": "HRV that morning against the usual, percent", "resting_hr_vs_usual": "resting heart rate that morning against the usual, beats",
    "form_day_before": "form the evening before", "load_3_days": "training load of the three days before", "km_7_days": "running in the seven days before, km",
    "km_vs_usual": "those seven days against the usual week, 1 is the same", "days_since_hard": "days since the last hard or long run",
    "strength_day_before": "strength the day before, share of sessions", "start_hour": "time of day it started, hour", "soreness": "soreness logged that day",
    "tiredness": "tiredness logged that day", "stress": "stress logged that day", "carbs_g_day_before": "carbohydrate the day before, g",
    "alcohol_kcal_day_before": "alcohol the day before, kcal", "temp_c": "air temperature during it, degrees", "pain_3_days": "worst pain given in the three days before, 0 to 10",
}
# Judged by checks and factors of their own, so left out where everything else is looked over.
NAMED_ELSEWHERE = ("sleep_h", "hrv", "resting_hr", "form", "soreness", "tiredness", "stress")


def before(run: dict, runs: list[dict], rows: list[dict], days: dict[str, dict], wellness: dict[str, dict], pains: list[dict]) -> dict:
    """What there was before one session, each None when it isn't known. The provider's form for a day already
    counts that day's training, so it is read the day before."""
    day = date.fromisoformat(run["date"])
    ago = lambda n: (day - timedelta(days=n)).isoformat()
    morning, that_day, yesterday = wellness.get(run["date"], {}), days.get(run["date"], {}), days.get(ago(1), {})
    usual = lambda name: (that_day.get(name) or {}).get("usual")
    hard = [r["date"] for r in runs if r["date"] < run["date"] and (r["kind"] in HARD_KINDS or r["quality"])]
    eaten = {}
    try:
        if nutrition.logged(day - timedelta(days=1)):
            eaten = nutrition.day_view(day - timedelta(days=1))
    except nutrition.NutritionError:
        pass
    first_day = rows[0]["date"]
    return {
        "sleep_h": morning.get("sleep_h"), "sleep_3_nights_h": rounded(average([wellness.get(ago(n), {}).get("sleep_h") for n in range(3)], 2)),
        "hrv_vs_usual_pct": rounded((morning["hrv"] / usual("hrv_7d") - 1) * 100) if morning.get("hrv") and usual("hrv_7d") else None,
        "resting_hr_vs_usual": rounded(morning["resting_hr"] - usual("resting_hr_7d")) if morning.get("resting_hr") and usual("resting_hr_7d") else None,
        "form_day_before": wellness.get(ago(1), {}).get("form"),
        "load_3_days": sum(days[ago(n)]["load"] for n in (1, 2, 3)) if ago(3) >= first_day else None,
        "km_7_days": yesterday.get("km_7d") if ago(7) >= first_day else None,
        "km_vs_usual": rounded(yesterday["km_7d"] / yesterday["km_weekly_before"], 2) if yesterday.get("km_weekly_before") else None,
        "days_since_hard": (day - date.fromisoformat(max(hard))).days if hard else None,
        "strength_day_before": float(any(r["sport"] == "strength" and r["date"] == ago(1) for r in rows)),
        "start_hour": int(run["start"][:2]) if run["start"] else None,
        "soreness": morning.get("soreness"), "tiredness": morning.get("tiredness"), "stress": morning.get("stress"),
        "carbs_g_day_before": eaten["totals"]["carbs_g"] if eaten else None, "alcohol_kcal_day_before": eaten["alcohol"]["kcal"] if eaten else None,
        "temp_c": run.get("temp_c"), "pain_3_days": max((e["score"] for e in pains if ago(3) <= e["date"] < run["date"]), default=None),
    }


def separation(worst: list[float], rest: list[float]) -> float:
    """How apart two groups are, from -1 (every one of the worst is lower) to 1 (every one is higher); 0 is no difference."""
    return sum((w > r) - (w < r) for w in worst for r in rest) / (len(worst) * len(rest))


def worst_sessions(runs: list[dict], rows: list[dict], days: list[dict], wellness: list[dict], daily: dict[str, dict] | None = None, pains: list[dict] = ()) -> dict:
    """What came before my five worst quality sessions? Each against the same for all the others. The named factors are one
    family; every other number there is of those days (`daily`) is a second, with its own bar, so that having many of them
    does not hide a plain answer. In each, a history where nothing matters shows something about one time in twenty."""
    by_day, by_date = {d["date"]: d for d in days}, {d["date"]: d for d in wellness}
    measured = [r for r in runs if r["quality"]]
    ranked = sorted(measured, key=lambda r: (r["quality"]["delivered_pct"], -(r["quality"]["pace_gap_pct"] or 0)))
    worst = ranked[:min(WORST, len(ranked) // 2)]
    keys, enough = {r["key"] for r in worst}, len(measured) >= ENOUGH_QUALITY
    marked = {i for i, r in enumerate(measured) if r["key"] in keys}
    came_before = {r["key"]: before(r, runs, rows, by_day, by_date, pains) for r in measured}

    def middles(name: str, cases: list[dict]) -> tuple[list, list]:
        return tuple([v for i, case in enumerate(cases) if (i in marked) is bad and (v := case.get(name)) is not None] for bad in (True, False))

    cases = [came_before[r["key"]] for r in measured]
    chance = {r["name"]: r["chance"] for r in stats.apart(cases, marked, list(FACTORS), FACTOR_CASES)} if enough else {}
    compared = []
    for name, label in FACTORS.items():
        groups = middles(name, cases)
        if not groups[0] or not groups[1]:
            continue
        middle = statistics.fmean if name == "strength_day_before" else statistics.median
        compared.append({
            "factor": name, "what": label, "worst": round(middle(groups[0]), 2), "others": round(middle(groups[1]), 2), "cases": [len(g) for g in groups],
            "separation": round(separation(*groups), 2), "chance": chance.get(name), "stands_out": chance.get(name, 1) <= stats.CHANCE,
        })
    compared.sort(key=lambda f: (not f["stands_out"], 1 if f["chance"] is None else f["chance"], -abs(f["separation"])))

    others, also = [], []
    if enough and daily:
        others = [signals.before(daily, r["date"], (date.fromisoformat(r["date"]) - timedelta(days=1)).isoformat()) for r in measured]
        also = stats.apart(others, marked, signals.names(others), FACTOR_CASES)
    return {
        "question": "What came before my five worst quality sessions?", "sessions_measured": len(measured), "sessions_not_measured": sum(bool(r.get("unmeasured")) for r in runs),
        "needed": ENOUGH_QUALITY, "enough": enough,
        "worst": [{k: r.get(k) for k in ("key", "date", "kind", "title", "rpe", "feel")} | r["quality"] | {"before": {k: v for k, v in came_before[r["key"]].items() if v is not None}} for r in worst],
        "compared": compared, "stands_out": [f["factor"] for f in compared if f["stands_out"]],
        "also_compared": len(also), "also_stands_out": [
            {"signal": f["name"], "worst": round(statistics.median(groups[0]), 2), "others": round(statistics.median(groups[1]), 2), "cases": f["cases"], "chance": f["chance"]}
            for f in also if f["chance"] <= stats.CHANCE and (groups := middles(f["name"], others))][:8],
    }


# --- every number there is ---------------------------------------------------------------------
def signal_table(daily: dict[str, dict], today: date) -> list[dict]:
    """Each daily number's last 7 days against what its 7-day averages were over the 100 days before. With so many of them the
    range is as wide as it takes for all together to stay inside it on most ordinary days."""
    found, names = [], sorted({name for day, values in daily.items() if day >= (today - timedelta(days=7)).isoformat() for name in values})
    for name in names:
        values = signals.dates(daily, name)
        week = lambda day: average([values.get(day - timedelta(days=i)) for i in range(7)], RECENT_MIN)
        earlier = [v for i in range(7, 7 + SIGNAL_BASELINE) if (v := values.get(today - timedelta(days=i))) is not None]
        weekly = [v for i in range(7, 1 + SIGNAL_BASELINE) if (v := week(today - timedelta(days=i))) is not None]
        latest = max((day for day in values if day <= today), default=None)
        if latest is None:
            continue
        found.append({"signal": name, "latest": values[latest], "date": latest.isoformat(), "avg_7d": week(today), "usual": statistics.fmean(earlier) if earlier else None,
                      "spread": statistics.stdev(weekly) if len(earlier) >= SIGNAL_DAYS and len(weekly) >= 14 else None})
    judged = sum(bool(f["spread"]) and f["avg_7d"] is not None for f in found)
    reach = NormalDist().inv_cdf(1 - stats.CHANCE / 2 / judged) * SIGNAL_REACH if judged else 0  # the spread is itself an estimate, from few separate weeks
    for f in found:
        spread, digits = f.pop("spread"), 2
        low, high = (f["usual"] - reach * spread, f["usual"] + reach * spread) if spread else (None, None)
        f["state"] = None if low is None or f["avg_7d"] is None else "below" if f["avg_7d"] < low else "above" if f["avg_7d"] > high else "usual"
        f |= {"avg_7d": rounded(f["avg_7d"], digits), "usual": rounded(f["usual"], digits), "low": rounded(low, digits), "high": rounded(high, digits)}
    return found


def signals_check(table: list[dict]) -> dict:
    judged, out = [f for f in table if f["state"]], [f for f in table if f["state"] in ("below", "above")]
    if not judged:
        return check("other_measures", "unknown", f"{len(table)} other daily numbers are kept; none has the {SIGNAL_DAYS} earlier days it takes to know its usual range.")
    named = "; ".join(f"{f['signal']} averages {f['avg_7d']:g}, {f['state']} its usual {f['low']:g} to {f['high']:g}" for f in out[:6])
    return check("other_measures", "look" if out else "ok", f"{len(out)} of {len(judged)} other daily numbers are outside their usual range over the last 7 days" + (f": {named}." if out else "."),
                 outside=[f["signal"] for f in out], judged=len(judged))


def form_check(runs: list[dict], watch: dict[str, dict], today: date) -> dict:
    """Every number of the easy runs of the last 4 weeks against the 4 before: running dynamics, efficiency, power, whatever there is.
    Amounts are left out; how far and how long is the plan's doing."""
    easy = [r for r in window(runs, today, 55, 0) if r["kind"] in (*EASY_KINDS, "unplanned") and not r["quality"]]
    skip = ("rpe", "feel", "temp_c")
    cases = [{name: value for name, value in (signals.of_record(mirror.load_file(r["key"]), skip) | {f"garmin.{k}": v for k, v in watch.get(r["key"], {}).items()}).items()
              if not signals.AMOUNT.search(name)} for r in easy]
    now = {i for i, r in enumerate(easy) if r["date"] >= (today - timedelta(days=27)).isoformat()}
    if len(now) < 5 or len(easy) - len(now) < 5:
        return check("run_measures", "unknown", f"{len(now)} easy runs in the last 4 weeks and {len(easy) - len(now)} in the 4 before; it takes 5 in each to compare how they were run.")
    tested = stats.apart(cases, now, signals.names(cases), (5, 5))
    out = [f for f in tested if f["chance"] <= stats.CHANCE]
    middle = lambda name, recent: statistics.median(case[name] for i, case in enumerate(cases) if (i in now) is recent and case.get(name) is not None)
    changed = [{"signal": f["name"], "now": round(middle(f["name"], True), 3), "before": round(middle(f["name"], False), 3)} for f in out]
    named = "; ".join(f"{c['signal']} {c['now']:g} against {c['before']:g}" for c in changed[:6])
    return check("run_measures", "look" if out else "ok", f"{len(out)} of {len(tested)} measures of the easy runs differ from the 4 weeks before" + (f": {named}." if out else "."), changed=changed, compared=len(tested))


# --- the checks --------------------------------------------------------------------------------
def check(name: str, state: str, text: str, **numbers) -> dict:
    """`state` is ok, look (worth the analyst's attention) or unknown (not enough data)."""
    return {"check": name, "state": state, "text": text} | numbers


def outside(days: list[dict], field: str, side: str) -> int:
    """For how many days in a row, up to the newest reading, the 7-day average has been on that side of the usual range."""
    count = 0
    for day in reversed([d for d in days if d[field] and d[field]["avg_7d"] is not None]):
        if day[field]["state"] != side:
            break
        count += 1
    return count


def recovery_checks(days: list[dict], today: date) -> list[dict]:
    found = []
    fresh = (today - timedelta(days=3)).isoformat()
    for name, field, label, unit, worse in (("hrv", "hrv_7d", "HRV", "ms", "below"), ("resting_hr", "resting_hr_7d", "Resting heart rate", "bpm", "above"), ("sleep", "sleep_7d", "Sleep", "h", "below")):
        latest = next((d for d in reversed(days) if d[name if name != "sleep" else "sleep_h"]), None)
        now = latest[field] if latest else None
        if latest is None or latest["date"] < fresh or now is None or now["state"] is None:
            found.append(check(name, "unknown", f"{label}: too few recent readings, or fewer than {BASELINE_MIN} earlier ones to compare with."))
            continue
        since = outside(days, field, now["state"])
        bad = now["state"] == worse and since >= 3
        where = "in the usual range" if now["state"] == "usual" else f"{now['state']} the usual range for {since} day{'s' if since > 1 else ''}"
        found.append(check(name, "look" if bad else "ok", f"{label} averages {now['avg_7d']:g} {unit} over 7 days, {where} ({now['low']:g} to {now['high']:g}), up to {latest['date']}.", days=since, avg_7d=now["avg_7d"], usual=now["usual"]))
    return found


def window(runs: list[dict], today: date, start: int, end: int) -> list[dict]:
    """Runs from `start` to `end` days ago, both included."""
    return [r for r in runs if (today - timedelta(days=start)).isoformat() <= r["date"] <= (today - timedelta(days=end)).isoformat()]


def weather(run: dict) -> tuple:
    """Runs in the same weather can be compared: heat raises the heart rate, and a watch on a wrist reads warmer than the air."""
    temperature = run.get("temp_c")
    return ("unknown",) if temperature is None else (run["temp_from"], max(0, int((temperature - 10) // 5)))


def easy_pace_check(runs: list[dict], hr: dict | None, today: date) -> dict:
    if hr is None:
        return check("easy_pace", "unknown", "Pace at an easy heart rate needs a max and a resting heart rate in the provider's profile.")
    pace = lambda seconds: units.pace(1000 / seconds)
    now, then = ([r for r in window(runs, today, *span) if r["easy_pace_s"]] for span in ((27, 0), (55, 28)))
    alike = [tuple([r["easy_pace_s"] for r in part if weather(r) == sky] for part in (now, then)) for sky in sorted({weather(r) for r in now + then}, key=str)]
    shift = stats.moved(alike, 5)
    at = f"Pace at {hr['easy']} bpm"
    if shift is None or min(shift["cases"]) < 4:
        latest = {"now_s": round(statistics.fmean(r["easy_pace_s"] for r in now)) if now else None, "heart_rate": hr["easy"]}
        if min(len(now), len(then)) >= 4:
            return check("easy_pace", "unknown", f"{at}: the last 4 weeks and the 4 before have too few runs in the same weather to compare.", **latest)
        return check("easy_pace", "unknown", f"{at}: {len(now)} comparable runs in the last 4 weeks and {len(then)} in the 4 before; it takes 4 in each.", **latest)
    a, change, noise = round(shift["now"]), round(shift["change"]), round(shift["noise"])
    how = f"{abs(change)} s/km {'faster' if change < 0 else 'slower'} than" if change else "the same as"
    trust = "more than runs differ by themselves" if shift["real"] else "within what runs differ by themselves"
    known = sum(r.get("temp_c") is not None for r in now + then)
    sky = "in like weather" if known == len(now) + len(then) else f"the temperature is known for {known} of {len(now) + len(then)} runs, so heat may play a part"
    return check("easy_pace", "look" if shift["real"] else "ok", f"{at} is {pace(a)} over the last 4 weeks, {how} in the 4 before, {trust} ({noise} s/km); {shift['cases'][0]} and {shift['cases'][1]} runs, {sky}.",
                 now_s=a, before_s=a - change, change_s=change, noise_s=noise, heart_rate=hr["easy"])


def felt_checks(runs: list[dict], today: date) -> list[dict]:
    """The athlete's own word, from the watch: is the same kind of run getting harder, or feeling worse?"""
    found = []
    recent, earlier = window(runs, today, 13, 0), window(runs, today, 69, 14)
    kinds = lambda r: "hard" if r["quality"] or r["kind"] in ("tempo", "intervals", "race") else r["kind"]
    for name, field, label, smallest, only in (("effort", "rpe", "RPE of the easy and long runs", 1, EASY_KINDS), ("feel", "feel", "Feel, 1 strong to 5 weak,", 0.7, None)):
        now, then = ([r for r in part if r[field] and (only is None or (r["kind"] in only and not r["quality"]))] for part in (recent, earlier))
        shift = stats.moved([tuple([r[field] for r in part if kinds(r) == kind] for part in (now, then)) for kind in sorted({kinds(r) for r in now + then})], smallest)
        if shift is None or shift["cases"][0] < 3 or shift["cases"][1] < 5:
            found.append(check(name, "unknown", f"{label} is known for {len(now)} runs in the last 2 weeks and {len(then)} in the 8 before; it takes 3 and 5."))
            continue
        change = round(shift["change"], 1)
        side = ("higher", "lower") if name == "effort" else ("worse", "better")
        side = side[0] if change > 0 else side[1]
        words = f"{label} averages {shift['now']:.1f} over the last 2 weeks, " + (f"{abs(change):g} {side} than" if change else "the same as") + " for the same kinds of run in the 8 before"
        words += f", {'more than' if shift['real'] else 'within'} the usual variation ({shift['noise']:.1f})."
        pace = [average([r["easy_pace_s"] for r in part]) for part in (now, then)]
        if name == "effort" and all(pace):
            words += f" Pace at the easy heart rate was {units.pace(1000 / pace[0])} against {units.pace(1000 / pace[1])}."
        found.append(check(name, "look" if shift["real"] and change > 0 else "ok", words, now=round(shift["now"], 1), change=change, runs=shift["cases"][0]))
    return found


def pain_check(today: date) -> dict:
    places = pain.places(today)
    if not places or max(p["date"] for p in places) < (today - timedelta(days=13)).isoformat():
        return check("pain", "unknown", "No pain score in the last 14 days, which is not the same as no pain.")
    followed = [p for p in places if p["score"]]
    words = "; ".join(f"{p['where']} {p['score']:g} of 10 on {p['date']}" + (f" (lately {', '.join(f'{s:g}' for s in p['scores'])})" if len(p["scores"]) > 1 else "") for p in followed)
    return check("pain", "look" if any(map(pain.worrying, followed)) else "ok", f"Pain: {words}." if followed else f"Pain was 0 of 10 when last asked, on {max(p['date'] for p in places)}.",
                 worst=max((p["score"] for p in followed), default=0), places=[p["where"] for p in followed])


def training_checks(runs: list[dict], weeks: list[dict], days: list[dict], sessions: list[dict], hr: dict | None, today: date) -> list[dict]:
    found = []
    found.append(easy_pace_check(runs, hr, today))

    easy = [r for r in window(runs, today, 27, 0) if r["too_fast"] is not None]
    fast = [r for r in easy if r["too_fast"]]
    found.append(check("easy_runs", "unknown" if len(easy) < 3 else "look" if len(fast) >= 3 and len(fast) / len(easy) >= 1 / 3 else "ok",
                       f"{len(fast)} of {len(easy)} easy and long runs in the last 4 weeks were faster than their target range.", too_fast=len(fast), runs=len(easy)))

    long = [r for r in runs if r["decoupling_pct"] is not None and (r["kind"] == "long" or r["time_s"] >= LONG_S) and not r["quality"]]
    drifts = [(r["date"], r["decoupling_pct"]) for r in long if (r["temp_c"] or 0) <= WARM_C]
    hot = len(long) - len(drifts)
    warm = f" Runs above {WARM_C} degrees are left out ({hot}): heat alone makes it drift." if hot else ""
    if hot and len(drifts) < 3 <= len(long):  # where it is always warm there is nothing else to go by
        drifts = [(r["date"], r["decoupling_pct"]) for r in long]
        warm = f" {hot} of the {len(long)} long runs were above {WARM_C} degrees, where heat alone makes it drift."
    if len(drifts) < 3:
        found.append(check("long_run_drift", "unknown", f"Heart-rate drift is known for {len(drifts)} long runs; it takes 3.{warm}"))
    else:
        a = statistics.median(v for _, v in drifts[-3:])
        b = statistics.median(v for _, v in drifts[-6:-3]) if len(drifts) >= 6 else None
        found.append(check("long_run_drift", "look" if a > 5 else "ok", f"Heart rate drifted {a:g}% against pace on the last 3 long runs" + (f", {b:g}% on the 3 before" if b is not None else "") + f". Under 5% is steady.{warm}", now_pct=a, before_pct=b))

    hard = [r["quality"] for r in window(runs, today, 27, 0) if r["quality"]]
    lost = sum(bool(r["unmeasured"]) for r in window(runs, today, 27, 0))
    unclear = f" {lost} more had neither a lap for each rep nor a usable recording." if lost else ""
    if len(hard) < 3:
        found.append(check("quality", "unknown", f"{len(hard)} quality sessions could be measured in the last 4 weeks; it takes 3.{unclear}", not_measured=lost))
    else:
        got, gaps = statistics.median(q["delivered_pct"] for q in hard), [q["pace_gap_pct"] for q in hard if q["pace_gap_pct"] is not None]
        gap = round(statistics.median(gaps), 1) if gaps else 0
        side = f"{abs(gap):g}% {'slower' if gap > 0 else 'faster'} than target" if gap else "on target"
        found.append(check("quality", "look" if got < 90 or gap <= -2 else "ok", f"The last {len(hard)} quality sessions delivered {got:g}% of the planned work in the middle case, {side}.{unclear}", delivered_pct=got, pace_gap_pct=gap, sessions=len(hard), not_measured=lost))

    latest = days[-1] if days else None
    usual = latest["km_weekly_before"] if latest else None
    if not usual or usual < 5:
        found.append(check("volume", "unknown", "The last 7 days have no 4 weeks of running before them to compare with."))
    else:
        ratio = latest["km_7d"] / usual
        found.append(check("volume", "look" if ratio > 1.3 else "ok", f"{latest['km_7d']:g} km in the last 7 days, against {usual:g} a week over the 4 before.", ratio=round(ratio, 2)))

    recent = [r["km"] for r in window(runs, today, 29, 0)]
    ahead = [s for s in sessions if s["state"] == "ahead" and s["session"].modality == "run" and s["session"].type != "race" and s["date"] <= today + timedelta(days=13)]
    if recent and ahead:
        longest, following = max(recent), max(ahead, key=lambda s: s["session"].distance_km)
        km = following["session"].distance_km
        found.append(check("longest_run", "look" if km > longest * 1.1 else "ok", f"The longest run in the next two weeks is {km:g} km ({following['date']}); the longest of the last 30 days was {longest:g}.", next_km=km, longest_km=longest))
    else:
        found.append(check("longest_run", "unknown", "No recent runs, or none planned, to compare."))

    due = [s for s in sessions if s["state"] in ("done", "missed") and s["date"] >= today - timedelta(days=56)]
    patterns = []
    for label, of in (("day", lambda s: DAYS[s["date"].weekday()]), ("kind", lambda s: s["session"].type)):
        every, missed = Counter(map(of, due)), Counter(of(s) for s in due if s["state"] == "missed")
        patterns += [{"by": label, "what": what, "missed": n, "of": every[what]} for what, n in missed.items() if n >= 3 and n / every[what] >= 0.4]
    count = sum(s["state"] == "missed" for s in due)
    text = f"{count} of {len(due)} sessions missed in 8 weeks." + "".join(f" {p['what'].replace('_', ' ')}: {p['missed']} of {p['of']}." for p in patterns)
    found.append(check("missed_sessions", "unknown" if not due else "look" if patterns else "ok", text, patterns=patterns))
    return found


def pace_check(review: dict) -> dict:
    chosen = review.get("suggestion")
    if review["paces"] is None:
        return check("paces", "unknown", "There is no plan, so no paces to check.")
    current = review["paces"]["current_vdot"]
    if chosen:
        return check("paces", "ok" if chosen["rejected_before"] else "look",
                     f"{chosen['distance_km']:g} km in {chosen['time']} on {chosen['date']} is VDOT {chosen['vdot']:g}; the plan's paces rest on {current:g}."
                     + (" The athlete turned down paces from this result." if chosen["rejected_before"] else ""))
    if review["benchmark_due"]:
        return check("paces", "look", f"The paces (VDOT {current:g}) rest on a result at least {paces.STALE_DAYS} days old. A test run would show whether they still fit.")
    return check("paces", "ok", f"Nothing newer than what the paces rest on (VDOT {current:g}) says they should move.")


# --- together ----------------------------------------------------------------------------------
def compute(today: date | None = None) -> dict:
    """Every table and the summary, from the files as they are now."""
    today = today or clock.today()
    rows = [r for r in mirror.rows() if r["date"] <= today.isoformat()]
    wellness = mirror.wellness("", today.isoformat())
    watch, pains = garmin_record.activities(), pain.entries(today)
    daily = signals.without_echoes(signals.by_day(wellness, [d for d in garmin_record.days() if d["date"] <= today.isoformat()]), NAMED_ELSEWHERE)
    all_spans = spans()
    sessions, by_activity = planned(all_spans, rows, today)
    hr = heart(all_spans)
    runs = run_table(rows, by_activity, hr, watch)
    days = day_table(rows, wellness, today)
    weeks = week_table(rows, sessions, runs, today)
    review = paces.review(today)
    table = signal_table(daily, today)
    checks = [*recovery_checks(days, today), pain_check(today), *felt_checks(runs, today), *training_checks(runs, weeks, days, sessions, hr, today), pace_check(review),
              signals_check(table), form_check(runs, watch, today)]
    volume, worst = volume_handled(weeks), worst_sessions(runs, rows, days, wellness, daily, pains)
    return {
        "summary": {
            "date": today.isoformat(), "newest_activity": rows[-1]["date"] if rows else None, "newest_wellness": wellness[-1]["date"] if wellness else None,
            "heart_rate": hr, "checks": checks, "volume_handled": volume | {"text": volume_text(volume)}, "worst_sessions": worst | {"text": worst_text(worst)}, "paces": review,
        },
        "runs": runs, "weeks": weeks, "days": days, "signals": table,
    }


def volume_text(answer: dict) -> str:
    if not answer["weeks_judged"]:
        return "No finished week with a plan yet."
    parts, runs, all_of_it = [], answer["no_run_missed"], answer["nothing_missed"]
    if runs["highest"]:
        parts.append(f"{runs['highest']['km']:g} km is the most in a week with no run missed (week of {runs['highest']['week_of']}; {runs['weeks']} of {answer['weeks_judged']} weeks had none)")
        parts.append(f"over four weeks in a row, {runs['best_4_weeks']['km_per_week']:g} km a week" if runs["best_4_weeks"] else "never yet four such weeks in a row")
    else:
        parts.append(f"every one of the {answer['weeks_judged']} weeks had a missed run")
    parts.append(f"with strength and cross-training done too, {all_of_it['highest']['km']:g} km" if all_of_it["highest"] else "no week had everything done, strength and cross-training included")
    return "; ".join(parts) + "." + ("" if answer["enough"] else " Too few weeks to lean on.")


def worst_text(answer: dict) -> str:
    if not answer["worst"]:
        return f"{answer['sessions_measured']} quality sessions could be measured; too few to rank."
    named = ", ".join(f"{w['date']} {w['title']} ({w['delivered_pct']}%)" for w in answer["worst"])
    apart = [f for f in answer["compared"] if f["stands_out"]]
    if not answer["enough"]:
        return f"Lowest share of the planned work: {named}. Only {answer['sessions_measured']} sessions measured, so what came before them can't be told from chance; it takes {answer['needed']}."
    also = "".join(f" Also apart, of {answer['also_compared']} other numbers: " + "; ".join(f"{f['signal']} {f['worst']:g} against {f['others']:g}" for f in answer["also_stands_out"][:4]) + "." for _ in answer["also_stands_out"][:1])
    if not apart:
        return f"Lowest share of the planned work: {named}. None of the {len(answer['compared'])} factors before them differs from the other {answer['sessions_measured'] - len(answer['worst'])} by more than chance.{also}"
    return f"Lowest share of the planned work: {named}. What stands out before them: " + "; ".join(f"{f['what']} {f['worst']:g} against {f['others']:g}" for f in apart) + "." + also


def brief(summary: dict) -> str:
    """The summary in lines, for the nightly run's context."""
    lines = [f"- {c['check']} [{c['state']}]: {c['text']}" for c in summary["checks"]]
    return "\n".join([
        *lines, f"- {summary['volume_handled']['question']} {summary['volume_handled']['text']}",
        f"- {summary['worst_sessions']['question']} {summary['worst_sessions']['text']}",
    ])


def folder():
    return workspace.root() / "metrics"


def fetch_recordings() -> int:
    """The recordings of quality sessions whose laps don't show the reps. One that can't be had is asked for again the next day."""
    rows, today = mirror.rows(), clock.today()
    _, by_activity = planned(spans(), rows, today)
    path, fetched = workspace.state() / "no_recording.json", 0
    failed = json.loads(path.read_text()) if path.exists() else {}
    wanted = [r["key"] for r in run_table(rows, by_activity, None) if r["unmeasured"] == "no recording yet" and failed.get(r["key"]) != today.isoformat()]
    for key in wanted[::-1][:RECORDINGS_AT_ONCE]:
        try:
            mirror.streams(key)
            fetched += 1
        except (ProviderError, mirror.NotFound):
            failed[key] = today.isoformat()
            workspace.write_file(path, json.dumps(failed))
    return fetched


def refresh(today: date | None = None) -> dict:
    """Compute everything and keep it under metrics/. Written, and committed, only where something changed."""
    if providers.active() is not None:
        fetch_recordings()
    with workspace.lock():
        found = compute(today)
        files = {"summary.json": json.dumps(found["summary"], indent=1) + "\n"}
        files |= {f"{name}.jsonl": "".join(json.dumps(row) + "\n" for row in found[name]) for name in ("runs", "weeks", "days", "signals")}
        for name, text in files.items():
            path = folder() / name
            if not path.exists() or path.read_text() != text:
                workspace.write_file(path, text)
        workspace.commit_protected(f"Metrics, {found['summary']['date']}", ["metrics"])
    return found["summary"]


def try_refresh() -> dict | None:
    """Refresh, for a caller whose own work matters more than the metrics."""
    try:
        return refresh()
    except Exception:
        log.exception("The metrics could not be computed")
        return None
