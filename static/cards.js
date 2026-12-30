// Cards: each type is drawn one way, from data the server built. Nothing here computes training facts.
import { amount, dateText, duration, el, km, table, timeText } from "./format.js";
import { weightChart } from "./chart.js";
import { markdown } from "./md.js";

const STATE = {
  done: ["Done", "good"], missed: ["Missed", "critical"], today: ["Today", "accent"], upcoming: ["", ""],
  skipped: ["Skipped", ""], replaced: ["Replaced", ""],
};
const KIND = { added: ["Added", "good"], removed: ["Removed", "critical"], moved: ["Moved", "warning"], changed: ["Changed", "warning"], skipped: ["Skipped", ""] };
const SPORT = { run: "Run", ride: "Ride", swim: "Swim", strength: "Strength", walk: "Walk", hike: "Hike", row: "Row", ski: "Ski", other: "Workout" };

function head(title, sub) {
  const box = el("div", null, "card-head");
  box.append(el("h3", title));
  if (sub) box.append(el("p", sub, "muted"));
  return box;
}

const mark = ([label, tone]) => el("span", label, `state ${tone}`.trim());

function fold(name, sub, ...content) {
  const box = el("details"), summary = el("summary", name);
  if (sub) summary.append(el("span", sub, "muted sum"));
  box.append(summary, ...content);
  return box;
}

function stat(label, value, unit) {
  const box = el("div", null, "stat");
  const v = el("span", value, "v");
  if (unit) v.append(" ", el("small", unit));
  box.append(el("span", label, "k"), v);
  return box;
}

function strip(...stats) {
  const box = el("div", null, "strip");
  box.append(...stats.filter(Boolean));
  return box;
}

// The provider's own page, where the charts are. The app draws only the weight.
function outLink(link) {
  if (!link?.url) return null;
  const a = el("a", link.label, "button");
  a.href = link.url;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  return a;
}

// A row to tap: the day it was, what it is, a few numbers and how it went.
function row({ day = "", title, meta, state = ["", ""], look = "" }, open) {
  const box = el("button", null, `row ${look}${day ? "" : " dayless"}`.trim());
  box.type = "button";
  if (day) box.append(el("span", day, "row-day"));
  box.append(el("span", title, "row-title"), mark(state));
  if (meta) box.append(el("span", meta, "row-meta"));
  box.addEventListener("click", open);
  return box;
}

const DAY = { weekday: "short", day: "numeric" };
const short = (activity) => [km(activity.distance_km), activity.avg_pace || duration(activity.moving_time_s)].filter(Boolean).join(" · ");
const nameOf = (activity) => activity.name || SPORT[activity.sport] || "Activity";

function sessionRow(session, ctx, dated = true) {
  const done = session.activities?.[0];
  return row({
    day: dated ? dateText(session.date, DAY) : "", title: session.title, look: session.state, state: session.state === "today" && !dated ? ["", ""] : STATE[session.state],
    meta: done ? short(done) : amount(session, session.title),
  }, () => (done ? ctx.peek("activity", { key: done.key }) : ctx.peek("session", { id: session.id })));
}

const extraRow = (activity, ctx, day = "") => row({ day, title: nameOf(activity), meta: short(activity), state: ["Extra", ""] }, () => ctx.peek("activity", { key: activity.key }));

// The sessions of one week, each row opening the session or the workout done for it.
function weekRows(data, ctx) {
  const list = el("div", null, "rows");
  for (const session of data.sessions) list.append(sessionRow(session, ctx));
  for (const extra of data.unplanned) list.append(extraRow(extra, ctx, dateText(extra.date, DAY)));
  return list;
}

const capital = (text) => text.charAt(0).toUpperCase() + text.slice(1);
const distance = (data) => (data.future ? `${data.planned_km} km` : `${data.done_km} of ${data.planned_km} km`);

function week(data, ctx) {
  const box = el("div", null, "card-body");
  box.append(head(`Week ${data.week_number} of ${data.of}`, `${dayRange(data.start_date, data.end_date)} · ${distance(data)}`));
  if (data.focus) box.append(el("p", data.focus));
  box.append(weekRows(data, ctx));
  return box;
}

function dayRange(start, end) {
  const sameMonth = start.slice(0, 7) === end.slice(0, 7);
  return `${dateText(start, sameMonth ? { day: "numeric" } : { day: "numeric", month: "short" })} – ${dateText(end, { day: "numeric", month: "short" })}`;
}

function weekFold(data, ctx) {
  const box = fold(`Week ${data.week_number}`, distance(data));
  box.open = data.current;
  box.querySelector("summary").firstChild.after(el("span", dayRange(data.start_date, data.end_date), "muted"));
  if (data.focus) box.append(el("p", data.focus, "muted"));
  box.append(weekRows(data, ctx));
  return box;
}

function steps(session) {
  if (!session.steps?.length) return null;
  const strength = session.modality === "strength";
  const rows = session.steps.map((s) => strength
    ? [s.description, `${s.repeat} × ${s.reps || ""}`.trim(), s.load]
    : [s.repeat > 1 ? `${s.repeat} ×` : "", s.description, s.distance_km ? km(s.distance_km) : s.duration_min ? `${s.duration_min} min` : "", s.target_pace]);
  return table(strength ? ["Exercise", "Sets", "Load"] : ["", "", "", "Target"], rows);
}

function session(data, ctx) {
  const box = el("div", null, "card-body");
  box.append(head(data.title, dateText(data.date, { weekday: "long", day: "numeric", month: "long" })));
  if (["skipped", "missed", "replaced"].includes(data.state)) box.append(mark(STATE[data.state]));
  const asks = amount(data, data.title);
  if (asks) box.append(el("p", asks, "lead"));
  if (data.description) box.append(el("p", data.description));
  const plan = steps(data);
  if (plan) box.append(plan);
  if (data.edit_note) box.append(el("p", data.edit_note, "muted"));
  if (data.moved_from) box.append(el("p", `Moved from ${dateText(data.moved_from)}`, "muted"));
  const list = el("div", null, "rows");
  for (const done of data.activities || []) list.append(row({ title: nameOf(done), meta: short(done), state: STATE.done }, () => ctx.peek("activity", { key: done.key })));
  if (list.childElementCount) box.append(list);
  return box;
}

const FEEL = { 1: "Strong", 2: "Good", 3: "Normal", 4: "Poor", 5: "Weak" };
const painStat = (entry) => stat(entry.where === "general" ? "Pain" : `Pain, ${entry.where}`, String(entry.score), "/ 10");

function activity(data) {
  const box = el("div", null, "card-body");
  box.append(head(nameOf(data), dateText(data.date, { weekday: "long", day: "numeric", month: "long" })));
  if (data.partial) box.append(el("p", data.partial_reason, "notice"));
  box.append(strip(
    data.distance_km ? stat("Distance", String(Number(data.distance_km.toFixed(2))), "km") : null,
    stat("Time", duration(data.moving_time_s)),
    data.avg_pace ? stat("Pace", data.avg_pace.replace("/km", ""), "/km") : null,
    data.avg_hr ? stat("Heart rate", String(data.avg_hr), data.max_hr ? `max ${data.max_hr}` : "") : null,
    data.load !== null && data.load !== undefined ? stat("Load", String(Math.round(data.load))) : null,
    data.rpe ? stat("RPE", String(data.rpe), "/ 10") : null,
    FEEL[data.feel] ? stat("Feel", FEEL[data.feel]) : null,
    data.temp_c !== null && data.temp_c !== undefined && data.temp_from === "weather" ? stat("Air", String(Math.round(data.temp_c)).replace("-", "−"), "°C") : null,
    ...(data.pain || []).map(painStat),
  ));
  if (data.planned && data.planned.title !== data.name) box.append(el("p", `Planned: ${data.planned.title}`, "muted"));
  if (data.intervals?.length) box.append(fold("Laps", "", table(["", "Distance", "Time", "Pace", "HR"], data.intervals.map((lap, i) => [lap.label || lap.type || String(i + 1), km(lap.distance_km), duration(lap.moving_time_s), lap.avg_pace, lap.avg_hr || ""]))));
  if (data.review) {
    box.append(el("h4", "Review"));
    box.append(markdown(data.review));
  }
  if (data.athlete_note) {
    box.append(el("h4", "Your note"));
    box.append(markdown(data.athlete_note));
  }
  const link = outLink(data.link);
  if (link) box.append(link);
  return box;
}

function activities(data, ctx) {
  const box = el("div", null, "card-body");
  box.append(head("Recent activities"));
  const list = el("div", null, "rows");
  for (const item of data.activities) list.append(row({ day: dateText(item.date, { day: "numeric", month: "short" }), title: nameOf(item), meta: short(item) }, () => ctx.peek("activity", { key: item.key })));
  if (!data.activities.length) list.append(el("p", "No activities yet.", "muted"));
  box.append(list);
  return box;
}

const WELLNESS = {
  sleep_h: ["Sleep", "h"], sleep_score: ["Sleep score", ""], resting_hr: ["Resting HR", "bpm"], hrv: ["HRV", "ms"], readiness: ["Readiness", ""],
  fitness: ["Fitness", ""], fatigue: ["Fatigue", ""], form: ["Form", ""], weight_kg: ["Weight", "kg"],
  soreness: ["Soreness", ""], tiredness: ["Tiredness", ""], stress: ["Stress", ""], mood: ["Mood", ""], motivation: ["Motivation", ""],
};

const MEAL = { breakfast: "Breakfast", lunch: "Lunch", dinner: "Dinner", snack: "Snacks" };
const grams = (value) => String(Math.round(value));
const signed = (value) => `${value > 0 ? "+" : value < 0 ? "−" : ""}${Math.abs(value)}`;

// How far a day's calories are toward the goal. Past the goal it is full; the number beside it says by how much.
function meter(kcal, goal) {
  const track = el("span", null, "meter");
  track.setAttribute("aria-hidden", "true");
  const fill = el("span");
  fill.style.width = `${Math.min(100, (kcal / goal) * 100)}%`;
  track.append(fill);
  return track;
}

// What was eaten against the goal: the calories large, the rest beneath.
function eaten(totals, against) {
  const kcal = el("p", number(totals.kcal), "hero");
  kcal.append(" ", el("small", against ? `of ${number(against.kcal.target)} kcal` : "kcal"));
  const rest = strip(...[["Carbs", "carbs_g"], ["Protein", "protein_g"], ["Fat", "fat_g"]].map(([label, key]) => stat(label, grams(totals[key]), against ? `of ${against[key].target} g` : "g")));
  return [kcal, against ? meter(totals.kcal, against.kcal.target) : null, rest].filter(Boolean);
}

// What was eaten, as the server added it up: the totals against the targets, each meal as a fold, what was burned.
function nutrition(data) {
  if (data.error) return [el("p", `The food log for this day can't be read. Ask your coach to fix it. (${data.error})`, "notice")];
  const parts = eaten(data.totals, data.against);
  const folds = el("div", null, "folds");
  for (const meal of data.meals) {
    const rows = meal.entries.map((entry) => [entry.estimate ? `${entry.label} (estimate)` : entry.label, entry.amount, entry.kcal, grams(entry.carbs_g), grams(entry.protein_g), grams(entry.fat_g)]);
    folds.append(fold(MEAL[meal.meal] || meal.meal, `${number(meal.kcal)} kcal`, table(["", "Amount", "kcal", "Carbs", "Protein", "Fat"], rows)));
  }
  if (folds.childElementCount) parts.push(folds);
  const { burned, alcohol } = data;
  const energy = strip(
    burned.total_kcal ? stat("Burned", number(burned.total_kcal), "kcal") : burned.training_kcal ? stat("Training", number(burned.training_kcal), "kcal") : null,
    data.balance_kcal !== null ? stat("Balance", signed(data.balance_kcal), "kcal") : null,
    data.water_l ? stat("Water", String(data.water_l), "l") : null,
    alcohol.kcal ? stat("Alcohol", String(alcohol.kcal), "kcal") : null,
  );
  if (energy.childElementCount) parts.push(energy);
  const lines = [
    ...(alcohol.drinks.length ? [alcohol.drinks.join(", ")] : []),
    ...(data.supplements.length ? [data.supplements.map((s) => [s.name, s.dose].filter(Boolean).join(" ")).join(", ")] : []),
    ...data.notes, ...data.problems,
  ];
  if (lines.length) {
    const notes = el("div", null, "notes");
    for (const line of lines) notes.append(el("p", line));
    parts.push(notes);
  }
  return parts;
}

const dayMonth = { day: "numeric", month: "short" };
const number = (value) => value.toLocaleString("en-GB");
const change = (value) => `${value > 0 ? "+" : value < 0 ? "−" : "±"}${Math.abs(value).toFixed(1)} kg`;

function caloriesRow(item, today, ctx) {
  const goal = item.target_kcal, logged = item.kcal !== null;
  const box = row({
    day: dateText(item.date, DAY), look: item.date === today ? "today" : "",
    title: logged ? number(item.kcal) : "",
    state: [!logged ? (item.problems.length ? "Can't be read" : "Not logged") : !goal ? "" : item.date === today && item.kcal < goal ? `${number(goal - item.kcal)} left` : signed(item.kcal - goal), ""],
  }, () => ctx.peek("day", { date: item.date }));
  if (logged && goal) box.append(meter(item.kcal, goal));
  return box;
}

function caloriesWeek(data, today, ctx) {
  const list = el("div", null, "rows");
  for (const item of data.days) list.append(caloriesRow(item, today, ctx));
  const box = fold(data.current ? "This week" : dayRange(data.start_date, data.end_date), data.average_kcal === null ? "" : `average ${number(data.average_kcal)}`, list);
  box.open = data.current;
  return box;
}

const macros = (goal) => `${Math.round(goal.carbs_g)} g carbs · ${Math.round(goal.protein_g)} g protein · ${Math.round(goal.fat_g)} g fat`;

function weight(data) {
  if (!data) return [el("p", "No weight recorded yet.", "muted")];
  const parts = [strip(
    stat("Latest", data.latest.kg.toFixed(1), "kg"),
    data.four_weeks ? stat("4 weeks", change(data.four_weeks.change_kg)) : null,
    data.start ? stat(`Since ${dateText(data.start.date, dayMonth)}`, change(data.start.change_kg)) : null,
  )];
  if (data.readings.length > 1) parts.push(weightChart(data.readings));
  const folds = el("div", null, "folds");
  folds.append(fold("Weekly averages", "", table(["Week from", "Average", "Change"], data.weeks.map((w) => [dateText(w.start_date, dayMonth), `${w.kg.toFixed(1)} kg`, w.change_kg === null ? "" : change(w.change_kg)]))));
  return [...parts, folds];
}

// Food and weight over time: today against the goal, every week as a fold, and the weight.
function nutritionPage(data, ctx) {
  const box = el("div", null, "card-body");
  const { totals, against, date } = data.today;
  box.append(head("Nutrition"), ...eaten(totals, against));
  for (const problem of data.today.problems) box.append(el("p", problem, "muted"));

  box.append(el("h4", "Daily goal"));
  if (data.goal) box.append(el("p", `${number(Math.round(data.goal.kcal))} kcal · ${macros(data.goal)}`), el("p", data.goal.reason, "muted"));
  else box.append(el("p", "No goal yet. Ask your coach to propose one.", "muted"));
  const others = data.goals.filter((goal) => goal.date !== data.goal?.date);
  if (others.length) {
    const list = el("ul", null, "plain notes");
    for (const goal of others) list.append(el("li", `From ${dateText(goal.date, { ...dayMonth, year: "numeric" })}: ${number(Math.round(goal.kcal))} kcal · ${macros(goal)}. ${goal.reason}`));
    box.append(fold("Other goals", "", list));
  }

  box.append(el("h4", "Daily calories"));
  const weeks = el("div", null, "folds");
  for (const item of data.weeks) weeks.append(caloriesWeek(item, date, ctx));
  box.append(weeks, el("h4", "Weight"), ...weight(data.weight));
  return box;
}

// One day in one place: the coach's morning status, what the athlete reported, what was planned, done and eaten.
// A part with nothing in it is left out.
function day(data, ctx) {
  const box = el("div", null, "card-body");
  const long = dateText(data.date, { weekday: "long", day: "numeric", month: "long" });
  box.append(data.is_today ? head("Today", long) : head(long));
  for (const said of data.coach) box.append(markdown(said.text));

  const list = el("div", null, "rows"), notes = [];
  for (const item of data.sessions) list.append(sessionRow(item, ctx, false));
  for (const done of data.activities) {
    if (!done.planned) list.append(extraRow(done, ctx));  // the row of its session opens a planned one
    if (done.athlete_note) notes.push(markdown(done.athlete_note));
  }
  box.append(el("h4", "Training"), list.childElementCount ? list : el("p", "Rest day", "muted"));

  if (data.checkins) notes.push(markdown(data.checkins));
  if (data.wellness_comments) notes.push(el("p", data.wellness_comments));
  if (notes.length) box.append(el("h4", "Your notes"), ...notes);

  if (data.pain?.length) box.append(el("h4", "Pain"), strip(...data.pain.map((entry) => stat(entry.where === "general" ? "Anywhere" : capital(entry.where), String(entry.score), "/ 10"))));

  const measured = Object.entries(data.wellness).filter(([key]) => WELLNESS[key]);
  if (measured.length) box.append(el("h4", "Measured"), strip(...measured.map(([key, value]) => stat(WELLNESS[key][0], String(Number(Number(value).toFixed(1))).replace("-", "−"), WELLNESS[key][1]))));
  if (data.nutrition) box.append(el("h4", "Nutrition"), ...nutrition(data.nutrition));

  const nav = el("div", null, "actions");
  const go = (label, date) => {
    const button = el("button", label);
    button.type = "button";
    button.addEventListener("click", () => ctx.peek("day", { date }));
    return button;
  };
  nav.append(go("Previous day", data.previous));
  if (data.next) nav.append(go("Next day", data.next));
  box.append(nav);
  return box;
}

const PACES = [["Easy", "easy"], ["Marathon", "marathon"], ["Threshold", "threshold"], ["Interval", "interval"], ["Repetition", "repetition"], ["Race", "race_pace"]];

function paces(now, before = null) {  // with the paces before, the ones that moved show what they were
  return strip(...PACES.filter(([, key]) => now[key]).map(([name, key]) => {
    const item = stat(name, now[key].replace("/km", ""), now[key].includes("-") ? "" : "/km");  // a range has no room for it
    if (before && before[key] !== now[key]) item.append(el("small", before[key].replace("/km", ""), "struck"));
    return item;
  }));
}

function plan(data, ctx) {
  const box = el("div", null, "card-body");
  box.append(head(data.goal, dateText(data.race_date, { day: "numeric", month: "long", year: "numeric" })));
  const current = data.all_weeks.find((w) => w.current);
  box.append(strip(
    data.days_to_go >= 0 ? stat("To go", String(data.days_to_go), "days") : null,
    data.goal_time ? stat("Goal", data.goal_time) : null,
    current ? stat("Week", String(current.week_number), `of ${data.weeks}`) : null,
  ));

  const past = data.all_weeks.filter((w) => !w.current && !w.future), coming = data.all_weeks.filter((w) => w.current || w.future);
  for (const phase of data.phases) {
    const weeks = coming.filter((w) => w.week_number >= phase.from_week && w.week_number <= phase.to_week);
    if (!weeks.length) continue;
    const folds = el("div", null, "folds");
    folds.append(...weeks.map((w) => weekFold(w, ctx)));
    box.append(el("h4", capital(phase.phase)), folds);
  }

  const more = el("div", null, "folds");
  if (past.length) {
    const folds = el("div", null, "folds");
    folds.append(...past.map((w) => weekFold(w, ctx)));
    more.append(fold("Earlier weeks", "", folds));
  }
  more.append(fold("Paces", "", paces(data.paces)));
  if (data.summary || data.warnings?.length) {
    const about = el("div", null, "notes");
    for (const text of [data.summary, ...(data.warnings || [])]) if (text) about.append(el("p", text));
    more.append(fold("About this plan", "", about));
  }
  if (data.versions?.length > 1) {
    const list = el("ul", null, "plain notes");
    for (const version of data.versions) list.append(el("li", `${timeText(version.at)}: ${version.message}`));
    more.append(fold("History", "", list));
  }
  box.append(more);
  return box;
}

function brief(s, other = null) {  // beside its other version, what both ask for is left out
  const asks = amount(s, s.title);
  return `${s.day} ${dateText(s.date, { day: "numeric", month: "short" })}: ${s.title}${asks && !(other && amount(other, other.title) === asks) ? ` (${asks})` : ""}`;
}

function diffEntry(entry) {
  const row = el("div", null, `diff ${entry.kind}`);
  row.append(mark(KIND[entry.kind]));
  const text = el("div");
  if (entry.kind === "added") text.append(el("p", brief(entry.after)));
  else if (entry.kind === "removed") text.append(el("p", brief(entry.before), "struck"));
  else {
    text.append(el("p", brief(entry.before, entry.after), "struck"));
    text.append(el("p", brief(entry.after, entry.before)));
  }
  row.append(text);
  return row;
}

function proposal(data, ctx) {
  const box = el("div", null, "card-body");
  box.append(head(data.kind === "new_plan" ? "New plan" : "Plan change", timeText(data.created_at)));
  box.append(markdown(data.rationale));
  if (data.plan) {
    box.append(el("p", `${data.plan.goal} · race ${dateText(data.plan.race_date)} · ${data.plan.weeks} weeks`, "lead"));
    if (data.plan.summary) box.append(el("p", data.plan.summary));
    box.append(paces(data.plan.paces));
  }
  if (data.paces) box.append(paces(data.paces.after, data.paces.before));
  if (data.expected) {
    box.append(el("h4", "What it should do"), el("p", data.expected.result));
    if (!data.outcome) box.append(el("p", `Checked on ${dateText(data.expected.check_on, { weekday: "long", day: "numeric", month: "long" })}`, "muted"));
    else box.append(mark([{ met: "It did", partly: "It did in part", missed: "It did not", unclear: "Can't be told" }[data.outcome.verdict], { met: "good", missed: "critical" }[data.outcome.verdict] || ""]), el("p", data.outcome.note));
  }
  for (const warning of data.warnings) box.append(el("p", warning, "notice"));
  const count = data.diff.reduce((n, w) => n + w.entries.length, 0);
  const all = fold(data.kind === "new_plan" ? `All ${data.diff.length} weeks` : `${count} change${count === 1 ? "" : "s"}`);
  all.open = data.kind !== "new_plan" && count <= 12;
  for (const w of data.diff) {
    const volumeNote = w.planned_km_before !== null && w.planned_km_before !== w.planned_km_after ? ` · ${w.planned_km_before} → ${w.planned_km_after} km` : ` · ${w.planned_km_after} km`;
    all.append(el("h4", `Week ${w.week_number}${volumeNote}`));
    for (const entry of w.entries) all.append(diffEntry(entry));
  }
  if (count) box.append(all);
  if (data.status === "pending") {
    const actions = el("div", null, "actions");
    const approve = el("button", "Approve", "primary");
    const reject = el("button", "Reject");
    const note = el("input");
    note.placeholder = "Why not? (optional)";
    note.hidden = true;
    note.setAttribute("aria-label", "Why you reject this");
    const status = el("p", "", "muted");
    status.hidden = true;
    approve.type = reject.type = "button";
    const act = async (path, body) => {
      approve.disabled = reject.disabled = true;
      status.hidden = false;
      status.textContent = "Working…";
      try {
        await ctx.post(`/api/proposals/${encodeURIComponent(data.id)}/${path}`, body);
      } catch (error) {
        status.textContent = error.message;
      }
      ctx.refresh();
    };
    approve.addEventListener("click", () => act("approve"));
    reject.addEventListener("click", () => {
      if (note.hidden) { note.hidden = false; note.focus(); reject.textContent = "Reject"; return; }
      act("reject", { note: note.value });
    });
    actions.append(approve, reject);
    box.append(note, actions, status);
  } else {
    const tone = { approved: "good", rejected: "critical", stale: "" }[data.status] || "";
    box.append(mark([{ approved: "Approved", rejected: "Rejected", stale: "Out of date" }[data.status] || data.status, tone]));
    if (data.decision_note) box.append(el("p", data.decision_note, "muted"));
  }
  return box;
}

function report(data) {
  const box = el("div", null, "card-body");
  box.append(head("Analyst report"), markdown(data.markdown, { imageBase: `reports/${data.id}`, headings: true }));
  return box;
}

function tableCard(data) {
  const box = el("div", null, "card-body");
  if (data.title) box.append(head(data.title));
  box.append(table(data.columns, data.rows));
  if (data.note) box.append(el("p", data.note, "muted"));
  return box;
}

function choice(data, ctx) {
  const box = el("div", null, "card-body");
  box.append(el("p", data.question, "lead"));
  const actions = el("div", null, "actions");
  for (const option of data.options) {
    const button = el("button", option);
    button.type = "button";
    button.addEventListener("click", () => {
      for (const other of actions.querySelectorAll("button")) other.disabled = true;
      ctx.send(option);
    });
    actions.append(button);
  }
  box.append(actions);
  return box;
}

const RENDER = { day, week, session, activity, activities, plan, nutrition: nutritionPage, proposal, report, table: tableCard, choice };
export const LIVE = new Set(["day", "week", "plan", "nutrition", "proposal", "activities", "session"]);

export const known = (type) => type in RENDER;  // a card from an earlier version that is no longer drawn is left out

export function renderCard(type, data, ctx) {
  const draw = RENDER[type];
  return draw ? draw(data, ctx) : el("p", `(a ${type} card this version of the page can't draw)`, "muted");
}
