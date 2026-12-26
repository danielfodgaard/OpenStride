// The page: one stream to read, one box to write in. It draws what the server sends and computes nothing.
import { LIVE, known, renderCard } from "./cards.js";
import { chip, dateText, el, timeText } from "./format.js";
import { markdown } from "./md.js";

const $ = (id) => document.getElementById(id);
const events = $("events"), live = $("live"), scroller = $("scroller"), peek = $("peek");
const state = { first: null, last: 0, cleared: 0, busy: false, files: [], liveCards: new Map(), source: null, retry: 1000, typing: null, loading: false };

// --- talking to the server ---------------------------------------------------------------------
async function api(path, options = {}) {
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error("The server can't be reached.");
  }
  if (response.status === 401) { location.href = "/login"; throw new Error("Log in again."); }
  let body = null;
  try { body = await response.json(); } catch { /* no body */ }
  if (!response.ok) throw new Error(body?.detail || body?.error || `The server answered ${response.status}.`);
  return body;
}

const post = (path, body) => api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });

function toast(text) {
  const node = el("div", text, "toast");
  $("toasts").append(node);
  setTimeout(() => node.remove(), 5000);
}

// --- cards -------------------------------------------------------------------------------------
const ctx = {
  post,
  send: (text) => sendMessage(text),
  refresh: () => { refreshLive(); loadGlance(); },
  peek: async (type, args) => {
    if (!peek.open) sheet(el("p", "Loading…", "muted"));
    try {
      sheet(renderCard(type, await api(`/api/card?type=${type}&args=${encodeURIComponent(JSON.stringify(args || {}))}`), ctx));
    } catch (error) {
      sheet(el("p", error.message, "card-head"));
    }
  },
};

// What a tap opens: one sheet over the conversation.
function sheet(content, page = "") {
  const close = el("button", null, "close");
  close.type = "button";
  close.innerHTML = '<svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><path d="M3 3l10 10M13 3L3 13"/></svg>';
  close.setAttribute("aria-label", "Close");
  close.addEventListener("click", () => peek.close());
  const same = page && peek.dataset.page === page;
  peek.dataset.page = page;
  peek.replaceChildren(close, content);
  if (!peek.open) peek.showModal();
  if (!same) peek.scrollTop = 0;
}
peek.addEventListener("click", (event) => { if (event.target === peek) peek.close(); });

async function fillCard(box, type, args, data) {
  try {
    const built = data || await api(`/api/card?type=${type}&args=${encodeURIComponent(JSON.stringify(args || {}))}`);
    keep(() => box.replaceChildren(renderCard(type, built, ctx)));
  } catch (error) {
    if (!box.childElementCount || box.firstElementChild.classList.contains("muted")) box.replaceChildren(el("p", error.message, "muted"));
  }
}

function cardEvent(event, type, args, data) {
  const box = el("section", null, `card card-${type}`);
  box.append(el("p", "Loading…", "muted"));
  fillCard(box, type, args, data);
  if (LIVE.has(type) && !data) state.liveCards.set(event.id, { box, type, args });
  return box;
}

function refreshLive() {
  for (const { box, type, args } of state.liveCards.values()) if (box.isConnected) fillCard(box, type, args);
}

// --- the stream --------------------------------------------------------------------------------
function renderEvent(event) {
  if (event.type === "message") {
    const row = el("div", null, `message ${event.role}`);
    if (event.role === "coach" && event.origin && !["athlete", "system"].includes(event.origin)) row.append(el("p", `${event.origin.replaceAll("_", " ")} · ${timeText(event.at)}`, "origin"));
    row.append(event.role === "coach" ? markdown(event.text) : el("p", event.text));
    for (const name of event.attachments || []) row.append(chip(name));
    return row;
  }
  if (event.type === "card") return known(event.card) ? cardEvent(event, event.card, event.args, event.data) : null;
  if (event.type === "proposal") return cardEvent(event, "proposal", { id: event.proposal_id });
  if (event.type === "notice") return el("p", event.text, `stream-note ${event.level || ""}`);
  if (event.type === "turn" && event.state === "failed") return el("p", event.error || "That turn failed.", "stream-note warning");
  if (event.type === "turn" && event.state === "stopped") return el("p", "Stopped.", "stream-note");
  return null;
}

// The end of the conversation is scroll position 0 and what is above it is negative, so at the end there is nothing to
// do: the browser stays there. For a reader further up, `keep` makes a change without moving what they are looking at.
function toEnd() {
  scroller.scrollTop = 0;
}

function keep(change, fixed = null) {
  if (!fixed && scroller.scrollTop < -24) {
    const top = scroller.getBoundingClientRect().top;
    fixed = [...events.children].find((node) => node.getBoundingClientRect().bottom > top);
  }
  const before = fixed?.getBoundingClientRect().top;
  change();
  if (fixed?.isConnected) scroller.scrollTop += fixed.getBoundingClientRect().top - before;
}

scroller.addEventListener("click", (event) => {  // a fold opens downward from where it was tapped
  const summary = event.target.closest("summary");
  if (!summary) return;
  event.preventDefault();
  keep(() => { summary.parentElement.open = !summary.parentElement.open; }, summary);
});

// On an iPhone the keyboard covers the page instead of making it smaller; this gives the page the part that is left.
window.visualViewport?.addEventListener("resize", () => {
  const { height, scale } = window.visualViewport;
  if (scale === 1 && window.innerHeight - height > 80) {
    document.documentElement.style.setProperty("--height", `${height}px`);
    if (!peek.open) window.scrollTo(0, 0);
  } else document.documentElement.style.removeProperty("--height");
});

function addEvent(event, { prepend = false } = {}) {
  if (event.id && !prepend) {
    if (event.id <= state.last) return;
    state.last = event.id;
  }
  if (event.id && (state.first === null || event.id < state.first)) state.first = event.id;
  const node = renderEvent(event);
  if (!node) return;
  node.dataset.id = event.id || "";
  if (prepend) events.prepend(node);
  else keep(() => events.append(node));
}

async function loadHistory() {
  const data = await api("/api/stream?limit=80");
  events.replaceChildren();
  state.last = 0;
  state.first = null;
  state.cleared = data.cleared || 0;
  for (const event of data.events) addEvent(event);
  setBusy(data.busy);
  if (!data.events.length) events.append(emptyState());
  toEnd();
  loadEarlier();
}

function emptyState() {
  const box = el("section", null, "card card-welcome");
  box.append(el("h3", "Welcome to OpenStride"));
  box.append(el("p", "Tell your coach about your next race and how you train, or ask about a run."));
  const actions = el("div", null, "actions");
  for (const text of ["I want to train for a race", "What do you know about my training so far?"]) {
    const button = el("button", text);
    button.type = "button";
    button.addEventListener("click", () => sendMessage(text));
    actions.append(button);
  }
  box.append(actions);
  return box;
}

// Older messages come in as the reader nears the top.
async function loadEarlier() {
  const above = scroller.scrollHeight - scroller.clientHeight + scroller.scrollTop;
  if (state.loading || above > 800 || !(state.first > state.cleared + 1)) return;
  state.loading = true;
  try {
    const data = await api(`/api/stream?limit=80&before=${state.first}`);
    if (!data.events.length) state.first = 0;
    for (const event of data.events.reverse()) addEvent(event, { prepend: true });
  } catch { /* the next scroll tries again */ }
  state.loading = false;
}
scroller.addEventListener("scroll", loadEarlier, { passive: true });

// The reply as it is written, and what the wait is for.
function setBusy(busy) {
  state.busy = busy;
  $("stop").hidden = !busy;
  $("send").hidden = busy;
  if (busy) showTyping("Working…");
  else clearTyping();
}

function showTyping(status, text) {
  keep(() => {
    if (!state.typing) {
      live.hidden = false;
      const reply = el("div", null, "message coach streaming");
      const line = el("p", "", "status");
      live.replaceChildren(reply, line);
      state.typing = { text: reply, line, raw: "" };
    }
    if (status) state.typing.line.textContent = status;
    if (text !== undefined) state.typing.text.textContent = text;
  });
}

function clearTyping() {
  state.typing = null;
  keep(() => { live.hidden = true; live.replaceChildren(); });
}

function connect() {
  const source = new EventSource("/api/events");
  state.source = source;
  source.addEventListener("open", async () => {
    state.retry = 1000;
    try {  // whatever was missed while the connection was down
      const data = await api(`/api/stream?after=${state.last}&limit=500`);
      if ((data.cleared || 0) !== state.cleared) { await loadHistory(); return; }  // cleared while this page was away
      events.querySelector(".card-welcome")?.remove();
      for (const event of data.events) addEvent(event);
      setBusy(data.busy);
    } catch { /* the next open tries again */ }
  });
  const on = (name, handler) => source.addEventListener(name, (message) => handler(JSON.parse(message.data)));
  for (const kind of ["message", "card", "proposal", "notice"]) {
    on(kind, (event) => {
      events.querySelector(".card-welcome")?.remove();
      if (kind === "message" && event.role === "coach" && state.typing) { state.typing.raw = ""; showTyping("", ""); }
      addEvent(event);
    });
  }
  on("turn", (event) => {
    if (event.state === "started") setBusy(true);
    else { addEvent(event); clearTyping(); }
  });
  on("clear", () => loadHistory().catch(() => {}));
  on("busy", (event) => setBusy(event.busy));
  on("status", (event) => showTyping(event.text));
  on("delta", (event) => {
    showTyping();
    state.typing.raw += event.text;
    showTyping("", state.typing.raw.trim() === "SILENT" ? "" : state.typing.raw.trimStart());
  });
  on("reset", () => { if (state.typing) { state.typing.raw = ""; showTyping("", ""); } });
  on("plan_changed", () => ctx.refresh());
  on("data_changed", () => { ctx.refresh(); if (peek.open && peek.dataset.page === "data") openData(); });
  source.addEventListener("error", () => {
    source.close();
    setTimeout(connect, state.retry);
    state.retry = Math.min(state.retry * 2, 30000);
  });
}

// --- the composer ------------------------------------------------------------------------------
const message = $("message");

function grow() {
  message.style.height = "auto";
  message.style.height = `${Math.min(message.scrollHeight, 200)}px`;
}

function showAttachments() {
  const box = $("attachments");
  box.hidden = !state.files.length;
  box.replaceChildren(...state.files.map((file, index) => {
    const item = chip(`${file.name} ×`);
    item.role = "button";
    item.tabIndex = 0;
    item.title = "Remove";
    item.addEventListener("click", () => { state.files.splice(index, 1); showAttachments(); });
    return item;
  }));
}

async function sendMessage(text) {
  const body = new FormData();
  body.append("text", text || "");
  for (const file of state.files) body.append("files", file);
  const sent = state.files;
  state.files = [];
  showAttachments();
  try {
    await api("/api/messages", { method: "POST", body });
    setBusy(true);
    toEnd();
    return true;
  } catch (error) {
    state.files = sent;
    showAttachments();
    toast(error.message);
    return false;
  }
}

$("composer").addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = message.value.trim();
  if (!text && !state.files.length) return;
  message.value = "";
  grow();
  if (!(await sendMessage(text))) { message.value = text; grow(); }
});
message.addEventListener("input", grow);
message.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing && window.matchMedia("(pointer: fine)").matches) {
    event.preventDefault();
    $("composer").requestSubmit();
  }
});
$("attach").addEventListener("click", () => $("file-input").click());
$("file-input").addEventListener("change", (event) => {
  state.files.push(...event.target.files);
  event.target.value = "";
  showAttachments();
});
document.addEventListener("dragover", (event) => event.preventDefault());
document.addEventListener("drop", (event) => {
  event.preventDefault();
  if (event.dataTransfer?.files?.length) { state.files.push(...event.dataTransfer.files); showAttachments(); }
});
$("stop").addEventListener("click", () => post("/api/turn/stop").catch((error) => toast(error.message)));

// --- the glance header -------------------------------------------------------------------------
function tile(value, sub, onClick, look = "") {
  const button = el("button", null, `tile ${look}`.trim());
  button.type = "button";
  button.append(el("span", value, "v"), el("span", sub, "s"));
  button.addEventListener("click", onClick);
  return button;
}

async function loadGlance() {
  let data;
  try { data = await api("/api/glance?page=2"); } catch { return; }
  const next = data.next_session, form = data.form, waiting = data.pending_proposals || [];
  const openDay = () => ctx.peek("day", { date: "today" });
  const tiles = [];
  if (waiting.length) tiles.push(tile("Plan change", "to approve", () => ctx.peek("proposal", { id: waiting[0] }), "waiting"));
  else if (next) tiles.push(tile(next.title, next.date === data.today ? "Today" : dateText(next.date), () => ctx.peek("session", { id: next.id })));
  tiles.push(form ? tile(String(form.value).replace("-", "−"), "Form", openDay, "form") : tile("Today", "", openDay));  // both open the day
  $("plan-button").hidden = !data.has_plan;
  $("glance").replaceChildren(...tiles);
}

// --- the data page: read-only, for trust, and the few things that are not a conversation -------
const TIER = { gated: "Changes only when you approve a proposal", recorded: "Written by the sync", server: "Written by the app", authored: "Written by your coach" };

function button(label, onClick, look = "") {
  const node = el("button", label, look);
  node.type = "button";
  node.addEventListener("click", onClick);
  return node;
}

function changes(name, log) {
  const fold = el("details"), list = el("ul", null, "plain notes");
  fold.append(el("summary", name), list);
  for (const entry of log) list.append(el("li", `${timeText(entry.at)}: ${entry.message}`));
  return fold;
}

async function openFile(path) {
  const data = await api(`/api/file?path=${encodeURIComponent(path)}`);
  const view = el("div", null, "card-body");
  const title = el("div", null, "card-head");
  title.append(el("h3", data.path), el("p", TIER[data.tier] || "", "muted"));
  view.append(title);
  if (data.image) {
    const image = el("img");
    image.src = `/api/raw?path=${encodeURIComponent(data.path)}`;
    image.alt = data.path;
    view.append(image);
  } else if (data.path.endsWith(".md")) {
    view.append(markdown(data.text, { headings: true, imageBase: data.path.split("/").slice(0, -1).join("/") }));
  } else {
    let text = data.text;
    if (data.path.endsWith(".json")) { try { text = JSON.stringify(JSON.parse(text), null, 1); } catch { /* as it is */ } }
    view.append(el("pre", text));
  }
  if (data.truncated) view.append(el("p", "The file is longer; this is its start.", "muted"));
  if (data.log?.length) view.append(changes("History", data.log));
  const actions = el("div", null, "actions");
  actions.append(button("Back", () => showData()));
  view.append(actions);
  sheet(view);
}

// The food bank: every food the coach has kept, under the athlete's own names for it.
function foodBank(bank) {
  const fold = el("details");
  fold.open = true;
  const summary = el("summary", "Food bank");
  if (bank.foods?.length) summary.append(el("span", "per 100 g", "muted"));
  fold.append(summary);
  if (bank.error) fold.append(el("p", bank.error, "notice"));
  else if (!bank.foods.length) fold.append(el("p", "No foods yet.", "muted"));
  else {
    const list = el("ul", null, "plain foods");
    for (const food of bank.foods) {
      const item = el("li");
      const [name, ...others] = food.names;
      item.append(el("strong", name), el("span", `${Math.round(food.kcal)} kcal · ${food.carbs_g} g carbs · ${food.protein_g} g protein · ${food.fat_g} g fat`));
      const more = [others.length ? `also ${others.join(", ")}` : "", food.piece_g ? `one is ${food.piece_g} g` : "", food.note].filter(Boolean).join(" · ");
      if (more) item.append(el("span", more, "muted"));
      list.append(item);
    }
    fold.append(list);
  }
  return fold;
}

function fileFolds(files) {
  const all = el("details"), folds = el("div", null, "folds");
  all.append(el("summary", "Files"), folds);
  const groups = new Map();
  for (const file of files) {
    const top = file.path.includes("/") ? file.path.split("/")[0] : "";
    if (!groups.has(top)) groups.set(top, []);
    groups.get(top).push(file);
  }
  for (const [name, inside] of groups) {
    const fold = el("details"), list = el("ul", null, "plain");
    const summary = el("summary", name || "other");
    summary.append(el("span", String(inside.length), "muted"));
    fold.append(summary, list);
    for (const file of inside.slice(-200).reverse()) {
      const item = el("li");
      item.append(button(file.path.split("/").slice(name ? 1 : 0).join("/"), () => openFile(file.path).catch((error) => toast(error.message)), "link"));
      list.append(item);
    }
    folds.append(fold);
  }
  return all;
}

async function openData() {
  const [status, listing, log, bank] = await Promise.all([
    api("/api/status"), api("/api/files"), api("/api/log?limit=15"), api("/api/foods").catch((error) => ({ error: error.message })),
  ]);
  const { provider, usage } = status;
  const box = el("div", null, "card-body");
  const head = el("div", null, "card-head");
  head.append(el("h3", "Data"));
  head.append(el("p", provider.connected ? `${provider.name}${provider.last_sync_at ? `, synced ${timeText(provider.last_sync_at)}` : ""}` : "No provider connected yet (see docs/SETUP.md)", "muted"));
  head.append(el("p", `$${usage.cost_usd.toFixed(2)}${usage.monthly_cap_usd ? ` of $${usage.monthly_cap_usd}` : ""} this month`, "muted"));
  box.append(head);
  if (provider.error) box.append(el("p", `Last sync failed: ${provider.error}`, "notice"));
  if (status.sandbox === "off") head.append(el("p", "Shell sandbox off (see docs/SETUP.md)", "muted"));

  const actions = el("div", null, "actions grid");
  if (provider.connected) {
    actions.append(button("Sync now", async (event) => {
      event.target.disabled = true;
      try { const result = await post("/api/sync"); toast(`Synced: ${result.new.length} new, ${result.updated.length} updated.`); } catch (error) { toast(error.message); }
      showData();
    }));
  }
  const backup = el("a", "Download backup", "button");
  backup.href = "/api/backup";
  actions.append(backup, button(isDark() ? "Light mode" : "Dark mode", () => { setTheme(isDark() ? "light" : "dark"); showData(); }), button("Clear conversation", askToClear));

  const folds = el("div", null, "folds");
  folds.append(foodBank(bank), fileFolds(listing.files), changes("Latest changes", log.log));
  box.append(actions, folds, el("p", `OpenStride ${status.version}`, "muted"));
  sheet(box, "data");
}

const showData = () => openData().catch((error) => sheet(el("p", error.message, "card-head")));
$("data-button").addEventListener("click", showData);
$("plan-button").addEventListener("click", () => ctx.peek("plan", {}));
$("nutrition-button").addEventListener("click", () => ctx.peek("nutrition", {}));

// Starting over: the coach saves what matters first, then the page empties. Nothing in the data is removed.
function askToClear() {
  const box = el("div", null, "card-body"), head = el("div", null, "card-head"), actions = el("div", null, "actions");
  head.append(el("h3", "Clear the conversation?"));
  actions.append(button("Clear", async (event) => {
    event.target.disabled = true;
    try { await post("/api/conversation/clear"); setBusy(true); } catch (error) { toast(error.message); }
    peek.close();
  }, "primary"), button("Cancel", () => peek.close()));
  box.append(head, el("p", "Your coach saves its notes first. Your plan and data stay."), actions);
  sheet(box);
}

// --- theme, start --------------------------------------------------------------
const isDark = () => (document.documentElement.dataset.theme || (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light")) === "dark";
const colorBrowser = () => { document.querySelector('meta[name="theme-color"]').content = isDark() ? "#161f25" : "#ffffff"; };

function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  try { localStorage.setItem("openstride:theme", theme); } catch { /* private mode */ }
  colorBrowser();
}
colorBrowser();

loadHistory().catch((error) => events.replaceChildren(el("p", error.message, "notice"))).finally(connect);
loadGlance();
