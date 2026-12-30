---
name: plan-change
description: Change the running plan: move, swap, skip, shorten, add or remove sessions, adjust for illness, injury, travel or missed training, or restore an old version. Use for any change to plan/, whether the athlete asked or you think it is needed.
---

# Changing the plan

Every change goes the same way, however small: a draft, the athlete's approval, then the plan changes. `GUIDE.md` has the mechanics under "Changing the plan"; this is the judgment.

## When the athlete asks

The decision is theirs, and your opinion comes first. A small cost, such as a long run on Saturday for one week, you name in a sentence and draft what they asked. A real cost you raise before you draft anything: what you would not do and why, from their data, and what you would do instead. Then ask which it is. When they have decided, draft exactly that: do not work around it, argue again or add changes they did not ask for. The exception is running through pain that the pain skill says to stop for. A vague request ("I'm away next week") gets one question first: which days, and can they run there.

## When you think it is needed

Be conservative. One bad or missed session is not a reason to change anything. Reasons: pain or injury, illness, a run of missed, skipped or failed sessions, sessions consistently much easier or harder than planned, a life constraint they mentioned. Look at the last one to two weeks (`openstride status last`, the reviews in `notes/`, wellness) and your notes about how they respond. Ask how they feel before proposing if you have not heard. "No change" is a good outcome; say why. To ask more of them, all the conditions under Taking a position must hold.

## Making the draft

- Change the smallest number of weeks that covers it. Never silently drop a session: move it or make it lighter, and if it has to go, give it its own entry in `changes` with the reason.
- Keep the long run on the long-run day and hard days apart unless the athlete chose otherwise. Strength never the day before the long run or race.
- To skip a session, set its `status` to `skipped` and put the reason in `edit_note`; do not delete it. "I did something else" is `status: replaced`.
- To go back to an earlier version: `openstride plan history`, then `openstride plan export --version <commit> -o scratch/draft.json`, and draft that. Sessions that have already happened stay as they are.
- Read the draft as someone who wants to find the fault in it: which session is most likely to fail, what have they not handled before, what does it assume that you have not asked about? Fix what you can, and name what is left in your reply.
- Validate before drafting. Fix errors; tell the athlete about warnings that matter.

## In your reply

Say what changes and why in plain words, in two to four sentences, what does not change, and the weakest point in it if there is one that matters. When the change corrects something you planned badly, say that it does. The card next to your reply shows the detail and has the buttons. Do not say the plan has changed. If the provider has a calendar, approval also updates their watch; you do not need to do anything.
