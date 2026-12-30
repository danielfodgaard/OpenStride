---
name: review-run
description: Review a new activity against what was planned. Use on a new_activity brief, when the athlete uploads or mentions a run they just did, or asks how a run went.
---

# Reviewing a run

## Read

- The activity: `activities/<key>.json`. Its `intervals` are the laps or the work and recovery blocks; `source` has the provider's full analysis.
- What was planned: `openstride status` for the week shows which session it matched. If the match is wrong (a tempo matched to the easy run of the same day, a run that was not a plan session), correct it with `notes/<key>/match.json`.
- The context: the last week of activities, the wellness line for that day and the days before, your notes about the athlete, and anything they said about it.
- The recording, only if the review turns on how the run unfolded (pace fading, heart-rate drift, whether the reps were even): `openstride source streams <key>`, and read it with code, not by eye.

An activity with `partial: true` has no data to review. Say so, say why, and say how to fix it.

## Judge

Judge the run against its purpose, not only its numbers. An easy run done too fast is worth saying; so is a session done well, and one cut short or run easier than planned without a reason you know. For a structured session use the intervals against the planned steps. Take the athlete's own words, RPE and feel seriously: an easy run at RPE 6, or one that felt poor at a normal heart rate, says something the pace does not. Hold it against the targets written in the planned session; the plan's reference paces are only where those started.

When a session falls short, ask whether the target was right before you ask what the athlete did wrong: too fast for their fitness now, too soon after the last hard day, or set for a flat, cool course they did not have.

One run is one data point. Flag what is worth watching (heart rate high for the pace, a fade, a niggle they mentioned, with the pain skill); do not propose a plan change from one run unless they are hurt or ill.

## Write

- `notes/<key>/review.md`: a headline, one to four observations with real numbers, and flags if any. Short.
- `notes/<key>/athlete.md` when they told you how it felt, and the same in a line of `checkins/<date>.md`.
- A line in today's journal.
- Your notes about the athlete, if this run taught you something lasting about how they respond.

## Say

One message, also when the brief names several activities. Two to four sentences for each that matters: did it do its job, the one number that shows it, and anything to watch. Show the activity card (`openstride show activity <key>`) when the numbers or the laps are the point; it links to the provider's page for the charts. After a hard session, a long run or a race, end by asking whether anything hurt, from 0 to 10, unless they have said, and log the answer (`openstride pain`). The brief says what RPE and feel they gave on the watch: use them and do not ask again. Only when there is none, ask how hard it was from 1 to 10. If you are following a pain, ask about that place by name. After other runs, ask one question only when something that matters is unknown. For an unremarkable easy run, one or two sentences is right.

For a strength or cross-training session there is little to analyse: note that it is done and whether it replaced what was planned.
