"""Nutrition: the food list, the daily log, the targets, and the arithmetic over them."""
import json
from datetime import date

import pytest

from app import cards, mirror, nutrition, workspace
from tests.conftest import read_json
from tests.test_cli import run_cli

TODAY, LONG_RUN = date(2026, 11, 25), date(2026, 11, 22)


@pytest.fixture
def pantry(ws):
    nutrition.add_food(["the normal oats", "oats"], 370, 60, 13, 7, "label", note="Brand X rolled oats")
    nutrition.add_food(["banana"], 89, 23, 1.1, 0.3, "general")
    nutrition.add_food(["egg", "eggs"], 143, 0.7, 12.6, 9.5, "general", piece_g=60)
    nutrition.add_food(["beer"], 43, 3.6, 0.5, 0, "general", piece_g=330, alcohol=True)
    return ws


def test_a_food_is_found_by_any_name_the_athlete_uses_and_one_name_means_one_food(pantry):
    assert nutrition.find_food("The  Normal OATS").id == nutrition.find_food("oats").id == "the-normal-oats"
    with pytest.raises(nutrition.NutritionError, match="Closest: the normal oats"):
        nutrition.find_food("normal oat")
    with pytest.raises(nutrition.NutritionError, match="already means the food the-normal-oats"):
        nutrition.add_food(["Oats"], 380, 58, 12, 8, "label")
    with pytest.raises(nutrition.NutritionError, match="kcal"):
        nutrition.add_food(["lard"], 9000, 0, 0, 100, "label")
    changed = nutrition.set_food("oats", add_names=["porridge oats"], drop_names=["oats"], kcal=375)
    assert changed.names == ["the normal oats", "porridge oats"] and changed.kcal == 375 and changed.note == "Brand X rolled oats"
    assert read_json(workspace.root() / "nutrition" / "foods.json")["foods"][0]["kcal"] == 375


def test_a_meal_is_added_up_from_the_list_and_the_amounts(pantry):
    logged = nutrition.log_meal("breakfast", [("the normal oats", "100g"), ("banana", "0,1 kg"), ("eggs", "2pc")], TODAY, "07:30")
    assert [e["amount"] for e in logged["logged"]] == ["100 g", "100 g", "2 × 60 g"]
    assert logged["logged"][2] | {"kcal": 172, "protein_g": 15.1} == logged["logged"][2]  # 143 kcal per 100 g, 120 g
    assert logged["logged_total"] == {"kcal": 631, "carbs_g": 83.8, "protein_g": 29.2, "fat_g": 18.7}
    stored = read_json(workspace.root() / "nutrition" / "log" / "2026-11-25.json")
    assert stored["entries"][0] == {"id": "e1", "kind": "food", "meal": "breakfast", "time": "07:30", "food": "the-normal-oats", "grams": 100.0}
    assert stored["entries"][2]["pieces"] == 2.0 and "grams" not in stored["entries"][2]


def test_nothing_is_logged_when_a_food_or_an_amount_is_not_understood(pantry):
    for items, message in (
        ([("oats", "100g"), ("skyr", "150g")], "no food called 'skyr'"),
        ([("oats", "100")], "needs a number and a unit"),
        ([("banana", "2pc")], "no weight for one piece"),
        ([], "at least one food"),
    ):
        with pytest.raises(nutrition.NutritionError, match=message):
            nutrition.log_meal("lunch", items, TODAY)
    assert not nutrition.logged(TODAY)
    with pytest.raises(nutrition.NutritionError, match="future"):
        nutrition.day_of("2026-11-26")
    assert nutrition.day_of("yesterday") == date(2026, 11, 24) and nutrition.day_of("2026-12-01", future=True)


def test_the_day_shows_how_much_is_estimated_and_stands_against_the_targets_of_that_day(pantry):
    nutrition.log_meal("breakfast", [("oats", "100g")], TODAY)
    nutrition.log_estimate("dinner", "Carbonara, restaurant", 850, 90, 30, 38, TODAY)
    nutrition.log_estimate("dinner", "Protein bar, from the wrapper", 180, 20, 0, 0, TODAY, measured=True)
    view = nutrition.day_view(TODAY)
    assert view["totals"] == {"kcal": 1400, "carbs_g": 170.0, "protein_g": 43.0, "fat_g": 45.0}
    assert view["estimated_kcal"] == 850 and view["estimated_share"] == 0.61 and view["against"] is None
    assert [(m["meal"], m["kcal"], len(m["entries"])) for m in view["meals"]] == [("breakfast", 370, 1), ("dinner", 1030, 2)]
    nutrition.set_targets(2600, 340, 130, 80, "Base phase", date(2026, 11, 1))
    result = nutrition.set_targets(3000, 420, 135, 85, "Heavy week,  agreed on Tuesday", TODAY)
    assert result["macro_kcal"] == 2985 and result["set"]["reason"] == "Heavy week, agreed on Tuesday"
    assert nutrition.day_view(TODAY)["against"]["kcal"] == {"target": 3000, "eaten": 1400, "left": 1600}
    assert nutrition.day_view(date(2026, 11, 24))["against"]["kcal"]["target"] == 2600 and nutrition.target_on(date(2026, 10, 31)) is None
    assert [t["reason"] for t in read_json(workspace.root() / "nutrition" / "targets.json")["history"]] == ["Base phase", "Heavy week, agreed on Tuesday"]
    with pytest.raises(nutrition.NutritionError, match="reason"):
        nutrition.set_targets(3000, 420, 135, 85, " ", TODAY)


def test_water_alcohol_and_supplements_sit_in_the_same_log(pantry):
    nutrition.log_meal("dinner", [("beer", "2pc")], TODAY)
    nutrition.log_estimate("snack", "Glass of red wine", 125, 4, 0, 0, TODAY, alcohol=True)
    nutrition.log_water(0.5, TODAY)
    nutrition.log_water(0.25, TODAY)
    nutrition.log_supplement("iron", TODAY, "20 mg")
    view = nutrition.day_view(TODAY)
    assert view["water_l"] == 0.75 and view["supplements"][0] | {"name": "iron", "dose": "20 mg"} == view["supplements"][0]
    assert view["alcohol"] == {"kcal": 409, "drinks": ["beer (2 × 330 g)", "Glass of red wine"]} and view["totals"]["kcal"] == 409
    nutrition.log_water(1.5, TODAY, whole_day=True)  # "1.5 litres today" is the day's figure
    assert nutrition.day_view(TODAY)["water_l"] == 1.5 and len(nutrition.day_view(TODAY)["water"]) == 1


def test_entries_are_copied_changed_and_removed(pantry):
    nutrition.log_meal("breakfast", [("oats", "100g"), ("eggs", "2pc")], date(2026, 11, 24), "07:00")
    nutrition.log_meal("lunch", [("banana", "120g")], date(2026, 11, 24))
    copied = nutrition.copy(date(2026, 11, 24), TODAY, "breakfast", "07:45")
    assert [(e["food"], e["time"]) for e in copied["logged"]] == [("the-normal-oats", "07:45"), ("egg", "07:45")] and copied["logged_total"]["kcal"] == 542
    assert nutrition.edit_entry("e1", TODAY, amount="150g")["day"]["totals"]["kcal"] == 727
    assert nutrition.edit_entry("e2", TODAY, food="banana", amount="100g", meal="snack")["logged"][0] | {"label": "banana", "meal": "snack", "kcal": 89} == nutrition.day_view(TODAY)["meals"][1]["entries"][0]
    with pytest.raises(nutrition.NutritionError, match="no weight for one piece"):
        nutrition.edit_entry("e2", TODAY, amount="2pc")
    assert nutrition.remove_entry("e2", TODAY)["day"]["totals"]["kcal"] == 555
    assert nutrition.log_meal("snack", [("banana", "100g")], TODAY)["logged"][0]["id"] == "e2"
    with pytest.raises(nutrition.NutritionError, match="no entry 'e9'"):
        nutrition.remove_entry("e9", TODAY)
    with pytest.raises(nutrition.NutritionError, match="Nothing was logged for dinner"):
        nutrition.copy(date(2026, 11, 24), TODAY, "dinner")


def test_a_food_in_the_log_is_changed_not_removed_and_the_days_follow_the_list(pantry):
    nutrition.log_meal("breakfast", [("oats", "100g")], TODAY)
    with pytest.raises(nutrition.NutritionError, match="in the log \\(2026-11-25\\)"):
        nutrition.remove_food("oats")
    nutrition.set_food("oats", kcal=380)  # a label corrected: the day already logged follows
    assert nutrition.day_view(TODAY)["totals"]["kcal"] == 380
    assert nutrition.remove_food("banana").id == "banana"
    foods = read_json(workspace.root() / "nutrition" / "foods.json")
    foods["foods"] = [f for f in foods["foods"] if f["id"] != "the-normal-oats"]  # removed by hand, behind the command
    (workspace.root() / "nutrition" / "foods.json").write_text(json.dumps(foods))
    view = nutrition.day_view(TODAY)
    assert view["totals"]["kcal"] == 0 and "not in the list any more" in view["problems"][0]


def test_the_balance_needs_the_resting_figure_and_does_not_count_training_time_twice(demo_ws):
    nutrition.add_food(["rice"], 130, 28, 2.7, 0.3, "general")
    nutrition.log_meal("dinner", [("rice", "2kg")], LONG_RUN, "19:00")
    run = next(row for row in mirror.rows() if row["date"] == "2026-11-22")
    before = nutrition.day_view(LONG_RUN)
    assert before["burned"] == {"training_kcal": 1265, "activities": [{"key": run["key"], "name": "Long", "sport": "run", "kcal": 1265}], "resting_kcal": None, "overlap_kcal": 0, "total_kcal": None}
    assert before["balance_kcal"] is None and before["totals"]["kcal"] == 2600
    after = nutrition.set_resting(1850, LONG_RUN)
    # 6540 s of running: 1850 * 6540 / 86400 = 140 kcal of resting burn the watch already counted in the run
    assert after["burned"] | {"resting_kcal": 1850, "overlap_kcal": 140, "total_kcal": 2975} == after["burned"] and after["balance_kcal"] == -375
    (workspace.root() / "settings.yaml").write_text("nutrition:\n  resting_covers_training: false\n")
    plain = nutrition.day_view(LONG_RUN)
    assert plain["burned"]["total_kcal"] == 3115 and plain["burned"]["overlap_kcal"] == 0 and plain["balance_kcal"] == -515
    rest_day = nutrition.set_resting(1800, date(2026, 11, 23))
    assert rest_day["burned"]["training_kcal"] == 0 and rest_day["burned"]["total_kcal"] == 1800 and rest_day["balance_kcal"] == -1800
    assert nutrition.set_resting(0, LONG_RUN)["balance_kcal"] is None


def test_an_activity_without_calories_is_left_out_and_said(demo_ws):
    run = next(row for row in mirror.rows() if row["date"] == "2026-11-22")
    path = workspace.root() / "activities" / f"{run['key']}.json"
    path.write_text(json.dumps(read_json(path) | {"calories": None}))
    view = nutrition.set_resting(1850, LONG_RUN)
    assert view["burned"]["training_kcal"] == 0 and view["burned"]["activities"][0]["kcal"] is None and view["balance_kcal"] == -1850
    assert view["notes"] == ["No calories came with Long, so the training figure leaves it out."]


def test_the_day_card_has_the_nutrition_section_only_when_something_was_logged(demo_ws):
    assert cards.build("day")["nutrition"] is None
    nutrition.add_food(["rice"], 130, 28, 2.7, 0.3, "general")
    nutrition.log_meal("lunch", [("rice", "200g")], TODAY, "12:30")
    shown = cards.build("day")["nutrition"]
    assert shown["totals"]["kcal"] == 260 and shown["meals"][0]["entries"][0]["label"] == "rice" and shown["balance_kcal"] is None
    assert cards.build("day", {"date": "yesterday"})["nutrition"] is None
    (workspace.root() / "nutrition" / "log" / "2026-11-25.json").write_text('{"date": "2026-11-25", "entries": [{"id": "e1", "meal": "brunch"}]}')
    assert "not in shape" in cards.build("day")["nutrition"]["error"]  # a file edited by hand into a bad shape is said, and the card still draws


def test_the_commands_as_the_coach_types_them(ws):
    run_cli("food", "add", "the normal oats", "--name", "oats", "--kcal", "370", "--carbs", "60", "--protein", "13", "--fat", "7", "--source", "label")
    egg = json.loads(run_cli("food", "add", "egg", "--name", "eggs", "--kcal", "143", "--carbs", "0.7", "--protein", "12.6", "--fat", "9.5", "--piece", "60", "--source", "general")[0])
    assert egg["id"] == "egg" and egg["piece_g"] == 60
    assert "--source label or general" in run_cli("food", "add", "skyr", "--kcal", "63", expect=1)[1]
    assert [f["id"] for f in json.loads(run_cli("food", "list", "OAT")[0])] == ["the-normal-oats"]
    assert json.loads(run_cli("food", "set", "eggs", "--piece", "55")[0])["piece_g"] == 55

    meal = json.loads(run_cli("nutrition", "meal", "breakfast", "the normal oats=100g", "eggs=2pc", "--time", "07:30")[0])
    assert meal["logged_total"]["kcal"] == 527 and meal["date"] == "2026-11-25"
    assert "no food called 'skyr'" in run_cli("nutrition", "meal", "lunch", "skyr=150g", expect=1)[1]
    run_cli("nutrition", "estimate", "dinner", "Pizza, restaurant", "--kcal", "900", "--carbs", "100", "--protein", "35", "--fat", "38", "--date", "yesterday")
    run_cli("nutrition", "estimate", "dinner", "Two beers", "--kcal", "290", "--carbs", "22", "--protein", "2", "--fat", "0", "--alcohol")
    run_cli("nutrition", "water", "1.5", "--total")
    run_cli("nutrition", "supplement", "iron", "--dose", "20 mg")
    run_cli("nutrition", "copy", "dinner", "--from", "yesterday")
    run_cli("nutrition", "edit", "e1", "--amount", "80g")
    run_cli("nutrition", "remove", "e2")
    assert json.loads(run_cli("nutrition", "resting", "1800")[0])["balance_kcal"] == 1486 - 1800
    assert "agreed" in run_cli("nutrition", "targets", "--kcal", "2600", expect=1)[1]
    run_cli("nutrition", "targets", "--kcal", "2600", "--carbs", "340", "--protein", "130", "--fat", "80", "--reason", "Agreed for the base phase")
    assert json.loads(run_cli("nutrition", "targets")[0])["history"][0]["date"] == "2026-11-25"

    day = json.loads(run_cli("nutrition", "day")[0])
    assert day["totals"]["kcal"] == 1486 and day["against"]["kcal"]["left"] == 1114 and day["estimated_share"] == 0.8
    assert day["water_l"] == 1.5 and day["alcohol"]["drinks"] == ["Two beers"] and day["supplements"][0]["name"] == "iron"
    assert json.loads(run_cli("nutrition", "day", "yesterday")[0])["totals"]["kcal"] == 900
    assert "YYYY-MM-DD" in run_cli("nutrition", "day", "soon", expect=1)[1]
    assert workspace.changed(["nutrition"]) and not workspace.enforce()  # the coach's own files: nothing is put back


def test_the_watch_s_calories_come_through_the_provider_into_the_record(demo_ws):
    from app.providers.intervals_icu import IntervalsIcu

    raw = {"id": "i1", "start_date_local": "2026-11-25T07:00:00", "type": "Run", "distance": 10000, "moving_time": 3000, "calories": 702}
    assert IntervalsIcu("i1", "key").neutral_activity(raw)["calories"] == 702
    assert IntervalsIcu("i1", "key").neutral_activity(raw | {"calories": None})["calories"] is None
    assert all(mirror.load(row["key"])["calories"] for row in mirror.rows())


def test_the_page_has_each_week_against_the_goal_and_averages_only_finished_logged_days(pantry):
    nutrition.set_targets(2000, 250, 120, 60, "Base phase", date(2026, 11, 1))
    nutrition.set_targets(2400, 300, 130, 70, "Heavy week", TODAY)
    for day, kcal in ((date(2026, 11, 9), 1900), (date(2026, 11, 23), 1800), (date(2026, 11, 24), 2300), (TODAY, 500)):
        nutrition.log_estimate("dinner", "Dinner", kcal, 0, 0, 0, day)
    nutrition.log_water(0.5, date(2026, 11, 18))  # a week with water and no food is not a week of zero calories
    page = cards.build("nutrition")
    assert page["today"]["against"]["kcal"] == {"target": 2400, "eaten": 500, "left": 1900} and page["today"]["logged"]
    assert page["goal"]["reason"] == "Heavy week" and [goal["kcal"] for goal in page["goals"]] == [2400, 2000]
    assert [week["start_date"] for week in page["weeks"]] == ["2026-11-23", "2026-11-09"]
    now, earlier = page["weeks"]
    assert [(day["date"], day["kcal"], day["target_kcal"]) for day in now["days"]] == [("2026-11-25", 500, 2400), ("2026-11-24", 2300, 2000), ("2026-11-23", 1800, 2000)]
    assert (now["current"], now["days_logged"], now["days_averaged"], now["average_kcal"], now["average_target_kcal"]) == (True, 3, 2, 2050, 2000)
    assert len(earlier["days"]) == 7 and earlier["days"][0]["kcal"] is None and earlier["average_kcal"] == 1900


def test_the_page_with_nothing_yet_and_with_a_day_that_cannot_be_read(ws):
    page = cards.build("nutrition")
    assert page["goal"] is None and page["weight"] is None and not page["today"]["logged"]
    assert [(week["current"], week["average_kcal"], len(week["days"])) for week in page["weeks"]] == [(True, None, 3)]
    nutrition.log_path(date(2026, 11, 10)).write_text("{")
    broken = next(day for day in cards.build("nutrition")["weeks"][1]["days"] if day["problems"])
    assert broken["date"] == "2026-11-10" and broken["kcal"] is None and "not valid JSON" in broken["problems"][0]
    (workspace.root() / "nutrition" / "foods.json").write_text("{")
    with pytest.raises(cards.CardError, match="can't be read"):
        cards.build("nutrition")


def test_weight_is_shown_in_averages_with_the_change_over_four_weeks_and_since_the_start(ws):
    def record(*days):
        for month in {day[:7] for day, _ in days}:
            rows = [json.dumps({"date": day, "weight_kg": kg}) for day, kg in days if day.startswith(month)]
            (workspace.root() / "wellness" / f"{month}.jsonl").write_text("\n".join(rows) + "\n")

    record(("2026-11-23", 71.0), ("2026-11-24", None), ("2026-11-25", 71.4))
    weight = nutrition.weight_view(TODAY)
    assert weight["latest"] == {"date": "2026-11-25", "kg": 71.4} and weight["average_kg"] == 71.2
    assert weight["four_weeks"] is None and weight["start"] is None
    record(("2026-10-05", 73.0), ("2026-10-27", 72.0), ("2026-10-28", 72.4), ("2026-11-23", 71.0), ("2026-11-25", 71.4), ("2026-11-26", 90.0))
    weight = nutrition.weight_view(TODAY)
    assert weight["four_weeks"] == {"date": "2026-10-22", "kg": 72.2, "change_kg": -1.0}
    assert weight["start"] == {"date": "2026-10-05", "kg": 73.0, "change_kg": -1.8}
    assert [(week["start_date"], week["kg"], week["change_kg"]) for week in weight["weeks"]] == [("2026-11-23", 71.2, -1.0), ("2026-10-26", 72.2, -0.8), ("2026-10-05", 73.0, None)]


def test_each_weight_reading_has_a_5_day_and_a_10_day_exponential_average(ws):
    path = workspace.root() / "wellness" / "2026-11.jsonl"
    path.write_text("".join(json.dumps({"date": day, "weight_kg": kg}) + "\n" for day, kg in (("2026-11-20", 72.0), ("2026-11-21", 71.0), ("2026-11-22", None), ("2026-11-25", 73.0))))
    readings = nutrition.weight_view(TODAY)["readings"]
    assert [(r["date"], r["kg"]) for r in readings] == [("2026-11-20", 72.0), ("2026-11-21", 71.0), ("2026-11-25", 73.0)]
    assert [r["ema_5"] for r in readings] == [72.0, 71.82, 72.47]  # 1 - e^(-1/5) = 0.181 of the way after a day, 1 - e^(-4/5) = 0.551 after four
    assert [r["ema_10"] for r in readings] == [72.0, 71.9, 72.27]


def test_the_averages_reach_back_past_what_the_chart_shows(ws):
    (workspace.root() / "wellness" / "2026-09.jsonl").write_text("".join(json.dumps({"date": day, "weight_kg": kg}) + "\n" for day, kg in (("2026-09-02", 80.0), ("2026-09-03", 70.0))))
    first = nutrition.weight_view(TODAY)["readings"][0]
    assert first == {"date": "2026-09-03", "kg": 70.0, "ema_5": 78.19, "ema_10": 79.05}
