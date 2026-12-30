---
name: check-change
description: Check whether an approved change to the plan did what it was meant to, and record the verdict. Use on a change_check brief, when the nightly check or the athlete raises whether a change worked, or when `openstride plan checks` shows one that is due.
---

# Did the change work?

Every change to a running plan says what it should lead to and when to look. This is the look. Its use is that you both learn how this athlete responds, so an honest "it did not" is worth as much as a "yes".

## Read

`openstride plan checks`: for each change what was expected, and the metric it was held to as it stood on the day it was approved and as it is now, both measured the same way. Then the proposal itself (`proposals/<id>.json`), the reviews and check-ins since, and what the athlete said.

## Judge

- Was the change carried out? A plan that was not followed has not been tested: that is `unclear`, or `--later` if it can still be.
- Did what was expected happen, by more than the numbers vary by themselves? The metrics say when a difference is within that.
- What else changed in those weeks: heat, illness, sleep, another change to the plan, a new watch? Name it. Before and after is not a trial, and two changes at once can't be told apart.
- Weigh the athlete's word about how it felt with the numbers.

Then one of `met`, `partly`, `missed`, `unclear`:

`openstride plan outcome <proposal> --verdict met --note "Quality sessions at 97% of plan against 84% before; two of the four were in cooler weather."`

Too early to tell, because of illness or a missed week: `--later YYYY-MM-DD` with the reason in `--note`. Do that once, not again and again.

## Then

Write what lasts under Response to training in your notes: what was changed, what came of it, how sure you are. When it did not work, say what you would do now; that is a new change with its own expected result, by the plan-change skill.

Tell the athlete in one to three sentences what you expected, what happened and what you take from it. When you were wrong, say so. A move or swap they asked for that simply went as planned needs no message: record it and reply `SILENT`.
