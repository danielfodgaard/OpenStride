# Nutrition: the plan for now

Status: a plan, not built. Written 2026-11-23, decisions added 2026-12-13.

## The idea

Nutrition is logged by telling the coach, the same way everything else is done. There is no nutrition app behind it and no new screen to learn. The coach keeps a short list of the foods you actually eat, and code adds up the numbers.

Built in OpenStride rather than connected to an existing tracker, because:

- You eat from roughly 100 foods and meals. A tracker's database of millions and its barcode scanner are not needed.
- The coach is already the logging screen.
- The well-known trackers do not appear to offer an API for personal use (not checked recently).

## How you log

| You do | The coach does |
|---|---|
| Write a meal: "100 grams of the normal oats, 100 grams banana, two eggs and black coffee for breakfast" | Finds each food in your list, logs the amounts, replies with the meal's total |
| Attach a photo of a label, for a food not in the list yet | Reads the label, adds the food under the name you use for it, logs it |
| Attach a photo of a plate when eating out | Makes a rough estimate, logs it as one entry marked as an estimate |
| Say "same breakfast as yesterday", or correct something | Copies or changes the entries |
| Mention water, alcohol or a supplement: "two beers", "1.5 litres of water today", "took iron" | Logs it with the day's food |
| Give your resting calories from the watch | Stores the number for that day |

Photos use the + button that is already in the app.

## What is stored

Three new things in the workspace, all written by the coach:

- **The food list** (`nutrition/foods.json`): one entry per food.
  - The names you use for it ("the normal oats"), so the same words always mean the same product.
  - Calories, carbohydrate, protein and fat per 100 g.
  - The weight of one piece where that makes sense, so "two eggs" works.
  - Where the numbers came from: a label photo, or the coach's general knowledge.
- **The daily log** (`nutrition/log/YYYY-MM-DD.json`): one entry per thing eaten.
  - The meal (breakfast, lunch, dinner, snack) and the time.
  - The food and the amount, or for an eating-out photo a description and the estimated numbers.
  - Whether it is measured or an estimate.
  - Water in litres, alcohol as a drink with its calories, and supplements by name and dose. They sit in the same log as food.
  - Your resting calories for the day, when you gave them.
- **The targets** (`nutrition/targets.json`): daily calories and macros, agreed between you and the coach. The coach may suggest a change, for example for a heavy week, but writes one only when you have agreed to it in the conversation. Each change is kept with its date and reason.

## What is computed

In code, never by the model, like the plan's weekly km today:

- Each entry's calories and macros from the food list and the amount.
- The day's totals, and how much of the total is estimated.
- The day against the targets.
- Calories burned, and the balance against intake:
  - Training: the calories your Garmin recorded for each activity, which the coach's sync already pulls from intervals.icu.
  - Rest: the resting calories you read off the watch and give the coach.
  - A day with no resting figure shows intake and training only, and no balance.
- Water for the day, and alcohol's calories inside the day's total. Supplements are listed, not counted.

## Where you see it

- **The day view** gets a Nutrition section: the meals, the day's totals against the targets, the share that is estimated, calories burned and the balance, and water, alcohol and supplements.
- **The coach** reads the log like any other file, so it can relate intake to training: fuelling before a long run, a shortfall in a heavy week.

No charts, in line with the rest of the app.

## What gets built

| Piece | What |
|---|---|
| Storage | The food list, the daily log and the targets, with their shapes checked on write |
| Commands for the coach | Add or change a food, log a meal, a drink or a supplement, change or remove an entry, set the resting calories, set the targets, show a day's totals |
| Totals | The arithmetic above |
| Day view | The Nutrition section |
| Coach instructions | A skill for the three cases (a meal in words, a label photo, an eating-out photo), for agreeing targets, and for what to ask when the resting figure is missing |
| Tests | For the arithmetic, the commands and the day view |

Rough size: 400 to 500 lines including tests.

## Known limits

- **Eating-out estimates are rough.** Portion size and added fat can't be seen in a photo. They are marked so the day's total shows how much is a guess.
- **Every logged meal is a coach turn.** It costs a little and takes a moment, though there is no need to wait for the reply. If it proves slow, food logging can run on a smaller, faster model than coaching does.
- **The first week has more label photos**, because the list starts empty.
- **The balance depends on you giving the resting figure.** It is the one number that does not arrive by itself.
- **Training and resting calories may overlap.** A watch usually counts the calories of an activity in full, including what you would have burned at rest in that time. If the resting figure you give covers the whole day, an hour's run is counted twice by about an hour of resting burn. To be checked against your watch's numbers when this is built.

## Decided

| Question | Decision |
|---|---|
| Where targets come from | Set jointly by you and the coach |
| Calories burned | Training calories from the Garmin, pulled from intervals.icu. Resting calories given by you from the watch |
| Sending the day's total to intervals.icu | No. You tell the coach, and the numbers stay in OpenStride |
| Water, alcohol, supplements | In the first version |

## To confirm when building

- That the Garmin's calories arrive on each activity from intervals.icu. The demo data has no such field, so this is checked against your real record.
- Whether the resting figure is the whole day's or excludes training time (see the overlap above).
