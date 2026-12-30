"""Two questions the metrics ask again and again, answered so that chance seldom passes for a finding.

`moved`: has a number moved by more than it varies by itself? `apart`: of many things measured, which differ
between two groups of cases by more than they would for groups drawn at random?
"""
import random
import statistics

SHUFFLES = 1000
CHANCE = 0.05


def moved(pairs: list[tuple[list[float], list[float]]], smallest: float = 0) -> dict | None:
    """The change from then to now over like-for-like groups, each (now, then); a group that has only one of the two is left out.
    `noise` is what a change must pass to be more than run-to-run variation (about one in twenty does by chance).
    None when there is too little to tell."""
    pairs = [(now, then) for now, then in pairs if now and then]
    free = sum(len(now) + len(then) - 2 for now, then in pairs)
    if free < 4:
        return None
    left = sum((v - statistics.fmean(group)) ** 2 for pair in pairs for group in pair for v in group)
    weights = [len(now) * len(then) / (len(now) + len(then)) for now, then in pairs]
    change = sum(w * (statistics.fmean(now) - statistics.fmean(then)) for w, (now, then) in zip(weights, pairs)) / sum(weights)
    noise = (2 + 3 / free) * (left / free / sum(weights)) ** 0.5  # close to Student's t at 95%
    cases = [sum(len(pair[side]) for pair in pairs) for side in (0, 1)]
    every = [v for now, _ in pairs for v in now]
    return {"change": change, "noise": max(noise, smallest), "real": abs(change) >= max(noise, smallest), "now": statistics.fmean(every), "cases": cases}


def ranks(values: list[float]) -> list[float]:
    """1 for the smallest; equal values share the middle of their places."""
    order = sorted(range(len(values)), key=values.__getitem__)
    found, start = [0.0] * len(values), 0
    while start < len(order):
        end = start
        while end + 1 < len(order) and values[order[end + 1]] == values[order[start]]:
            end += 1
        for place in range(start, end + 1):
            found[order[place]] = (start + end) / 2 + 1
        start = end + 1
    return found


def apart(cases: list[dict], marked: set[int], names: list[str], least: tuple[int, int]) -> list[dict]:
    """What sets the marked cases apart from the others, the most telling first.

    `separation` runs from -1 (every marked case is lower) to 1 (every one is higher). `chance` is how often groups drawn at
    random differ that much in *any* of the names, so asking about more things raises the bar for each of them."""
    tested = []
    for name in names:
        known = [i for i, case in enumerate(cases) if case.get(name) is not None]
        inside = sum(i in marked for i in known)
        if inside < least[0] or len(known) - inside < least[1]:
            continue
        found, middle = ranks([cases[i][name] for i in known]), (len(known) + 1) / 2
        centred = [0.0] * len(cases)
        for i, rank in zip(known, found):
            centred[i] = rank - middle
        spread = sum(c * c for c in centred) / len(known)
        if spread:
            tested.append((name, centred, set(known), spread))

    def strength(chosen, centred, known, spread) -> float:
        inside = sum(i in known for i in chosen)
        if not 0 < inside < len(known):
            return 0.0
        return abs(sum(centred[i] for i in chosen)) / (spread * inside * (len(known) - inside) / (len(known) - 1)) ** 0.5

    draw = random.Random(0)  # the same data give the same answer
    highest = []
    for _ in range(SHUFFLES if tested else 0):
        chosen = draw.sample(range(len(cases)), len(marked))
        highest.append(max(strength(chosen, *test[1:]) for test in tested))
    results = []
    for name, centred, known, spread in tested:
        inside = sum(i in marked for i in known)
        real = strength(marked, centred, known, spread)
        results.append({
            "name": name, "cases": [inside, len(known) - inside], "chance": round(sum(h >= real - 1e-9 for h in highest) / SHUFFLES, 3),
            "separation": round(2 * sum(centred[i] for i in marked) / (inside * (len(known) - inside)), 2),
        })
    return sorted(results, key=lambda r: (r["chance"], -abs(r["separation"])))
