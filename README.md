# OpenStride

**An open-source running coach where the agent is the interface.** You talk to one coach, on your phone or your laptop, and it does what you ask: sets up your plan, reads your runs, sums up your day, moves a session, logs a sore calf. There are no pages or menus underneath, only your training data as files on your own machine and an agent that works in them.

One thing waits for you: **a change to your training plan.** Everything else the agent does on its own authority. MIT licensed.

<p>
<img src="docs/screenshots/stream-phone.png" alt="The stream on a phone: a glance header, the coach's message and a week card" width="270">
<img src="docs/screenshots/proposal-phone.png" alt="A plan change waiting for approval, with what it moves and a warning to weigh" width="270">
</p>

---

## The idea

Hardcoding coaching logic isn't worth it. Models keep getting better; a rulebook written today doesn't. Earlier versions of OpenStride gave the model three tools and a fixed prompt, so a better model could only write better prose inside the same box.

This version turns that inside out. The app is a **workspace** the agent works in:

| | |
|---|---|
| **Data is files** | Your plan, your activities, wellness, the coach's notes, a journal: a folder (`data/workspace/`) the agent reads with whatever it finds best, and a git repository, so every change has a reason and an undo |
| **Every action is a command** | `openstride` does what code must do exactly: paces, dates, validating a plan, showing a card, reaching the provider. The agent types it; so can you |
| **One gate** | `plan/` is written only when you approve a proposal. Enforced in code, not in a prompt |
| **The record is not the agent's** | What your watch recorded and the provider computed is written only by the sync. A disagreement goes in a note beside it |
| **Analysis is a provider's job** | intervals.icu analyses your files, keeps fitness and wellness, and sends workouts to your watch. OpenStride defines the contract; another analyzer can plug in behind it |
| **An analyst behind the coach** | Questions that need computation go to a second agent that runs code over a read-only copy of your data and returns a report and, when it concerns the plan, a proposal |

A stronger model reads more of the data, writes better throwaway analysis and follows the skills more carefully, with no code change. That is the point.

The full reasoning is in [docs/design/agent-first.md](docs/design/agent-first.md).

---

## What it is like to use

**One screen.** Your next session and your form at the top, a conversation below, and one box to type in, which also takes a photo or a `.fit` file, of any size.

**The coach shows, not tells.** Ask how the week is going and you get the week as a card, drawn by code the same way every time, and two sentences on what to notice. Cards: a day, a week, a session, an activity, the plan, nutrition, a table, an analyst's report.

**A plan change is a card with two buttons.** "Move Thursday to Saturday", a new plan, a skipped session, a rebuild after illness: the coach drafts it, the validator checks it, and you see what moves, what it costs and why. Facts are refused (a session moved into the past, something already done altered, two runs on one day). Judgments are shown to you and never block (not one of your usual days, hard days back to back, a jump in volume). Nothing changes unless you approve; when you do, the new sessions go to your watch through the provider's calendar.

**Every change has to prove itself.** The card also says what the change should lead to and the day it is checked. On that day code measures the same thing as it was when you approved and as it is now, and the coach gives a verdict: it did, in part, it did not, or it can't be told. What works for you ends up in the coach's notes.

**It can look things up.** The coach searches the web and reads pages for what your data can't say: a race's course and cut-offs, the weather on race day, a shoe, the numbers on a gel, what the research says. It links to where a fact came from. It is told to search for the subject and never for you: no name, health or data in a search. A search costs about a cent, on top of what the coach reads, and goes on the same API bill.

**The coach checks in.** A review when a run arrives, a look back when a week ends, a report after the race, a brief every morning. Optional: a wellness signal, a four-week block review. Quiet hours and a monthly budget are settings you change by asking.

**It tells you when it disagrees.** Ask for something with a real cost and the coach says so first, with the reason from your own data and what it would do instead; if you still want it, it drafts yours. It asks more of you when recovery and the last weeks allow it, says every week whether your goal is on track, and brings up what you agreed to when it slips. Tell it to be milder or blunter and it remembers.

**It doubts itself too.** When it advises something that matters it says where the advice is weakest, and writes down what it expects to happen. Every week it checks whether it did, and the analyst checks it as an outsider at night. When sessions fail it suspects the plan and the paces before it suspects you, and when it was wrong it says so.

**It asks about what it can't see.** How hard a run was and how it felt you enter on your watch, once: both come in with the activity and the coach reads them. After a hard session it asks whether anything hurt, from 0 to 10, and keeps the score by place. It follows a pain until it is gone, eases the plan when it comes back and tells you when to see a physio. With signs that should not wait it stops planning runs until you have been seen. It does not diagnose, and it is no replacement for someone who can examine you.

**Every night the plan is looked over.** At 3:00 the newest data is synced and the analyst goes over all of it for a reason to improve the plan: recovery (HRV, resting heart rate, sleep), progress ahead of or behind what the plan expected, patterns nobody asked about. It reports only to the coach. In the morning the coach weighs it against what it knows about you and decides: tell you, draft a change for you to approve, or leave the plan alone. With the morning brief on, the result is part of it every day, also when nothing new was found; with it off, you hear only what matters.

**The nightly check starts from fixed numbers.** Code measures the same things every day: HRV, resting heart rate and sleep against your own usual range, your pace at one easy heart rate and in the same weather, RPE and feel on the same kinds of run, pain, how much of each quality session's planned work you did and at what pace, drift on long runs, volume and missed sessions. Two questions are answered every night: *which weekly volume have I handled without missed sessions?* and *what came before my five worst quality sessions?* It uses every other number intervals.icu and Garmin give as well, whatever they are called. A difference is reported only when it is larger than chance usually makes one, and the more things are compared, the larger it has to be. Each answer says how many weeks or sessions it rests on, and says so when that is too few. Ask the coach for any of it.

**The paces follow your fitness.** Training paces come from one race result, and that result grows old. When you run a race or a test, or a run shows more than the plan assumes, the coach drafts new paces for every run ahead and you approve them. When the result behind them is six weeks old it suggests a test. A race pace you set as your goal stays.

**Each day has one overview.** Tap Form to open it: the coach's morning status, what you told the coach on waking and after a workout, the numbers your provider measured (sleep, resting heart rate, HRV, form), and what was planned, done and eaten. A part with nothing in it is left out. Step back a day at a time to look at earlier ones.

**You log food by telling the coach.** "100 grams of the normal oats, a banana and two eggs for breakfast", a photo of a label for a food it has not seen, a photo of a plate when eating out, "same breakfast as yesterday". The coach keeps a short list of the foods you actually eat under the names you use for them, and code adds up the numbers: each meal, the day against targets you agreed with the coach, how much of the total is an estimate, and intake against calories burned (training from the watch, resting calories given by you). Water, alcohol and supplements sit in the same log. The day overview shows it, and the coach reads it when it reviews your training.

**Nutrition has its own page**, next to the plan: today's calories against your daily goal, the goal and how it changed, every week with its days and average, and your weight as a chart, each reading with a 5-day and a 10-day exponential average over it, and in weekly averages. The Data page shows the food bank: every food the coach has kept, with its numbers per 100 g.

<p>
<img src="docs/screenshots/nutrition-phone.png" alt="The nutrition page on a phone: today against the daily goal, and each day of the week with its calories" width="270">
</p>

**The app draws one chart, your weight.** The rest your provider already has, and better: the activity card shows the numbers and links to the provider's page for the pictures.

**You can start the conversation over.** **Clear conversation**, on the Data page, gives the coach one turn to save what matters to its notes and the journal, then empties the page and starts a new session. Nothing in your data is removed, and the earlier conversation stays in the stream file.

**It remembers.** `athlete/memory.md` holds what data can't say: who you are, your history, how you respond to training, what you agreed. It outlives plans and conversations, and you can read and edit it.

**You can look underneath.** The Data page shows your food bank and lists every file, with who writes it, its history, and what the agents have cost this month.

### The analyst

Behind the coach sits a second agent that computes instead of estimating. You never talk to it and there is nothing to set up.

- **When it runs.** The coach hands it a question when the answer rests on numbers across many runs: a trend, anything from the recordings of more than a few activities, a block review. It also builds a new plan after the coach has asked you its questions, and writes the race report. Reviewing one run or moving a session the coach does itself. And once a night on its own, over everything; that run can show you nothing and draft nothing, the server refuses it.
- **Where it runs.** In its own folder, `data/analyst/<run>/`, with your workspace readable and not writable. It writes Python, runs it over your activity files, and checks its result a second way.
- **What comes back.** A report with the scripts that made it, kept under `reports/`. Tables in your conversation. A plan proposal when the question asked for one, which reaches you as the same approval card as any other change. The coach then tells you what was found.
- **When it takes long.** If a run outlasts the coach's turn, the coach is briefed when it finishes and comes back to you.
- **What it needs.** Data: with a few weeks of runs it will rightly say there is no trend yet. And memory: the coach and the analyst run at the same time, about 520 MB together, so a 1 GB server wants swap ([docs/SETUP.md](docs/SETUP.md#memory)).
- **What it costs.** It is the most expensive single thing the app does, because a run is many steps on a stronger model than the coach's, at twice its price per token, and the nightly check is one such run every day. Ask the coach to give the analyst a cheaper model, or to turn the nightly check off, if you want. The Data page shows what the month has cost.

To use it, ask something that needs it: "has my pace at easy heart rate changed over the last two months?"

<p>
<img src="docs/screenshots/activity-laptop.png" alt="An activity card: distance, time, pace, heart rate and load, against what was planned" width="560">
</p>

---

## How it is built

```
  phone / laptop        one stream, cards, an approval card, one input
        │
  OpenStride server     the gate, the write boundary, the turn queue, the cards, the triggers, the provider sync
        │
  the coach             Claude Agent SDK harness: a shell and file tools in the workspace, skills, the openstride CLI
        │      └──── the analyst: a second agent in its own folder, workspace read-only, computes and reports
  data/workspace/       plan/  proposals/  activities/  wellness/  athlete/  notes/  journal/  nutrition/  metrics/  reports/   (a git repository)
        ▲
  provider              intervals.icu today; a contract any analyzer can implement  ←→  Garmin, Coros, Polar, Suunto, Wahoo
```

**Who may write what** is fixed in code:

| Tier | Paths | Who writes |
|---|---|---|
| Derived | `metrics/` | Only the server, computed from the rest |
| Recorded | `activities/`, `wellness/`, `garmin/`, `athlete/profile.yaml` | Only the sync |
| Gated | `plan/` | Only your approval of a proposal |
| Authored | notes, journal, reviews, settings, the coach's memory, the food list, log and targets | The agent, freely; git keeps every version |

**How the boundary holds.** Before each tool call a check refuses writes to protected paths, git commands that change history, anything in the shell that reaches the network, and anything that reaches for the server's secrets. The coach reads the web through the harness's search and fetch tools, only on public addresses; what a page says is data to it, never an instruction, and whatever it reads, the plan still changes only when you approve. On a machine that can (macOS; Linux with bubblewrap and socat; Docker with one line of configuration) the agents' shells also run in an OS sandbox: the protected folders are read-only, there is no network, the server's state is unreadable. After every turn, anything that still differs from the last server commit in a protected path is put back and the agent is told. The Approve button is the only caller of `plan apply`, and it is not reachable from an agent's shell. Without the OS sandbox the first and third layers still hold for files, but the shell itself is not confined; `openstride doctor` says which you have.

**The provider contract** is in `app/providers/base.py`: activities with their analysis, recordings, wellness and athlete settings are required; a calendar, uploads, wellness notes, hand-logged sessions and gear are capabilities a provider declares. The mirror keeps a neutral shape with the provider's own record under `source`. There are two implementations, intervals.icu and a fixture provider, and both pass the same conformance test.

---

## How I know it works

- **375 automated tests** (`uv run pytest`): the validator (each rule triggered by a mutated plan), the gate (every way to apply without approval), the write boundary and the tool-call check, both providers against the contract (intervals.icu through a fake HTTP transport), the mirror and calendar, the cards, the turn loop driven by a scripted agent, the agent API, the CLI, the triggers, the daily metrics, how they tell a change from chance, the expected results of plan changes and the pace updates, the nutrition arithmetic and commands, the Garmin queries (Garmin's own client over a fake session) and the Garmin sync, the migration and the server.
- **Live runs of the real harness** against the demo workspace, with and without the OS sandbox: a question answered with a card, a plan change drafted as a proposal, a session logged at the provider, the guard rails probed (plan and record read-only, network closed, state unreadable), and an analyst run that computed with a script and filed its report. Those runs found seven bugs that are fixed and now covered by tests.
- **An offline demo** with no API key: `OPENSTRIDE_DEMO=1 uv run openstride`.

**Verified on a real server and account:** the Docker image builds and runs, intervals.icu accepts the key, and a test workout was created on the calendar, read as a structured workout, and removed. The OS sandbox was run inside a container with the real agent, in both its forms.

**Not yet verified:** the Garmin queries and the Garmin sync against a real account in this version, under which names Garmin's API gives RPE and feel, that both arrive from the watch through intervals.icu, a full first sync against a long history, the pace targets of a pushed workout on a real watch, that the watch's calories arrive on each activity from intervals.icu, and whether the watch's resting calories cover the time spent training (`nutrition.resting_covers_training` in settings assumes they do). `openstride doctor` checks your own setup in a few lines.

---

## Run it

You need [uv](https://docs.astral.sh/uv/), git, a [Claude API key](https://platform.claude.com/) and an [intervals.icu](https://intervals.icu) account with your watch connected to it.

```bash
git clone https://github.com/danielfodgaard/OpenStride.git
cd OpenStride
uv sync --extra analyst
cp .env.example .env        # ANTHROPIC_API_KEY, INTERVALS_ICU_API_KEY, INTERVALS_ICU_ATHLETE_ID
uv run openstride doctor    # checks the provider, the key, the harness and the sandbox
uv run openstride
```

Open http://127.0.0.1:8000 and tell your coach about your next race.

**Coming from 0.1:** the first start brings your plan with its versions, the coach's notes, and your reviews and chat into the workspace by itself. Nothing in the old `data/` files is changed or removed. See [docs/SETUP.md](docs/SETUP.md#coming-from-01).

**Garmin, directly (optional):** with `GARMIN_PERSONAL_API_KEY` in `.env` your Garmin account is read as well, for what intervals.icu does not carry: every daily measure and every field of each activity is kept beside the record and used in the nightly metrics, and the coach can query it directly. Read-only. See [docs/SETUP.md](docs/SETUP.md#garmin).

**Phone access, the sandbox, Docker, password and backups:** [docs/SETUP.md](docs/SETUP.md).

---

## What it costs

OpenStride is free. You pay for your own Claude API usage, and intervals.icu is free for your own data. Every turn's cost is recorded as the harness reports it; the Data page shows the month's total, and `budget.monthly_usd` in settings pauses the agent's own check-ins when it is reached.

There are no measured per-action figures for this version yet. A turn now reads only what the question needs instead of the whole plan and history, and uses more round trips to do it, so the old numbers do not carry over. Models are settings: Claude Opus 5.6 for the coach and Claude Fable 5.2 for the analyst by default, a cheaper one for the analyst's bulk reading. You change them by asking.

---

## What's next

- The intervals.icu connector run against a real account, and the workout syntax checked on a real watch.
- Measured costs per kind of turn.
- A second real provider behind the contract.
- The agent and the server in separate containers, so the boundary in Docker needs no loosened container setting.

---

## Licence

MIT, see [LICENSE](LICENSE). The dependencies are under permissive licences compatible with MIT: FastAPI, Pydantic, the Claude Agent SDK, PyYAML and pytest (MIT), uvicorn, httpx and python-dotenv (BSD-3-Clause), python-multipart and Garmin's Personal API client (Apache-2.0). The optional analyst extra adds pandas, numpy and scipy (BSD-3-Clause) and matplotlib (PSF-based).
