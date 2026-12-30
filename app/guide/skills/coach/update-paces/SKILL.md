---
name: update-paces
description: Move the plan's paces to the athlete's current fitness after a race, a test or a run that shows it, or plan the test that would. Use when a brief says a run bears on the paces, when the athlete gives a new race result or asks if their paces still fit, when a benchmark is due, or when sessions at a pace keep feeling too hard or too easy.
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

## Do the zones fit how they run?

The formula fits an average runner. This athlete may hold more or less than it says, most often at the ends: the marathon pace of someone with little endurance, the short reps of someone with little speed. Hold each pace against the last four weeks (`openstride metrics runs`: pace, heart rate, RPE and `quality` for each run), and what they said:

- **Easy:** is it easy? RPE 2 to 4, and heart rate well below threshold. If easy runs keep coming out faster than the range at a low heart rate and RPE, the range may be too slow, and they are not running undisciplined. If they need RPE 5 to hold it, it is too fast.
- **Threshold and intervals:** can they finish the work at the pace, around RPE 7 for threshold and 8 to 9 for intervals? Reps that fade in session after session point to a pace that is too fast; reps that end fresh, to one that is too slow.
- **Heart-rate zones:** they are the provider's, in `athlete/profile.yaml`, and often rest on a max heart rate worked out from age. When a run shows a higher heart rate than their max, or easy running lands in zone 3, doubt the zones before the athlete. Check the recording for a spike first. You cannot change them: tell the athlete what to correct at the provider.

It takes three sessions of a kind, on comparable days, to say that a zone is wrong. Then say so, how sure you are, and suggest a test to settle it. If waiting for the test costs them, draft that one pace moved in the coming sessions with the plan-change skill, as a trial, with what you expect from it in the draft.

## Make the draft

1. `openstride plan repace -o scratch/draft.json`, with the result when it is not the suggested one. Code moves the reference paces and every run from tomorrow on to the same effort at the new fitness. Distances, days, strength and a race pace set by the goal time do not change.
2. Read it. Paces inside a description are moved too; check that the text still makes sense.
3. `expected` is filled in: the quality sessions come out at the new paces, checked after three weeks. Change it if you expect something else.
4. Put the rationale in your own words: the result, what it says, what changes. Then `openstride plan validate` and `openstride plan draft`.

Tell the athlete in two to four sentences what the result shows and what the main paces become. When the predicted race time is well off the goal in either direction, say so: changing the goal is their decision and a separate one.

Turned down? The old paces stand. Write why in your notes, and don't raise the same result again.

## When a test is due

`benchmark_due` is true when the paces rest on a result six weeks old or more and the race is more than two weeks away. Suggest a test in a lighter week, in place of that week's quality session, never on top of it: 5 km all out, a parkrun or 30 minutes as far as they can, on a flat course they can use again, with an easy day before and after. Draft it with the plan-change skill, with "test" in the title, so the result is recognised when it arrives. If a race is coming anyway, use that.
