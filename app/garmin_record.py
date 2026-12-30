"""Garmin's numbers, kept: every daily measure and every field of each activity, so they can be compared over months.

The provider stays the system of record; this is beside it, under garmin/, with Garmin's own field names. What a query
returns is walked by app/signals, so nothing here lists Garmin's fields. One line per day and one per activity:
garmin/YYYY-MM.jsonl {"date", "asked", "values"} and garmin/activities.jsonl {"key", "id", "start_local", "values"}.

The newest days are asked for again, because a day goes on and a watch can sync late; older ones are filled in a few at
a time, so a first run does not ask Garmin for hundreds of days at once.
"""
import json
import logging
import re
from datetime import date, datetime, timedelta

from app import clock, garmin, mirror, signals, workspace

log = logging.getLogger(__name__)

RANGES = ("summary", "sleep", "hrv", "body-battery", "stress", "vo2max", "steps", "weight", "hydration", "wellness-activities")
DAILY = ("sleep-detail", "heart-rate", "spo2", "fitness-age", "food", "cycle")  # one request for each day
RANGE_DAYS, SHORT_RANGE_DAYS = 28, 7  # Garmin may refuse more in one request; refused, it is asked for in short ones
HISTORY_DAYS = 112
AGAIN_DAYS = 3
FILL_DAYS = 5  # older days filled in by one sync, for the queries that take a day each
EVERY = timedelta(hours=3)
START_SLACK_S = 180
FELT = re.compile(r"workout_?(feel|rpe)$", re.I)


def folder():
    return workspace.root() / "garmin"


def state_path():
    return workspace.state() / "garmin.json"


def state() -> dict:
    try:
        return json.loads(state_path().read_text()) if state_path().exists() else {}
    except ValueError:
        return {}


def read(path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []


def days() -> list[dict]:
    return [record for path in sorted(folder().glob("????-??.jsonl")) for record in read(path)]


def activities() -> dict[str, dict]:
    """Garmin's fields for an activity, by the workspace's key for it."""
    return {row["key"]: row["values"] for row in read(folder() / "activities.jsonl") if row.get("key")}


def felt(values: dict) -> dict:
    """RPE (1 to 10) and feel (1 strong to 5 weak) from the watch's self-evaluation, which Garmin keeps as 0 to 100 with 100 the best."""
    found = {}
    for name, value in values.items():
        what = FELT.search(name)
        if what and 0 <= value <= 100:
            found["rpe" if what.group(1).lower() == "rpe" else "feel"] = round(value / 10) if what.group(1).lower() == "rpe" else 5 - round(value / 25)
    return found


def matched(start: str, sport_rows: list[dict]) -> str:
    """The key of the workspace's activity that started then."""
    try:
        at = datetime.fromisoformat(start)
        near = min(((abs((datetime.fromisoformat(r["start_local"]) - at).total_seconds()), r["key"]) for r in sport_rows), default=(START_SLACK_S + 1, ""))
    except (TypeError, ValueError):
        return ""
    return near[1] if near[0] <= START_SLACK_S else ""


class Stop(Exception):
    """Garmin wants no more requests now, or refuses the key: what has come so far is kept."""


def ask(name: str, client, **args) -> tuple[object, int]:
    """One query's data, and 200, 404 when Garmin has nothing there, or the status of a refusal that concerns only this one."""
    try:
        return garmin.query(name, client=client, **args)["data"], 200
    except garmin.GarminError as error:
        if error.status in (401, 403, 429) or error.status is None:
            raise Stop(str(error)) from None
        return None, error.status


def pull(client, today: date, fill: bool) -> tuple[dict, dict, str]:
    """(values by day, queries answered by day, why it stopped early)."""
    values: dict[str, dict] = {}
    asked: dict[str, set] = {}
    known = {record["date"]: set(record["asked"]) for record in days()}
    first = today - timedelta(days=HISTORY_DAYS - 1)
    recent = {(today - timedelta(days=i)).isoformat() for i in range(AGAIN_DAYS)}

    def take(name: str, data, status: int, covers: list[str]) -> None:
        if status not in (200, 404):
            return  # not answered, so it is asked for again another time
        for day, found in signals.flatten(data, name, covers[0] if len(covers) == 1 else "").items():
            if day in covers:
                values.setdefault(day, {}).update(found)
        for day in covers:
            asked.setdefault(day, set()).add(name)

    try:
        for name in RANGES:
            missing = [d for i in range(HISTORY_DAYS) if (d := (first + timedelta(days=i)).isoformat()) in recent or fill and name not in known.get(d, ())]
            length = RANGE_DAYS
            while missing:
                start = date.fromisoformat(missing[0])
                end = min(start + timedelta(days=length - 1), today)
                span = [(start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)]
                data, status = ask(name, client, start_date=span[0], end_date=span[-1])
                if status == 400 and len(span) > SHORT_RANGE_DAYS:
                    length = SHORT_RANGE_DAYS
                    continue
                take(name, data, status, span)
                missing = [d for d in missing if d > span[-1]]
        older = [d for i in range(AGAIN_DAYS, HISTORY_DAYS) if set(DAILY) - known.get(d := (today - timedelta(days=i)).isoformat(), set())][:FILL_DAYS if fill else 0]
        for day in [*sorted(recent, reverse=True), *older]:
            for name in DAILY:
                if day in recent or name not in known.get(day, ()):
                    take(name, *ask(name, client, day=day), [day])
    except Stop as stopped:
        return values, asked, str(stopped)
    return values, asked, ""


def pull_activities(client, today: date, fill: bool) -> tuple[list[dict], str]:
    """Every activity Garmin lists that is new or recent. The list has nearly all fields; the self-evaluation may only be in the activity itself."""
    have = {str(row["id"]): row for row in read(folder() / "activities.jsonl")}
    since = today - timedelta(days=HISTORY_DAYS if fill and not state().get("activities_filled") else AGAIN_DAYS)
    rows, found, start, why = mirror.rows(), [], 0, ""
    try:
        while True:
            data, _ = ask("activities", client, start_date=since.isoformat(), end_date=today.isoformat(), limit=garmin.MAX_ACTIVITIES, start=start)
            page = data if isinstance(data, list) else next((v for v in (data or {}).values() if isinstance(v, list)), []) if isinstance(data, dict) else []
            for item in page:
                if not isinstance(item, dict) or not item.get("activityId"):
                    continue
                ident, begun = str(item["activityId"]), str(item.get("startTimeLocal") or "").replace(" ", "T")[:19]
                values = signals.flatten({k: v for k, v in item.items() if k not in signals.DATE_KEYS}).get("", {})
                old = have.get(ident, {})
                if not felt(values) and old.get("detailed"):
                    values = old["values"] | values
                found.append({"key": matched(begun, rows), "id": ident, "start_local": begun, "detailed": old.get("detailed", False), "values": values})
            start += len(page)
            if len(page) < garmin.MAX_ACTIVITIES:
                break
        provider_rpe = {row["key"] for row in rows if row.get("rpe") and row.get("feel")}
        for row in sorted(found, key=lambda r: r["start_local"], reverse=True)[:FILL_DAYS]:
            if row["detailed"] or felt(row["values"]) or row["key"] in provider_rpe:
                continue
            detail, _ = ask("activity", client, target=row["id"])
            row["values"] = signals.flatten(detail or {}).get("", {}) | row["values"]
            row["detailed"] = True
    except Stop as stopped:
        why = str(stopped)
    return found, why


def keep(values: dict, asked: dict, found: list[dict]) -> None:
    by_month: dict[str, dict[str, dict]] = {}
    for day in asked:
        by_month.setdefault(day[:7], {})[day] = {"date": day, "asked": sorted(asked[day]), "values": values.get(day, {})}
    for month, fresh in by_month.items():
        path = folder() / f"{month}.jsonl"
        kept = {record["date"]: record for record in read(path)}
        for day, record in fresh.items():
            old = kept.get(day, {"asked": [], "values": {}})  # what Garmin leaves out today does not erase what it said before
            kept[day] = {"date": day, "asked": sorted({*old["asked"], *record["asked"]}), "values": old["values"] | record["values"]}
        write(path, [kept[day] for day in sorted(kept)])
    path = folder() / "activities.jsonl"
    kept = {row["id"]: row for row in read(path)} | {row["id"]: row for row in found}
    rows = mirror.rows()
    for row in kept.values():
        row["key"] = row["key"] or matched(row["start_local"], rows)  # the provider may have got it later than Garmin
    write(path, sorted(kept.values(), key=lambda r: r["start_local"]))


def write(path, records: list[dict]) -> None:
    text = "".join(json.dumps(record) + "\n" for record in records)
    if records and (not path.exists() or path.read_text() != text):
        workspace.write_file(path, text)


def sync(client: garmin.PersonalApi | None = None, today: date | None = None, fill: bool = True) -> dict:
    client, today = client or garmin.PersonalApi(), today or clock.today()
    found, why = pull_activities(client, today, fill)
    values, asked = {}, {}
    if not why:
        values, asked, why = pull(client, today, fill)
    with workspace.lock():
        keep(values, asked, found)
        workspace.commit_protected(f"Sync from Garmin: {len(asked)} days, {len(found)} activities", ["garmin"])
        workspace.write_file(state_path(), json.dumps({
            "at": workspace.now_iso(), "error": why, "activities_filled": state().get("activities_filled") or (fill and not why),
        }, indent=1))
    return {"days": len(asked), "activities": len(found), "stopped": why}


def try_sync(now: bool = False, fill: bool = True) -> dict | None:
    """What a provider sync does besides: at most every three hours unless something new is known to be there, and never in the way of it."""
    if not garmin.connected():
        return None
    last = state().get("at")
    if last and not now and datetime.now().astimezone() - datetime.fromisoformat(last).astimezone() < EVERY:
        return None
    try:
        return sync(fill=fill)
    except Exception:
        log.exception("Garmin could not be synced")
        return None
