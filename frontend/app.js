/* DocGuard — interface web (JavaScript pur, sans dépendance, compatible CSP stricte) */
"use strict";
const API = "/api";
const S = { token: localStorage.getItem("dg_token"), user: null, cats: [], cfg: {}, timer: null, v: {},
  lang: localStorage.getItem("dg_lang") || ((navigator.language || "fr").toLowerCase().startsWith("en") ? "en" : "fr") };

const $ = (s, r = document) => r.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const t = (k, vars = {}) => {
  let s = (I18N[k] && I18N[k][S.lang]) ?? k;
  for (const [a, b] of Object.entries(vars)) s = s.replace(`{${a}}`, b);
  return s;
};
const fmt = (iso) => iso ? new Intl.DateTimeFormat(S.lang, { dateStyle: "medium", timeStyle: "short" }).format(new Date(iso)) : "—";
const size = (n) => n < 1024 ? `${n} ${t("unit.b")}` : n < 1048576 ? `${(n / 1024).toFixed(1)} ${t("unit.kb")}` : `${(n / 1048576).toFixed(1)} ${t("unit.mb")}`;
const catName = (code) => { const c = S.cats.find((x) => x.code === code); return c ? c["name_" + S.lang] : code; };
const errMsg = (code) => I18N["err." + code] ? t("err." + code) : t("err.generic");
const can = (...roles) => S.user && roles.includes(S.user.role);

function toast(msg, err = false) {
  const d = document.createElement("div");
  d.className = "toast" + (err ? " err" : "");
  d.textContent = msg;
  $("#toasts").append(d);
  setTimeout(() => d.remove(), err ? 7000 : 4000);
}

async function api(path, { method = "GET", body, form } = {}) {
  const headers = {};
  if (S.token) headers.Authorization = "Bearer " + S.token;
  if (body) headers["Content-Type"] = "application/json";
  let r;
  try { r = await fetch(API + path, { method, headers, body: form || (body ? JSON.stringify(body) : undefined) }); }
  catch { throw { code: "network" }; }
  if (r.status === 401 && S.user && path !== "/auth/login") { clearSession(); location.hash = "#/login"; throw { code: "session_expired" }; }
  if (!r.ok) {
    let code = "generic";
    try { const j = await r.json(); code = typeof j.detail === "string" ? j.detail : (r.status === 422 ? "invalid_input" : "generic"); } catch { /* corps vide */ }
    throw { code, status: r.status };
  }
  return r.json();
}
const safe = (fn) => async (...a) => { try { return await fn(...a); } catch (e) { if (e.code) toast(errMsg(e.code), true); else console.error(e); } };

function clearSession() { S.token = null; S.user = null; localStorage.removeItem("dg_token"); }
function stopTimer() { if (S.timer) { clearInterval(S.timer); S.timer = null; } }
const badge = (kind, v) => `<span class="badge b-${esc(v)}">${esc(t(kind + "." + v))}</span>`;

/* ---------------- squelette ---------------- */
function shell(active, inner) {
  const nav = [["dashboard", "nav.dashboard"], ["documents", "nav.documents"]];
  if (can("admin")) nav.push(["admin", "nav.admin"]);
  return `<header class="top"><a class="brand" href="#/dashboard"><img src="/static/favicon.svg" alt="">DocGuard</a>
  <nav class="main" aria-label="${esc(t("nav.label"))}">${nav.map(([h, k]) => `<a href="#/${h}" ${active === h ? 'aria-current="page"' : ""}>${esc(t(k))}</a>`).join("")}</nav>
  <div class="right">${langSwitch()}<a class="who" href="#/account">${esc(S.user.display_name)} · ${esc(t("role." + S.user.role))}</a>
  <button data-act="logout">${esc(t("nav.logout"))}</button></div></header><main id="main" tabindex="-1">${inner}</main>`;
}
const langSwitch = () => `<div class="lang" role="group" aria-label="${esc(t("lang.label"))}">
  <button data-act="lang" data-lang="fr" aria-pressed="${S.lang === "fr"}" lang="fr" title="Français">FR</button>
  <button data-act="lang" data-lang="en" aria-pressed="${S.lang === "en"}" lang="en" title="English">EN</button></div>`;

function applyLang() {
  document.documentElement.lang = S.lang;
  $("#skip").textContent = t("skip");
  document.title = "DocGuard — " + t("tagline");
}

/* ---------------- routeur ---------------- */
async function route() {
  stopTimer();
  applyLang();
  const [, page = "dashboard", arg] = (location.hash || "#/dashboard").split("/");
  if (!S.token) return viewLogin();
  if (!S.user) {
    try { S.user = await api("/auth/me"); } catch { clearSession(); return viewLogin(); }
  }
  if (!S.cats.length) S.cats = await api("/categories");
  const views = { dashboard: viewDashboard, documents: viewDocuments, analysis: () => viewAnalysis(+arg), admin: viewAdmin, account: viewAccount, login: () => (location.hash = "#/dashboard") };
  await safe(views[page] || viewDashboard)();
  $("#main")?.focus({ preventScroll: true });
}
window.addEventListener("hashchange", route);

/* ---------------- connexion ---------------- */
async function viewLogin() {
  try { S.cfg = await fetch(API + "/auth/config").then((r) => r.json()); } catch { /* ignore */ }
  $("#app").innerHTML = `<div class="login card"><div class="row sp"><span></span>${langSwitch()}</div>
  <div class="brand"><img src="/static/favicon.svg" width="36" height="36" alt="">DocGuard</div>
  <p class="muted center">${esc(t("tagline"))}</p>
  <form data-form="login" novalidate><label for="em">${esc(t("login.email"))}</label><input id="em" type="email" autocomplete="username" required>
  <label for="pw">${esc(t("login.password"))}</label><input id="pw" type="password" autocomplete="current-password" required>
  <div id="lerr" class="alert err" role="alert" hidden></div><p><button class="primary block">${esc(t("login.submit"))}</button></p></form>
  ${S.cfg.allow_registration ? `<p class="small"><a href="#" data-act="register">${esc(t("login.register"))}</a></p>` : ""}
  <p class="small muted">${esc(t("login.notice"))}</p></div>`;
}

/* ---------------- tableau de bord ---------------- */
async function viewDashboard() {
  const d = await api("/dashboard");
  const st = (k) => d.by_status[k] || 0;
  $("#app").innerHTML = shell("dashboard", `<h1>${esc(t("nav.dashboard"))}</h1>
  <div class="grid g4"><div class="card stat"><b>${d.documents}</b><span>${esc(t("dash.documents"))}</span></div>
  <div class="card stat"><b>${d.analyses}</b><span>${esc(t("dash.analyses"))}</span></div>
  <div class="card stat"><b>${d.to_review}</b><span>${esc(t("dash.toreview"))}</span></div>
  <div class="card stat"><b>${st("running") + st("queued")}</b><span>${esc(t("dash.running"))}</span></div></div>
  <div class="card"><h2>${esc(t("dash.recent"))}</h2>${d.recent.length ? `<div class="tablewrap"><table><thead><tr><th>${esc(t("col.document"))}</th><th>${esc(t("col.status"))}</th><th>${esc(t("col.date"))}</th><th></th></tr></thead><tbody>
  ${d.recent.map((a) => `<tr><td>${esc(a.document)}</td><td>${badge("astatus", a.status)}</td><td>${fmt(a.created_at)}</td><td><a href="#/analysis/${a.id}">${esc(t("act.open"))}</a></td></tr>`).join("")}</tbody></table></div>` : `<p class="muted">${esc(t("dash.empty"))}</p>`}</div>
  <div class="alert info">${esc(t("disclaimer"))}</div>`);
}

/* ---------------- documents ---------------- */
async function viewDocuments() {
  const f = (S.v.docFilter ||= { q: "", status: "" });
  const docs = await api(`/documents?q=${encodeURIComponent(f.q)}&status=${encodeURIComponent(f.status)}`);
  const active = $("#app").contains(document.activeElement) && document.activeElement.dataset.docfilter;
  $("#app").innerHTML = shell("documents", `<h1>${esc(t("nav.documents"))}</h1>
  ${can("admin", "analyst") ? `<div class="card"><h2>${esc(t("doc.import"))}</h2><div class="drop" id="drop">
  <p>${esc(t("doc.drop"))}</p><input id="file" type="file" multiple accept=".pdf,.docx,.txt,.png,.jpg,.jpeg" aria-label="${esc(t("doc.choose"))}">
  <p class="small muted">${esc(t("doc.formats", { max: S.v.maxMb || 20 }))}</p></div></div>` : ""}
  <div class="card"><div class="row inline"><input data-docfilter="q" type="search" placeholder="${esc(t("doc.search"))}" value="${esc(f.q)}" aria-label="${esc(t("doc.search"))}">
  <select data-docfilter="status" aria-label="${esc(t("col.status"))}"><option value="">${esc(t("filter.all"))}</option>
  ${["uploaded", "processing", "analyzed", "error"].map((s) => `<option value="${s}" ${f.status === s ? "selected" : ""}>${esc(t("dstatus." + s))}</option>`).join("")}</select></div>
  <div class="tablewrap"><table><thead><tr><th>${esc(t("col.name"))}</th><th>${esc(t("col.type"))}</th><th>${esc(t("col.size"))}</th><th>${esc(t("col.status"))}</th><th>${esc(t("col.toreview"))}</th><th>${esc(t("col.owner"))}</th><th>${esc(t("col.date"))}</th><th>${esc(t("col.actions"))}</th></tr></thead><tbody>
  ${docs.map((d) => `<tr><td>${esc(d.name)}</td><td>${esc(d.kind.toUpperCase())}</td><td>${size(d.size)}</td><td>${badge("dstatus", d.status)}${d.last_analysis && ["queued", "running"].includes(d.last_analysis.status) ? ` <progress max="${d.last_analysis.pages_total || 1}" value="${d.last_analysis.pages_done}"></progress>` : ""}</td>
  <td>${d.to_review}</td><td>${esc(d.owner)}</td><td>${fmt(d.created_at)}</td><td class="row">
  ${d.can_write ? `<button data-act="analyze" data-id="${d.id}">${esc(d.last_analysis ? t("act.reanalyze") : t("act.analyze"))}</button>` : ""}
  ${d.last_analysis ? `<a class="btn" href="#/analysis/${d.last_analysis.id}">${esc(t("act.results"))}</a>` : ""}
  ${d.can_write ? `<button data-act="share" data-id="${d.id}">${esc(t("act.share"))}</button><button class="danger" data-act="delete-doc" data-id="${d.id}">${esc(t("act.delete"))}</button>` : ""}</td></tr>`).join("") || `<tr><td colspan="8" class="muted">${esc(t("doc.none"))}</td></tr>`}</tbody></table></div></div>`);
  if (active) { const el = $(`[data-docfilter="${active}"]`); el.focus(); if (el.setSelectionRange) el.setSelectionRange(el.value.length, el.value.length); }
  const drop = $("#drop");
  if (drop) {
    ["dragover", "dragenter"].forEach((e) => drop.addEventListener(e, (ev) => { ev.preventDefault(); drop.classList.add("over"); }));
    ["dragleave", "drop"].forEach((e) => drop.addEventListener(e, (ev) => { ev.preventDefault(); drop.classList.remove("over"); }));
    drop.addEventListener("drop", (ev) => upload(ev.dataTransfer.files));
    $("#file").addEventListener("change", (ev) => upload(ev.target.files));
  }
  if (docs.some((d) => d.last_analysis && ["queued", "running"].includes(d.last_analysis.status)))
    S.timer = setInterval(() => safe(viewDocuments)(), 2000);
}
const upload = safe(async (fl) => {
  if (!fl.length) return;
  const fd = new FormData();
  [...fl].forEach((f) => fd.append("files", f));
  toast(t("doc.uploading"));
  const res = await api("/documents", { method: "POST", form: fd });
  res.forEach((r) => toast(r.ok ? t("doc.uploaded", { name: r.name }) : `${r.name} — ${errMsg(r.error)}`, !r.ok));
  await viewDocuments();
});

/* ---------------- analyse / revue ---------------- */
async function viewAnalysis(id) {
  const V = S.v.an && S.v.an.id === id ? S.v.an : (S.v.an = { id, f: { category: "", status: "", q: "", min: 0 }, page: 1, sel: null });
  const a = await api(`/analyses/${id}`);
  V.a = a;
  const run = ["queued", "running"].includes(a.status);
  if (!run) { V.dets = await api(`/analyses/${id}/detections?` + new URLSearchParams({ category: V.f.category, status: V.f.status, min_score: V.f.min, q: V.f.q })); V.exports = await api(`/analyses/${id}/exports`); }
  const total = Object.values(a.summary).reduce((n, c) => n + Object.values(c).reduce((x, y) => x + y, 0), 0);
  const lowOcr = a.pages.some((p) => p.method === "ocr_unavailable" || (p.method === "ocr" && p.quality < 60));
  $("#app").innerHTML = shell("documents", `<p><a href="#/documents">← ${esc(t("nav.documents"))}</a></p>
  <div class="card"><div class="row sp"><div><h1>${esc(a.document_name)}</h1>${badge("astatus", a.status)}
  <span class="muted small"> ${esc(t("an.lang"))}: ${esc(a.language ? t("langname." + a.language) : "—")} · ${esc(t("an.engine"))} ${esc(a.engine_version)} · ${fmt(a.finished_at)}</span></div></div>
  ${run ? `<p>${esc(t("an.progress", { done: a.pages_done, total: a.pages_total || "?" }))}</p><progress max="${a.pages_total || 1}" value="${a.pages_done}"></progress>` : ""}
  ${a.status === "error" ? `<div class="alert err" role="alert">${esc(t("err." + (a.error_code || "analysis_failed")))}</div>` : ""}
  ${lowOcr ? `<div class="alert warn">${esc(t("an.lowocr"))}</div>` : ""}</div>
  ${run || a.status === "error" ? "" : analysisBody(a, V, total)}`);
  if (run) S.timer = setInterval(() => safe(viewAnalysis)(id), 1500);
  else if (a.pages.length) await loadPage(V.page, V.sel);
}
function analysisBody(a, V, total) {
  const chips = S.cats.map((c) => { const s = a.summary[c.code]; if (!s) return ""; const n = s.pending + s.to_verify; return `<button data-act="cat-filter" data-code="${c.code}" aria-pressed="${V.f.category === c.code}">${esc(c["name_" + S.lang])} · ${Object.values(s).reduce((x, y) => x + y, 0)}${n ? ` (${n} ${esc(t("an.toreview"))})` : ""}</button>`; }).join("");
  const w = a.can_write;
  return `<div class="split"><div class="card"><h2>${esc(t("an.detections"))} (${V.dets.length}/${total})</h2>
  <div class="chips">${chips || `<span class="muted">${esc(t("an.nothing"))}</span>`}</div>
  <div class="row inline"><select data-filter="status" aria-label="${esc(t("col.status"))}"><option value="">${esc(t("filter.allstatus"))}</option>${["pending", "to_verify", "confirmed", "rejected"].map((s) => `<option value="${s}" ${V.f.status === s ? "selected" : ""}>${esc(t("dets." + s))}</option>`).join("")}</select>
  <input data-filter="q" type="search" placeholder="${esc(t("an.search"))}" value="${esc(V.f.q)}" aria-label="${esc(t("an.search"))}">
  <label class="check"><input data-filter="min" type="checkbox" ${V.f.min ? "checked" : ""}> ${esc(t("an.minscore"))}</label></div>
  <div class="tablewrap"><table><thead><tr><th>${esc(t("col.category"))}</th><th>${esc(t("col.value"))}</th><th>${esc(t("col.page"))}</th><th>${esc(t("col.score"))}</th><th>${esc(t("col.source"))}</th><th>${esc(t("col.status"))}</th>${w ? `<th>${esc(t("col.actions"))}</th>` : ""}</tr></thead><tbody>
  ${V.dets.map((d) => `<tr class="${V.sel === d.id ? "sel" : ""}" data-act="open-det" data-id="${d.id}" data-page="${d.page}"><td>${esc(catName(d.category))}</td>
  <td class="val"><code>${esc(d.value)}</code>${d.masked ? ` <span class="muted small" title="${esc(t("an.maskedhint"))}">🔒</span>` : ""}</td><td>${d.page}</td>
  <td><meter min="0" max="1" low=".5" high=".8" optimum="1" value="${d.score}"></meter> ${Math.round(d.score * 100)}%</td><td class="small">${esc(d.source)}${d.origin === "ocr" ? " · OCR" : ""}</td><td>${badge("dets", d.status)}</td>
  ${w ? `<td class="act"><button class="icon" data-act="decide" data-d="confirm" data-id="${d.id}" title="${esc(t("act.confirm"))}" aria-label="${esc(t("act.confirm"))}">✓</button>
  <button class="icon" data-act="decide" data-d="reject" data-id="${d.id}" title="${esc(t("act.reject"))}" aria-label="${esc(t("act.reject"))}">✗</button>
  <button class="icon" data-act="decide" data-d="reopen" data-id="${d.id}" title="${esc(t("act.reopen"))}" aria-label="${esc(t("act.reopen"))}">↺</button>
  <select data-change="recat" data-id="${d.id}" aria-label="${esc(t("act.recat"))}"><option value="">${esc(t("act.recat"))}…</option>${S.cats.filter((c) => c.code !== d.category).map((c) => `<option value="${c.code}">${esc(c["name_" + S.lang])}</option>`).join("")}</select>
  <button class="icon" data-act="history" data-id="${d.id}" title="${esc(t("act.history"))}" aria-label="${esc(t("act.history"))}">⏱</button></td>` : ""}</tr>`).join("") || `<tr><td colspan="7" class="muted">${esc(t("an.nothing"))}</td></tr>`}</tbody></table></div></div>
  <div><div class="card"><h2>${esc(t("an.viewer"))}</h2><div class="row inline"><button data-act="page" data-p="-1" aria-label="${esc(t("act.prev"))}">‹</button>
  <span id="pginfo"></span><button data-act="page" data-p="1" aria-label="${esc(t("act.next"))}">›</button></div><div id="pgmeta" class="small muted"></div>
  <div class="viewer" id="viewer" tabindex="0" aria-label="${esc(t("an.viewer"))}"></div><p class="small muted">${esc(t("an.viewerhint"))}</p></div>
  ${w ? `<div class="card"><h2>${esc(t("an.manual"))}</h2><form data-form="manual"><label for="mv">${esc(t("an.manualvalue"))}</label><input id="mv" required maxlength="300">
  <label for="mc">${esc(t("col.category"))}</label><select id="mc">${S.cats.map((c) => `<option value="${c.code}">${esc(c["name_" + S.lang])}</option>`).join("")}</select>
  <p><button class="primary">${esc(t("act.add"))}</button> <span class="small muted">${esc(t("an.manualhint"))}</span></p></form></div>` : ""}
  <div class="card"><h2>${esc(t("an.exports"))}</h2><div class="row">
  <button data-act="export" data-type="report_pdf">${esc(t("exp.pdf"))}</button><button data-act="export" data-type="report_csv">${esc(t("exp.csv"))}</button>
  ${w ? `<button class="primary" data-act="export" data-type="redacted">${esc(t("exp.redacted"))}</button>` : ""}</div>
  <p class="small muted">${esc(t("exp.hint"))}</p>
  <ul>${V.exports.map((e) => `<li><button data-act="download" data-id="${e.id}" data-name="${esc(e.filename)}">⬇ ${esc(e.filename)}</button> <span class="small muted">${fmt(e.created_at)}</span></li>`).join("")}</ul></div></div></div>`;
}
async function loadPage(p, focus) {
  const V = S.v.an, a = V.a;
  const nums = a.pages.map((x) => x.page);
  V.page = nums.includes(p) ? p : nums[0];
  const pg = await api(`/analyses/${V.id}/pages/${V.page}`);
  const spans = [...pg.spans].sort((x, y) => x.start - y.start);
  let html = "", pos = 0;
  for (const s of spans) {
    if (s.start < pos) continue;
    html += esc(pg.text.slice(pos, s.start)) + `<mark class="s-${s.status}" data-act="open-det" data-id="${s.id}" data-page="${V.page}" title="${esc(catName(s.category))}">${esc(pg.text.slice(s.start, s.end))}</mark>`;
    pos = s.end;
  }
  html += esc(pg.text.slice(pos));
  $("#viewer").innerHTML = html || `<span class="muted">${esc(t("an.emptypage"))}</span>`;
  $("#pginfo").textContent = t("an.pageof", { p: V.page, n: nums.length });
  $("#pgmeta").textContent = `${t("pm." + pg.method)}${pg.quality != null ? " · " + t("an.quality") + " " + Math.round(pg.quality) + "%" : ""}`;
  if (focus) { const m = $(`mark[data-id="${focus}"]`); if (m) { m.classList.add("focus"); m.scrollIntoView({ block: "center" }); } }
}

/* ---------------- administration ---------------- */
async function viewAccount() {
  $("#app").innerHTML = shell("", `<h1>${esc(t("acc.title"))}</h1><div class="card field"><form data-form="password">
  <label for="cp">${esc(t("acc.current"))}</label><input id="cp" type="password" autocomplete="current-password" required>
  <label for="np">${esc(t("acc.new"))}</label><input id="np" type="password" autocomplete="new-password" required><p class="small muted">${esc(t("acc.policy"))}</p>
  <p><button class="primary">${esc(t("acc.change"))}</button></p></form></div>`);
}
async function viewAdmin() {
  if (!can("admin")) { location.hash = "#/dashboard"; return; }
  const tab = S.v.adminTab || "users";
  const tabs = ["users", "categories", "rules", "settings", "audit"];
  let body = "";
  if (tab === "users") {
    const us = await api("/admin/users"); S.v.users = us;
    body = `<div class="card"><h2>${esc(t("adm.newuser"))}</h2><form data-form="newuser" class="row inline"><input id="nu-name" placeholder="${esc(t("adm.name"))}" required aria-label="${esc(t("adm.name"))}">
    <input id="nu-email" type="email" placeholder="${esc(t("login.email"))}" required aria-label="${esc(t("login.email"))}"><input id="nu-pw" type="password" placeholder="${esc(t("login.password"))}" required aria-label="${esc(t("login.password"))}" autocomplete="new-password">
    <select id="nu-role" aria-label="${esc(t("adm.role"))}">${["analyst", "reader", "admin"].map((r) => `<option value="${r}">${esc(t("role." + r))}</option>`).join("")}</select><button class="primary">${esc(t("act.create"))}</button></form></div>
    <div class="card tablewrap"><table><thead><tr><th>${esc(t("adm.name"))}</th><th>${esc(t("login.email"))}</th><th>${esc(t("adm.role"))}</th><th>${esc(t("col.status"))}</th><th>${esc(t("col.actions"))}</th></tr></thead><tbody>
    ${us.map((u) => `<tr><td>${esc(u.display_name)}</td><td>${esc(u.email)}</td><td><select data-change="urole" data-id="${u.id}" aria-label="${esc(t("adm.role"))}">${["admin", "analyst", "reader"].map((r) => `<option value="${r}" ${u.role === r ? "selected" : ""}>${esc(t("role." + r))}</option>`).join("")}</select></td>
    <td>${u.active ? esc(t("adm.active")) : esc(t("adm.disabled"))}${u.locked ? " 🔒" : ""}</td><td class="row"><button data-act="toggle-user" data-id="${u.id}">${esc(u.active ? t("adm.disable") : t("adm.enable"))}</button><button data-act="reset-pw" data-id="${u.id}">${esc(t("adm.resetpw"))}</button></td></tr>`).join("")}</tbody></table></div>`;
  } else if (tab === "categories") {
    const cs = await api("/categories"); S.cats = cs;
    body = `<div class="card tablewrap"><table><thead><tr><th>${esc(t("col.category"))}</th><th>${esc(t("adm.desc"))}</th><th>${esc(t("adm.active"))}</th><th>${esc(t("adm.threshold"))}</th></tr></thead><tbody>
    ${cs.map((c) => `<tr><td>${esc(c["name_" + S.lang])}${c.sensitivity >= 3 ? ` <span class="chip">${esc(t("adm.enhanced"))}</span>` : ""}</td><td class="small">${esc(c["desc_" + S.lang])}</td>
    <td><input type="checkbox" data-change="cat-active" data-code="${c.code}" ${c.active ? "checked" : ""} aria-label="${esc(t("adm.active"))}"></td>
    <td><input type="number" step="0.05" min="0.05" max="1" value="${c.threshold}" data-change="cat-thr" data-code="${c.code}" aria-label="${esc(t("adm.threshold"))}" class="narrow"></td></tr>`).join("")}</tbody></table><p class="small muted">${esc(t("adm.thrhint"))}</p></div>`;
  } else if (tab === "rules") {
    const rs = await api("/admin/rules");
    body = `<div class="card"><h2>${esc(t("adm.newrule"))}</h2><form data-form="newrule" class="row inline"><input id="r-name" placeholder="${esc(t("adm.name"))}" required aria-label="${esc(t("adm.name"))}">
    <input id="r-pat" placeholder="${esc(t("adm.pattern"))}" required class="wide" aria-label="${esc(t("adm.pattern"))}"><select id="r-cat" aria-label="${esc(t("col.category"))}">${S.cats.map((c) => `<option value="${c.code}">${esc(c["name_" + S.lang])}</option>`).join("")}</select>
    <button class="primary">${esc(t("act.create"))}</button></form><p class="small muted">${esc(t("adm.rulehint"))}</p></div>
    <div class="card tablewrap"><table><thead><tr><th>${esc(t("adm.name"))}</th><th>${esc(t("adm.pattern"))}</th><th>${esc(t("col.category"))}</th><th></th></tr></thead><tbody>
    ${rs.map((r) => `<tr><td>${esc(r.name)}</td><td><code>${esc(r.pattern)}</code></td><td>${esc(catName(r.category))}</td><td><button class="danger" data-act="del-rule" data-id="${r.id}">${esc(t("act.delete"))}</button></td></tr>`).join("") || `<tr><td colspan="4" class="muted">${esc(t("adm.norules"))}</td></tr>`}</tbody></table></div>`;
  } else if (tab === "settings") {
    const s = await api("/admin/settings"); S.v.maxMb = s.max_upload_mb;
    body = `<div class="card field"><form data-form="settings"><label for="s1">${esc(t("set.maxmb"))}</label><input id="s1" type="number" min="1" max="200" value="${s.max_upload_mb}">
    <label for="s2">${esc(t("set.retention"))}</label><input id="s2" type="number" min="0" max="3650" value="${s.retention_days}"><p class="small muted">${esc(t("set.retentionhint"))}</p>
    <label for="s3">${esc(t("set.ocrlangs"))}</label><input id="s3" value="${esc(s.ocr_langs)}" pattern="[a-z_]{3,8}(\\+[a-z_]{3,8}){0,3}"><p class="small muted">${esc(t("set.ocrhint"))}</p>
    <label for="s4">${esc(t("set.ocrq"))}</label><input id="s4" type="number" min="0" max="100" value="${s.ocr_min_quality}">
    <p class="row"><button class="primary">${esc(t("act.save"))}</button><button type="button" data-act="purge">${esc(t("set.purge"))}</button></p></form></div>`;
  } else {
    const log = await api("/admin/audit?limit=200");
    body = `<div class="card tablewrap"><p class="small muted">${esc(t("aud.hint"))}</p><table><thead><tr><th>${esc(t("col.date"))}</th><th>${esc(t("aud.user"))}</th><th>${esc(t("aud.action"))}</th><th>${esc(t("aud.target"))}</th><th>${esc(t("aud.result"))}</th></tr></thead><tbody>
    ${log.map((l) => `<tr><td>${fmt(l.ts)}</td><td>${l.user_id ?? "—"}</td><td>${esc(l.action)}</td><td>${esc(l.target_type)} ${l.target_id ?? ""}</td><td>${esc(l.result)}</td></tr>`).join("")}</tbody></table></div>`;
  }
  $("#app").innerHTML = shell("admin", `<h1>${esc(t("nav.admin"))}</h1><div class="tabs" role="tablist">${tabs.map((x) => `<button role="tab" data-act="admin-tab" data-tab="${x}" aria-selected="${x === tab}">${esc(t("adm.tab." + x))}</button>`).join("")}</div>${body}`);
}

/* ---------------- boîtes de dialogue ---------------- */
function dialog(html) { const d = $("#dlg"); d.innerHTML = html + `<form method="dialog" class="row end"><button>${esc(t("act.close"))}</button></form>`; d.showModal(); }

/* ---------------- actions (délégation d'événements) ---------------- */
const act = {
  lang: (b) => { S.lang = b.dataset.lang; localStorage.setItem("dg_lang", S.lang); route(); },
  logout: safe(async () => { try { await api("/auth/logout", { method: "POST" }); } catch { /* ignore */ } clearSession(); S.cats = []; location.hash = "#/login"; route(); }),
  register: () => dialog(`<h2>${esc(t("login.register"))}</h2><form data-form="register"><label for="rn">${esc(t("adm.name"))}</label><input id="rn" required><label for="re">${esc(t("login.email"))}</label><input id="re" type="email" required>
    <label for="rp">${esc(t("login.password"))}</label><input id="rp" type="password" required autocomplete="new-password"><p class="small muted">${esc(t("acc.policy"))}</p><button class="primary">${esc(t("login.register"))}</button></form>`),
  analyze: safe(async (b) => { const r = await api(`/documents/${b.dataset.id}/analyze`, { method: "POST" }); location.hash = `#/analysis/${r.analysis_id}`; }),
  "delete-doc": safe(async (b) => { if (!confirm(t("confirm.delete"))) return; await api(`/documents/${b.dataset.id}`, { method: "DELETE" }); toast(t("doc.deleted")); viewDocuments(); }),
  share: safe(async (b) => {
    const id = b.dataset.id, [dir, doc] = await Promise.all([api("/directory"), api(`/documents/${id}`)]);
    dialog(`<h2>${esc(t("act.share"))}</h2><p class="small muted">${esc(t("share.hint"))}</p>${dir.map((u) => `<label class="check"><input type="checkbox" data-change="share" data-doc="${id}" data-user="${u.id}" ${doc.shared_with.includes(u.id) ? "checked" : ""}> ${esc(u.display_name)} <span class="muted small">(${esc(t("role." + u.role))})</span></label>`).join("")}`);
  }),
  "cat-filter": (b) => { const V = S.v.an; V.f.category = V.f.category === b.dataset.code ? "" : b.dataset.code; route(); },
  "open-det": (b) => { const V = S.v.an; V.sel = +b.dataset.id; document.querySelectorAll("tr.sel").forEach((r) => r.classList.remove("sel")); document.querySelector(`tr[data-id="${V.sel}"]`)?.classList.add("sel"); safe(loadPage)(+b.dataset.page, V.sel); },
  decide: safe(async (b) => { await api(`/detections/${b.dataset.id}`, { method: "PATCH", body: { decision: b.dataset.d } }); S.v.an.sel = +b.dataset.id; await viewAnalysis(S.v.an.id); }),
  history: safe(async (b) => { const h = await api(`/detections/${b.dataset.id}/history`); dialog(`<h2>${esc(t("act.history"))}</h2>${h.length ? `<ul>${h.map((x) => `<li>${fmt(x.at)} — ${esc(x.user)} — ${esc(t("dec." + x.decision))}${x.comment ? " — " + esc(x.comment) : ""}</li>`).join("")}</ul>` : `<p class="muted">${esc(t("hist.none"))}</p>`}`); }),
  page: safe(async (b) => { const V = S.v.an, nums = V.a.pages.map((p) => p.page), i = nums.indexOf(V.page) + +b.dataset.p; if (i >= 0 && i < nums.length) { V.sel = null; await loadPage(nums[i]); } }),
  export: safe(async (b) => {
    if (b.dataset.type === "redacted" && !confirm(t("confirm.redact"))) return;
    const e = await api(`/analyses/${S.v.an.id}/exports`, { method: "POST", body: { type: b.dataset.type, lang: S.lang } });
    toast(t("exp.done")); if (e.unreviewed && b.dataset.type === "redacted") toast(t("exp.unreviewed", { n: e.unreviewed }));
    await viewAnalysis(S.v.an.id);
  }),
  download: safe(async (b) => {
    const r = await fetch(`${API}/exports/${b.dataset.id}/download`, { headers: { Authorization: "Bearer " + S.token } });
    if (!r.ok) throw { code: "not_found" };
    const url = URL.createObjectURL(await r.blob()), a = document.createElement("a");
    a.href = url; a.download = b.dataset.name; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 2000);
  }),
  "admin-tab": (b) => { S.v.adminTab = b.dataset.tab; safe(viewAdmin)(); },
  "toggle-user": safe(async (b) => { const u = S.v.users.find((x) => x.id === +b.dataset.id); await api(`/admin/users/${u.id}`, { method: "PATCH", body: { active: !u.active } }); viewAdmin(); }),
  "reset-pw": safe(async (b) => { const pw = prompt(t("adm.newpw")); if (!pw) return; await api(`/admin/users/${b.dataset.id}`, { method: "PATCH", body: { password: pw } }); toast(t("saved")); }),
  "del-rule": safe(async (b) => { if (!confirm(t("confirm.delete"))) return; await api(`/admin/rules/${b.dataset.id}`, { method: "DELETE" }); viewAdmin(); }),
  purge: safe(async () => { if (!confirm(t("confirm.purge"))) return; const r = await api("/admin/purge", { method: "POST" }); toast(t("set.purged", { n: r.deleted_documents })); }),
};
document.addEventListener("click", (e) => { const b = e.target.closest("[data-act]"); if (b && act[b.dataset.act]) { if (b.tagName === "A") e.preventDefault(); act[b.dataset.act](b, e); } });

document.addEventListener("change", safe(async (e) => {
  const el = e.target, k = el.dataset.change;
  if (el.dataset.filter) { const V = S.v.an; V.f[el.dataset.filter] = el.type === "checkbox" ? (el.checked ? 0.7 : 0) : el.value; return route(); }
  if (el.dataset.docfilter) { S.v.docFilter[el.dataset.docfilter] = el.value; return viewDocuments(); }
  if (k === "recat" && el.value) { await api(`/detections/${el.dataset.id}`, { method: "PATCH", body: { decision: "recategorize", category: el.value } }); await viewAnalysis(S.v.an.id); }
  if (k === "urole") { await api(`/admin/users/${el.dataset.id}`, { method: "PATCH", body: { role: el.value } }); toast(t("saved")); }
  if (k === "cat-active") { await api(`/admin/categories/${el.dataset.code}`, { method: "PATCH", body: { active: el.checked } }); toast(t("saved")); }
  if (k === "cat-thr") { await api(`/admin/categories/${el.dataset.code}`, { method: "PATCH", body: { threshold: +el.value } }); toast(t("saved")); }
  if (k === "share") { const m = el.checked ? "POST" : "DELETE"; await api(`/documents/${el.dataset.doc}/shares${el.checked ? "" : "/" + el.dataset.user}`, { method: m, body: el.checked ? { user_id: +el.dataset.user } : undefined }); toast(t("saved")); }
}));
let typing;
document.addEventListener("input", (e) => {
  const el = e.target;
  if (el.dataset.filter === "q") { clearTimeout(typing); typing = setTimeout(() => { S.v.an.f.q = el.value; route(); }, 400); }
  if (el.dataset.docfilter === "q") { clearTimeout(typing); typing = setTimeout(() => { S.v.docFilter.q = el.value; safe(viewDocuments)(); }, 350); }
});

document.addEventListener("submit", safe(async (e) => {
  const form = e.target.dataset.form; if (!form) return; e.preventDefault();
  const v = (id) => $("#" + id).value;
  if (form === "login") {
    try {
      const r = await api("/auth/login", { method: "POST", body: { email: v("em"), password: v("pw") } });
      S.token = r.access_token; S.user = r.user; localStorage.setItem("dg_token", S.token); location.hash = "#/dashboard"; route();
    } catch (err) { const box = $("#lerr"); box.hidden = false; box.textContent = errMsg(err.code); }
  } else if (form === "register") {
    await api("/auth/register", { method: "POST", body: { display_name: v("rn"), email: v("re"), password: v("rp") } }); $("#dlg").close(); toast(t("login.registered"));
  } else if (form === "password") {
    const r = await api("/auth/password", { method: "POST", body: { current_password: v("cp"), new_password: v("np") } });
    S.token = r.access_token; localStorage.setItem("dg_token", S.token); e.target.reset(); toast(t("saved"));
  } else if (form === "manual") {
    await api(`/analyses/${S.v.an.id}/detections`, { method: "POST", body: { page: S.v.an.page, value: v("mv"), category: v("mc") } }); toast(t("saved")); await viewAnalysis(S.v.an.id);
  } else if (form === "newuser") {
    await api("/admin/users", { method: "POST", body: { display_name: v("nu-name"), email: v("nu-email"), password: v("nu-pw"), role: v("nu-role") } }); toast(t("saved")); viewAdmin();
  } else if (form === "newrule") {
    await api("/admin/rules", { method: "POST", body: { name: v("r-name"), pattern: v("r-pat"), category: v("r-cat") } }); toast(t("saved")); viewAdmin();
  } else if (form === "settings") {
    await api("/admin/settings", { method: "PUT", body: { max_upload_mb: +v("s1"), retention_days: +v("s2"), ocr_langs: v("s3"), ocr_min_quality: +v("s4") } }); toast(t("saved"));
  }
}));

route();
