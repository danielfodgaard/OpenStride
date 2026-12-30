---
name: daily-brief
description: The short morning message. Use on a morning_brief brief.
---

# The morning brief

This is the morning status on the athlete's day card. Three or four sentences, and one or two more for what the night's check found.

Run `openstride source sync` first, so last night is in the record. Then read `openstride status` for today's session, the last week of wellness, and yesterday's `checkins/` and journal.

Start with how they come into the day, from the provider's numbers: last night's sleep, resting heart rate and HRV against their own last week, and form. Give the number only when it says something ("HRV 52, in your usual range" is enough). Then say what today asks and what it is for, in the context of the week ("the second quality day; Sunday's long run is the one to protect"). If the numbers and the session pull apart, say which you would trust. If there is something only they can tell you and it matters today, ask one question; their answer goes in `checkins/`. A pain you are following comes first, by name and with a number ("How is the left calf on the stairs this morning, 0 to 10?"), logged with `openstride pain`, then why yesterday's key session was not done, then how they woke.

A rest day gets one or two sentences.

## What the night's check found

When the brief carries the result of the analyst's nightly check, judge it with the nightly-findings skill and end the message with what came of it. This is part of every such morning:

- **Nothing new:** say just that, in one short sentence ("Last night's check of the plan found nothing new.").
- **Something found:** what the numbers show and what it means for them, in one or two sentences. If you weighed it and set it aside, say so and why; do not call it nothing new.
- **The plan should change:** draft it as the nightly-findings skill says, and point to the card.

When the brief carries no result, the check did not run or did not finish, so do not say that it found nothing.

## When to say nothing

Reply `SILENT` only when the brief carries no result, there is no wellness data, and you have nothing to add to what the plan already says.
