---
name: analysis
description: How to answer a question from the athlete's data with code. Use for any question that is not the nightly check or a plan to build.
---

# Doing an analysis

## Load

```python
import json, pathlib
ws = pathlib.Path("<workspace path from the question>")
index = [json.loads(line) for line in (ws / "activities/index.jsonl").read_text().splitlines() if line.strip()]
wellness = [json.loads(line) for path in sorted((ws / "wellness").glob("*.jsonl")) for line in path.read_text().splitlines() if line.strip()]
plan = json.loads((ws / "plan/plan.json").read_text()) if (ws / "plan/plan.json").exists() else None
```

One activity in full is `activities/<key>.json`; its recording is fetched with `openstride source streams <key>` and read from the path that prints (`columns`, one list per channel, same length). Fetch recordings only for the activities the question needs. Which planned session an activity counts as: `openstride activities` gives `session_id` per activity.

`metrics/` already has every run, week and day measured one fixed way (`runs.jsonl`, `weeks.jsonl`, `days.jsonl`, and `signals.jsonl` for every other daily number; `GUIDE.md` says how). Start from it when it holds what the question needs, and go to the recordings for the rest.

## Method

- State the question as something measurable before computing. "Is my easy pace drifting faster" becomes pace on easy-typed runs over time, and pace at a fixed heart-rate band to separate fitness from effort.
- Compare like with like: same session type, similar duration; mind hills (altitude), heat (`temp_c` on the activity), and treadmill or track runs.
- Exclude or flag bad data rather than averaging it in: activities with `partial: true`, missing heart rate, GPS gaps, the first minutes of heart-rate lag.
- Use everything there is: the provider's own fields under `source`, `garmin/` when it is there (every daily measure, and training effect, running dynamics and power for each activity), RPE and feel, `athlete/pain.jsonl`. Then hold what you find to a bar that rises with how much you tried: compare against shuffled data, or see whether it holds in a period you did not look at, and say how many things you compared.
- With few data points, say so and give the numbers rather than a trend line. A handful of runs does not make a trend.

## Deliver

`report/report.md`: the answer in the first paragraph, then a short table or the key numbers, a chart if it shows something a number does not, then method and limits. Save scripts and derived tables in `report/`. Charts for the report: matplotlib, saved as PNG in `report/`, linked with a relative path.

For the athlete's stream, at most two cards: `openstride show table --from table.json` (up to 200 rows). The stream draws no charts; a chart belongs in the report. Title them with the finding, not the method.

Your last message is the summary for the coach: the answer, the numbers it rests on, and how sure you are.
