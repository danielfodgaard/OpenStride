"""Nutrition: the foods the athlete eats, what they ate each day, and the targets.

Three files under nutrition/, written by the coach through the `openstride food` and `openstride nutrition`
commands, which check their shape. Every number the athlete sees (an entry's calories, a day's totals, the
balance against what was burned) is added up here, never by the model.
"""
import difflib
import json
import math
import re
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app import clock, mirror, workspace

Meal = Literal["breakfast", "lunch", "dinner", "snack"]
MEALS: tuple[Meal, ...] = ("breakfast", "lunch", "dinner", "snack")
MACROS = ("kcal", "carbs_g", "protein_g", "fat_g")
# What an amount can be written in, as grams (a millilitre counts as a gram) or as pieces.
GRAMS = {"g": 1, "kg": 1000, "ml": 1, "cl": 10, "dl": 100, "l": 1000}
PIECES = ("pc", "pcs", "x")
AMOUNT = re.compile(r"(\d+(?:[.,]\d+)?)\s*([a-z]+)", re.I)
CLOCK = r"([01]\d|2[0-3]):[0-5]\d"


class NutritionError(Exception):
    """Something that can't be logged or read, with a message the coach can act on."""


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Food(Strict):
    """One food the athlete eats. The numbers are per 100 g."""

    id: str = Field(min_length=1)
    names: list[str] = Field(min_length=1)  # the words the athlete uses for it
    kcal: float = Field(ge=0, le=900)
    carbs_g: float = Field(ge=0, le=100)
    protein_g: float = Field(ge=0, le=100)
    fat_g: float = Field(ge=0, le=100)
    piece_g: float | None = Field(default=None, gt=0)  # the weight of one, so "two eggs" works
    alcohol: bool = False
    source: Literal["label", "general"]  # a label photo, or the coach's general knowledge
    note: str = ""


class Entry(Strict):
    """One thing eaten or drunk, or a supplement taken."""

    id: str
    kind: Literal["food", "water", "supplement"] = "food"
    meal: Meal | None = None
    time: str = Field(default="", pattern=f"^({CLOCK})?$")
    food: str = ""  # a food from the list, with grams or pieces
    grams: float | None = Field(default=None, gt=0)
    pieces: float | None = Field(default=None, gt=0)
    description: str = ""  # or something not in the list, with its own numbers
    kcal: float | None = Field(default=None, ge=0)
    carbs_g: float | None = Field(default=None, ge=0)
    protein_g: float | None = Field(default=None, ge=0)
    fat_g: float | None = Field(default=None, ge=0)
    alcohol: bool = False
    estimate: bool = False
    litres: float | None = Field(default=None, gt=0)  # water
    name: str = ""  # supplement
    dose: str = ""

    @model_validator(mode="after")
    def one_shape(self):
        if self.kind == "water":
            if self.litres is None:
                raise ValueError("water needs litres")
        elif self.kind == "supplement":
            if not self.name:
                raise ValueError("a supplement needs a name")
        elif self.meal is None:
            raise ValueError(f"food needs a meal: {', '.join(MEALS)}")
        elif self.food:
            if (self.grams is None) == (self.pieces is None):
                raise ValueError("a food from the list needs grams or pieces, not both")
        elif not self.description or any(getattr(self, macro) is None for macro in MACROS):
            raise ValueError("an entry is a food from the list with an amount, or a description with kcal, carbs_g, protein_g and fat_g")
        return self


class DayLog(Strict):
    date: date
    resting_kcal: float | None = Field(default=None, gt=0)  # read off the watch by the athlete
    entries: list[Entry] = []


class Target(Strict):
    date: date  # the first day it holds
    kcal: float = Field(gt=0)
    carbs_g: float = Field(ge=0)
    protein_g: float = Field(ge=0)
    fat_g: float = Field(ge=0)
    reason: str = Field(min_length=1)


# --- storage -----------------------------------------------------------------------------------
def folder():
    return workspace.root() / "nutrition"


def log_path(day: date):
    return folder() / "log" / f"{day.isoformat()}.json"


def explain(error: ValidationError) -> str:
    return "; ".join(f"{'.'.join(str(part) for part in issue['loc']) or 'entry'}: {issue['msg'].removeprefix('Value error, ')}" for issue in error.errors())


def read(path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text())
    except ValueError as error:
        raise NutritionError(f"nutrition/{path.relative_to(folder()).as_posix()} is not valid JSON: {error}") from error


def parse(model, data, where: str):
    try:
        return model.model_validate(data)
    except ValidationError as error:
        raise NutritionError(f"{where} is not in shape: {explain(error)}") from error


def write(path, data) -> None:
    workspace.write_file(path, json.dumps(data, indent=1, ensure_ascii=False) + "\n")


def foods() -> list[Food]:
    data = read(folder() / "foods.json", {"foods": []})
    rows = data.get("foods") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise NutritionError('nutrition/foods.json is not in shape: it is {"foods": [...]}.')
    return [parse(Food, row, "A food in nutrition/foods.json") for row in rows]


def save_foods(items: list[Food]) -> None:
    taken: dict[str, str] = {}
    for food in items:
        for word in {norm(food.id), *(norm(name) for name in food.names)}:
            if not word:
                raise NutritionError("A food's name can't be empty.")
            if taken.setdefault(word, food.id) != food.id:
                raise NutritionError(f"{word!r} already means the food {taken[word]}. One name is one food; pick another name, or change that food.")
    write(folder() / "foods.json", {"foods": [food.model_dump(mode="json", exclude_none=True) for food in items]})


def load_log(day: date) -> DayLog:
    data = read(log_path(day), None)
    return DayLog(date=day) if data is None else parse(DayLog, data, f"nutrition/log/{day.isoformat()}.json")


def save_log(log: DayLog) -> None:
    keep = {"id", "kind"}
    entries = [{k: v for k, v in entry.model_dump(mode="json").items() if k in keep or not (v is None or v is False or v == "")} for entry in log.entries]
    write(log_path(log.date), {"date": log.date.isoformat(), "resting_kcal": log.resting_kcal, "entries": entries})


def targets() -> list[Target]:
    data = read(folder() / "targets.json", {"history": []})
    rows = data.get("history") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise NutritionError('nutrition/targets.json is not in shape: it is {"history": [...]}.')
    return sorted((parse(Target, row, "A target in nutrition/targets.json") for row in rows), key=lambda target: target.date)


def target_on(day: date, known: list[Target] | None = None) -> Target | None:
    """The targets that held on a day: the latest set on or before it."""
    return next((target for target in reversed(targets() if known is None else known) if target.date <= day), None)


# --- reading what the coach typed --------------------------------------------------------------
def day_of(text: str | None, future: bool = False) -> date:
    today = clock.today()
    try:
        day = today if text in (None, "", "today") else today - timedelta(days=1) if text == "yesterday" else date.fromisoformat(text)
    except ValueError as error:
        raise NutritionError("A date is YYYY-MM-DD, today or yesterday.") from error
    if day > today and not future:
        raise NutritionError("The log holds what was eaten: not a day in the future.")
    return day


def norm(text: str) -> str:
    return " ".join(str(text).casefold().split())


def find_food(reference: str, items: list[Food] | None = None) -> Food:
    """A food by its id or by any of the names the athlete uses for it."""
    items = foods() if items is None else items
    wanted = norm(reference)
    for food in items:
        if wanted == norm(food.id) or wanted in (norm(name) for name in food.names):
            return food
    known = {norm(name): food for food in items for name in (food.id, *food.names)}
    close = sorted({known[word].names[0] for word in difflib.get_close_matches(wanted, list(known), n=5, cutoff=0.5)} | {food.names[0] for word, food in known.items() if wanted and wanted in word})
    hint = f" Closest: {', '.join(close)}." if close else ""
    raise NutritionError(f"There is no food called {reference!r} in the list.{hint} Ask which they mean, or add it with `openstride food add`.")


def amount_of(text: str, food: Food) -> dict:
    """"100g", "2.5dl" or "2pc" as grams or pieces."""
    match = AMOUNT.fullmatch(str(text).strip())
    unit = match.group(2).lower() if match else ""
    if not match or (unit not in GRAMS and unit not in PIECES):
        raise NutritionError(f"The amount {text!r} for {food.names[0]} needs a number and a unit: 100g, 250ml, 2pc.")
    number = float(match.group(1).replace(",", "."))
    if number <= 0:
        raise NutritionError(f"The amount for {food.names[0]} must be more than zero.")
    if unit in GRAMS:
        return {"grams": number * GRAMS[unit], "pieces": None}
    if food.piece_g is None:
        raise NutritionError(f"{food.names[0]} has no weight for one piece. Give grams, or set it: `openstride food set {food.id} --piece <grams>`.")
    return {"grams": None, "pieces": number}


def slug(name: str, taken: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", norm(name)).strip("-") or "food"
    ident, count = base, 1
    while ident in taken:
        count += 1
        ident = f"{base}-{count}"
    return ident


# --- the arithmetic ----------------------------------------------------------------------------
def numbers(entry: Entry, by_id: dict[str, Food]) -> dict:
    """One entry's grams, calories and macros, unrounded. Raises when its food is gone from the list."""
    if not entry.food:
        return {"grams": None} | {macro: getattr(entry, macro) for macro in MACROS}
    food = by_id.get(entry.food)
    if food is None:
        raise NutritionError(f"Entry {entry.id} is of the food {entry.food!r}, which is not in the list any more.")
    grams = entry.grams if entry.grams is not None else entry.pieces * (food.piece_g or 0)
    if not grams:
        raise NutritionError(f"Entry {entry.id} counts pieces of {food.names[0]}, which has no weight for one piece.")
    return {"grams": grams} | {macro: getattr(food, macro) * grams / 100 for macro in MACROS}


def rounded(values: dict) -> dict:
    return {"kcal": round(values["kcal"])} | {macro: round(values[macro], 1) for macro in MACROS[1:]}


def total(rows: list[dict]) -> dict:
    return {macro: sum(row[macro] for row in rows) for macro in MACROS}


def number_text(value: float) -> str:
    return f"{value:g}" if value != round(value) else str(round(value))


def entry_view(entry: Entry, by_id: dict[str, Food], problems: list[str]) -> tuple[dict, dict]:
    """An entry as it is shown, and its unrounded numbers for the totals."""
    food = by_id.get(entry.food)
    try:
        exact = numbers(entry, by_id)
    except NutritionError as error:
        problems.append(str(error))
        exact = {"grams": None} | dict.fromkeys(MACROS, 0.0)
    if entry.pieces is not None:
        amount = f"{number_text(entry.pieces)} × {number_text(food.piece_g)} g" if food and food.piece_g else f"{number_text(entry.pieces)} pieces"
    else:
        amount = f"{number_text(round(exact['grams'], 1))} g" if exact["grams"] else ""
    view = {
        "id": entry.id, "meal": entry.meal, "time": entry.time, "food": entry.food, "label": food.names[0] if food else entry.description or entry.food,
        "amount": amount, "estimate": entry.estimate, "alcohol": entry.alcohol or bool(food and food.alcohol),
    }
    return view | rounded(exact), exact


def training(day: date) -> dict:
    """What the watch recorded for the day's activities, as the provider passed it on."""
    found, kcal, seconds, missing = [], 0.0, 0, []
    for row in mirror.rows():
        if row["date"] != day.isoformat():
            continue
        try:
            record = mirror.load(row["key"])
        except (OSError, ValueError, mirror.NotFound):
            record = row
        calories = record.get("calories")
        if calories:
            kcal += calories
            seconds += record.get("moving_time_s") or 0
        else:
            missing.append(row["name"] or row["sport"])
        found.append({"key": row["key"], "name": row["name"] or row["sport"], "sport": row["sport"], "kcal": round(calories) if calories else None})
    return {"activities": found, "kcal": kcal, "seconds": seconds, "missing": missing}


def day_view(day: date) -> dict:
    """One day added up: the meals, the totals against the targets, what was burned, and the balance."""
    log, problems = load_log(day), []
    by_id = {food.id: food for food in foods()}
    meals, exact_rows, estimated, alcohol, water, glasses, supplements = {meal: [] for meal in MEALS}, [], 0.0, [], 0.0, [], []
    for entry in log.entries:
        if entry.kind == "water":
            water += entry.litres
            glasses.append({"id": entry.id, "litres": entry.litres, "time": entry.time})
        elif entry.kind == "supplement":
            supplements.append({"id": entry.id, "name": entry.name, "dose": entry.dose, "time": entry.time})
        else:
            view, exact = entry_view(entry, by_id, problems)
            meals[entry.meal].append((view, exact))
            exact_rows.append(exact)
            estimated += exact["kcal"] if entry.estimate else 0
            if view["alcohol"]:
                alcohol.append((view, exact))
    totals = total(exact_rows)
    target = target_on(day)
    against = None
    if target:
        against = {macro: {"target": round(getattr(target, macro)), "eaten": rounded(totals)[macro], "left": round(getattr(target, macro) - totals[macro])} for macro in MACROS}
    done = training(day)
    burned = {"training_kcal": round(done["kcal"]), "activities": done["activities"], "resting_kcal": None, "overlap_kcal": 0, "total_kcal": None}
    notes = [f"No calories came with {name}, so the training figure leaves it out." for name in done["missing"]]
    balance = None
    if log.resting_kcal:
        # A watch counts an activity's calories in full, so a whole-day resting figure covers that time twice.
        overlap = log.resting_kcal * done["seconds"] / 86400 if workspace.settings()["nutrition"]["resting_covers_training"] else 0
        spent = done["kcal"] + log.resting_kcal - overlap
        burned |= {"resting_kcal": round(log.resting_kcal), "overlap_kcal": round(overlap), "total_kcal": round(spent)}
        balance = round(totals["kcal"] - spent)
    return {
        "date": day.isoformat(),
        "meals": [{"meal": meal, "entries": [view for view, _ in rows]} | rounded(total([exact for _, exact in rows])) for meal, rows in meals.items() if rows],
        "totals": rounded(totals),
        "estimated_kcal": round(estimated), "estimated_share": round(estimated / totals["kcal"], 2) if totals["kcal"] else 0,
        "targets": target.model_dump(mode="json") if target else None, "against": against,
        "burned": burned, "balance_kcal": balance,
        "water_l": round(water, 2), "water": glasses,
        "alcohol": {"kcal": round(sum(exact["kcal"] for _, exact in alcohol)), "drinks": [f"{view['label']} ({view['amount']})" if view["amount"] else view["label"] for view, _ in alcohol]},
        "supplements": supplements, "notes": notes, "problems": problems,
    }


def logged(day: date) -> bool:
    return log_path(day).exists()


# --- over time ---------------------------------------------------------------------------------
def mean(values: list[float]) -> float:
    return sum(values) / len(values)


def day_calories(day: date, by_id: dict[str, Food], known: list[Target]) -> dict:
    """A day's calories against the goal of that day. No calories when no food was logged, which is not a day of zero."""
    target = target_on(day, known)
    view = {"date": day.isoformat(), "kcal": None, "target_kcal": round(target.kcal) if target else None, "problems": []}
    try:
        eaten = [entry_view(entry, by_id, view["problems"])[1] for entry in load_log(day).entries if entry.kind == "food"]
    except NutritionError as error:
        return view | {"problems": [str(error)]}
    return view | {"kcal": round(total(eaten)["kcal"]) if eaten else None}


def calorie_weeks(today: date) -> list[dict]:
    """Each week with food logged, and this one, newest first. A week's averages leave out today, which is not over."""
    by_id, known = {food.id: food for food in foods()}, targets()
    this_week = today - timedelta(days=today.weekday())
    starts = {this_week}
    for path in (folder() / "log").glob("*.json"):
        try:
            day = date.fromisoformat(path.stem)
        except ValueError:
            continue
        if day <= today:
            starts.add(day - timedelta(days=day.weekday()))
    weeks = []
    for start in sorted(starts, reverse=True):
        days = [day_calories(start + timedelta(days=n), by_id, known) for n in range(7) if start + timedelta(days=n) <= today]
        if start != this_week and not any(day["kcal"] is not None or day["problems"] for day in days):
            continue
        over = [day for day in days if day["kcal"] is not None and day["date"] != today.isoformat()]
        aims = [day["target_kcal"] for day in over]
        weeks.append({
            "start_date": start.isoformat(), "end_date": (start + timedelta(days=6)).isoformat(), "current": start == this_week,
            "days_logged": sum(day["kcal"] is not None for day in days), "days_averaged": len(over),
            "average_kcal": round(mean([day["kcal"] for day in over])) if over else None,
            "average_target_kcal": round(mean(aims)) if aims and None not in aims else None,
            "days": days[::-1],
        })
    return weeks


WEIGHT_WEEKS = 12


def moving_average(rows: list[tuple[date, float]], days: int) -> list[float]:
    """An exponential average the way fitness and fatigue are made: a day moves it by 1 - e^(-1/days) of the distance,
    and a reading after a gap by as much as the days it stands for. It starts at the first reading."""
    averages: list[float] = []
    for i, (day, kg) in enumerate(rows):
        if i == 0:
            averages.append(kg)
            continue
        gap = (day - rows[i - 1][0]).days
        averages.append(averages[-1] + (kg - averages[-1]) * (1 - math.exp(-gap / days)))
    return averages


def weight_view(today: date) -> dict | None:
    """Weight as the provider has it: each reading with its 5-day and 10-day exponential averages, and seven-day
    averages for the change over time, because one morning's figure moves with water and food."""
    rows = [(date.fromisoformat(day["date"]), day["weight_kg"]) for day in mirror.wellness(newest=today.isoformat()) if day.get("weight_kg")]
    if not rows:
        return None

    def average(end: date) -> float | None:
        values = [kg for day, kg in rows if end - timedelta(days=7) < day <= end]
        return round(mean(values), 1) if values else None

    def since(day: date) -> dict | None:
        """The change from the seven days that began on a day."""
        then = average(day + timedelta(days=6))
        return None if then is None else {"date": day.isoformat(), "kg": then, "change_kg": round(now - then, 1)}

    (first, _), (latest, latest_kg) = rows[0], rows[-1]
    now = average(latest)
    by_week: dict[date, list[float]] = {}
    for day, kg in rows:
        by_week.setdefault(day - timedelta(days=day.weekday()), []).append(kg)
    weeks = []
    for start, values in sorted(by_week.items()):
        kg = round(mean(values), 1)
        weeks.append({"start_date": start.isoformat(), "kg": kg, "days": len(values), "change_kg": round(kg - weeks[-1]["kg"], 1) if weeks else None})
    shown_from = today - timedelta(weeks=WEIGHT_WEEKS)
    readings = [  # averaged over the whole record, so the first point shown does not start from nothing
        {"date": day.isoformat(), "kg": kg, "ema_5": round(fast, 2), "ema_10": round(slow, 2)}
        for (day, kg), fast, slow in zip(rows, moving_average(rows, 5), moving_average(rows, 10)) if day > shown_from
    ]
    return {
        "readings": readings,
        "latest": {"date": latest.isoformat(), "kg": round(latest_kg, 1)}, "average_kg": now,
        "four_weeks": since(latest - timedelta(days=34)),
        "start": since(first) if latest - first > timedelta(days=34) else None,
        "weeks": weeks[-WEIGHT_WEEKS:][::-1],
    }


def overview() -> dict:
    """The nutrition page: today against the goal, the goal and how it changed, the calories day by day, and the weight."""
    today = clock.today()
    now, view = target_on(today), day_view(today)
    return {
        "today": {key: view[key] for key in ("date", "totals", "against", "estimated_share", "problems")} | {"logged": bool(view["meals"])},
        "goal": now.model_dump(mode="json") if now else None,
        "goals": [target.model_dump(mode="json") for target in reversed(targets())],
        "weeks": calorie_weeks(today), "weight": weight_view(today),
    }


# --- what the coach does -----------------------------------------------------------------------
def add_food(names: list[str], kcal: float, carbs_g: float, protein_g: float, fat_g: float, source: str,
             piece_g: float | None = None, alcohol: bool = False, note: str = "") -> Food:
    items = foods()
    names = [" ".join(name.split()) for name in names]
    food = parse(Food, {
        "id": slug(names[0] if names else "", {item.id for item in items}), "names": names, "kcal": kcal, "carbs_g": carbs_g, "protein_g": protein_g,
        "fat_g": fat_g, "piece_g": piece_g, "alcohol": alcohol, "source": source, "note": note,
    }, "The food")
    save_foods(items + [food])
    return food


def set_food(reference: str, add_names: list[str] | None = None, drop_names: list[str] | None = None, **changes) -> Food:
    items = foods()
    food = find_food(reference, items)
    names = [name for name in food.names if norm(name) not in {norm(drop) for drop in drop_names or []}]
    names += [" ".join(name.split()) for name in add_names or [] if norm(name) not in {norm(known) for known in names}]
    data = food.model_dump() | {key: value for key, value in changes.items() if value is not None} | {"names": names}
    changed = parse(Food, data, "The food")
    save_foods([changed if item.id == food.id else item for item in items])
    return changed


def remove_food(reference: str) -> Food:
    items = foods()
    food = find_food(reference, items)
    used = sorted(path.stem for path in (folder() / "log").glob("*.json") if any(entry.get("food") == food.id for entry in (read(path, {}) or {}).get("entries", [])))
    if used:
        raise NutritionError(f"{food.names[0]} is in the log ({', '.join(used[-3:])}{' and earlier' if len(used) > 3 else ''}), and those days are added up from it. Change it instead, or leave it.")
    save_foods([item for item in items if item.id != food.id])
    return food


def next_id(log: DayLog) -> str:
    return f"e{max((int(entry.id[1:]) for entry in log.entries if re.fullmatch(r'e\d+', entry.id)), default=0) + 1}"


def stamp(day: date, time: str | None) -> str:
    return time or (f"{clock.now():%H:%M}" if day == clock.today() else "")


def append(log: DayLog, **fields) -> Entry:
    entry = parse(Entry, {"id": next_id(log)} | {key: value for key, value in fields.items() if value is not None}, "The entry")
    log.entries.append(entry)
    return entry


def result(day: date, entries: list[Entry]) -> dict:
    """What a logging command answers: what was logged with its numbers, and where the day stands."""
    by_id, problems = {food.id: food for food in foods()}, []
    views = [entry_view(entry, by_id, problems) for entry in entries if entry.kind == "food"]
    view = day_view(day)
    return {
        "date": day.isoformat(), "logged": [shown for shown, _ in views] or [entry.model_dump(mode="json", exclude_defaults=True) for entry in entries],
        "logged_total": rounded(total([exact for _, exact in views])) if views else None,
        "day": {key: view[key] for key in ("totals", "against", "estimated_share", "water_l", "balance_kcal")},
    }


def log_meal(meal: str, items: list[tuple[str, str]], day: date, time: str | None = None, estimate: bool = False) -> dict:
    """Foods from the list, each with an amount. Nothing is logged unless every one is found."""
    known, log = foods(), load_log(day)
    if not items:
        raise NutritionError("Give at least one food: oats=100g eggs=2pc.")
    made = []
    for reference, amount in items:
        food = find_food(reference, known)
        made.append(append(log, meal=meal, time=stamp(day, time), food=food.id, estimate=estimate or None, **amount_of(amount, food)))
    save_log(log)
    return result(day, made)


def log_estimate(meal: str, description: str, kcal: float, carbs_g: float, protein_g: float, fat_g: float, day: date,
                 time: str | None = None, alcohol: bool = False, measured: bool = False) -> dict:
    """Something that is not in the list, with its own numbers: a plate eaten out, a drink."""
    log = load_log(day)
    entry = append(log, meal=meal, time=stamp(day, time), description=description, kcal=kcal, carbs_g=carbs_g, protein_g=protein_g, fat_g=fat_g,
                   alcohol=alcohol or None, estimate=not measured or None)
    save_log(log)
    return result(day, [entry])


def log_water(litres: float, day: date, whole_day: bool = False) -> dict:
    log = load_log(day)
    if whole_day:  # "1.5 litres today" is the day's figure, not one more glass
        log.entries = [entry for entry in log.entries if entry.kind != "water"]
    entry = append(log, kind="water", litres=litres, time=stamp(day, None))
    save_log(log)
    return result(day, [entry])


def log_supplement(name: str, day: date, dose: str = "", time: str | None = None) -> dict:
    log = load_log(day)
    entry = append(log, kind="supplement", name=name, dose=dose, time=stamp(day, time))
    save_log(log)
    return result(day, [entry])


def edit_entry(entry_id: str, day: date, amount: str | None = None, food: str | None = None, **changes) -> dict:
    log = load_log(day)
    entry = next((item for item in log.entries if item.id == entry_id), None)
    if entry is None:
        raise NutritionError(f"{day.isoformat()} has no entry {entry_id!r}. `openstride nutrition day {day.isoformat()}` lists them.")
    data = entry.model_dump() | {key: value for key, value in changes.items() if value is not None}
    if food:
        data["food"] = find_food(food).id
        data |= dict.fromkeys(("description", *MACROS), None) | {"description": ""}
    if amount:
        if not data["food"]:
            raise NutritionError("An amount is for a food from the list. This entry has its own numbers: change those.")
        data |= amount_of(amount, find_food(data["food"]))
    changed = parse(Entry, data, "The entry")
    if changed.kind == "food":
        numbers(changed, {item.id: item for item in foods()})  # refuses pieces of a food that has no piece weight
    log.entries = [changed if item.id == entry_id else item for item in log.entries]
    save_log(log)
    return result(day, [changed])


def remove_entry(entry_id: str, day: date) -> dict:
    log = load_log(day)
    if not any(entry.id == entry_id for entry in log.entries):
        raise NutritionError(f"{day.isoformat()} has no entry {entry_id!r}. `openstride nutrition day {day.isoformat()}` lists them.")
    log.entries = [entry for entry in log.entries if entry.id != entry_id]
    save_log(log)
    return {"removed": entry_id} | result(day, [])


def copy(source: date, day: date, meal: str | None = None, time: str | None = None) -> dict:
    """"Same breakfast as yesterday": the food of one meal, or of the whole day, logged again."""
    wanted = [entry for entry in load_log(source).entries if entry.kind == "food" and meal in (None, entry.meal)]
    if not wanted:
        raise NutritionError(f"Nothing was logged for {meal or 'any meal'} on {source.isoformat()}.")
    log = load_log(day)
    made = [append(log, **(entry.model_dump(exclude={"id", "time"}) | {"time": stamp(day, time)})) for entry in wanted]
    save_log(log)
    return result(day, made)


def set_resting(kcal: float, day: date) -> dict:
    log = load_log(day)
    log.resting_kcal = kcal or None
    save_log(parse(DayLog, log.model_dump(), "The day"))
    view = day_view(day)
    return {"date": day.isoformat(), "burned": view["burned"], "balance_kcal": view["balance_kcal"], "notes": view["notes"]}


def set_targets(kcal: float, carbs_g: float, protein_g: float, fat_g: float, reason: str, day: date) -> dict:
    """New targets from a day on. The earlier ones stay, each with its date and reason."""
    target = parse(Target, {"date": day, "kcal": kcal, "carbs_g": carbs_g, "protein_g": protein_g, "fat_g": fat_g, "reason": " ".join(reason.split())}, "The targets")
    history = sorted([item for item in targets() if item.date != day] + [target], key=lambda item: item.date)
    write(folder() / "targets.json", {"history": [item.model_dump(mode="json") for item in history]})
    return {"set": target.model_dump(mode="json"), "macro_kcal": round(4 * carbs_g + 4 * protein_g + 9 * fat_g)}
