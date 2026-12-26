---
name: nightly-check
description: The run that looks over everything each night for a reason to improve the plan. Use when the question says this is the nightly check.
---

# The nightly check

Nobody asked a question. You look for what the athlete and the coach have not seen: a reason the plan should change, or could be better. Most nights there is none, and saying so is a good result.

You report to the coach and to nobody else. The coach decides whether a finding is a good idea, and the athlete decides whether the plan changes. Cards and drafts are refused in this run; what would have been one goes in the report.

## Read first

- The plan and what it is for: `plan/plan.json`, `plan/request.json`, `plan/paces.json`.
- What is already known: `athlete/memory.md`, `journal/` for the last two weeks, `journal/weeks/`, the last few nightly reports (`reports/*nightly-check*/report.md`), and `proposals/` from the last month. Something the coach already weighed, or the athlete rejected, is not a finding again unless the numbers have moved since.
- What the numbers can't say: `checkins/` and `notes/*/athlete.md`.

## Compute

Use all the history for the baselines, and the newest days for what is changing.

- **Recovery.** HRV as a 7-day average against the athlete's own range over the last 60 days (mean and spread), resting heart rate and sleep the same way, and form. One bad night is noise; several days outside the range, or HRV and resting heart rate moving together, is not. When Garmin is connected, `openstride garmin` has its HRV summaries.
- **Progress against the plan.** Pace at a fixed easy heart rate over time, quality sessions against their target paces, heart-rate drift on long runs, and what recent hard efforts or races say about current fitness against the paces the plan was built from. Is the athlete ahead, on track or behind, and what does that say about the goal?
- **Load.** Volume and sessions done against planned, how fast it is rising, and which kinds of session keep being missed, cut short or done too hard.
- **What nobody asked.** Look for one or two patterns in this athlete's data that would change what they should do: what precedes their best and worst sessions (sleep, days since a hard run, weekday, time of day, fuelling). With this many looks something will always seem to be there, so hold it to a higher bar: a sensible mechanism, enough cases, and still there in a different window.

Recovery data for the night in progress is not in yet; the newest is from yesterday morning. Say which day your newest numbers are from.

## Report

`report/report.md`, titled with the finding ("Nightly check: easy pace is 9 s/km ahead of the plan" or "Nightly check: nothing new"). Keep it to one page. For each finding, three at most:

- what it is, with the numbers and the dates, and what is new since the last report;
- how sure you are, and what else could explain it;
- what it would change in the plan: which weeks and sessions, and how. When that is concrete, put the changed weeks in `report/draft.json` in the shape a draft takes (`openstride plan export`) and check it with `openstride plan validate --from report/draft.json`.

Save the scripts, not the data they read. Your last message is the summary for the coach: the findings in order of weight, or "Nothing new" with the one or two numbers that show it.
