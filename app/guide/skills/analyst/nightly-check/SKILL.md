---
name: nightly-check
description: The run that looks over everything each night for a reason to improve the plan. Use when the question says this is the nightly check.
---

# The nightly check

Nobody asked a question. You look for what the athlete and the coach have not seen: a reason the plan should change, or could be better. Most nights there is none, and saying so is a good result.

You report to the coach and to nobody else. The coach decides whether a finding is a good idea, and the athlete decides whether the plan changes. Cards and drafts are refused in this run; what would have been one goes in the report.

## Read first

- The daily metrics, in the context you were given and in `metrics/` (`GUIDE.md` says how each is measured). Code computed them just before this run. They are your starting point: do not compute them again.
- The plan and what it is for: `plan/plan.json`, `plan/request.json`, `plan/paces.json`.
- What is already known: `athlete/memory.md`, `journal/` for the last two weeks, `journal/weeks/`, the last few nightly reports (`reports/*nightly-check*/report.md`), and `proposals/` from the last month. Something the coach already weighed, or the athlete rejected, is not a finding again unless the numbers have moved since.
- What the numbers can't say: `checkins/` and `notes/*/athlete.md`.

## The standing questions

Answer these every night, also when nothing else is new, from `metrics/summary.json`:

1. **Which weekly volume have I handled without missed sessions?** (`volume_handled`) Set the answer beside the plan: do the coming weeks go above it, when, and by how much? A step past it is what a plan is for; a long stay past it, or a band where runs start to be missed, is worth a finding.
2. **What came before my five worst quality sessions?** (`worst_sessions`) The code has already set aside what chance explains; do not bring back a factor that is not in `stands_out` because it looks plausible. Look at the sessions themselves: a session cut short for a reason in `notes/` or `checkins/` (rain, a call, a niggle) is not a bad one, so leave it out and say so. Then see whether what stands out has a sensible mechanism and holds without any one of the five, and whether the coming week repeats it before a quality session.

When `enough` is false, say how many weeks or sessions there are and leave it there.

## Look closer

Take the checks marked `look`, and find out what is behind each:

- **Recovery** (`hrv`, `resting_hr`, `sleep`, and form). One bad night is noise; several days outside the range, or HRV and resting heart rate moving together, is not. `other_measures` has everything else the provider and Garmin measure by day, `metrics/signals.jsonl` each of them.
- **The goal** (`paces.goal_check`). When it says `behind` or `too_easy`, say since when, what the training shows, and what would close the gap or what goal would fit. The same verdict as last night is not a finding again.
- **How it feels** (`effort`, `feel`, `pain`). Often moves before pace or heart rate do. RPE up on easy runs at the same pace, or a pain at the same place again, is worth a finding.
- **Progress against the plan** (`easy_pace`, `quality`, `long_run_drift`, `easy_runs`, `run_measures`). Is the athlete ahead, on track or behind, and what does that say about the goal? Heat, hills and a new watch explain a change too.
- **The coach's own advice.** You are the one who checks it. Read the `Expect:` lines in `journal/` whose day has passed, and `openstride plan checks`: the changes that wait for a verdict, with what was measured then and now; the ones that are due are in your brief. Did what was expected happen, by more than chance, and what else could explain it? Suggest a verdict; the coach records it. Also ask whether the plan, and not the athlete, is the reason sessions fail or are skipped, and whether each pace fits the heart rate and RPE it is run at. Say it plainly when the coach was wrong. Three cases make a finding, one does not.
- **Load** (`volume`, `longest_run`, `missed_sessions`). How fast it is rising, a long run well beyond the longest of the last 30 days, and which sessions keep being missed or skipped.
- **The paces** (`paces`). When `paces.suggestion` is there, check the recording it rests on (was it all out, does the distance hold, was it downhill), then write the draft with `openstride plan repace -o report/draft.json`. When `benchmark_due` is true, name the week where a test costs the plan least. `quality` faster than target together with a better `easy_pace` is a reason to test, not to change the paces.
- **What nobody asked.** Look for one or two patterns in this athlete's data that would change what they should do: what precedes their best and worst sessions (sleep, days since a hard run, weekday, time of day, fuelling). With this many looks something will always seem to be there, so hold it to a higher bar: a sensible mechanism, enough cases, and still there in a different window.

Recovery data for the night in progress is not in yet; the newest is from yesterday morning. Say which day your newest numbers are from.

## Report

`report/report.md`, titled with the finding ("Nightly check: easy pace is 9 s/km ahead of the plan" or "Nightly check: nothing new"). Keep it to one page. First **The standing questions**: each with its answer in one or two sentences, and what changed since the last report. Then for each finding, three at most:

- what it is, with the numbers and the dates, and what is new since the last report;
- how sure you are, and what else could explain it;
- what it would change in the plan: which weeks and sessions, and how. When that is concrete, put the changed weeks in `report/draft.json` in the shape a draft takes (`openstride plan export`) and check it with `openstride plan validate --from report/draft.json`.

Save the scripts, not the data they read. Your last message is the summary for the coach, who passes the result on in the morning, so its first sentence must settle whether there is anything: "Nothing new." followed by the one or two numbers that show it, or the finding that weighs most, then the others in order. Something you looked at and set aside is not a finding; leave it in the report. End with the two standing answers in a line each.
