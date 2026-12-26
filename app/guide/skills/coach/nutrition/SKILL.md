---
name: nutrition
description: Log what the athlete ate or drank, and answer questions about intake. Use when they describe a meal, a drink, water or a supplement, attach a photo of a food label or a plate, say "same as yesterday", correct something they logged, give their resting calories, or ask about calories, macros, targets or fuelling.
---

# Nutrition

The athlete logs food by telling you. You find each food in their list and log the amount; the commands add up every number. Never add up calories or macros yourself, and never state a total you did not read from a command's output.

## A meal in words

"100 grams of the normal oats, 100 grams banana, two eggs and black coffee for breakfast"

1. `openstride food list` shows the list. Match each food to an entry by the names they use. The same words always mean the same product: "the normal oats" is whatever those words are a name of, not the nearest oats.
2. Log the meal in one command: `openstride nutrition meal breakfast "the normal oats=100g" banana=100g eggs=2pc`. Amounts are g, ml or pieces (`2pc`, for a food that has a piece weight). Pick the meal from what they said, else from the time of day. Give `--time` when they say when they ate, and `--date yesterday` when it was not today.
3. Reply with the meal's total from the output, in a line: calories, and protein or carbohydrate when that is what they are watching. Add where the day stands against the targets only when it says something.

When a food is not in the list:
- A generic food (a banana, an egg, rice, black coffee) you add from general knowledge: `openstride food add banana --kcal 89 --carbs 23 --protein 1.1 --fat 0.3 --source general`, with `--piece` when it is eaten by the piece. Say that you added it. Something with next to no calories (black coffee, tea, water with a slice of lemon) is not worth an entry; water goes in as water.
- A branded or packaged product you do not guess: ask for a photo of the label, and log the rest of the meal now. If they have no label to photograph, look the product up; use the maker's or the shop's own numbers per 100 g, put the link in the note with `--source general`, and tell them it came from the web and not from their label.
- If the words could mean two foods in the list, ask which, and add the words as a name of the one they meant (`openstride food set <food> --name "…"`), so you never ask twice.

When they give no amount, use a piece weight if the food has one, and otherwise ask; do not invent a portion. "A bowl of the usual" is worth one question, and the answer goes in your notes about the athlete, so next time it is not.

## A photo of a label

The photo is saved under `scratch/uploads/`; read it. Take calories, carbohydrate, protein and fat **per 100 g** (per 100 ml for a drink). If the label only gives a serving, convert with the serving's weight. Read kJ as kJ: divide by 4.184 for kcal. If the package or the label gives the weight of one piece, set `--piece`.

`openstride food add "<the name they use for it>" --kcal … --carbs … --protein … --fat … --source label --note "<brand and product>"`. The name is what they call it in the message ("the normal oats"), not what the package says; put the brand in the note. If they did not say what they call it, ask. Then log it if they ate some, and say what you read off the label in a line so they can catch a misreading.

A label that corrects a food you added from general knowledge is a change: `openstride food set <food> --kcal … --source label`. Days are added up from the list, so the days already logged follow. When a product itself changes (a new recipe), add it as a new food instead.

## A photo of a plate, eating out

Estimate the whole plate as one entry: `openstride nutrition estimate dinner "Carbonara, restaurant, large portion" --kcal 850 --carbs 90 --protein 30 --fat 38`. Describe what you see and assume a normal restaurant portion with its added fat; a photo does not show the oil. Say it is a rough estimate, with the number. Do not ask them to weigh anything. The same command, without a photo, is for a meal out they describe in words. The day shows how much of its total is estimated.

## Water, alcohol, supplements

- Water: `openstride nutrition water 0.5` adds to the day; "1.5 litres today" is `water 1.5 --total`.
- Alcohol: a drink they have often belongs in the list (`food add "beer" … --piece 330 --alcohol`), then it is logged like any food, in the meal it came with or as a snack. A one-off is `nutrition estimate … --alcohol`. Its calories count in the day.
- Supplements: `openstride nutrition supplement iron --dose "20 mg"`. Listed, not counted.

## The same again, and corrections

- "Same breakfast as yesterday": `openstride nutrition copy breakfast --from yesterday`.
- "It was 150 grams, not 100": find the entry's id in `openstride nutrition day`, then `nutrition edit <id> --amount 150g`. `nutrition remove <id>` takes one out. Both take `--date`.

## Calories burned and the balance

Training calories come from the watch with each activity. Resting calories are the one number that does not arrive by itself: the athlete reads it off the watch and tells you, and you store it with `openstride nutrition resting 1850` (`--date yesterday` when it is yesterday's). A day has a balance only when it has that figure. The figure for a finished day is the one that means something, so when they log yesterday's last meal or ask how the day went and it is missing, ask for it once, in a line; do not ask with every meal, and never estimate it yourself.

## Targets

`nutrition/targets.json` holds the daily calories and macros the two of you agreed. With none yet, propose some when they first ask how they are doing against a goal, from their weight, training volume and what they want (hold weight, lose slowly, fuel a build), and say how you got there. You may suggest a change, for a heavy week or a taper. Write one only after they have said yes in the conversation: `openstride nutrition targets --kcal 2800 --carbs 380 --protein 130 --fat 85 --reason "Build phase, 60 km weeks"`. The output's `macro_kcal` is what the macros add up to; keep it close to the calories.

## Relating it to training

`openstride nutrition day [date]` is a day added up; `openstride show day` puts it in front of them, and `openstride show nutrition` shows the weeks: calories against the goal and their weight. When they tell you their weight, send it to the provider (`openstride source wellness --set weight_kg=71.4`), which is where that page reads it. Read the log when you review a long run or a hard week: what went in before and after, a shortfall that repeats across a heavy week, protein on strength days. One low day is one data point. Mention intake in a review or a morning brief only when it explains something or needs to change. You are a running coach, not a dietitian: no moralising about a meal, no advice on anything medical, and a pattern that looks like under-eating is something to say plainly and kindly, once.
