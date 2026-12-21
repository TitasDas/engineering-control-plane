const $ = (s, r = document) => r.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const api = (u, o) => fetch(u, o).then(r => r.ok ? r.json() : r.json().then(e => Promise.reject(e)));
const post = (u, b) => api(u, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b) });

const TABS = [["today", "Today"], ["tasks", "Tasks"], ["inbox", "Inbox"], ["work", "Work"], ["board", "Board"], ["learning", "Learning"]];
let tab = location.hash.slice(1) || "today";
let picked = null, state = {};
// The org is the frame everything else is read through: it survives a reload, and it can be linked
// to, so a bookmark can open straight into one organisation.
let org = new URLSearchParams(location.search).get("org") ?? localStorage.getItem("ecp.org") ?? "";

function ago(iso) {
  const m = Math.floor((Date.now() - new Date(iso)) / 60000);
  if (m < 60) return `${Math.max(m, 0)}m`;
  if (m < 1440) return `${Math.floor(m / 60)}h`;
  return `${Math.floor(m / 1440)}d`;
}
const VERDICT = { done: "done", done_with_caveats: "caveats", blocked: "blocked", needs_decision: "decision" };

// Small line icons, drawn here so the app needs no icon font and no network.
const ICONS = {
  check: '<path d="M3 8.5l3.2 3.2L13 5"/>',
  alert: '<path d="M8 3v6.2"/><path d="M8 12.6v.4"/>',
  stop: '<rect x="4" y="4" width="8" height="8" rx="1.5"/>',
  question: '<path d="M5.4 6.1a2.6 2.6 0 1 1 3.8 2.3c-.8.4-1.2.9-1.2 1.8"/><path d="M8 12.7v.3"/>',
  neq: '<path d="M3 6h10M3 10h10M10.5 3l-5 10"/>',
  right: '<path d="M3 8h10M9 4l4 4-4 4"/>',
  left: '<path d="M13 8H3M7 4L3 8l4 4"/>',
  up: '<path d="M8 13V3M4 7l4-4 4 4"/>',
  down: '<path d="M8 3v10M4 9l4 4 4-4"/>',
  x: '<path d="M4 4l8 8M12 4l-8 8"/>',
  undo: '<path d="M4 7h5.5a3 3 0 0 1 0 6H6"/><path d="M6.5 4.5L4 7l2.5 2.5"/>',
  plus: '<path d="M8 3v10M3 8h10"/>',
  sync: '<path d="M13 8a5 5 0 0 1-8.8 3.2M3 8a5 5 0 0 1 8.8-3.2"/><path d="M12.2 2v3h-3M3.8 14v-3h3"/>',
  theme: '<circle cx="8" cy="8" r="5.2"/><path d="M8 2.8v10.4a5.2 5.2 0 0 0 0-10.4z" fill="currentColor" stroke="none"/>',
};
const icon = n => `<svg class="ic" viewBox="0 0 16 16" aria-hidden="true" focusable="false">${ICONS[n]}</svg>`;
// A status is never colour alone: each one carries its own icon and its word.
const badge = (tone, ic, label) => `<span class="badge ${tone}">${icon(ic)}${esc(label)}</span>`;
const VERDICT_BADGE = { done: ["ok", "check"], done_with_caveats: ["warn", "alert"], blocked: ["bad", "stop"], needs_decision: ["warn", "question"] };
const verdictBadge = v => badge(...(VERDICT_BADGE[v] || ["", "question"]), VERDICT[v] || v);
const dot = `<span class="dot" aria-hidden="true">·</span>`;

function toast(msg) {
  const el = document.createElement("div"); el.className = "toast"; el.setAttribute("role", "status"); el.textContent = msg;
  document.body.appendChild(el); setTimeout(() => el.remove(), 2600);
}
async function copy(text, what) {
  try { await navigator.clipboard.writeText(text); toast(`${what} copied. Paste it yourself.`); }
  catch { toast("Select the text and copy it."); }
}

function nav() {
  $("#nav").innerHTML = TABS.map(([k, label]) => {
    const n = k === "inbox" ? (state.inbox || []).length
      : k === "tasks" ? (state.tasks || []).length
        : k === "board" ? (state.today?.task_counts?.doing || 0)
        : k === "today" ? (state.today?.reports_waiting || []).length + (state.today?.approvals_waiting || []).length : 0;
    const you = k === "inbox" || k === "today";      // these two count things waiting on me
    return `<button data-tab="${k}" class="${k === tab ? "on" : ""}" ${k === tab ? 'aria-current="page"' : ""}>${label}${n ? `<span class="n ${you ? "you" : ""}">${n}</span>` : ""}</button>`;
  }).join("");
  $("#nav").querySelectorAll("button").forEach(b => b.onclick = () => { tab = b.dataset.tab; picked = null; location.hash = tab; render(); });
}

const q = extra => {
  const p = new URLSearchParams(extra || {});
  if (org) p.set("org", org);
  const s = p.toString();
  return s ? `?${s}` : "";
};

async function load() {
  const [today, inbox, work, tasks, sources, board, learning] = await Promise.all([
    api(`/api/today${q()}`), api("/api/inbox"), api(`/api/work${q()}`),
    api(`/api/tasks${q({ state: taskFilter.state })}`), api("/api/sources"), api(`/api/board${q()}`),
    api("/api/learning").catch(() => [])]);
  state = { today, inbox, work, tasks, sources, board, learning };
}

function orgbar() {
  const orgs = state.today?.orgs || [];
  const total = orgs.reduce((n, o) => n + o.open, 0);
  const btn = (id, name, kind, n, stale) => `<button data-org="${id}" class="${org === id ? "on " + kind : ""}" aria-pressed="${org === id}" ${stale ? `title="${stale} open three weeks or more"` : ""}>
      <span class="k ${kind}" ${kind === "all" ? "" : `title="${kind}"`}></span><span class="nm">${esc(name)}</span><span class="c ${stale ? "warn" : ""}">${n}</span></button>`;
  $("#orgbar").innerHTML = btn("", "All", "all", total, 0) +
    orgs.filter(o => o.open || o.id !== "unassigned").map(o => btn(o.id, o.name, o.kind, o.open, o.stale)).join("");
  $("#orgbar").querySelectorAll("button").forEach(b => b.onclick = () => {
    org = b.dataset.org;
    localStorage.setItem("ecp.org", org);
    const url = new URL(location.href);
    org ? url.searchParams.set("org", org) : url.searchParams.delete("org");
    history.replaceState(null, "", url);
    picked = null;
    render();
  });
}

const KIND_LABEL = {
  review: "Someone is waiting on my review", ticket: "Assigned to me in the tracker",
  next_action: "Next action I said I would take", waiting_for: "Waiting on something",
  todo: "On my list", question: "A question to answer",
};
const SOURCE_LABEL = { notes: "notes", github: "github", jira: "jira", slack: "slack", ecp: "ecp" };

function ageClass(d) { return d >= 21 ? "old" : d >= 7 ? "mid" : "new"; }
const ageTitle = d => d >= 21 ? `title="Open ${d} days, three weeks or more"` : `title="Open ${d} day${d === 1 ? "" : "s"}"`;
const workTag = id => `<span class="tag ref">${esc(id)}</span>`;
function orgName(id) { return (state.today?.orgs || []).find(o => o.id === id)?.name || id; }

function taskRow(t, showProject = true) {
  return `<div class="row task" data-task="${t.id}">
    <span class="age ${ageClass(t.age_days)}" ${ageTitle(t.age_days)}>${t.age_days}d</span>
    <span><span class="ttl">${t.url ? `<a href="${esc(t.url)}" target="_blank" rel="noopener">${esc(t.text)}</a>` : esc(t.text)}</span>
      <span class="sub2">${[org ? "" : esc(orgName(t.org)), esc(SOURCE_LABEL[t.source] || t.source), showProject && t.project ? esc(t.project) : "", t.work_id ? workTag(t.work_id) : ""].filter(Boolean).join(dot)}</span></span>
    <span class="rowacts">${t.state === "open"
      ? `<button class="btn small ghost" data-done="${t.id}" title="Close it">Done</button><button class="btn small ghost" data-drop="${t.id}" title="Not an action after all">Drop</button>`
      : `<button class="btn small ghost" data-reopen="${t.id}" title="Put it back on the board">Bring back</button>`}</span>
  </div>`;
}

function sourceStrip() {
  const ss = state.sources || [];
  const at = state.lastSync || state.today?.last_sync;
  const last = at ? `synced ${ago(at.endsWith("Z") || at.includes("+") ? at : at + "Z")} ago` : "never synced";
  return `<div class="strip">
    ${ss.map(s => `<span class="src-chip ${s.available ? "ok" : "off"}" title="${esc(s.detail)}">${icon(s.available ? "check" : "x")}${esc(s.name)}${s.available ? "" : " off"}</span>`).join("")}
    <span class="note">${last}</span>
    <button class="btn small" id="sync">${icon("sync")}Sync now</button></div>`;
}

// ---------- Today ----------
function viewToday() {
  const t = state.today, reps = t.reports_waiting || [], apps = t.approvals_waiting || [];
  const tasks = state.tasks || [], counts = t.task_counts || { open: 0, quiet: 0 };
  const group = k => tasks.filter(x => x.kind === k);
  const order = ["review", "ticket", "next_action", "waiting_for", "todo", "question"];
  const stale = counts.stale || 0;
  const oldest = tasks.length ? tasks[0].age_days : 0;
  const stat = (n, label, you) => `<div class="stat ${you && n ? "you" : ""}"><b>${n}</b><span>${label}</span></div>`;
  return `
  <div class="pagehead"><div class="hdr"><h2>${org ? esc(orgName(org)) : "Today"}</h2></div>${sourceStrip()}</div>
  <div class="stats">
    ${stat(counts.open, "open")}
    ${stat(`${oldest}<small>d</small>`, "oldest")}
    ${stat(reps.length, `report${reps.length === 1 ? "" : "s"} to check`, true)}
    ${stat(apps.length, `message${apps.length === 1 ? "" : "s"} waiting on you`, true)}
    ${stale ? stat(stale, "open three weeks or more") : ""}
    ${counts.quiet ? stat(counts.quiet, "gone quiet") : ""}
  </div>
  ${reps.length || apps.length ? `<h3 class="sect">Waiting on you</h3><div class="cards">
    ${reps.length ? `<div class="pane you"><h3>Reports to check${t.disputed ? ` ${badge("bad", "neq", `${t.disputed} disputed`)}` : ""}</h3>
      ${reps.map(r => `<div class="row" data-goto="inbox" data-id="${r.id}"><span class="id">${esc(r.work_id)}</span>
        <span><span class="ttl clamp">${esc(r.understood)}</span><span class="sub2">${verdictBadge(r.verdict)}</span></span>
        <span class="age">${ago(r.created_at)}</span></div>`).join("")}</div>` : ""}
    ${apps.length ? `<div class="pane you"><h3>Messages waiting on your yes</h3>
      ${apps.map(a => `<div class="row" data-goto="inbox"><span class="id">${esc(a.mode)}</span>
        <span><span class="ttl clamp">${esc(a.summary)}${a.payload && a.payload.length > a.summary.length ? "…" : ""}</span><span class="sub2"><span class="mono">${esc(a.target)}</span></span></span><span class="age">${ago(a.created_at)}</span></div>`).join("")}</div>` : ""}
  </div>` : ""}
  ${tasks.length ? `<h3 class="sect">Open tasks</h3>` : ""}
  <div class="flow">
    ${order.map(k => {
      const g = group(k);
      if (!g.length) return "";
      return `<div class="pane"><h3>${esc(KIND_LABEL[k] || k)} <span class="cnt">${g.length}</span></h3>${g.map(x => taskRow(x)).join("")}</div>`;
    }).join("")}
  </div>
  ${tasks.length ? "" : `<div class="pane" style="margin-top:var(--s5)"><div class="empty">Nothing open${org ? ` in ${esc(orgName(org))}` : ""}. Either the sources are quiet, or they could not be reached, see the chips above.</div></div>`}`;
}

// ---------- Tasks ----------
let taskFilter = { state: "open", source: "" };
const STATES = [["open", "Open"], ["quiet", "Gone quiet"], ["done", "Done"], ["dropped", "Dropped"]];
function viewTasks() {
  const all = state.tasks || [];
  const items = taskFilter.source ? all.filter(t => t.source === taskFilter.source) : all;
  const closed = taskFilter.state !== "open";
  const bySource = {};
  all.forEach(t => bySource[t.source] = (bySource[t.source] || 0) + 1);
  return `<div class="pagehead"><div class="hdr"><h2>Tasks</h2><span class="sub">${closed ? "Closed, quiet or dropped. Bring any of them back." : "Everything I owe, oldest first. Derived from the sources; nothing here is closed by guesswork."}</span></div>
  ${sourceStrip()}</div>
  <div class="filters">
    <div class="seg" role="group" aria-label="State">
    ${STATES.map(([k, label]) => `<button class="btn small ${taskFilter.state === k ? "on" : ""}" aria-pressed="${taskFilter.state === k}" data-state="${k}">${label}</button>`).join("")}
    </div>
    <div class="seg" role="group" aria-label="Source">
    <button class="btn small ${taskFilter.source ? "" : "on"}" aria-pressed="${!taskFilter.source}" data-src="">All <span class="num">${all.length}</span></button>
    ${Object.entries(bySource).map(([k, n]) => `<button class="btn small ${taskFilter.source === k ? "on" : ""}" aria-pressed="${taskFilter.source === k}" data-src="${k}">${esc(k)} <span class="num">${n}</span></button>`).join("")}
    </div>
  </div>
  <div class="pane">${items.length ? items.map(x => taskRow(x)).join("") : `<div class="empty">Nothing here.</div>`}</div>
  <p class="note" style="margin-top:var(--s3)">A task goes quiet when its source stops mentioning it. It is never marked done for you.</p>`;
}

// ---------- Inbox ----------
function reportHtml(r) {
  const c = r.independent_check;
  const part = (n, label, inner) => `<div class="part"><span class="pn" aria-hidden="true">${n}</span><div class="eyebrow">${label}</div>${inner}</div>`;
  const list = xs => xs && xs.length ? `<ul>${xs.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : `<p class="note">none</p>`;
  return `
  <div class="body"><div class="report">
    ${part(1, "what I understood", `<p class="lead">${esc(r.understood)}</p><p class="note">Done means: ${esc(r.done_means)}</p>`)}
    ${part(2, "verdict", `<p class="verdict">${verdictBadge(r.verdict)}<span>${esc(r.verdict_line)}</span></p>`)}
    ${part(3, "what I did", list(r.did))}
    ${part(4, "evidence", r.evidence.length ? r.evidence.map(e => `<div class="ev"><span class="k">${esc(e.label)}<small>${esc(e.kind)}</small></span><span><span class="ref">${esc(e.ref)}</span><br><span class="note">proves: ${esc(e.proves)}</span></span></div>`).join("") : `<p class="note">none</p>`)}
    ${part(5, "check it in two minutes", list(r.check_in_two_minutes))}
    ${part(6, "not done, assumed", `${list(r.not_done)}${r.assumptions && r.assumptions.length ? `<p class="note" style="margin-top:var(--s2)">assumed:</p>${list(r.assumptions)}` : ""}`)}
    ${c ? part(7, `independent check <span class="lc">· ${esc(c.vendor)}${c.same_vendor ? " (same vendor, none other configured)" : ""}</span>`,
      `<div class="check7 ${c.stance === "agrees" ? "agrees" : ""}"><b>${icon(c.stance === "agrees" ? "check" : "neq")} ${esc(c.stance.replace("_", " "))}</b>${(c.notes || []).map(n => `<div>${esc(n)}</div>`).join("")}</div>`)
      : part(7, "independent check", `<p class="note">Verification was off for this run.</p>`)}
    ${r.questions_for_user && r.questions_for_user.length ? part("", "questions for me",
      r.questions_for_user.map(q => `<div class="msg"><div class="top">draft answer ready</div><div class="q">${esc(q.question)}<br><span class="note">${esc(q.draft_answer)}</span></div></div>`).join("")) : ""}
    ${r.approvals && r.approvals.length ? part("", `proposed messages <span class="lc">· ${r.approvals.filter(a => a.state === "pending").length} pending</span>`,
      r.approvals.map(a => msgHtml(a)).join("")) : ""}
  </div></div>
  <div class="actions">
    <button class="btn primary" data-review="verified" data-id="${r.id}">${icon("check")}Verified</button>
    <button class="btn" data-review="sent_back" data-id="${r.id}">Send back with a note</button>
    <button class="btn" data-review="rejected" data-id="${r.id}">Reject</button>
    <span class="note">Nothing has been sent. Approving a Slack or email message hands you the text.</span>
  </div>`;
}
function msgHtml(a) {
  const decided = a.state !== "pending";
  const modeLabel = { post: "the ECP posts this after your yes", paste: "paste-ready, you post it", draft: "saved as a draft for you to send" }[a.mode];
  return `<div class="msg">
    <div class="top"><b>${esc(a.target)}</b><span class="tag">${esc(a.mode)}</span><span>${modeLabel}</span>
      ${decided ? (a.state === "approved" ? badge("ok", "check", a.state) : badge("bad", "x", a.state)) : ""}</div>
    <textarea id="pay-${a.id}" aria-label="Message to ${esc(a.target)}" ${decided ? "readonly" : ""}>${esc(a.payload)}</textarea>
    <div class="acts">
      ${decided ? `<span class="note">${esc(a.result || a.state)}</span>`
    : `<button class="btn small primary" data-approve="${a.id}">Approve</button>
           <button class="btn small" data-reject="${a.id}">Reject</button>`}
      <button class="btn small ghost end" data-copy="${a.id}">Copy</button>
    </div></div>`;
}
function viewInbox() {
  const reps = state.inbox;
  if (!reps.length) return `<div class="pagehead"><div class="hdr"><h2>Inbox</h2></div></div><div class="pane"><div class="empty">Empty. Every report you have checked is gone from here.</div></div>`;
  const cur = reps.find(r => r.id === picked) || reps[0];
  picked = cur.id;
  return `<div class="pagehead"><div class="hdr"><h2>Inbox</h2><span class="sub">${reps.length} to read, disputed first. Two minutes each.</span></div></div>
  <div class="two">
    <div class="pane"><h3>Reports</h3>
      ${reps.map(r => `<div class="row ${r.id === cur.id ? "on" : ""}" ${r.id === cur.id ? 'aria-current="true"' : ""} data-pick="${r.id}">
        <span class="id">${esc(r.work_id)}</span>
        <span><span class="ttl">${esc(r.work_title)}</span><span class="sub2">${verdictBadge(r.verdict)}
        ${r.independent_check ? (r.disputed ? badge("bad", "neq", "disputed") : badge("ok", "check", "checked")) : ""}</span></span>
        <span class="age">${ago(r.created_at)}</span></div>`).join("")}
    </div>
    <div class="pane"><h3><span class="tag ref">${esc(cur.work_id)}</span> ${esc(cur.work_title)}<span class="end">report${cur.independent_check ? ` · checked by ${esc(cur.independent_check.vendor)}` : ""}</span></h3>${reportHtml(cur)}</div>
  </div>`;
}

// ---------- Work ----------
function viewWork() {
  if (picked && picked.startsWith("WORK-")) return `<div id="wd">loading…</div>`;
  const ws = state.work;
  const status = w => w.status === "done" ? badge("ok", "check", "status done") : `<span class="badge">status ${esc(w.status).replace(/_/g, " ")}</span>`;
  return `<div class="pagehead"><div class="hdr"><h2>Work</h2><span class="sub">${ws.length} item${ws.length === 1 ? "" : "s"}. One record per task: what it is, where it came from, what was decided, what ran.</span></div></div>
  <div class="cards">${ws.map(w => `<div class="card" data-goto="work" data-id="${w.id}">
    <h4>${esc(w.title)}</h4><div class="note">${esc(w.goal || "no goal recorded")}</div>
    <div class="meta"><span class="tag ref">${esc(w.id)}</span><span class="tag">${esc(w.family)} task</span>${status(w)}</div>
  </div>`).join("") || `<div class="empty">No work items yet.</div>`}</div>`;
}
async function renderWorkDetail(id) {
  const d = await api(`/api/work/${id}`), ctx = await api(`/api/work/${id}/context`);
  const w = d.work;
  const sec = (title, rows) => rows.length ? `<div class="grp"><div class="eyebrow">${title}</div>${rows.join("")}</div>` : "";
  $("#wd").innerHTML = `
  <div class="hdr inline"><button class="btn small" data-goto="work" data-id="">${icon("left")}Work</button><h2>${esc(w.title)}</h2>
    <span class="tag ref">${esc(w.id)}</span><span class="tag">${esc(w.family)} task</span><span class="badge">status ${esc(w.status).replace(/_/g, " ")}</span></div>
  <div class="two even">
    <div class="pane"><h3>Record</h3><div class="body">
      <div class="kv"><span class="k">goal</span><span>${esc(w.goal || "—")}</span>
      <span class="k">next</span><span>${esc(w.next_action || "—")}</span>
      <span class="k">summary</span><span>${esc(w.summary || "—")}</span></div>
      ${sec("sources", d.sources.map(s => `<div class="src"><span class="tag">${esc(s.provider)}:${esc(s.kind)}</span> ${s.url ? `<a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.ref)}</a>` : esc(s.ref)}${s.excerpt ? `<div class="note">${esc(s.excerpt.slice(0, 180))}</div>` : ""}</div>`))}
      ${sec("decisions", d.decisions.map(x => `<div class="src">${esc(x.statement)}${x.decided_by ? ` <span class="note">(${esc(x.decided_by)})</span>` : ""}${x.rationale ? `<div class="note">${esc(x.rationale)}</div>` : ""}</div>`))}
      ${sec("open questions", d.open_questions.filter(q => !q.resolved).map(x => `<div class="src">${esc(x.question)}${x.target_person ? ` <span class="tag">for ${esc(x.target_person)}</span>` : ""}${x.draft_answer ? `<div class="note">draft: ${esc(x.draft_answer)}</div>` : ""}</div>`))}
      ${sec("requirements", d.requirements.map(x => `<div class="src"><span class="tag">${esc(x.status)}</span> ${esc(x.statement)}</div>`))}
      ${sec("runs", d.runs.map(x => `<div class="src"><span class="tag">${esc(x.runner)}</span> ${esc(x.role)} · ${esc(x.status)} <span class="note">${esc(x.vendor)}</span></div>`))}
      ${sec("approvals", d.approvals.map(x => `<div class="src">${x.state === "approved" ? badge("ok", "check", x.state) : `<span class="badge">${esc(x.state)}</span>`} ${esc(x.action)} → ${esc(x.target)} <span class="tag">${esc(x.mode)}</span></div>`))}
    </div></div>
    <div class="pane"><h3>Context package an agent receives<span class="end">profile ${esc(w.family)}</span></h3><div class="body">
      <p class="note">This is what gets handed to Claude Code or Codex on dispatch, and what a verifier reads. Nothing is rebuilt by hand.</p>
      <pre class="ctx">${esc(ctx.markdown)}</pre>
      <button class="btn small" data-copyctx="1">Copy context</button>
    </div></div>
  </div>`;
  $("#wd").querySelector("[data-copyctx]").onclick = () => copy(ctx.markdown, "Context");
}

// ---------- Board ----------
const COLS = [["todo", "To do"], ["doing", "In progress"], ["done", "Done"], ["not_mine", "Not assigned to me"]];
let dragId = null;

// Where each column can send a card. Drag works too, but every move is reachable by a button, because
// a list of forty is faster to move with a click than a drag, and drag alone leaves keyboards out.
const MOVES = {
  todo: [["doing", "Start", "right", "Start"], ["done", "Done", "check", "Done"]],
  doing: [["todo", "Back to to do", "left", "Back"], ["done", "Done", "check", "Done"]],
  done: [["todo", "Reopen", "undo", "Reopen"]],
  not_mine: [["todo", "Claim it", "plus", "Claim"]],
};

function card(t) {
  const moves = MOVES[t.column] || [];
  const reorder = t.column === "todo" || t.column === "doing";
  return `<div class="tick task-card" draggable="true" data-card="${t.id}" data-col="${t.column}">
    <div class="t">${t.url
      ? `<a href="${esc(t.url)}" target="_blank" rel="noopener" draggable="false">${esc(t.text)}</a>`
      : esc(t.text)}</div>
    <div class="meta">
      <span class="age ${ageClass(t.age_days)}" ${ageTitle(t.age_days)}>${t.age_days}d</span>
      <span>${esc(SOURCE_LABEL[t.source] || t.source)}</span>
      ${org ? "" : `<span>${esc(orgName(t.org))}</span>`}
      ${t.project ? `<span class="proj">${esc(t.project)}</span>` : ""}
      ${t.kind === "review" ? badge("warn", "alert", "review") : ""}
      ${t.column === "not_mine" && t.assignee ? `<span class="badge">${esc(t.assignee)}</span>` : ""}
      ${t.work_id ? workTag(t.work_id) : ""}
    </div>
    <div class="cardacts">
      ${reorder ? `<button class="mv" data-up="${t.id}" title="Move up the order" aria-label="Move up the order">${icon("up")}</button>
                   <button class="mv" data-down="${t.id}" title="Move down the order" aria-label="Move down the order">${icon("down")}</button>` : ""}
      <span class="gap"></span>
      ${moves.map(([to, label, glyph, short]) => `<button class="mv go" data-move="${t.id}" data-to="${to}" title="${label}" aria-label="${label}">${icon(glyph)}${short}</button>`).join("")}
      <button class="mv" data-drop="${t.id}" title="Not an action after all" aria-label="Drop: not an action after all">${icon("x")}</button>
    </div></div>`;
}

function viewBoard() {
  const b = state.board || { columns: { todo: [], doing: [], done: [] }, done_total: 0 };
  return `<div class="pagehead"><div class="hdr"><h2>Board${org ? ` · ${esc(orgName(org))}` : ""}</h2>
    <span class="sub">Move a task with the buttons on it, or drag it. The arrows set the order you will do them in. Done closes it; ✕ drops it.</span></div>
  ${sourceStrip()}</div>
  <div class="board">${COLS.map(([k, label]) => {
    const items = b.columns[k] || [];
    const note = k === "todo" ? "in the order I will do them"
      : k === "doing" ? "started, not finished"
        : k === "done" ? "closed by me, or by the source"
          : "someone else owns these";
    return `<div class="col" data-column="${k}">
      <h3><span>${label}</span><span class="cnt">${k === "done" ? b.done_total : items.length}</span><span class="colnote">${note}</span></h3>
      <div class="colbody" data-dropbody="${k}">${items.map(card).join("") || `<div class="empty small">nothing here</div>`}</div>
    </div>`;
  }).join("")}</div>`;
}

function reorderWithin(id, delta) {
  const b = state.board;
  for (const [k] of COLS) {
    const items = (b.columns[k] || []).map(t => t.id);
    const i = items.indexOf(id);
    if (i < 0) continue;
    const j = i + delta;
    if (j < 0 || j >= items.length) return null;
    items.splice(j, 0, items.splice(i, 1)[0]);
    return { column: k, order: items };
  }
  return null;
}

function wireBoard() {
  document.querySelectorAll("[data-move]").forEach(el => el.onclick = async e => {
    e.stopPropagation();
    await post("/api/board/move", { task_id: el.dataset.move, column: el.dataset.to, order: [] });
    if (el.dataset.to === "done") toast("Closed. It leaves the open list.");
    if (el.dataset.to === "todo" && el.closest("[data-col='not_mine']")) toast("Claimed. It is on your board now.");
    render();
  });
  document.querySelectorAll("[data-up],[data-down]").forEach(el => el.onclick = async e => {
    e.stopPropagation();
    const id = el.dataset.up || el.dataset.down;
    const move = reorderWithin(id, el.dataset.up ? -1 : 1);
    if (!move) return;
    await post("/api/board/move", { task_id: id, column: move.column, order: move.order });
    render();
  });

  document.querySelectorAll("[data-card]").forEach(el => {
    el.addEventListener("dragstart", e => {
      dragId = el.dataset.card;
      el.classList.add("dragging");
      e.dataTransfer.effectAllowed = "move";
      e.dataTransfer.setData("text/plain", dragId);   // Firefox needs a payload before it will drag
    });
    el.addEventListener("dragend", () => { el.classList.remove("dragging"); dragId = null; });
  });

  const after = (body, y) => {
    const cards = [...body.querySelectorAll("[data-card]:not(.dragging)")];
    return cards.find(c => { const r = c.getBoundingClientRect(); return y < r.top + r.height / 2; }) || null;
  };

  document.querySelectorAll("[data-dropbody]").forEach(body => {
    body.addEventListener("dragover", e => {
      e.preventDefault();
      body.parentElement.classList.add("over");
      const dragging = document.querySelector(".dragging");
      if (!dragging) return;
      const ref = after(body, e.clientY);
      body.querySelector(".empty")?.remove();
      ref ? body.insertBefore(dragging, ref) : body.appendChild(dragging);
    });
    body.addEventListener("dragleave", () => body.parentElement.classList.remove("over"));
    body.addEventListener("drop", async e => {
      e.preventDefault();
      body.parentElement.classList.remove("over");
      const id = dragId || e.dataTransfer.getData("text/plain");
      if (!id) return;
      const column = body.dataset.dropbody;
      const order = [...body.querySelectorAll("[data-card]")].map(c => c.dataset.card);
      try {
        await post("/api/board/move", { task_id: id, column, order });
        if (column === "done") toast("Closed. It leaves the open list.");
      } catch { toast("Could not move it. Nothing changed."); }
      render();
    });
  });
}


// ---------- Learning ----------
// Courses live in their own repos and this reads them. Ticking an item writes to the course's own
// progress file, so the repo, the Obsidian note and this tab never disagree. Learning is not client
// work, so the org switcher does not filter it: a course shows its org as a label and nothing more.
function weekRow(c, w) {
  const links = [
    ...w.slides.map(s => `<a href="${esc(s.url)}" target="_blank" rel="noopener">slides ${esc(s.label)}</a>`),
    w.recap ? `<a href="${esc(w.recap.url)}" target="_blank" rel="noopener">recap ${w.recap.minutes}m</a>` : "",
    w.assignment ? `<a href="${esc(w.assignment.href)}" target="_blank" rel="noopener">assignment</a>` : "",
  ].filter(Boolean).join(" · ");
  // An older server sends only a count; a newer one sends the list. Both read fine here.
  const rd = w.reading || [];
  const reading = !rd.length ? (w.reading_count ? `${w.reading_count} reading${w.reading_count === 1 ? "" : "s"}` : "")
    : `<details><summary>${rd.length} reading${rd.length === 1 ? "" : "s"}</summary>
        <ul>${rd.map(r =>
          `<li><a href="${esc(r.href)}" target="_blank" rel="noopener">${esc(r.label)}</a></li>`).join("")}</ul></details>`;
  const ticks = w.items.map(i =>
    `<button class="tk ${i.done ? "on" : ""}" aria-pressed="${i.done ? "true" : "false"}" data-tick="${c.id}|${w.n}|${i.key}" data-val="${i.done ? "0" : "1"}"
      title="${i.done ? "Untick" : "Tick"} ${esc(i.label)}"><span class="bx">${i.done ? icon("check") : ""}</span>${esc(i.label)}</button>`).join("");
  return `<div class="row task week">
    <span class="frac ${w.done === w.total ? "full" : ""}" title="${w.done} of ${w.total} items done">${w.done}/${w.total}</span>
    <span><span class="ttl">${esc(w.name)}</span>${w.done_on ? ` ${badge("ok", "check", `closed ${w.done_on}`)}` : ""}
      <span class="sub2">week ${w.n}${w.hours ? ` · about ${w.hours}h` : ""}${links ? ` · ${links}` : ""}</span>
      ${w.goal ? `<span class="sub2">${esc(w.goal)}</span>` : ""}
      ${reading ? `<span class="sub2">${reading}</span>` : ""}
      <span class="ticks">${ticks}</span></span></div>`;
}

function courseHtml(c) {
  if (c.error) return `<div class="pane" style="margin-bottom:var(--s4)"><h3>${esc(c.title)}</h3>
    <div class="body"><p class="note">${esc(c.error)}</p></div></div>`;
  const pct = c.items_total ? Math.round(100 * c.items_done / c.items_total) : 0;
  const nx = c.next;
  return `<div class="pane" style="margin-bottom:var(--s4)">
    <h3>${esc(c.title)}${c.org ? ` <span class="tag">${esc(orgName(c.org))}</span>` : ""}
      <span class="end">${c.weeks_closed}/${c.weeks_total} weeks closed · ${c.items_done}/${c.items_total} items · ${pct}%</span></h3>
    <div class="body" style="border-bottom:1px solid var(--line)">
      <div class="kv">
        ${nx ? `<span class="k">next up</span><span>${esc(nx.label)}, week ${nx.n}: ${esc(nx.name)}</span>` : `<span class="k">next up</span><span>Nothing left to tick. Pick a final project.</span>`}
        <span class="k">work in</span><span class="path">${esc(c.root)}</span>
        ${c.note ? `<span class="k">written up in</span><span class="path">${esc(c.note)}</span>` : ""}
        ${c.site ? `<span class="k">course</span><span><a href="${esc(c.site)}" target="_blank" rel="noopener">${esc(c.site)}</a></span>` : ""}
      </div>
      <div class="bar" role="img" aria-label="${pct}% of items done"><i style="width:${pct}%"></i></div>
    </div>
    ${c.weeks.map(w => weekRow(c, w)).join("")}</div>`;
}

function viewLearning() {
  const cs = state.learning || [];
  if (!cs.length) return `<div class="pagehead"><div class="hdr"><h2>Learning</h2><span class="sub">What I am working through</span></div></div>
    <div class="empty block">No courses yet. Add one to <span class="mono">~/.config/ecp/config.toml</span>:
    <pre>[[learning.courses]]
path = "~/courses/my-course"</pre>
    The folder needs <span class="mono">data/syllabus.json</span> and <span class="mono">data/progress.json</span> in it.</div>`;
  const items = cs.reduce((n, c) => n + c.items_done, 0), total = cs.reduce((n, c) => n + c.items_total, 0);
  return `<div class="pagehead"><div class="hdr"><h2>Learning</h2><span class="sub">${cs.length} course${cs.length === 1 ? "" : "s"} · ${items} of ${total} items done</span></div></div>
    ${cs.map(courseHtml).join("")}
    <p class="note">Ticking here writes to the course's own progress file and re-renders its checklist and notes. Nothing is stored in the ECP database.</p>`;
}

// ---------- render ----------
async function render() {
  await load(); nav(); orgbar();
  const v = $("#view");
  const vm = state.today?.verification || { default: "off", by_family: {} };
  const byFam = Object.entries(vm.by_family || {}).filter(([, m]) => m !== vm.default).map(([f]) => f);
  $("#verifymode").textContent = `verify: ${vm.default}` + (byFam.length ? ` · ${byFam.join(", ")} cross-vendor` : "");
  $("#verifymode").title = "Cross-vendor verification: a model from the other vendor checks each report before you see it. Set in config.toml.";
  if (tab === "today") v.innerHTML = viewToday();
  else if (tab === "tasks") v.innerHTML = viewTasks();
  else if (tab === "inbox") v.innerHTML = viewInbox();
  else if (tab === "work") { v.innerHTML = viewWork(); if (picked && picked.startsWith("WORK-")) await renderWorkDetail(picked); }
  else if (tab === "learning") v.innerHTML = viewLearning();
  else { v.innerHTML = viewBoard(); wireBoard(); }
  wire();
}
function wire() {
  // Rows and cards that open something are focusable, and Enter or Space opens them.
  document.querySelectorAll("div[data-pick],div[data-goto]").forEach(el => {
    el.tabIndex = 0; el.setAttribute("role", "button");
    el.onkeydown = e => { if (e.target === el && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); el.click(); } };
  });
  document.querySelectorAll("[data-pick]").forEach(el => el.onclick = () => { picked = el.dataset.pick; render(); });
  document.querySelectorAll("[data-goto]").forEach(el => el.onclick = () => {
    tab = el.dataset.goto; picked = el.dataset.id || null; location.hash = tab; render();
  });
  document.querySelectorAll("[data-review]").forEach(el => el.onclick = async () => {
    const outcome = el.dataset.review;
    let note = "";
    if (outcome === "sent_back") { note = prompt("What should the agent do differently?") || ""; if (!note) return; }
    await post(`/api/reports/${el.dataset.id}/review`, { outcome, note });
    picked = null; toast(outcome === "verified" ? "Verified. Nothing was sent." : outcome === "sent_back" ? "Sent back with your note." : "Rejected."); render();
  });
  document.querySelectorAll("[data-approve]").forEach(el => el.onclick = async () => {
    const id = el.dataset.approve, payload = $(`#pay-${id}`).value;
    const a = await post(`/api/approvals/${id}`, { approve: true, payload });
    if (a.mode !== "post") await copy(payload, a.mode === "paste" ? "Message" : "Draft");
    else toast("Approved. It will be posted when the connector is wired.");
    render();
  });
  document.querySelectorAll("[data-reject]").forEach(el => el.onclick = async () => {
    await post(`/api/approvals/${el.dataset.reject}`, { approve: false }); toast("Rejected."); render();
  });
  document.querySelectorAll("[data-copy]").forEach(el => el.onclick = () => copy($(`#pay-${el.dataset.copy}`).value, "Message"));
  document.querySelectorAll("[data-src]").forEach(el => el.onclick = () => { taskFilter.source = el.dataset.src; render(); });
  document.querySelectorAll("[data-state]").forEach(el => el.onclick = () => { taskFilter.state = el.dataset.state; render(); });
  document.querySelectorAll("[data-reopen]").forEach(el => el.onclick = async () => {
    await post(`/api/board/move`, { task_id: el.dataset.reopen, column: "todo", order: [] });
    toast("Back on the board, in To do."); render();
  });
  document.querySelectorAll("[data-tick]").forEach(el => el.onclick = async () => {
    const [course, week, item] = el.dataset.tick.split("|");
    const done = el.dataset.val === "1";
    try {
      await post(`/api/learning/${encodeURIComponent(course)}/weeks/${week}`, { item, done });
      toast(done ? `${item} ticked for week ${week}.` : `${item} unticked for week ${week}.`);
    } catch (e) { toast(e?.detail || "Could not save that. Nothing changed."); }
    render();
  });
  document.querySelectorAll("button[data-done]").forEach(el => el.onclick = async () => {
    await post(`/api/tasks/${el.dataset.done}/close`, { drop: false }); toast("Closed."); render();
  });
  document.querySelectorAll("button[data-drop]").forEach(el => el.onclick = async () => {
    await post(`/api/tasks/${el.dataset.drop}/close`, { drop: true }); toast("Dropped, not tracked any more."); render();
  });
  const sync = $("#sync");
  if (sync) sync.onclick = async () => {
    sync.disabled = true; sync.innerHTML = `${icon("sync")}Syncing…`;
    try {
      const r = await post("/api/sync", {});
      state.lastSync = r.at;
      const s = r.summary;
      toast(`${s.new} new, ${s.seen} still open, ${s.quiet} gone quiet, ${s.closed} closed by their source`);
    } catch (e) { toast("Sync failed. See the launcher log."); }
    render();
  };
}

// Keep it live: refresh from the store on a timer, and let the server's own poll pull the sources.
let timer = setInterval(() => { if (!document.hidden && !dragId) render(); }, 30000);
document.addEventListener("visibilitychange", () => { if (!document.hidden) render(); });
const themeLabel = () => { $("#theme").innerHTML = `${icon("theme")}Theme: ${document.documentElement.getAttribute("data-theme") || "system"}`; };
$("#theme").onclick = () => {
  const cur = document.documentElement.getAttribute("data-theme");
  const next = cur === "dark" ? "light" : cur === "light" ? "" : "dark";
  next ? document.documentElement.setAttribute("data-theme", next) : document.documentElement.removeAttribute("data-theme");
  themeLabel();
};
themeLabel();
window.addEventListener("hashchange", () => { const h = location.hash.slice(1); if (h && h !== tab) { tab = h; picked = null; render(); } });
render();
