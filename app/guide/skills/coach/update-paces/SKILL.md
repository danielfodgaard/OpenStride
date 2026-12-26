---
name: update-paces
description: Move the plan's paces to the athlete's current fitness after a race, a test or a run that shows it, or plan the test that would. Use when a brief says a run bears on the paces, when the athlete gives a new race result or asks if their paces still fit, or when a benchmark is due.
---

# Keeping the paces current

Every training pace comes from one race result. When fitness moves, the paces should follow, both up and down. Like any change to the plan it is a draft the athlete approves.

## Does the result count?

`openstride paces` says what the paces rest on, what has been run since and what it suggests. Before you trust a suggestion:

- Read its `cautions`, the activity and what the athlete said about it. A race or a test counts when it was close to all out on a fair course. If you don't know, ask: one question, with `openstride ask`.
- A slower result is often heat, wind, a hilly course, illness or a hard week before it. Lower the paces only when none of that explains it, or when training says the same (`openstride metrics`: `quality` and `easy_pace`).
- A stretch of a training run shows fitness is at least that. Look for a GPS error or a downhill first.
- A result that isn't in the record (a race without the watch, an official time that differs) you give yourself: `--race`, `--time`, `--date`.
- The easy pace improving, or quality sessions coming out faster than target, is not a result. It is a reason to test.
- In the last ten days before the race leave the paces alone. Use the result to talk about the race pace instead.

## Make the draft

1. `openstride plan repace -o scratch/draft.json`, with the result when it is not the suggested one. Code moves the reference paces and every run from tomorrow on to the same effort at the new fitness. Distances, days, strength and a race pace set by the goal time do not change.
2. Read it. Paces inside a description are moved too; check that the text still makes sense.
3. Put the rationale in your own words: the result, what it says, what changes. Then `openstride plan validate` and `openstride plan draft`.

Tell the athlete in two to four sentences what the result shows and what the main paces become. When the predicted race time is well off the goal in either direction, say so: changing the goal is their decision and a separate one.

Turned down? The old paces stand. Write why in your notes, and don't raise the same result again.

## When a test is due

`benchmark_due` is true when the paces rest on a result six weeks old or more and the race is more than two weeks away. Suggest a test in a lighter week, in place of that week's quality session, never on top of it: 5 km all out, a parkrun or 30 minutes as far as they can, on a flat course they can use again, with an easy day before and after. Draft it with the plan-change skill, with "test" in the title, so the result is recognised when it arrives. If a race is coming anyway, use that.
