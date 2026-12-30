"""Pain on a scale of 0 to 10, at the athlete's word: one line for each time they gave a number, by place.

0 is none and 10 the worst they can imagine. A 0 matters as much as a 5: it is how a niggle ends. No line means nothing
is known, which is not the same as no pain.
"""
import json
from datetime import date, timedelta

from app import clock, workspace

OPEN_DAYS = 21  # a place last heard of longer ago than this is no longer followed
MILD = 3  # up to here, and gone once warm, easy running can go on: the pain skill's line


class PainError(Exception):
    """An entry that can't be kept, with a message the agent can act on."""


def path():
    return workspace.root() / "athlete" / "pain.jsonl"


def entries(until: date | None = None) -> list[dict]:
    if not path().exists():
        return []
    found = []
    for line in path().read_text().splitlines():
        try:
            entry = json.loads(line)
            date.fromisoformat(entry["date"])
            if 0 <= float(entry["score"]) <= 10 and entry["where"]:
                found.append(entry)
        except (ValueError, KeyError, TypeError):  # the file is the coach's to edit; one bad line must not hide the rest
            continue
    found.sort(key=lambda e: (e["date"], e.get("time") or ""))
    return [e for e in found if until is None or e["date"] <= until.isoformat()]


def log(score: float, where: str, day: str = "today", activity: str = "", note: str = "") -> dict:
    where = " ".join(where.lower().split())
    if not where:
        raise PainError("Say where it hurts, or `general` for a 0 that covers everything.")
    if not 0 <= score <= 10:
        raise PainError("Pain is 0 (none) to 10 (the worst imaginable).")
    try:
        when = clock.today() if day in ("", "today") else clock.today() - timedelta(days=1) if day == "yesterday" else date.fromisoformat(day)
    except ValueError:
        raise PainError("The date is YYYY-MM-DD, today or yesterday.") from None
    if when > clock.today():
        raise PainError("That day hasn't come yet.")
    entry = {"date": when.isoformat(), "time": f"{clock.now():%H:%M}" if when == clock.today() else "", "where": where, "score": int(score) if score == int(score) else score}
    entry |= {k: v for k, v in (("activity", activity), ("note", note.strip())) if v}
    with workspace.lock():
        before = path().read_text() if path().exists() else ""
        workspace.write_file(path(), before + ("\n" if before and not before.endswith("\n") else "") + json.dumps(entry) + "\n")
    return entry


def places(today: date) -> list[dict]:
    """Each place heard of lately, with its last scores, the worst first. A general 0 answers for every place."""
    since = (today - timedelta(days=OPEN_DAYS)).isoformat()
    recent = [e for e in entries(today) if e["date"] >= since]
    found = []
    for where in dict.fromkeys(e["where"] for e in recent):
        mine = [e for e in recent if e["where"] == where or (e["where"] == "general" and e["score"] == 0)]
        found.append({"where": where, "score": mine[-1]["score"], "date": mine[-1]["date"], "scores": [e["score"] for e in mine][-5:], "days": len({e["date"] for e in mine if e["score"]})})
    return sorted(found, key=lambda p: -p["score"])


def worrying(place: dict) -> bool:
    """High, clearly rising, or there day after day."""
    scores = place["scores"]
    return place["score"] > MILD or (len(scores) > 1 and place["score"] - scores[-2] >= 2) or (place["score"] > 0 and place["days"] >= 3)
