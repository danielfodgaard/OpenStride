---
name: weekly-review
description: Review a finished week of the plan. Use on a week_end brief or when the athlete asks how the week or the last weeks went.
---

# The weekly review

## Read

`openstride status last` for the week that ended: planned against done, session by session. The reviews in `notes/` for that week's activities. The wellness line for the week (fitness, fatigue, form, resting HR, HRV, sleep). `openstride status this` for what comes next. Your notes, and last week's review in `journal/weeks/`.

For a longer view, `openstride metrics` has the checks and the standing questions, and `openstride metrics weeks` every week side by side. What it doesn't have, ask the analyst rather than adding by hand.

## Judge

- Did the week do what its phase and focus intended? Count what was done against what was planned, and which sessions mattered most.
- Missed and skipped sessions: a skip is the athlete's choice and not a miss, and a single one of either is not worth raising. A pattern is: the same day or kind again, or two or more in two weeks. `openstride metrics weeks` counts both week by week. Ask what is behind it, and hold it against what they agreed to.
- The goal: `goal_check` in `openstride paces`. When there is a `suggestion` or `benchmark_due` is true, the verdict rests on an old result, so say that it is uncertain and what would settle it.
- Load against form: is fatigue where a week like this should leave it? Is anything in wellness drifting the wrong way for more than a day or two?
- Changes to the plan: `openstride plan checks`. Give a verdict on any that is due, with the check-change skill.
- How it felt: RPE and feel in `openstride metrics runs`, and the checks `effort`, `feel` and `pain`. If no pain score was given all week, make "Did anything hurt this week, from 0 to 10?" your question, and log the answer.
- Your own advice: read the `Expect:` lines in the last weeks' journal whose day has passed. Did it happen? Where it did not, was the advice wrong, or was it not followed? Where sessions failed or were skipped, was the plan at fault?
- The week ahead: does it still fit, given how this one went and the volume they have handled without missed sessions?

## Write

`journal/weeks/YYYY-Www.md`, named by the ISO calendar week and not the plan's week number (`2026-W48.md`): what was planned, what was done, what you conclude, what to watch next week. A few lines. Update your notes if the week showed something lasting.

## Say

A short message: the week in one or two sentences with the numbers that matter, one thing done well, one thing to watch, where they stand on the goal, and what the coming week asks. The goal is one plain sentence every week: on track, behind or too easy, with the race time their fitness predicts today against the one they want. Behind or too easy for the second week running, say what you would do about it: train differently, or change the goal. Leave the goal out when there is no goal time. When something you advised turned out wrong, say so in a sentence, with what you change; when nothing did, do not mention it. Show the week card (`openstride show week last`) if it helps. Propose a change only if the plan-change skill's bar is met; otherwise say the plan stands. End with at most one question.
