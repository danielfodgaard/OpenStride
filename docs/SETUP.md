# OpenStride setup

How to connect your activities, reach OpenStride from your phone, and keep it safe. For the basic install, see the [README](../README.md).

## The provider: intervals.icu

OpenStride does not read your watch. A provider does, analyses the recordings, and OpenStride mirrors the result. The first provider is [intervals.icu](https://intervals.icu), which is free for your own data.

1. Create an intervals.icu account and connect your watch platform to it **directly** under Settings (Garmin, Coros, Polar, Suunto, Wahoo). Do not route it through Strava: Strava does not let intervals.icu pass its data on through the API, and those activities arrive empty.
2. Under Settings, Developer Settings, copy your **API key** and your **athlete id** (it looks like `i123456`).
3. Put both in `.env`:

       INTERVALS_ICU_API_KEY=...
       INTERVALS_ICU_ATHLETE_ID=i123456

4. Check it: `uv run openstride doctor`. It says who you are connected as. `uv run openstride doctor --write` also creates one test workout a year from now on your calendar, reports whether intervals.icu read it as a structured workout, and removes it.
5. Start OpenStride. The first sync brings the last 180 days; after that it polls every 15 minutes (`sync_minutes` in settings) and on **Sync now** in the Data page. For more history, ask your coach to sync from an earlier date.

**What flows where.** Activities, their analysis, wellness and your zones come in and are kept under `data/workspace/activities/`, `wellness/` and `athlete/profile.yaml`. When you approve a plan change, the sessions still ahead go out to your intervals.icu calendar as structured workouts, and intervals.icu sends them to your watch if you turned that on there. A session with no recording that you tell your coach about is logged on intervals.icu as a manual activity; how you feel is written to its wellness page.

**If you edit a planned workout on intervals.icu,** the next sync notices and your coach asks what you want: make the plan match (a proposal) or put the calendar back. OpenStride never adopts a change to the plan from outside by itself.

**The key** lives only in `.env`. It is never written into the workspace, never shown to the agent's shell, and never sent to Claude.

**RPE and how it felt.** Enter both on the watch when it asks after a run, before you save (on a Garmin: Self Evaluation in the activity's settings). They come in with the activity, so there is nothing to type twice. What you change afterwards in Garmin Connect may not reach intervals.icu.

**Another analyzer.** The contract is `app/providers/base.py`; `app/providers/demo.py` is a small complete implementation to copy from. A provider that has no calendar simply does not offer watch delivery.

## The sandbox

The agent has a shell. Three things keep it inside the lines: a check before each tool call, an OS sandbox around the shell, and a check after each turn that puts back anything protected that changed. The first and third always run. The second depends on the machine:

| Machine | What it needs |
|---|---|
| macOS | Nothing; Seatbelt is built in |
| Linux | `bubblewrap` and `socat` (`sudo apt install bubblewrap socat`) |
| Docker | One line in a `compose.override.yaml`; see below |
| Windows | Run under WSL |

`uv run openstride doctor` says whether it is on and, when it is not, why. The Data page shows it too. With it on, the agent's shell can write only what the agent authors, cannot read the server's state or `.env`, and has no network. With it off, a script the agent runs in its shell is not confined by the OS: the plan and the record are still restored after the turn if touched, and commands that name the server, the environment or the network are refused, but a script written to get around that could reach your API key in the shell's environment, the network, and the server's own approve route. A model following its instructions does none of this; the sandbox is what makes it impossible rather than unlikely.

### In Docker

A default container may not make the namespaces the sandbox is built from, because Docker's syscall filter refuses them. Create `compose.override.yaml` beside `compose.yaml` (Compose reads it by itself, git ignores it, and a deploy does not reset it):

    services:
      openstride:
        security_opt:
          - seccomp=unconfined

Then:

    docker compose up -d --force-recreate
    docker compose exec openstride openstride doctor

`doctor` should now say `sandbox: on, in the form a container allows`. In that form the shell is confined to what the agent authors and has no network, but it can still see the other processes in the container, your API key in the server's environment among them. The shell has no network to send it anywhere. The coach's web search and fetch are outside the shell, so what stands between a key and the web in this form is the check on commands and the coach following its instructions, not the OS.

If `doctor` still says OFF, its line gives bubblewrap's reason. On a host with AppArmor, add `- apparmor=unconfined` under `security_opt` and recreate.

For the full form, where the shell also gets its own process list and the key is scrubbed from its environment, add one more line:

          - systempaths=unconfined

and `doctor` says plainly `sandbox: on`.

What you trade: `seccomp=unconfined` removes Docker's syscall filter from this container, and `systempaths=unconfined` shows it kernel paths Docker normally hides. Both make the container wall thinner in exchange for a wall around the agent's shell inside it. On a server that runs only OpenStride that is the better trade. I ran both forms in a container with the real agent: plan and record read-only, network closed, the server's state unreadable. I have not run them on a host with AppArmor.

`OPENSTRIDE_SANDBOX` in `.env`: `auto` (the default: the strongest form the machine can run), `on` (the full form, or no shell at all), `weak` (the container form), or `off`. Leave it on `auto`.

## Memory

Each agent turn starts the harness as a separate process. Measured on the demo data:

| What is running | Memory |
|---|---|
| Server idle | about 100 MB |
| One coach turn | about 300 MB |
| A coach turn that starts an analyst run | about 520 MB, plus the analyst's own Python |

On a 1 GB server a normal turn fits and an analyst run is at the limit. Without swap, Linux kills a process when memory runs out, and a turn dies with no explanation. Add swap once:

    sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
    sudo mkswap /swapfile && sudo swapon /swapfile
    echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab

`free -m` should then show about 2047 on the Swap line.

## Phone access

Phone and laptop use one server over HTTPS. Nothing syncs: both talk to the same OpenStride, and the laptop must be on and running it. The recommended way is Tailscale, which needs no public port and gives a valid certificate:

1. Install Tailscale on the laptop and the phone, and log in with the same account on both.
2. Once per tailnet: in the [admin console](https://login.tailscale.com/admin/dns), enable MagicDNS and HTTPS Certificates. The script tells you if this is missing.
3. Once per machine, so the script doesn't need root: `sudo tailscale set --operator=$USER`.
4. Start OpenStride, then run `scripts/phone-access.sh` (Windows: `powershell -File scripts\phone-access.ps1`). If you changed the port, set `OPENSTRIDE_PORT` for the script too.
5. Open the printed `https://<machine>.<tailnet>.ts.net` URL on the phone and use Add to Home Screen.

The server stays bound to localhost; only devices in your tailnet can reach it. `scripts/phone-access-off.sh` (or `.ps1`) turns it off, and clears any other `tailscale serve` setting on the machine too. No password is needed unless you share the tailnet with other people. Never use `tailscale funnel`: it would put this server on the public internet.

On a server without Tailscale installed, uncomment the `tailscale` service in `compose.yaml`, follow the notes there, and put `TS_AUTHKEY` in `.env`.

The app needs a connection to the server; nothing is kept on the phone.

## Garmin

intervals.icu holds your record. Garmin knows more than it passes on (Body Battery, stress, sleep stages, training effect, VO2 max), and your coach can ask it directly through Garmin's official, read-only Personal API:

1. Create a key at <https://connect.garmin.com/app/settings/personalApiToken> and choose 365 days. It is shown once.
2. Set `GARMIN_PERSONAL_API_KEY=<your key>` in `.env` and restart. A key left from 0.1 is picked up as it is, unless `GARMIN_SYNC=off`.
3. `openstride doctor` says whether Garmin accepts it.

**What is synced.** From then on the server also keeps Garmin's numbers in the workspace, under `garmin/`: every daily measure and every field of each activity for the last 16 weeks and onwards, at most every three hours and when a new run arrives. Measures that take a request per day are filled in backwards a few days at a time, so the full history takes some weeks to come in. The metrics use all of it, and like the rest of the workspace the agents read it. `GARMIN_SYNC=off` turns Garmin off; what was kept stays until you delete the folder.

Then ask: "what did Garmin make of my sleep this week?" The coach and the analyst run `openstride garmin <query>`; the server makes the call, so neither ever sees the key. The key mints a 24-hour access token, kept in `data/state/secrets/` with mode 600 and left out of backups. What Garmin returns goes to the model like the rest of your data, and is not added to the record. Nothing is written to Garmin. When the key expires, the coach says Garmin refused it: make a new one and replace it.

## Password

Set `OPENSTRIDE_PASSWORD` for any setup other than localhost or Tailscale. Every page and API route then needs a login, valid for 30 days on that device. Changing the password signs every device out.

The server refuses to listen beyond localhost with no password, because it holds your API keys and an open server can spend your money and approve changes to your plan. `OPENSTRIDE_ALLOW_OPEN=1` overrides that; `compose.yaml` sets it because the container must listen on all its interfaces while the only published port is on the host's localhost. If you change `ports:` to publish wider, set a password.

## Settings you change by asking

`data/workspace/settings.yaml` holds what is yours to tune, and your coach changes it when you say so ("send the morning brief at 6:45", "no messages after nine", "cap the month at $10"):

| Setting | Default | |
|---|---|---|
| `triggers.new_activity`, `week_end`, `plan_end`, `calendar_drift`, `change_check` | on | A review when a run arrives, a look back when a week ends, a report after the race, a question when the calendar was edited, a verdict on a change to the plan on the day it was to be checked |
| `triggers.morning_brief`, `morning_brief_time` | on, 07:30 | The morning status on the day's overview: how you come into the day from the provider's numbers, what the day asks, and what the nightly check found, or that it found nothing new |
| `triggers.wellness_signal`, `block_review` | off | A question when resting HR, HRV, sleep or form departs from your own baseline; a computed review every four weeks |
| `triggers.nightly_analysis`, `nightly_analysis_time` | on, 03:00 | The analyst goes over all the data for a reason to improve the plan and reports to the coach, who takes it up in the morning brief, or when quiet hours end if that is off. One analyst run a day, so the largest regular cost. It needs a plan, and the server running at some point in the three hours from that time |
| `quiet_hours` | 21:30 to 07:00 | Everything but a new activity waits for morning |
| `budget.monthly_usd` | 0 (no cap) | The agent's own check-ins pause when the month reaches it; it still answers you |
| `models`, `effort` | Claude Opus 5.6 for the coach, Claude Fable 5.2 for the analyst | A stronger or cheaper model is one line. Both need an Anthropic organization with 30-day data retention: under zero data retention their requests are refused |
| `sync_minutes` | 15 | 0 turns the timer off |

Times are the server's local time. A container runs on UTC until you set its time zone: a line like `TZ=Europe/Copenhagen` in `.env`, then recreate it.

## Backups

`GET /api/backup`, or **Download backup** in the Data page, gives `openstride-backup-<date>.zip`: the data folder without secrets, locks and the analyst's scratch folders. `scripts/backup.sh <folder>` writes the same zip and is safe while the server runs. For a daily backup at 03:00, in `crontab -e`:

    0 3 * * * PATH=$HOME/.local/bin:$PATH /path/to/OpenStride/scripts/backup.sh $HOME/openstride-backups

To restore, stop the server and unzip into an empty data folder. The workspace is also a git repository: `git -C data/workspace log` is everything that ever changed, with the reason.

With Docker: `docker compose exec openstride openstride backup /app/data/backups`.

## Coming from 0.1

The new version keeps its data in new folders beside the old ones: `data/workspace/`, `data/state/` and `data/analyst/`. Your old files (`data/plans/`, `data/activities/`, `data/reviews/`, `data/athlete/`) are only ever read, never changed or removed.

The first time the new version starts on an old data folder, it brings over by itself:

- **The plan**, with every earlier version as a commit in the workspace's history.
- **The coach's notes** about you.
- **Reviews, your notes on runs, hand-logged sessions and the chat**, as text under `journal/legacy/`, where the coach can read them.

Activities themselves now come from the provider. If your watch history is already on intervals.icu, the first sync has it. If it is not, `uv run openstride migrate --upload` (with Docker: `docker compose exec openstride openstride migrate --upload`) also sends the raw `.fit` and `.gpx` files OpenStride kept, and your hand-logged sessions, to intervals.icu.

The plan is not sent to your intervals.icu calendar by the migration. Ask your coach to send it ("put my plan on my watch"), or it goes with your first approved change.

`openstride migrate` runs the same import by hand; `--force` replaces a plan the workspace already has, and running it twice changes nothing. To go back to 0.1, check out the old version: its files are where it left them. `GARMIN_SYNC` and `GARMIN_PERSONAL_API_KEY` in `.env` still work, for a different purpose: see [Garmin](#garmin). `GARMIN_PUSH` and `GARMIN_SYNC_MINUTES` are no longer used; intervals.icu takes that role.

## Docker

    docker compose up -d --build
    docker compose exec openstride openstride doctor

The image has git, bubblewrap, socat and the analyst's Python packages. In a default container the sandbox is off; the sandbox section above has the one line that turns it on.
