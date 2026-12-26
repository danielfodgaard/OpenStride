// Cards: each type is drawn one way, from data the server built. Nothing here computes training facts.
import { amount, chip, dateText, duration, el, km, table, timeText } from "./format.js";
import { weightChart } from "./chart.js";
import { markdown } from "./md.js";

const STATE = {
  done: ["Done", "good"], missed: ["Missed", "critical"], today: ["Today", "warning"], upcoming: ["", ""],
  skipped: ["Skipped", ""], replaced: ["Did something else", ""],
};
const KIND = { added: ["Added", "good"], removed: ["Removed", "critical"], moved: ["Moved", "warning"], changed: ["Changed", "warning"], skipped: ["Skipped", ""] };
const SPORT = { run: "Run", ride: "Ride", swim: "Swim", strength: "Strength", walk: "Walk", hike: "Hike", row: "Row", ski: "Ski", other: "Workout" };

function head(title, sub) {
  const box = el("div", null, "card-head");
  box.append(el("h3", title));
  if (sub) box.append(el("p", sub, "muted"));
  return box;
}

function stat(label, value, unit) {
  const box = el("div", null, "stat");
  const v = el("span", value, "v");
  if (unit) v.append(el("small", unit));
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
  const a = el("a", `${link.label} ↗`, "button quiet out");
  a.href = link.url;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  return a;
}

function activityLine(activity) {
  return [SPORT[activity.sport] || activity.sport, km(activity.distance_km), duration(activity.moving_time_s), activity.avg_pace, activity.avg_hr ? `${activity.avg_hr} bpm` : ""].filter(Boolean).join(" · ");
}

function sessionRow(session, ctx) {
  const row = el("button", null, `row ${session.state}`);
  row.type = "button";
  const left = el("span", null, "row-main");
  left.append(el("span", `${session.day} ${dateText(session.date, { day: "numeric", month: "short" })}`, "row-day"), el("span", session.title, "row-title"));
  const meta = el("span", null, "row-meta");
  const done = session.activities?.[0];
  meta.append(el("span", done ? activityLine(done) : amount(session)));
  const [label, tone] = STATE[session.state] || ["", ""];
  if (label) meta.append(chip(label, tone));
  row.append(left, meta);
  row.addEventListener("click", () => (done ? ctx.peek("activity", { key: done.key }) : ctx.peek("session", { id: session.id })));
  return row;
}

// The sessions of one week, each row opening the session or the workout done for it.
function weekRows(data, ctx) {
  const list = el("div", null, "rows");
  for (const session of data.sessions) list.append(sessionRow(session, ctx));
  for (const extra of data.unplanned) {
    const row = el("button", null, "row unplanned");
    row.type = "button";
    const left = el("span", null, "row-main");
    left.append(el("span", dateText(extra.date, { weekday: "short", day: "numeric", month: "short" }), "row-day"), el("span", extra.name || SPORT[extra.sport] || "Activity", "row-title"));
    const meta = el("span", null, "row-meta");
    meta.append(el("span", activityLine(extra)), chip("Not in the plan"));
    row.append(left, meta);
    row.addEventListener("click", () => ctx.peek("activity", { key: extra.key }));
    list.append(row);
  }
  return list;
}

function week(data, ctx) {
  const box = el("div", null, "card-body");
  box.append(head(`Week ${data.week_number} of ${data.of} · ${data.phase}`, `${dateText(data.start_date)} to ${dateText(data.end_date)}${data.focus ? ` · ${data.focus}` : ""}`));
  box.append(strip(stat("Running", `${data.done_km} / ${data.planned_km}`, "km"), stat("Sessions", `${data.sessions_done} / ${data.sessions_planned}`)));
  box.append(weekRows(data, ctx));
  return box;
}

function dayRange(start, end) {
  const sameMonth = start.slice(0, 7) === end.slice(0, 7);
  return `${dateText(start, sameMonth ? { day: "numeric" } : { day: "numeric", month: "short" })} – ${dateText(end, { day: "numeric", month: "short" })}`;
}

function weekFold(data, ctx) {
  const fold = el("details", null, `week-fold${data.current ? " current" : ""}`);
  fold.open = data.current;
  const started = !data.future;
  const summary = el("summary");
  const title = el("span", null, "week-title");
  title.append(el("strong", `Week ${data.week_number}`), el("span", dayRange(data.start_date, data.end_date), "week-dates"));
  const parts = [started ? `${data.done_km} of ${data.planned_km} km` : `${data.planned_km} km`, started ? `${data.sessions_done} of ${data.sessions_planned} sessions` : `${data.sessions_planned} sessions`];
  summary.append(title, el("span", parts.join(" · "), "week-meta"));
  if (data.current) summary.append(chip("Now", "accent"));
  fold.append(summary);
  if (data.focus) fold.append(el("p", data.focus, "muted"));
  fold.append(weekRows(data, ctx));
  return fold;
}

// Every week of the plan as a fold under its phase, with only the current one open.
function allWeeks(weeks, phases, ctx) {
  const box = el("div", null, "weeks");
  for (const phase of phases) {
    box.append(el("h4", `${capital(phase.phase)} · ${weeksText(phase)}`, "phase-head"));
    for (const data of weeks) if (data.week_number >= phase.from_week && data.week_number <= phase.to_week) box.append(weekFold(data, ctx));
  }
  return box;
}

const capital = (text) => text.charAt(0).toUpperCase() + text.slice(1);
const weeksText = (p) => (p.from_week === p.to_week ? `week ${p.from_week}` : `weeks ${p.from_week}–${p.to_week}`);

function steps(session) {
  if (!session.steps?.length) return null;
  const strength = session.modality === "strength";
  const rows = session.steps.map((s) => strength
    ? [s.description, `${s.repeat} × ${s.reps || ""}`.trim(), s.load]
    : [s.repeat > 1 ? `${s.repeat} ×` : "", s.description, s.distance_km ? km(s.distance_km) : s.duration_min ? `${s.duration_min} min` : "", s.target_pace]);
  return table(strength ? ["Exercise", "Sets × reps", "Load"] : ["", "Step", "Amount", "Target"], rows);
}

function session(data, ctx) {
  const box = el("div", null, "card-body");
  const [label, tone] = STATE[data.state] || ["", ""];
  const title = head(data.title, `${data.day} ${dateText(data.date)}${data.week_number ? ` · week ${data.week_number}` : ""} · ${data.type.replace("_", " ")}`);
  if (label) title.append(chip(label, tone));
  box.append(title);
  if (amount(data)) box.append(el("p", amount(data), "lead"));
  if (data.description) box.append(el("p", data.description));
  const plan = steps(data);
  if (plan) box.append(plan);
  if (data.edit_note) box.append(el("p", data.edit_note, "muted"));
  if (data.moved_from) box.append(el("p", `First planned for ${dateText(data.moved_from)}.`, "muted"));
  for (const activity of data.activities || []) {
    const open = el("button", `Done: ${activityLine(activity)}`, "quiet");
    open.type = "button";
    open.addEventListener("click", () => ctx.peek("activity", { key: activity.key }));
    box.append(open);
  }
  return box;
}

function activity(data) {
  const box = el("div", null, "card-body");
  box.append(head(data.name || SPORT[data.sport] || "Activity", `${dateText(data.date, { weekday: "long", day: "numeric", month: "long" })} · ${SPORT[data.sport] || data.sport}`));
  if (data.partial) box.append(el("p", data.partial_reason, "notice"));
  box.append(strip(
    data.distance_km ? stat("Distance", String(Number(data.distance_km.toFixed(2))), "km") : null,
    stat("Time", duration(data.moving_time_s)),
    data.avg_pace ? stat("Pace", data.avg_pace.replace("/km", ""), "/km") : null,
    data.avg_hr ? stat(data.max_hr ? "HR avg / max" : "Heart rate", `${data.avg_hr}${data.max_hr ? ` / ${data.max_hr}` : ""}`) : null,
    data.load !== null && data.load !== undefined ? stat("Load", String(Math.round(data.load))) : null,
    data.rpe ? stat("RPE", String(data.rpe), "/ 10") : null,
  ));
  if (data.planned) box.append(el("p", `Planned: ${data.planned.title}${amount(data.planned) ? ` (${amount(data.planned)})` : ""}`, "muted"));
  else box.append(el("p", "Not a planned session.", "muted"));
  if (data.intervals?.length) {
    const fold = el("details");
    fold.append(el("summary", `Laps and intervals (${data.intervals.length})`));
    fold.append(table(["", "Distance", "Time", "Pace", "HR"], data.intervals.map((lap, i) => [lap.label || lap.type || String(i + 1), km(lap.distance_km), duration(lap.moving_time_s), lap.avg_pace, lap.avg_hr || ""])));
    box.append(fold);
  }
  if (data.review) {
    box.append(el("h4", "Review"));
    box.append(markdown(data.review));
  }
  if (data.athlete_note) {
    box.append(el("h4", "Your note"));
    box.append(markdown(data.athlete_note));
  }
  const link = outLink(data.link);
  if (link) box.append(el("p", "Pace, heart rate and the route are charted there:", "muted"), link);
  return box;
}

function activities(data, ctx) {
  const box = el("div", null, "card-body");
  box.append(head("Recent activities"));
  const list = el("div", null, "rows");
  for (const item of data.activities) {
    const row = el("button", null, "row");
    row.type = "button";
    const left = el("span", null, "row-main");
    left.append(el("span", dateText(item.date), "row-day"), el("span", item.name || SPORT[item.sport] || "Activity", "row-title"));
    const meta = el("span", null, "row-meta");
    meta.append(el("span", activityLine(item)));
    if (!item.session_id) meta.append(chip("Not in the plan"));
    row.append(left, meta);
    row.addEventListener("click", () => ctx.peek("activity", { key: item.key }));
    list.append(row);
  }
  if (!data.activities.length) list.append(el("p", "No activities yet.", "muted"));
  box.append(list);
  return box;
}

const WELLNESS = {
  sleep_h: ["Sleep", "h"], sleep_score: ["Sleep score", ""], resting_hr: ["Resting HR", "bpm"], hrv: ["HRV", "ms"], readiness: ["Readiness", ""],
  fitness: ["Fitness", ""], fatigue: ["Fatigue", ""], form: ["Form", ""], ramp: ["Ramp", "/ week"], weight_kg: ["Weight", "kg"],
  soreness: ["Soreness", ""], tiredness: ["Tiredness", ""], stress: ["Stress", ""], mood: ["Mood", ""], motivation: ["Motivation", ""],
};

const MEAL = { breakfast: "Breakfast", lunch: "Lunch", dinner: "Dinner", snack: "Snacks" };
const grams = (value) => String(Math.round(value));
const signed = (value) => `${value > 0 ? "+" : value < 0 ? "−" : ""}${Math.abs(value)}`;

// What was eaten, as the server added it up: the meals, the totals against the targets, what was burned.
function nutrition(data) {
  if (!data) return [el("p", "Nothing logged. Tell your coach what you ate, or send a photo of a label or a plate.", "muted")];
  if (data.error) return [el("p", `The food log for this day can't be read. Ask your coach to fix it. (${data.error})`, "muted")];
  const parts = [];
  const of = (key, value) => (data.against ? `/ ${data.against[key].target}${key === "kcal" ? " kcal" : " g"}` : key === "kcal" ? "kcal" : "g");
  const eaten = strip(
    stat("Calories", String(data.totals.kcal), of("kcal")),
    stat("Carbs", grams(data.totals.carbs_g), of("carbs_g")),
    stat("Protein", grams(data.totals.protein_g), of("protein_g")),
    stat("Fat", grams(data.totals.fat_g), of("fat_g")),
    data.totals.kcal ? stat("Estimated", String(Math.round(data.estimated_share * 100)), "% of calories") : null,
  );
  eaten.classList.add("wide");
  parts.push(eaten);

  for (const meal of data.meals) {
    const rows = meal.entries.map((entry) => {
      const name = el("span", entry.label);
      if (entry.estimate) name.append(" ", chip("Estimate", "warning"));
      return [name, entry.amount, entry.kcal, grams(entry.carbs_g), grams(entry.protein_g), grams(entry.fat_g)];
    });
    const fold = el("details");
    fold.open = true;
    fold.append(el("summary", `${MEAL[meal.meal] || meal.meal} · ${meal.kcal} kcal`), table(["", "Amount", "kcal", "Carbs", "Protein", "Fat"], rows, [2, 3, 4, 5]));
    parts.push(fold);
  }

  const burned = data.burned;
  const energy = strip(
    burned.training_kcal ? stat("Training", String(burned.training_kcal), "kcal") : null,
    burned.resting_kcal ? stat("Resting", String(burned.resting_kcal), "kcal") : null,
    burned.total_kcal ? stat("Burned", String(burned.total_kcal), "kcal") : null,
    data.balance_kcal !== null ? stat("Balance", signed(data.balance_kcal), "kcal") : null,
    data.water_l ? stat("Water", String(data.water_l), "l") : null,
    data.alcohol.kcal ? stat("Alcohol", String(data.alcohol.kcal), "kcal") : null,
  );
  if (energy.childElementCount) {
    energy.classList.add("wide");
    parts.push(energy);
  }
  const lines = [];
  if (burned.resting_kcal === null) lines.push("No balance: give your coach the day's resting calories from the watch to get one.");
  else if (burned.overlap_kcal) lines.push(`Burned leaves out ${burned.overlap_kcal} kcal of resting burn that the training figure already holds.`);
  if (data.alcohol.drinks.length) lines.push(`Alcohol: ${data.alcohol.drinks.join(", ")}.`);
  if (data.supplements.length) lines.push(`Supplements: ${data.supplements.map((s) => [s.name, s.dose].filter(Boolean).join(" ")).join(", ")}.`);
  lines.push(...data.notes, ...data.problems);
  if (lines.length) {
    const notes = el("div", null, "plain-notes");
    for (const line of lines) notes.append(el("p", line));
    parts.push(notes);
  }
  return parts;
}

const dayMonth = { day: "numeric", month: "short" };
const number = (value) => value.toLocaleString("en-GB");
const change = (value) => `${value > 0 ? "+" : value < 0 ? "−" : "±"}${Math.abs(value).toFixed(1)} kg`;

// How far a day's calories are toward the goal. Past the goal it is full; the number beside it says by how much.
function meter(kcal, goal) {
  const track = el("span", null, "meter");
  track.setAttribute("aria-hidden", "true");
  const fill = el("span");
  fill.style.width = `${Math.min(100, (kcal / goal) * 100)}%`;
  track.append(fill);
  return track;
}

function caloriesRow(item, today, ctx) {
  const row = el("button", null, `row calories${item.date === today ? " today" : ""}`);
  row.type = "button";
  row.append(el("span", dateText(item.date), "row-day"));
  if (item.kcal === null) row.append(el("span", item.problems.length ? "Can't be read; ask your coach to fix it" : "Nothing logged", "muted"));
  else {
    const goal = item.target_kcal;
    const eaten = el("span", number(item.kcal), "row-title");
    eaten.append(el("small", goal ? ` / ${number(goal)} kcal` : " kcal"));
    row.append(eaten);
    if (goal) row.append(el("span", item.date === today && item.kcal < goal ? `${number(goal - item.kcal)} left` : signed(item.kcal - goal), "row-meta"), meter(item.kcal, goal));
  }
  row.addEventListener("click", () => ctx.peek("day", { date: item.date }));
  return row;
}

function caloriesWeek(data, today, ctx) {
  const fold = el("details", null, `week-fold${data.current ? " current" : ""}`);
  fold.open = data.current;
  const summary = el("summary");
  const title = el("span", null, "week-title");
  title.append(el("strong", data.current ? "This week" : dayRange(data.start_date, data.end_date)));
  if (data.current) title.append(el("span", dayRange(data.start_date, data.end_date), "week-dates"));
  const average = data.average_kcal === null ? "" : `average ${number(data.average_kcal)}${data.average_target_kcal ? ` of ${number(data.average_target_kcal)}` : ""} kcal`;
  summary.append(title, el("span", [average, `${data.days_logged} day${data.days_logged === 1 ? "" : "s"} logged`].filter(Boolean).join(" · "), "week-meta"));
  fold.append(summary);
  const list = el("div", null, "rows");
  for (const item of data.days) list.append(caloriesRow(item, today, ctx));
  fold.append(list);
  return fold;
}

const macros = (goal) => `${Math.round(goal.carbs_g)} g carbs, ${Math.round(goal.protein_g)} g protein, ${Math.round(goal.fat_g)} g fat`;

function weight(data, link) {
  if (!data) return [el("p", "No weight recorded yet. Weigh in on a scale your provider reads, or tell your coach your weight.", "muted")];
  const facts = strip(
    stat(`Latest, ${dateText(data.latest.date, dayMonth)}`, data.latest.kg.toFixed(1), "kg"),
    stat("7-day average", data.average_kg.toFixed(1), "kg"),
    data.four_weeks ? stat("Over 4 weeks", change(data.four_weeks.change_kg)) : null,
    data.start ? stat(`Since ${dateText(data.start.date, { ...dayMonth, year: "numeric" })}`, change(data.start.change_kg)) : null,
  );
  facts.classList.add("wide");
  const parts = [facts];
  if (data.readings.length > 1) parts.push(weightChart(data.readings), el("p", "The averages are exponential, like fitness and fatigue: the latest days count most.", "muted"));
  parts.push(table(["Week from", "Average", "Change"], data.weeks.map((w) => [dateText(w.start_date, dayMonth), `${w.kg.toFixed(1)} kg`, w.change_kg === null ? "" : change(w.change_kg)]), [1, 2]));
  const out = outLink(link);
  if (out) parts.push(out);
  return parts;
}

// Food and weight over time: today against the goal, every week as a fold, and the weight as a chart and in weekly averages.
function nutritionPage(data, ctx) {
  const box = el("div", null, "card-body nutrition");
  box.append(head("Nutrition"));

  box.append(el("h4", "Today"));
  const { totals, against, date } = data.today;
  const now = strip(
    stat("Calories", number(totals.kcal), against ? `/ ${number(against.kcal.target)} kcal` : "kcal"),
    ...[["Carbs", "carbs_g"], ["Protein", "protein_g"], ["Fat", "fat_g"]].map(([label, key]) => stat(label, grams(totals[key]), against ? `/ ${against[key].target} g` : "g")),
  );
  now.classList.add("wide");
  box.append(now);
  if (against) box.append(meter(totals.kcal, against.kcal.target));
  if (!data.today.logged) box.append(el("p", "Nothing logged yet today. Tell your coach what you ate, or send a photo of a label or a plate.", "muted"));
  for (const problem of data.today.problems) box.append(el("p", problem, "muted"));

  box.append(el("h4", "Daily goal"));
  if (data.goal) {
    box.append(el("p", `${number(Math.round(data.goal.kcal))} kcal`, "lead"), el("p", `${macros(data.goal)}. Since ${dateText(data.goal.date, { ...dayMonth, year: "numeric" })}: ${data.goal.reason}`, "sub"));
  } else box.append(el("p", "No goal yet. Ask your coach to propose one; it is set once you agree.", "muted"));
  if (data.goals.length > 1 || (data.goals.length && !data.goal)) {
    const fold = el("details");
    fold.append(el("summary", `All goals (${data.goals.length})`));
    const list = el("ul");
    for (const goal of data.goals) list.append(el("li", `From ${dateText(goal.date, { ...dayMonth, year: "numeric" })}: ${number(Math.round(goal.kcal))} kcal, ${macros(goal)}. ${goal.reason}`));
    fold.append(list);
    box.append(fold);
  }

  box.append(el("h4", "Daily calories"));
  const weeks = el("div", null, "weeks");
  for (const item of data.weeks) weeks.append(caloriesWeek(item, date, ctx));
  box.append(weeks, el("p", "Averages are over the days with food logged, without today.", "muted"));

  box.append(el("h4", "Weight"), ...weight(data.weight, data.link));
  return box;
}

// One day in one place: the coach's morning status, what the athlete reported, what was planned and done.
function day(data, ctx) {
  const box = el("div", null, "card-body day");
  const title = head(data.is_today ? "Today" : dateText(data.date, { weekday: "long" }), dateText(data.date, { weekday: "long", day: "numeric", month: "long", year: "numeric" }));
  box.append(title);

  box.append(el("h4", "Morning status"));
  if (data.coach.length) for (const said of data.coach) box.append(markdown(said.text));
  else box.append(el("p", data.is_today ? "No morning status yet. Ask your coach to turn on the morning brief to get one every day." : "No morning status that day.", "muted"));

  box.append(el("h4", "What you reported"));
  if (data.checkins) box.append(markdown(data.checkins));
  if (data.wellness_comments) box.append(el("p", data.wellness_comments));
  if (!data.checkins && !data.wellness_comments) box.append(el("p", "Nothing yet. Tell your coach how you woke up or how a workout felt, and it is kept here.", "muted"));

  const measured = Object.entries(data.wellness);
  if (measured.length) {
    box.append(el("h4", "Measured"));
    box.append(strip(...measured.map(([key, value]) => stat(WELLNESS[key]?.[0] || key, String(Number(Number(value).toFixed(1))), WELLNESS[key]?.[1]))));
  }

  box.append(el("h4", "Training"));
  const list = el("div", null, "rows");
  for (const item of data.sessions) list.append(sessionRow(item, ctx));
  for (const done of data.activities) {
    if (done.planned) {
      if (done.athlete_note) list.append(markdown(done.athlete_note));
      continue;  // its session row above opens it
    }
    const row = el("button", null, "row unplanned");
    row.type = "button";
    const left = el("span", null, "row-main");
    left.append(el("span", done.name || SPORT[done.sport] || "Activity", "row-title"));
    const meta = el("span", null, "row-meta");
    meta.append(el("span", activityLine(done)), chip("Not in the plan"));
    row.append(left, meta);
    row.addEventListener("click", () => ctx.peek("activity", { key: done.key }));
    list.append(row);
    if (done.athlete_note) list.append(markdown(done.athlete_note));
  }
  if (!list.childElementCount) list.append(el("p", "Rest day: nothing planned, nothing recorded.", "muted"));
  box.append(list);

  box.append(el("h4", "Nutrition"), ...nutrition(data.nutrition));

  const nav = el("div", null, "actions day-nav");
  const go = (label, date) => {
    const button = el("button", label, "quiet");
    button.type = "button";
    button.addEventListener("click", () => ctx.peek("day", { date }));
    return button;
  };
  nav.append(go("← Day before", data.previous));
  if (data.next) nav.append(go("Day after →", data.next));
  const link = outLink(data.link);
  if (link) nav.append(link);
  box.append(nav);
  return box;
}

function paces(p) {
  const list = el("dl", null, "paces");
  for (const [name, value] of [["Easy", p.easy], ["Marathon", p.marathon], ["Threshold", p.threshold], ["Interval", p.interval], ["Repetition", p.repetition], ["Race", p.race_pace]]) {
    if (!value) continue;
    const item = el("div");
    item.append(el("dt", name), el("dd", value));
    list.append(item);
  }
  return list;
}

function plan(data, ctx) {
  const box = el("div", null, "card-body plan");
  box.append(head(data.goal));
  const current = data.all_weeks.find((w) => w.current);
  const facts = strip(
    stat("Race day", dateText(data.race_date, { day: "numeric", month: "short", year: "numeric" })),
    stat("To go", data.days_to_go >= 0 ? String(data.days_to_go) : "Done", data.days_to_go >= 0 ? "days" : ""),
    data.goal_time ? stat("Goal", data.goal_time) : null,
    current ? stat("Week", String(current.week_number), `of ${data.weeks}`) : null,
  );
  facts.classList.add("wide");
  box.append(facts);

  box.append(el("h4", "Phases"));
  const phases = el("ol", null, "phase-list");
  for (const p of data.phases) {
    const item = el("li", null, p.current ? "current" : p.past ? "past" : "");
    item.append(el("strong", capital(p.phase)), el("span", capital(weeksText(p))), el("span", dayRange(p.start_date, p.end_date)), el("span", `${p.planned_km} km`, "num"));
    if (p.current) item.append(chip("Now", "accent"));
    phases.append(item);
  }
  box.append(phases);

  box.append(el("h4", "Reference paces"), paces(data.paces));

  if (data.summary || data.warnings?.length) {
    const about = el("details");
    about.append(el("summary", "About this plan"));
    if (data.summary) about.append(el("p", data.summary));
    if (data.warnings?.length) {
      const notes = el("ul", null, "plain-notes");
      for (const warning of data.warnings) notes.append(el("li", warning));
      about.append(notes);
    }
    box.append(about);
  }

  box.append(el("h4", `All ${data.all_weeks.length} weeks`));
  box.append(allWeeks(data.all_weeks, data.phases, ctx));
  if (data.versions?.length > 1) {
    const fold = el("details");
    fold.append(el("summary", `Plan history (${data.versions.length})`));
    const list = el("ul");
    for (const version of data.versions) list.append(el("li", `${timeText(version.at)}: ${version.message}`));
    fold.append(list);
    box.append(fold);
  }
  return box;
}

function brief(s) {
  return `${s.day} ${dateText(s.date, { day: "numeric", month: "short" })}: ${s.title}${amount(s) ? ` (${amount(s)})` : ""}`;
}

function diffEntry(entry) {
  const row = el("div", null, `diff ${entry.kind}`);
  const [label, tone] = KIND[entry.kind];
  row.append(chip(label, tone));
  const text = el("div", null, "diff-text");
  if (entry.kind === "added") text.append(el("p", brief(entry.after)));
  else if (entry.kind === "removed") text.append(el("p", brief(entry.before), "struck"));
  else {
    text.append(el("p", brief(entry.before), "struck"));
    text.append(el("p", brief(entry.after)));
  }
  row.append(text);
  return row;
}

function proposal(data, ctx) {
  const box = el("div", null, "card-body proposal");
  const title = head(data.kind === "new_plan" ? "A new plan, for your approval" : "A plan change, for your approval", `${data.author === "analyst" ? "Built by the analyst" : "From your coach"} · ${timeText(data.created_at)}`);
  box.append(title);
  box.append(markdown(data.rationale));
  if (data.plan) {
    box.append(el("p", `${data.plan.goal} · race ${dateText(data.plan.race_date)} · ${data.plan.weeks} weeks`, "lead"));
    if (data.plan.summary) box.append(el("p", data.plan.summary));
    box.append(paces(data.plan.paces));
  }
  for (const warning of data.warnings) box.append(el("p", `To weigh: ${warning}`, "notice"));
  const fold = el("details");
  const count = data.diff.reduce((n, w) => n + w.entries.length, 0);
  fold.open = data.kind !== "new_plan" && count <= 12;
  fold.append(el("summary", data.kind === "new_plan" ? `All ${data.diff.length} weeks` : `${count} change${count === 1 ? "" : "s"} in ${data.diff.length} week${data.diff.length === 1 ? "" : "s"}`));
  for (const w of data.diff) {
    const volumeNote = w.planned_km_before !== null && w.planned_km_before !== w.planned_km_after ? ` · ${w.planned_km_before} → ${w.planned_km_after} km` : ` · ${w.planned_km_after} km`;
    fold.append(el("h4", `Week ${w.week_number} · ${w.phase} · from ${dateText(w.start_date)}${volumeNote}`));
    for (const entry of w.entries) fold.append(diffEntry(entry));
  }
  box.append(fold);
  if (data.status === "pending") {
    const actions = el("div", null, "actions");
    const approve = el("button", "Approve", "primary");
    const reject = el("button", "Reject");
    const note = el("input");
    note.placeholder = "Why not? (optional, goes to your coach)";
    note.hidden = true;
    note.setAttribute("aria-label", "Why you reject this");
    const status = el("p", "", "muted");
    approve.type = reject.type = "button";
    const act = async (path, body) => {
      approve.disabled = reject.disabled = true;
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
      if (note.hidden) { note.hidden = false; note.focus(); reject.textContent = "Confirm reject"; return; }
      act("reject", { note: note.value });
    });
    actions.append(approve, reject);
    box.append(actions, note, status, el("p", "Nothing changes unless you approve.", "muted"));
  } else {
    const tone = { approved: "good", rejected: "critical", stale: "" }[data.status] || "";
    const line = el("p");
    line.append(chip({ approved: "Approved", rejected: "Rejected", stale: "Out of date" }[data.status] || data.status, tone));
    if (data.decided_at) line.append(` ${timeText(data.decided_at)}`);
    box.append(line);
    if (data.decision_note) box.append(el("p", data.decision_note, "muted"));
  }
  return box;
}

function report(data) {
  const box = el("div", null, "card-body");
  box.append(head("Analyst report"));
  const fold = el("details");
  fold.open = true;
  fold.append(el("summary", "Read the report"));
  fold.append(markdown(data.markdown, { imageBase: `reports/${data.id}`, headings: true }));
  box.append(fold);
  if (data.files.length) box.append(el("p", `With it: ${data.files.join(", ")}`, "muted"));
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
