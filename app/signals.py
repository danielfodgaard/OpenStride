"""Every number the sources give, whatever they call it: by day and by activity.

Nothing here knows a field's name in advance. A provider's own record and Garmin's replies are walked, and each number
in them becomes a signal under the path it was found at, so a measure either of them adds is used from the day it arrives.
"""
import re
from datetime import date

ISO_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
DATE_KEYS = ("calendarDate", "calendar_date", "summaryDate", "date", "day")
# What is not a measure: identities, clock times, places, and settings that only describe the account.
NOT_A_MEASURE = re.compile(
    r"(^|[._])(id|uid|pk|key|version|uuid|owner|lat|lon|lng)$|(?<=[a-z])(Id|Ids|Pk|Uuid|Version)$|_ids?$"
    r"|timestamp|epoch|gmt|offset|time_?zone|latitude|longitude|(start|end)_?(time|date|index)|(Local|InMillis)$|user_?profile|profile_?(id|pk)|device|sensor|email|birth|colou?r",
    re.I,
)
# Measured overnight or on waking: known before that day's training. Anything else on the same day may be the training itself.
OVERNIGHT = re.compile(r"sleep|hrv|resting|respiration|spo2|readiness|soreness", re.I)
AMOUNT = re.compile(r"distance|duration|elapsed|moving|calories|joules|steps|load|trimp|zone|laps?($|[^a-z])|count|length|total|sum|kg|weight|height|fitness|fatigue|atl|ctl", re.I)


def number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value == value and abs(value) != float("inf")


def own_day(value: dict) -> str | None:
    for key in DATE_KEYS:
        if isinstance(value.get(key), str) and ISO_DAY.match(value[key]):
            return value[key][:10]
    return None


def day_in(value: dict) -> str | None:
    """The day a record is about: its own date, or the one date the records inside it agree on."""
    inside = {day for inner in value.values() if isinstance(inner, dict) and (day := own_day(inner))}
    return own_day(value) or (inside.pop() if len(inside) == 1 else None)


def clock_hour(name: str, value: float) -> float | None:
    """Local wall time kept as epoch milliseconds, as the hour of the day. Past midnight counts on from 24, so bedtimes can be averaged."""
    if not name.endswith("TimestampLocal") or not 1e12 < value < 1e13:
        return None
    hour = value / 3_600_000 % 24
    return round(hour + 24 if "start" in name.lower() and hour < 12 else hour, 2)


def flatten(value, path: str = "", day: str = "") -> dict[str, dict[str, float]]:
    """day -> {path: number}. A record that carries its own date moves to that day; lists without dates are curves and
    readings through the day, and stay where they are: their summary is in the fields beside them."""
    found: dict[str, dict[str, float]] = {}

    def walk(item, at: str, when: str) -> None:
        if isinstance(item, dict):
            when = day_in(item) or when
            for key, inner in item.items():
                name = f"{at}.{key}" if at else str(key)
                if number(inner):
                    hour = clock_hour(name, inner)
                    if hour is not None:
                        found.setdefault(when, {})[f"{name.removesuffix('TimestampLocal')}Hour"] = hour
                    elif not NOT_A_MEASURE.search(name):
                        found.setdefault(when, {})[name] = inner
                elif isinstance(inner, (dict, list)):
                    walk(inner, name, when)
        elif isinstance(item, list):
            for inner in item:
                if isinstance(inner, dict) and day_in(inner):
                    walk(inner, at, when)

    walk(value, path, day)
    return found


def of_record(record: dict, skip: tuple[str, ...] = ()) -> dict[str, float]:
    """The numbers of one record: its neutral fields under their names, and the provider's own under `source`."""
    found = {name: value for name, value in record.items() if number(value) and name not in skip}
    own = flatten({k: v for k, v in (record.get("source") or {}).items() if k not in DATE_KEYS}).get("", {})
    return found | {f"source.{name}": value for name, value in own.items()}


def by_day(wellness: list[dict], garmin_days: list[dict]) -> dict[str, dict[str, float]]:
    """Every daily number there is: the provider's under its own name, Garmin's under garmin.<query>."""
    days = {record["date"]: of_record(record) for record in wellness}
    for record in garmin_days:
        days.setdefault(record["date"], {}).update({f"garmin.{name}": value for name, value in record["values"].items()})
    return days


def without_echoes(days: dict[str, dict[str, float]], named: tuple[str, ...]) -> dict[str, dict[str, float]]:
    """The same without the named measures, and without any number that only repeats one of them, in its own unit or another."""
    drop = set(named)
    for name in {name for values in days.values() for name in values} - drop:
        for other in named:
            pairs = [(v[name], v[other]) for v in days.values() if v.get(name) and v.get(other)]
            ratios = [a / b for a, b in pairs]
            if len(pairs) >= 3 and len({b for _, b in pairs}) > 1 and max(ratios) - min(ratios) <= 0.02 * abs(max(ratios)):
                drop.add(name)
                break
    return {day: {k: v for k, v in values.items() if k not in drop} for day, values in days.items()}


def before(days: dict[str, dict[str, float]], day: str, yesterday: str) -> dict[str, float]:
    """What was known before a session on `day`: that night's measures, and the day before for everything a session changes."""
    return {f"{name} (that morning)": v for name, v in days.get(day, {}).items() if OVERNIGHT.search(name)} | {
        f"{name} (the day before)": v for name, v in days.get(yesterday, {}).items() if not OVERNIGHT.search(name)}


def names(cases: list[dict]) -> list[str]:
    """Every name that varies over the cases. Two that always say the same are one: the first is kept."""
    kept, seen = [], set()
    for name in sorted({name for case in cases for name in case}):
        values = tuple(case.get(name) for case in cases)
        known = {v for v in values if v is not None}
        if len(known) > 1 and values not in seen:
            seen.add(values)
            kept.append(name)
    return kept


def dates(days: dict[str, dict[str, float]], name: str) -> dict[date, float]:
    return {date.fromisoformat(day): values[name] for day, values in days.items() if name in values}
