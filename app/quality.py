"""How much of a session's planned hard work was done, and how fast.

The laps say it when there is one for each rep. With the watch's automatic laps, or none pressed, a lap holds rep and jog
together and would make a good session look bad; then the recording says it, second by second. With neither, nothing is said.
"""
import statistics

from app import units

AUTO_LAPS_KM = (1.0, 1.609, 5.0)
PIECE_S = 3  # the recording is read in pieces this long
SMOOTH = 5  # each piece as the middle of this many, which takes out GPS noise and keeps the edges of a rep sharp


def hard_steps(session, easy_fast: int) -> list[tuple[int, float, float]]:
    """The steps of a planned run that are faster than easy: (repeat, km, seconds per km)."""
    found = []
    for step in session.steps:
        given = units.pace_seconds(step.target_pace)
        target = sum(given) / len(given) if given else 0
        if not target or target >= easy_fast:
            continue
        km = step.distance_km or step.duration_min * 60 / target
        if km > 0:
            found.append((step.repeat, km, target))
    return found


def work(session, easy_fast: int) -> list[tuple[float, float]]:
    """The hard steps added up: (km, seconds per km), fastest first."""
    return sorted(((repeat * km, target) for repeat, km, target in hard_steps(session, easy_fast)), key=lambda part: part[1])


def timed(record: dict) -> list[tuple[float, float]]:
    return [(lap["distance_km"], lap["moving_time_s"]) for lap in record.get("intervals") or [] if (lap.get("distance_km") or 0) >= 0.05 and lap.get("moving_time_s")]


def delivered(parts: list[tuple[float, float]], stretches: list[tuple[float, float]], easy_fast: int) -> dict:
    """The fastest stretches, each (km, seconds), against the planned parts."""
    wanted = sum(km for km, _ in parts)
    fast = sorted(((km, seconds / km) for km, seconds in stretches if seconds / km < easy_fast), key=lambda stretch: stretch[1])
    done = expected = actual = 0.0
    left = [list(part) for part in parts]
    for km, pace_s in fast:
        while km > 1e-6 and left:
            take = min(km, left[0][0])
            done, expected, actual = done + take, expected + take * left[0][1], actual + take * pace_s
            km -= take
            left[0][0] -= take
            if left[0][0] <= 1e-6:
                left.pop(0)
    share = 1.0 if done / wanted >= 0.97 else done / wanted  # a lap button and GPS are a few percent out
    return {
        "planned_km": round(wanted, 2), "done_km": round(done, 2), "done_pct": round(share * 100),
        "target_pace_s": round(sum(km * target for km, target in parts) / wanted), "pace_s": round(actual / done) if done else None,
        "pace_gap_pct": round((actual / expected - 1) * 100, 1) if done else None,  # above 0 is slower than planned
        "delivered_pct": round(share * min(1.0, expected / actual) * 100) if done else 0,
    }


def delivery(session, record: dict, easy_fast: int | None) -> dict | None:
    """By the laps. None when the plan has no hard steps, or the recording no laps to tell work from warm-up."""
    parts, laps = work(session, easy_fast) if easy_fast else [], timed(record)
    return delivered(parts, laps, easy_fast) if parts and len(laps) >= 2 else None


def automatic(laps: list[tuple[float, float]]) -> bool:
    """Every lap but the last as long as the watch's automatic ones."""
    return len(laps) >= 3 and any(all(abs(km - length) <= 0.02 * length for km, _ in laps[:-1]) and laps[-1][0] <= length * 1.02 for length in AUTO_LAPS_KM)


def laps_tell(steps: list[tuple[int, float, float]], laps: list[tuple[float, float]], easy_fast: int) -> bool:
    """Whether the laps separate the reps from what is between them."""
    if len(laps) < 2 or automatic(laps):
        return False
    longest, slowest = max(km for _, km, _ in steps), max(target for _, _, target in steps)
    fast = [(km, seconds / km) for km, seconds in laps if seconds / km < easy_fast]
    if any(km > 1.3 * longest and pace_s > 1.03 * slowest for km, pace_s in fast):
        return False  # longer than any rep and slower: rep and jog in one lap
    return bool(fast) or any(abs(km - step) <= 0.2 * step for km, _ in laps for _, step, _ in steps)


def pieces(columns: dict) -> list[tuple[float, float]]:
    """The recording as short stretches of (km, seconds)."""
    times, metres = columns.get("time_s") or [], columns.get("distance_m") or []
    points = [(t, d) for t, d in zip(times, metres) if t is not None and d is not None]
    if len(points) < 2:
        return []
    at, grid = 0, []
    for second in range(int(points[0][0]), int(points[-1][0]) + 1, PIECE_S):
        while at + 2 < len(points) and points[at + 1][0] <= second:
            at += 1
        (t0, d0), (t1, d1) = points[at], points[at + 1]
        grid.append(d0 + (d1 - d0) * min(max((second - t0) / (t1 - t0), 0), 1) if t1 > t0 else d0)
    steps = [max(b - a, 0) for a, b in zip(grid, grid[1:])]
    reach = SMOOTH // 2
    smooth = [statistics.median(steps[max(0, i - reach):i + reach + 1]) for i in range(len(steps))]
    return [(m / 1000, PIECE_S) for m in smooth if m > 0]


def measure(session, record: dict, easy_fast: int | None, recording) -> tuple[dict | None, str]:
    """(what was delivered, "") or (None, why it can't be said); (None, "") when nothing hard was planned.
    `recording` is called for the recording only when the laps don't do, and gives None when it has not been fetched."""
    steps = hard_steps(session, easy_fast) if easy_fast else []
    if not steps:
        return None, ""
    laps, parts = timed(record), work(session, easy_fast)
    if laps_tell(steps, laps, easy_fast):
        return delivered(parts, laps, easy_fast) | {"from": "laps"}, ""
    recorded = recording()
    stretches = pieces((recorded or {}).get("columns") or {})
    if stretches and sum(km for km, _ in stretches) >= 0.8 * (record.get("distance_km") or 0):
        return delivered(parts, stretches, easy_fast) | {"from": "recording"}, ""
    if automatic(laps) and min(km for _, km, _ in steps) >= 3 * laps[0][0]:
        return delivered(parts, laps, easy_fast) | {"from": "laps"}, ""  # a long steady stretch: at most its two ends are mixed
    return None, "no recording yet" if recorded is None else "no lap for each rep and no usable recording"
