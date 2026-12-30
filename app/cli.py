"""The `openstride` command: every action the app has, for the agents and for you.

Facts (paces, dates, validate, diff, status) are computed right here from the workspace files.
Anything that leaves the workspace (a card, a draft for the athlete, the provider, the analyst) is asked
of the server, through the spool folder and token an agent's turn is started with.
"""
import argparse
import json
import os
import sys
from datetime import date
from pathlib import Path

RACES = {"5k": 5.0, "10k": 10.0, "hm": 21.0975, "half": 21.0975, "m": 42.195, "marathon": 42.195}


def out(value) -> None:
    print(value if isinstance(value, str) else json.dumps(value, indent=1, default=str))


def fail(message: str, problems=None, code: int = 1):
    print(message, file=sys.stderr)
    for problem in problems or []:
        print(f"- {problem}", file=sys.stderr)
    sys.exit(code)


def read_json(path: str):
    try:
        text = sys.stdin.read() if path == "-" else Path(path).read_text()
        return json.loads(text)
    except OSError as error:
        fail(f"Can't read {path}: {error.strerror}.")
    except ValueError as error:
        fail(f"{path} is not valid JSON: {error}")


def server(method: str, path: str, body: dict | None = None, timeout: float = 120) -> dict:
    """Ask the server, as the agent whose turn this shell belongs to."""
    from app import spool

    folder, token = os.environ.get("OPENSTRIDE_SPOOL"), os.environ.get("OPENSTRIDE_TURN")
    if not folder or not token:
        fail("This command runs inside an agent's turn: it puts something in front of the athlete or reaches the provider. Outside one, use the app.")
    try:
        status, detail = spool.ask(Path(folder), token, method, path, body, timeout)
    except TimeoutError:
        fail("The OpenStride server did not answer in time. Try once more; if it persists, tell the athlete.")
    except OSError as error:
        fail(f"The request could not be written ({error.strerror}). Tell the athlete.")
    if status >= 400:
        fail(detail.get("error") or detail.get("detail") or f"The server answered {status}.", detail.get("problems"))
    return detail


def call(name: str, **args) -> dict:
    return server("POST", f"/call/{name}", {"args": {k: v for k, v in args.items() if v is not None}})


# --- facts -------------------------------------------------------------------------------------
def cmd_paces(a) -> None:
    from app.vdot import compute_paces

    if not a.race and not a.time:
        from app import paces

        return out(paces.review())
    if not a.race or not a.time:
        fail("Give both --race and --time, or neither to see what the record says about the plan's paces.")
    distance = RACES.get(str(a.race).lower()) or float(a.race)
    goal_distance = (RACES.get(str(a.goal_race).lower()) or float(a.goal_race)) if a.goal_race else distance
    try:
        out(compute_paces(distance, a.time, goal_distance, a.goal_time))
    except ValueError as error:
        fail(str(error))


def cmd_dates(a) -> None:
    from app import clock
    from app.models import DAYS

    try:
        race, start = date.fromisoformat(a.race), date.fromisoformat(a.start) if a.start else clock.today()
    except ValueError:
        fail("Dates are YYYY-MM-DD.")
    starts = clock.week_starts(start, race)
    out({
        "today": clock.today().isoformat(), "race_date": race.isoformat(), "race_weekday": DAYS[race.weekday()], "days_to_go": (race - clock.today()).days,
        "weeks": len(starts), "week_starts": [{"week": i + 1, "monday": day.isoformat()} for i, day in enumerate(starts)],
    })


def cmd_status(a) -> None:
    from app import cards

    try:
        out(cards.status(a.week))
    except cards.CardError as error:
        fail(str(error))


def cmd_activities(a) -> None:
    from app import cards, mirror, plan

    rows = [r for r in mirror.rows() if (not a.since or r["date"] >= a.since) and (not a.sport or r["sport"] == a.sport)]
    found = cards.matches(plan.load())
    out([r | {"session_id": found.by_activity.get(r["key"], "")} for r in rows[-a.limit:]])


def cmd_metrics(a) -> None:
    """Computed here and now, so a correction in notes/ counts at once; metrics/ holds the same as of the last sync."""
    from app import metrics

    found = metrics.compute()
    if a.table == "summary":
        return out(found["summary"])
    if a.table in ("volume", "worst"):
        return out(found["summary"][{"volume": "volume_handled", "worst": "worst_sessions"}[a.table]])
    out([row for row in found[a.table] if not a.since or (row.get("date") or row["start"]) >= a.since])


def cmd_settings(a) -> None:
    from app import workspace

    current = workspace.settings()
    if a.action == "get" or not a.action:
        value = current
        for part in (a.key or "").split("."):
            if part:
                value = value.get(part) if isinstance(value, dict) else None
        out(workspace.dump_yaml(value) if isinstance(value, (dict, list)) else str(value))
        return
    if not a.key or a.value is None:
        fail("Usage: openstride settings set <key.path> <value>")
    path = workspace.root() / "settings.yaml"
    if not path.parent.exists():
        fail("There is no workspace yet. Start the server once.")
    import yaml

    node, parts = workspace.DEFAULT_SETTINGS, a.key.split(".")
    for part in parts:
        if not isinstance(node, dict) or part not in node:
            fail(f"There is no setting {a.key}. `openstride settings get` shows them all.")
        node = node[part]
    try:
        value = a.value if isinstance(node, str) else yaml.safe_load(a.value)  # a time such as 22:00 stays text
    except yaml.YAMLError:
        value = a.value
    if not isinstance(value, type(node)) and not (isinstance(node, float) and isinstance(value, int)):
        fail(f"{a.key} takes a {type(node).__name__}, like {node!r}.")
    stored = workspace.load_yaml(path, {})
    stored = stored if isinstance(stored, dict) else {}
    target = stored
    for part in parts[:-1]:
        target = target.setdefault(part, {}) if isinstance(target.get(part), dict) or part not in target else target[part]
    target[parts[-1]] = value
    workspace.write_file(path, workspace.dump_yaml(workspace.merged(workspace.DEFAULT_SETTINGS, stored)))
    out(f"{a.key} = {value!r}")


# --- the plan ----------------------------------------------------------------------------------
def load_draft(a) -> dict:
    payload = read_json(a.file)
    if not isinstance(payload, dict) or "weeks" not in payload:
        fail('A draft is a JSON object with "weeks" (the complete weeks you are changing), "rationale" and "changes". `openstride plan export` gives you one to start from.')
    if getattr(a, "rationale", None):
        payload["rationale"] = a.rationale
    return payload


def write_draft(a, text: str, next_step: str) -> None:
    if not a.output:
        return out(text)
    Path(a.output).parent.mkdir(parents=True, exist_ok=True)
    Path(a.output).write_text(text)
    out(f"Wrote {a.output}. {next_step}, then `openstride plan draft --from {a.output}`.")


def cmd_repace(a) -> None:
    from app import clock, paces, plan

    if bool(a.race) != bool(a.time):
        fail("Give both --race and --time, or neither to use the result the record suggests.")
    try:
        if a.race:
            distance, time, day = RACES.get(a.race.lower()) or float(a.race), a.time, date.fromisoformat(a.date) if a.date else clock.today()
        else:
            chosen = paces.review()["suggestion"]
            if chosen is None:
                fail("Nothing in the record says the paces should move (`openstride paces`). For a result that isn't in it: --race 5k --time 21:30 --date YYYY-MM-DD.")
            distance, time, day = chosen["distance_km"], chosen["time"], date.fromisoformat(chosen["date"])
        draft = paces.repace(distance, time, day)
    except plan.PlanError as error:
        fail(str(error), error.problems)
    except ValueError as error:
        fail(str(error))
    write_draft(a, json.dumps(draft, indent=1), "Read the sessions, put the rationale in your own words")


def cmd_plan(a) -> None:
    from app import plan

    if a.action == "repace":
        return cmd_repace(a)
    if a.action == "export":
        doc = plan.load() if not a.version else None
        if a.version:
            try:
                doc = plan.at_version(a.version)
            except Exception:
                fail(f"There is no plan in commit {a.version}. `openstride plan history` lists them.")
        if doc is None:
            fail("There is no plan yet. A new plan is drafted with --new; the new-plan skill has the shape.")
        weeks = [int(n) for n in a.weeks.split(",")] if a.weeks else None
        text = json.dumps(plan.as_draft(doc, "", weeks), indent=1)
        write_draft(a, text, "Edit the sessions, fill in rationale and changes")
    elif a.action in ("validate", "diff"):
        try:
            doc, errors, warnings, _ = plan.check(load_draft(a), a.new)
        except plan.PlanError as error:
            fail(str(error), error.problems)
        if a.action == "validate":
            out({"valid": not errors, "errors": errors, "warnings": warnings})
            sys.exit(1 if errors else 0)
        out({"errors": errors, "warnings": warnings, "diff": plan.diff(None if a.new else plan.load(), doc)})
    elif a.action == "draft":
        out(server("POST", "/plan/draft", {"payload": load_draft(a), "new": a.new}))
    elif a.action == "history":
        out(plan.history())
    elif a.action == "checks":
        from app import outcomes

        out(outcomes.views())
    elif a.action == "outcome":
        if not a.proposal:
            fail("Which change? `openstride plan checks` lists them.")
        out(call("plan_outcome", proposal=a.proposal, verdict=a.verdict, note=a.note, later=a.later))
    elif a.action == "apply":
        try:
            plan.apply(a.proposal, a.approval or "")
        except plan.PlanError as error:
            fail(str(error), error.problems)
        out("Applied.")


def cmd_pain(a) -> None:
    from app import clock, pain

    if a.score is None:
        return out({"places": pain.places(clock.today()), "entries": pain.entries()[-a.limit:]})
    if a.activity:
        from app import mirror

        try:
            a.activity = mirror.find(a.activity)["key"]
        except mirror.NotFound as error:
            fail(str(error))
    try:
        out(pain.log(a.score, a.where or ("general" if a.score == 0 else ""), a.date or "today", a.activity or "", a.note or ""))
    except pain.PainError as error:
        fail(str(error))


# --- nutrition ---------------------------------------------------------------------------------
def cmd_food(a) -> None:
    from app import nutrition

    try:
        if a.action == "add":
            if None in (a.kcal, a.carbs, a.protein, a.fat) or not a.source:
                fail("A new food needs --kcal, --carbs, --protein and --fat per 100 g, and --source label or general.")
            out(nutrition.add_food([a.food, *(a.name or [])], a.kcal, a.carbs, a.protein, a.fat, a.source, a.piece, a.alcohol, a.note or "").model_dump(exclude_none=True))
        elif a.action == "set":
            out(nutrition.set_food(
                a.food, a.name, a.drop_name, kcal=a.kcal, carbs_g=a.carbs, protein_g=a.protein, fat_g=a.fat, piece_g=a.piece,
                alcohol=a.alcohol or None, source=a.source, note=a.note,
            ).model_dump(exclude_none=True))
        elif a.action == "remove":
            out({"removed": nutrition.remove_food(a.food).id})
        else:
            words = nutrition.norm(a.food or "")
            out([f.model_dump(exclude_none=True) for f in nutrition.foods() if not words or any(words in nutrition.norm(n) for n in (f.id, *f.names))])
    except nutrition.NutritionError as error:
        fail(str(error))


def cmd_nutrition(a) -> None:
    from app import nutrition

    try:
        if a.action == "day":
            return out(nutrition.day_view(nutrition.day_of(a.day)))
        if a.action == "targets":
            given = (a.kcal, a.carbs, a.protein, a.fat)
            if all(value is None for value in given):
                return out({"history": [target.model_dump(mode="json") for target in nutrition.targets()]})
            if None in given or not a.reason:
                fail("Targets are set whole: --kcal, --carbs, --protein, --fat and --reason, once the athlete has agreed to them.")
            return out(nutrition.set_targets(*given, a.reason, nutrition.day_of(a.date, future=True)))
        day = nutrition.day_of(a.date)
        if a.action == "meal":
            items = [(food, amount) for food, _, amount in (item.rpartition("=") for item in a.items)]
            out(nutrition.log_meal(a.meal, items, day, a.time, a.estimate))
        elif a.action == "estimate":
            out(nutrition.log_estimate(a.meal, a.description, a.kcal, a.carbs, a.protein, a.fat, day, a.time, a.alcohol, a.measured))
        elif a.action == "water":
            out(nutrition.log_water(a.litres, day, a.total))
        elif a.action == "supplement":
            out(nutrition.log_supplement(a.name, day, a.dose or "", a.time))
        elif a.action == "edit":
            estimate = True if a.estimate else False if a.measured else None
            out(nutrition.edit_entry(
                a.entry, day, a.amount, a.food, meal=a.meal, time=a.time, description=a.description, kcal=a.kcal, carbs_g=a.carbs,
                protein_g=a.protein, fat_g=a.fat, litres=a.litres, dose=a.dose, estimate=estimate,
            ))
        elif a.action == "remove":
            out(nutrition.remove_entry(a.entry, day))
        elif a.action == "copy":
            out(nutrition.copy(nutrition.day_of(a.source), day, None if a.meal == "all" else a.meal, a.time))
        elif a.action == "resting":
            out(nutrition.set_resting(a.kcal, day))
    except nutrition.NutritionError as error:
        fail(str(error))


# --- into the stream ---------------------------------------------------------------------------
def cmd_show(a) -> None:
    args, data = {}, None
    if a.card == "week":
        args = {"week": a.target or "this"}
    elif a.card in ("session", "report", "proposal"):
        if not a.target:
            fail(f"Which {a.card}? Give its id.")
        args = {"id": a.target}
    elif a.card == "activity":
        if not a.target:
            fail("Which activity? Give its key from `openstride activities`.")
        args = {"key": a.target}
    elif a.card == "activities":
        args = {"limit": a.limit}
    elif a.card == "day":
        args = {"date": a.target or "today"}
    elif a.card == "table":
        if not a.source:
            fail("`openstride show table --from <file.json>`: the data to show.")
        data = read_json(a.source)
    out(server("POST", "/show", {"card": a.card, "args": args, "data": data}))


def cmd_ask(a) -> None:
    out(server("POST", "/ask", {"question": a.question, "options": a.options}))


# --- the provider ------------------------------------------------------------------------------
def cmd_source(a) -> None:
    if a.action == "capabilities":
        out(call("source_capabilities"))
    elif a.action == "check":
        out(call("source_check"))
    elif a.action == "sync":
        out(call("source_sync", since=a.since))
    elif a.action == "streams":
        out(call("source_streams", reference=a.target))
    elif a.action == "push":
        out(call("source_push", force=a.force))
    elif a.action == "upload":
        out(call("source_upload", path=str(Path(a.target).resolve())))
    elif a.action == "wellness":
        fields = {}
        for item in a.set or []:
            key, _, value = item.partition("=")
            try:
                fields[key] = json.loads(value)
            except ValueError:
                fields[key] = value
        if not fields:
            fail("Give at least one field: --set soreness=3 --set comments='calf tight'")
        out(call("source_wellness", day=a.date or "today", fields=fields))
    elif a.action == "log":
        entry = {"sport": a.sport, "date": a.date or "today", "minutes": a.minutes, "distance_km": a.distance, "rpe": a.rpe, "title": a.title, "note": a.note, "time": a.time}
        out(call("source_log", entry={k: v for k, v in entry.items() if v is not None}))


def cmd_garmin(a) -> None:
    result = call(
        "garmin_query", query=a.query, target=a.target, day=a.date, start_date=a.start_date, end_date=a.end_date,
        activity_type=a.type, limit=a.limit, start=a.start,
    )
    if a.output:
        Path(a.output).parent.mkdir(parents=True, exist_ok=True)
        Path(a.output).write_text(json.dumps(result, indent=1))
        out(f"Wrote {a.output}.")
    else:
        out(result)


def cmd_analyse(a) -> None:
    if not a.run and not a.question:
        fail('Usage: openstride analyse "<the question>" [--web], or --run <id> to keep waiting for one.')
    body = {"question": a.question or "", "web": a.web, "effort": a.effort or "", "context": a.context or "", "run": a.run or "", "wait": a.wait}
    out(server("POST", "/analyse", body, timeout=a.wait + 30))


# --- for you, outside an agent -----------------------------------------------------------------
def cmd_serve(a) -> None:
    import uvicorn

    from app import config

    problem = config.open_server_problem()
    if problem:  # the app's lifespan refuses too; here it is one clean line and no traceback
        sys.exit(problem)
    uvicorn.run("app.server:app", host=config.settings.host, port=config.settings.port)


def cmd_backup(a) -> None:
    from app import server as web

    out(str(web.write_backup(a.folder)))


def cmd_migrate(a) -> None:
    from app import config, migrate, workspace

    workspace.init()
    report = migrate.run(Path(a.source) if a.source else config.settings.data_dir, upload=a.upload, force=a.force)
    out("\n".join(report))


def cmd_doctor(a) -> None:
    from app import config, garmin, providers, workspace
    from app.providers import ProviderError
    from app.runtime import claude_sdk

    lines = [f"data folder: {config.settings.data_dir}", f"workspace: {'present' if (workspace.root() / '.git').exists() else 'not set up yet (start the server once)'}"]
    provider = providers.active()
    if provider is None:
        lines.append("provider: none. Set INTERVALS_ICU_API_KEY and INTERVALS_ICU_ATHLETE_ID in .env.")
    else:
        try:
            who = provider.check()
            lines.append(f"provider: {provider.name}, connected as {who.get('athlete') or who.get('id')}")
            if a.write and provider.capabilities.calendar:
                lines += write_test(provider)
        except ProviderError as error:
            lines.append(f"provider: {provider.name}, NOT working: {error}")
    lines.append(f"garmin: {garmin.setup_text()}")
    lines.append(f"Anthropic API key: {'set' if os.environ.get('ANTHROPIC_API_KEY') else 'NOT set (ANTHROPIC_API_KEY in .env)'}")
    try:
        import claude_agent_sdk

        lines.append(f"agent harness: claude-agent-sdk {claude_agent_sdk.__version__}")
    except ImportError:
        lines.append("agent harness: NOT installed (uv sync)")
    level = claude_sdk.sandbox_level()
    if level == "strong":
        lines.append("sandbox: on. The agents' shells can write only what they author, read no secrets and reach no network.")
    elif level == "weak":
        lines.append(
            "sandbox: on, in the form a container allows. The agents' shells can write only what they author and reach no "
            "network; they can still see the other processes in the container (docs/SETUP.md says how to close that too)."
        )
    else:
        why = claude_sdk.sandbox_probe()[1] if config.settings.sandbox == "auto" else "OPENSTRIDE_SANDBOX=off"
        lines.append(
            f"sandbox: OFF ({why}). The plan and the record are still guarded by the tool-call check and the check after "
            "each turn, but the agent's shell is not confined by the OS. docs/SETUP.md has the one setting that turns it on."
        )
    out("\n".join(lines))


def write_test(provider) -> list[str]:
    """Prove the calendar works, with a workout a year out that is removed again."""
    from datetime import timedelta

    from app import clock

    day = clock.today() + timedelta(days=400)
    session = {
        "id": "doctor-test", "date": day.isoformat(), "type": "intervals", "modality": "run", "title": "OpenStride test (delete me)",
        "distance_km": 5, "duration_min": 0, "target_pace": "4:30/km", "description": "A connection test.",
        "steps": [{"repeat": 1, "description": "Warm up", "distance_km": 2, "duration_min": 0, "target_pace": "5:30-6:00/km", "reps": 0, "load": ""},
                  {"repeat": 3, "description": "Rep", "distance_km": 0.4, "duration_min": 0, "target_pace": "4:00/km", "reps": 0, "load": ""},
                  {"repeat": 3, "description": "Jog recovery", "distance_km": 0, "duration_min": 2, "target_pace": "", "reps": 0, "load": ""}],
    }
    made = provider.put_event(session, {"cross_training": ""})
    provider.delete_event(made["id"])
    verdict = "read as a structured workout" if made["structured"] else "NOT read as a structured workout (it would show as text)"
    return [f"calendar: a test workout on {day} was created, {verdict}, and removed", *(f"  note: {note}" for note in made["notes"])]


def macros(parser, of: str, required: bool = False) -> None:
    parser.add_argument("--kcal", type=float, required=required, help=f"calories {of}")
    for name, label in (("carbs", "carbohydrate"), ("protein", "protein"), ("fat", "fat")):
        parser.add_argument(f"--{name}", type=float, required=required, help=f"grams of {label} {of}")


def build() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="openstride", description="OpenStride: your training data as a workspace. With no command, runs the server.")
    sub = parser.add_subparsers(dest="command", metavar="command")

    p = sub.add_parser("paces", help="VDOT and reference paces from a recent race; with no arguments, whether the plan's paces still fit the record")
    p.add_argument("--race", help="distance of the recent race: km, or 5k, 10k, hm, m")
    p.add_argument("--time", help="its time, h:mm:ss or mm:ss")
    p.add_argument("--goal-race", help="the goal race distance, if different")
    p.add_argument("--goal-time", help="the goal time, for goal VDOT and race pace")
    p.set_defaults(handler=cmd_paces)

    p = sub.add_parser("dates", help="the plan's weeks for a race date: Mondays, weekday of the race, days to go")
    p.add_argument("--race", required=True, help="race date, YYYY-MM-DD")
    p.add_argument("--start", help="first day of the plan (default today)")
    p.set_defaults(handler=cmd_dates)

    p = sub.add_parser("status", help="one week of the plan against what was done (default: this week)")
    p.add_argument("week", nargs="?", help="a week number, this, next or last")
    p.set_defaults(handler=cmd_status)

    p = sub.add_parser("activities", help="the activity index, with the planned session each counts as")
    p.add_argument("--since", help="YYYY-MM-DD")
    p.add_argument("--sport", help="run, ride, swim, strength, …")
    p.add_argument("--limit", type=int, default=30)
    p.set_defaults(handler=cmd_activities)

    p = sub.add_parser("metrics", help="the daily measures: checks, volume handled, worst quality sessions, and the tables behind them; signals is every daily number the provider and Garmin give")
    p.add_argument("table", nargs="?", default="summary", choices=["summary", "volume", "worst", "runs", "weeks", "days", "signals"])
    p.add_argument("--since", help="runs, weeks, days: from this day, YYYY-MM-DD")
    p.set_defaults(handler=cmd_metrics)

    p = sub.add_parser("plan", help="export, repace, validate, diff and draft plan changes; what earlier changes led to; history")
    p.add_argument("action", choices=["export", "repace", "validate", "diff", "draft", "history", "checks", "outcome", "apply"])
    p.add_argument("proposal", nargs="?", help="for outcome and apply: the proposal id")
    p.add_argument("--from", dest="file", default="-", help="the draft file (default: stdin)")
    p.add_argument("--new", action="store_true", help="the draft is a whole new plan with its request")
    p.add_argument("--rationale", help="why, for the athlete; overrides the draft's own")
    p.add_argument("--weeks", help="for export: week numbers, comma-separated (default: all)")
    p.add_argument("--version", help="for export: a commit from `plan history`, to start from an old version")
    p.add_argument("--race", help="for repace: distance of the new result: km, or 5k, 10k, hm, m (default: the result the record suggests)")
    p.add_argument("--time", help="for repace: its time, h:mm:ss or mm:ss")
    p.add_argument("--date", help="for repace: the day it was run, YYYY-MM-DD (default today)")
    p.add_argument("-o", "--output", help="for export and repace: write to this file instead of stdout")
    p.add_argument("--verdict", choices=["met", "partly", "missed", "unclear"], help="for outcome: did the change do what was expected")
    p.add_argument("--note", help="for outcome: the numbers it rests on, and what else could explain them")
    p.add_argument("--later", help="for outcome: too early to tell, look again on this day, YYYY-MM-DD")
    p.add_argument("--approval", help="for apply: the athlete's approval token")
    p.set_defaults(handler=cmd_plan)

    p = sub.add_parser("pain", help="log a pain score the athlete gave, 0 to 10; with no score, what is followed and the last entries")
    p.add_argument("score", nargs="?", type=float, help="0 (none) to 10 (the worst imaginable)")
    p.add_argument("--where", help="the place in the athlete's words, the same each time: left calf. Not needed for a 0 that covers everything")
    p.add_argument("--activity", help="the activity it was about, by key")
    p.add_argument("--date", help="YYYY-MM-DD, today or yesterday (default today)")
    p.add_argument("--note", help="when it came and what it does: from 5 km on, eased after")
    p.add_argument("--limit", type=int, default=20)
    p.set_defaults(handler=cmd_pain)

    p = sub.add_parser("show", help="put a card in front of the athlete")
    p.add_argument("card", choices=["day", "week", "session", "activity", "activities", "plan", "nutrition", "report", "proposal", "table"])
    p.add_argument("target", nargs="?", help="day: YYYY-MM-DD, today, yesterday. week: number, this, next, last. session/report/proposal: its id. activity: its key")
    p.add_argument("--from", dest="source", help="table: the JSON file to show")
    p.add_argument("--limit", type=int, default=10, help="activities: how many")
    p.set_defaults(handler=cmd_show)

    p = sub.add_parser("ask", help="ask the athlete a question they answer with a tap")
    p.add_argument("question")
    p.add_argument("--options", nargs="+", required=True)
    p.set_defaults(handler=cmd_ask)

    p = sub.add_parser("source", help="the provider: sync, recordings, calendar, wellness, hand-logged sessions")
    p.add_argument("action", choices=["capabilities", "check", "sync", "streams", "push", "upload", "wellness", "log"])
    p.add_argument("target", nargs="?", help="streams: an activity key or id. upload: a file under scratch/uploads/")
    p.add_argument("--since", help="sync: from this day, YYYY-MM-DD")
    p.add_argument("--force", action="store_true", help="push: send every session again, replacing what is on the calendar")
    p.add_argument("--date", help="wellness, log: YYYY-MM-DD (default today)")
    p.add_argument("--set", action="append", help="wellness: field=value, repeatable")
    p.add_argument("--sport", help="log: run, strength, ride, swim, walk, hike, row, ski, other")
    p.add_argument("--minutes", type=float, help="log: how long")
    p.add_argument("--distance", type=float, help="log: km")
    p.add_argument("--rpe", type=int, help="log: 1-10")
    p.add_argument("--title", help="log: what it was")
    p.add_argument("--note", help="log: anything the athlete said about it")
    p.add_argument("--time", help="log: start time, HH:MM")
    p.set_defaults(handler=cmd_source)

    p = sub.add_parser("garmin", help="read the athlete's Garmin account: sleep, HRV, Body Battery, activities and more")
    p.add_argument("query", nargs="?", help="what to ask for (default: list the queries)")
    p.add_argument("target", nargs="?", help="activity, activity-workouts: the Garmin activity id")
    p.add_argument("--date", help="queries about one day: YYYY-MM-DD, today or yesterday (default today)")
    p.add_argument("--from", dest="start_date", help="queries over a range: the first day (default a week)")
    p.add_argument("--to", dest="end_date", help="queries over a range: the last day (default today)")
    p.add_argument("--type", help="activities: running, cycling, … (`garmin activity-types` lists them)")
    p.add_argument("--limit", type=int, help="activities: how many (default 20)")
    p.add_argument("--start", type=int, help="activities: skip this many, for the next page")
    p.add_argument("-o", "--output", help="write the reply to this file instead of stdout")
    p.set_defaults(handler=cmd_garmin)

    p = sub.add_parser("food", help="the food list: the foods the athlete eats, per 100 g, under the names they use")
    p.add_argument("action", choices=["list", "add", "set", "remove"])
    p.add_argument("food", nargs="?", help="add: the name the athlete uses. set, remove: its id or any of its names. list: words to look for")
    p.add_argument("--name", action="append", help="another name the athlete uses for it, repeatable")
    p.add_argument("--drop-name", action="append", help="set: a name that should no longer mean this food")
    macros(p, "per 100 g")
    p.add_argument("--piece", type=float, help="grams in one piece (an egg, a slice, a can), so an amount can be 2pc")
    p.add_argument("--alcohol", action="store_true", help="it is an alcoholic drink")
    p.add_argument("--source", choices=["label", "general"], help="where the numbers came from: a label photo, or general knowledge")
    p.add_argument("--note", help="brand, flavour, anything that tells it apart")
    p.set_defaults(handler=cmd_food)

    p = sub.add_parser("nutrition", help="the daily food log: meals, water, alcohol, supplements, resting calories, targets, a day added up")
    actions = p.add_subparsers(dest="action", metavar="action", required=True)
    meals = ["breakfast", "lunch", "dinner", "snack"]

    def action(name: str, text: str, date_help: str | None = "the day, YYYY-MM-DD, today or yesterday (default today)"):
        made = actions.add_parser(name, help=text)
        if date_help:
            made.add_argument("--date", help=date_help)
        made.set_defaults(handler=cmd_nutrition)
        return made

    q = action("meal", "log foods from the list: nutrition meal breakfast oats=100g banana=100g eggs=2pc")
    q.add_argument("meal", choices=meals)
    q.add_argument("items", nargs="+", metavar="food=amount", help="a food's id or name, and 100g, 250ml or 2pc")
    q.add_argument("--time", help="HH:MM (default now, for today)")
    q.add_argument("--estimate", action="store_true", help="the amounts are a guess")
    q = action("estimate", "log something not in the list with its own numbers, marked as an estimate: a plate eaten out, a drink")
    q.add_argument("meal", choices=meals)
    q.add_argument("description")
    macros(q, "for the whole portion", required=True)
    q.add_argument("--time", help="HH:MM (default now, for today)")
    q.add_argument("--alcohol", action="store_true", help="it is an alcoholic drink")
    q.add_argument("--measured", action="store_true", help="the numbers are known, not a guess")
    q = action("water", "log water in litres")
    q.add_argument("litres", type=float)
    q.add_argument("--total", action="store_true", help="this is the whole day's figure: replaces what was logged")
    q = action("supplement", "log a supplement taken")
    q.add_argument("name")
    q.add_argument("--dose", help="as said: 20 mg, one tablet")
    q.add_argument("--time", help="HH:MM (default now, for today)")
    q = action("edit", "change one entry; its id is in `nutrition day`", "the day the entry is on (default today)")
    q.add_argument("entry")
    q.add_argument("--amount", help="100g, 250ml or 2pc")
    q.add_argument("--food", help="a different food from the list")
    q.add_argument("--meal", choices=meals)
    q.add_argument("--time", help="HH:MM")
    q.add_argument("--description")
    macros(q, "for an entry with its own numbers")
    q.add_argument("--litres", type=float)
    q.add_argument("--dose")
    q.add_argument("--estimate", action="store_true")
    q.add_argument("--measured", action="store_true")
    q = action("remove", "remove one entry", "the day the entry is on (default today)")
    q.add_argument("entry")
    q = action("copy", "log a meal again: nutrition copy breakfast --from yesterday", "the day to log it on (default today)")
    q.add_argument("meal", choices=[*meals, "all"])
    q.add_argument("--from", dest="source", required=True, help="the day to copy from")
    q.add_argument("--time", help="HH:MM (default now, for today)")
    q = action("resting", "the day's resting calories, as the athlete read them off the watch (0 clears)")
    q.add_argument("kcal", type=float)
    q = action("targets", "show the targets, or set new ones the athlete agreed to", "the first day the new targets hold (default today)")
    macros(q, "a day")
    q.add_argument("--reason", help="why, in a line; kept with the date")
    q = action("day", "one day added up: meals, totals against targets, calories burned, the balance", None)
    q.add_argument("day", nargs="?", help="YYYY-MM-DD, today or yesterday (default today)")

    p = sub.add_parser("analyse", help="hand a question to the analyst, which computes over the data in a sandbox")
    p.add_argument("question", nargs="?")
    p.add_argument("--context", help="what from the conversation the analyst needs to know")
    p.add_argument("--web", action="store_true", help="let this run search and read the web")
    p.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"])
    p.add_argument("--run", help="keep waiting for an earlier run")
    p.add_argument("--wait", type=float, default=540, help="seconds to wait before reporting it is still running")
    p.set_defaults(handler=cmd_analyse)

    sub.add_parser("reports", help="what the analyst has produced").set_defaults(handler=lambda a: out(call("reports")))
    sub.add_parser("usage", help="what the agents have cost this month").set_defaults(handler=lambda a: out(call("usage")))

    p = sub.add_parser("commit", help="name this turn's commit: one line on what you changed and why")
    p.add_argument("-m", "--message", required=True)
    p.set_defaults(handler=lambda a: out(call("commit", message=a.message)))

    p = sub.add_parser("restore", help="put a file you authored back as it was in an earlier commit")
    p.add_argument("path")
    p.add_argument("--from", dest="revision", required=True, help="a commit from git log")
    p.set_defaults(handler=lambda a: out(call("restore", path=str(Path(a.path).resolve()), revision=a.revision)))

    p = sub.add_parser("settings", help="read or change settings.yaml")
    p.add_argument("action", nargs="?", choices=["get", "set"])
    p.add_argument("key", nargs="?")
    p.add_argument("value", nargs="?")
    p.set_defaults(handler=cmd_settings)

    sub.add_parser("serve", help="run the server (the default)").set_defaults(handler=cmd_serve)
    p = sub.add_parser("backup", help="write a zip of the data folder")
    p.add_argument("folder", type=Path)
    p.set_defaults(handler=cmd_backup)
    p = sub.add_parser("migrate", help="bring a pre-0.2 data folder into the workspace; the old files are left as they are")
    p.add_argument("--from", dest="source", help="the old data folder (default: the data folder itself)")
    p.add_argument("--upload", action="store_true", help="also send the old raw .fit/.gpx files and hand-logged sessions to the provider")
    p.add_argument("--force", action="store_true", help="replace a plan the workspace already has")
    p.set_defaults(handler=cmd_migrate)
    p = sub.add_parser("doctor", help="check the provider, the key, the harness and the sandbox")
    p.add_argument("--write", action="store_true", help="also create and remove a test workout on the provider's calendar")
    p.set_defaults(handler=cmd_doctor)
    return parser


def main() -> None:
    parser = build()
    arguments = parser.parse_args()
    if arguments.command is None:
        return cmd_serve(arguments)
    arguments.handler(arguments)


if __name__ == "__main__":
    main()
