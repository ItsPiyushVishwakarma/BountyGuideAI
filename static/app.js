/* BountyGuideAI front-end — plain JS, no build step, no CDN.
 * Hash router → view functions that render into #view.
 * SECURITY: everything user-supplied goes through esc() — you WILL paste XSS
 * payloads into this app, so it must never render them as HTML. */
"use strict";

// ------------------------------------------------------------------ helpers
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const money = (n) => "$" + Math.round(n || 0).toLocaleString();
const view = () => $("#view");
const META = { bug_classes: {}, phases: [], items: [], statuses: [] };
const GUIDE_CLASSES = new Set(); // filled at boot from /api/guides

async function api(method, path, body) {
  const res = await fetch(path, { method, headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined });
  let data = null;
  try { data = await res.json(); } catch { /* empty */ }
  if (!res.ok) {
    const err = new Error((data && (data.detail?.message || data.detail)) || res.statusText);
    err.status = res.status; err.detail = data?.detail;
    throw err;
  }
  return data;
}
const GET = (p) => api("GET", p), POST = (p, b) => api("POST", p, b), PUT = (p, b) => api("PUT", p, b), DEL = (p) => api("DELETE", p);

function toast(msg, isErr = false) {
  const t = $("#toast");
  t.textContent = msg; t.className = "toast" + (isErr ? " err" : "");
  clearTimeout(t._h); t._h = setTimeout(() => t.classList.add("hidden"), isErr ? 5000 : 2200);
}
function openModal(html) { $("#modal-body").innerHTML = html; $("#modal").classList.remove("hidden"); const f = $("#modal-body input, #modal-body textarea, #modal-body select"); f && f.focus(); }
function closeModal() { $("#modal").classList.add("hidden"); $("#modal-body").innerHTML = ""; }
document.addEventListener("click", (e) => {
  if (e.target.matches("[data-close]") || e.target.id === "modal") closeModal();
  const cp = e.target.closest("[data-copy]");
  if (cp) { copyText(cp.dataset.copy || $(cp.dataset.copyFrom)?.innerText || ""); }
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closeModal();
  if (e.target.matches("input, textarea, select")) return;
  const map = { g: "#/", p: "#/programs", f: "#/findings", l: "#/library", c: "#/coach", s: "#/settings" };
  if (map[e.key]) location.hash = map[e.key];          // keyboard shortcuts
  if (e.key === "n" && $(".fab")) $(".fab").click();
});
async function copyText(t) {
  try { await navigator.clipboard.writeText(t); toast("Copied ✓"); }
  catch { const a = document.createElement("textarea"); a.value = t; document.body.appendChild(a); a.select(); document.execCommand("copy"); a.remove(); toast("Copied ✓"); }
}

/** Tiny, safe markdown renderer for AI answers (escapes first). */
function md(src) {
  const blocks = String(src || "").split(/```/);
  return blocks.map((chunk, i) => {
    if (i % 2) return `<pre><code>${esc(chunk.replace(/^\w*\n/, ""))}</code></pre>`;
    let html = "", list = null;
    const close = () => { if (list) { html += `</${list}>`; list = null; } };
    for (const raw of chunk.split("\n")) {
      let line = esc(raw)
        .replace(/`([^`]+)`/g, "<code>$1</code>")
        .replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>")
        .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
      let m;
      if ((m = line.match(/^(#{1,4})\s+(.*)/))) { close(); html += `<h3>${m[2]}</h3>`; }
      else if ((m = line.match(/^\s*[-*]\s+(.*)/))) { if (list !== "ul") { close(); html += "<ul>"; list = "ul"; } html += `<li>${m[1]}</li>`; }
      else if ((m = line.match(/^\s*\d+[.)]\s+(.*)/))) { if (list !== "ol") { close(); html += "<ol>"; list = "ol"; } html += `<li>${m[1]}</li>`; }
      else if (!line.trim()) { close(); }
      else { close(); html += `<p>${line}</p>`; }
    }
    close();
    return html;
  }).join("");
}

// badges
const scopeBadge = (s) => `<span class="badge b-${esc(s)}">${{ in: "✓ IN SCOPE", out: "⛔ OUT OF SCOPE", unknown: "? SCOPE UNCONFIRMED" }[s] || esc(s)}</span>`;
const autoBadge = (a) => `<span class="badge b-auto-${esc(a)}">${{ yes: "🤖 Automation OK", no: "🚫 NO automation", limited: "⚠ Limited automation" }[a] || esc(a)}</span>`;
const statusBadge = (s) => `<span class="badge st-${esc(s)}">${esc(s)}</span>`;
const sevBadge = (s) => `<span class="badge b-sev-${esc(s)}">${esc(s)}</span>`;
const bcLabel = (k) => META.bug_classes[k]?.label || k;
const progress = (pct) => `<div class="progress" title="${pct}%"><i style="width:${Math.max(0, Math.min(100, pct))}%"></i></div>`;
const opt = (v, cur, label) => `<option value="${esc(v)}" ${String(v) === String(cur ?? "") ? "selected" : ""}>${esc(label ?? v)}</option>`;
const bugClassOptions = (cur, withAny = false) => (withAny ? opt("", cur, "Any bug class") : "") +
  Object.entries(META.bug_classes).filter(([k]) => !["recon", "report"].includes(k)).map(([k, v]) => opt(k, cur, v.label)).join("");
function bars(obj, fmt = (v) => v) {
  const entries = Object.entries(obj || {});
  if (!entries.length) return `<div class="empty small">No data yet</div>`;
  const max = Math.max(...entries.map(([, v]) => v), 1);
  return `<div class="bars">${entries.map(([k, v]) => `<div class="bar"><span>${esc(k)}</span><div class="track"><i style="width:${(100 * v) / max}%"></i></div><span class="n">${esc(fmt(v))}</span></div>`).join("")}</div>`;
}
/** Read a form into an object (checkboxes → booleans). */
function formData(form) {
  const o = {};
  for (const el of form.elements) {
    if (!el.name) continue;
    o[el.name] = el.type === "checkbox" ? el.checked : el.value;
  }
  return o;
}
function field(name, label, value, type = "text", extra = "") {
  if (type === "textarea") return `<div class="field"><label>${label}</label><textarea name="${name}" ${extra}>${esc(value)}</textarea></div>`;
  return `<div class="field"><label>${label}</label><input name="${name}" type="${type}" value="${esc(value)}" ${extra}></div>`;
}
function selectField(name, label, optionsHtml, extra = "") {
  return `<div class="field"><label>${label}</label><select name="${name}" ${extra}>${optionsHtml}</select></div>`;
}

// ------------------------------------------------------------------- router
const NAV = [["#/", "🏠", "Home"], ["#/programs", "🗂", "Programs"], ["#/findings", "🐞", "Findings"], ["#/library", "📚", "Library"], ["#/coach", "🧠", "Coach"], ["#/settings", "⚙", "Settings"]];
const ROUTES = [
  [/^#?\/?$/, viewDashboard],
  [/^#\/programs$/, viewPrograms],
  [/^#\/program\/(\d+)$/, viewProgram],
  [/^#\/target\/(\d+)$/, viewTarget],
  [/^#\/findings$/, viewFindings],
  [/^#\/finding\/(new|\d+)$/, viewFinding],
  [/^#\/library(?:\/(guides|payloads|cves))?$/, viewLibrary],
  [/^#\/guide\/(\w+)$/, viewGuide],
  [/^#\/coach$/, viewCoach],
  [/^#\/settings$/, viewSettings],
];
async function route() {
  const h = location.hash || "#/";
  const base = "#/" + (h.split("/")[1] || "");
  const navHtml = NAV.map(([href, icon, label]) => {
    const on = href === "#/" ? base === "#/" : base === href || (href === "#/programs" && base === "#/program") || (href === "#/findings" && base === "#/finding") || (href === "#/library" && base === "#/guide");
    return `<a href="${href}" class="${on ? "on" : ""}"><span>${icon}</span>${label}</a>`;
  }).join("");
  $("#bottomnav").innerHTML = navHtml;
  $("#topnav").innerHTML = navHtml;
  closeModal();
  for (const [re, fn] of ROUTES) {
    const m = h.match(re);
    if (m) {
      view().innerHTML = `<div class="loading">Loading…</div>`;
      try { await fn(...m.slice(1)); } catch (e) { view().innerHTML = `<div class="empty">Error: ${esc(e.message)}</div>`; }
      window.scrollTo(0, 0);
      return;
    }
  }
  view().innerHTML = `<div class="empty">Not found</div>`;
}
window.addEventListener("hashchange", route);

// ================================================================ DASHBOARD
async function viewDashboard() {
  const d = await GET("/api/dashboard");
  const focus = d.focus.length ? d.focus.map((f) => `
    <a class="card link next-card" href="#/target/${f.target_id}">
      <div class="row between"><b>${esc(f.title)}</b><span class="badge">${esc(bcLabel(f.bug_class))}</span></div>
      <div class="small muted">${esc(f.program)} · <span class="mono">${esc(f.target)}</span></div>
      <div class="reasons">${f.reasons.map(esc).join(" · ")}</div>
    </a>`).join("") : `<div class="empty">Mark a program <b>active</b> and add an in-scope target — your personalised to-test list appears here.</div>`;
  const stale = d.stale.length ? d.stale.map((f) => `
    <a class="card link" href="#/finding/${f.id}"><div class="row between"><b>${esc(f.title)}</b><span class="badge b-stale">⏰ ${f.days_in_status}d in ${esc(f.status)}</span></div>
    <div class="small muted">${esc(f.program_name)} — consider a polite follow-up comment</div></a>`).join("") : `<div class="empty small">No stale submissions 👌</div>`;

  view().innerHTML = `
    <h1>Today</h1>
    <div class="kpis">
      <div class="card kpi good"><div class="v">${money(d.total_earned)}</div><div class="l">Total earned</div></div>
      <div class="card kpi warn"><div class="v">${money(d.pending_usd)}</div><div class="l">Pending</div></div>
      <div class="card kpi"><div class="v">${d.success_rate}%</div><div class="l">Success (${d.paid_count}/${d.submitted})</div></div>
      <div class="card kpi"><div class="v">${d.dupe_rate}%</div><div class="l">Dupe rate</div></div>
      <div class="card kpi"><div class="v">${d.hours}h</div><div class="l">Hours logged</div></div>
      <div class="card kpi good"><div class="v">${money(d.per_hour)}/h</div><div class="l">Your hourly rate</div></div>
      <div class="card kpi" style="grid-column: span 2"><div class="v" style="font-size:1.05rem">${d.best_program ? `<a href="#/program/${d.best_program.id}">${esc(d.best_program.name)}</a> · ${money(d.best_program.roi)}/h` : "—"}</div><div class="l">Best ROI program</div></div>
    </div>
    <h2>🎯 Test next <span class="small muted" style="text-transform:none">(ranked by ROI + your history)</span></h2>
    <div class="grid two">${focus}</div>
    <h2>⏰ Stale follow-ups (14d+)</h2><div class="stack">${stale}</div>
    <div class="grid two">
      <div><h2>Submissions by status</h2><div class="card">${bars(d.by_status)}</div></div>
      <div><h2>Bugs by class</h2><div class="card">${bars(d.by_class)}</div></div>
      <div><h2>Earned by class</h2><div class="card">${bars(d.earned_by_class, money)}</div></div>
      <div><h2>Earnings by month</h2><div class="card">${bars(d.monthly, money)}</div></div>
    </div>
    <h2>Programs by ROI</h2>
    <div class="card"><table><tr><th>Program</th><th>Earned</th><th>Hours</th><th>$/h</th></tr>
      ${d.programs.map((p) => `<tr><td><a href="#/program/${p.id}">${esc(p.name)}</a></td><td>${money(p.earned)}</td><td>${p.hours}</td><td>${p.roi == null ? "—" : money(p.roi)}</td></tr>`).join("")}
    </table></div>`;
}

// ================================================================= PROGRAMS
async function viewPrograms() {
  const list = await GET("/api/programs");
  view().innerHTML = `
    <div class="row between"><h1>Programs</h1></div>
    <div class="grid two">${list.map(programCard).join("") || `<div class="empty">No programs yet. Tap “+ Program”.</div>`}</div>
    <button class="primary fab" id="add">+ Program</button>`;
  $("#add").onclick = () => programForm();
}
function programCard(p) {
  return `<a class="card link" href="#/program/${p.id}">
    <div class="row between"><h3>${esc(p.name)}</h3><span class="badge b-${esc(p.status)}">${esc(p.status)}</span></div>
    <div class="row small muted">${esc(p.platform)} · ${p.targets} targets · ${p.findings} findings</div>
    <div class="row" style="margin-top:.4rem">${autoBadge(p.automation)}<span class="badge">${money(p.earned)} · ${p.roi == null ? "no hours" : money(p.roi) + "/h"}</span></div>
  </a>`;
}
function programForm(p = {}) {
  const platforms = ["HackerOne", "Bugcrowd", "Intigriti", "YesWeHack", "self-hosted"];
  openModal(`
    <h2>${p.id ? "Edit" : "New"} program</h2>
    <form id="pf">
      ${field("name", "Name *", p.name, "text", "required")}
      <div class="grid two">
        ${selectField("platform", "Platform", platforms.map((x) => opt(x, p.platform)).join(""))}
        ${selectField("status", "Status", ["watching", "active", "paused"].map((x) => opt(x, p.status)).join(""))}
        ${selectField("automation", "Automation allowed?", [["no", "No"], ["limited", "Limited"], ["yes", "Yes"]].map(([v, l]) => opt(v, p.automation || "no", l)).join(""))}
        ${field("launch_date", "Launch date", p.launch_date || "", "date")}
      </div>
      ${field("url", "Program URL", p.url, "url")}
      <label>Payout table</label>
      <div class="grid two">
        ${field("payout_low", "Low", p.payout_low)}${field("payout_medium", "Medium", p.payout_medium)}
        ${field("payout_high", "High", p.payout_high)}${field("payout_critical", "Critical", p.payout_critical)}
      </div>
      ${field("in_scope", "In-scope assets (one per line, wildcards OK: *.example.com)", p.in_scope, "textarea")}
      ${field("out_scope", "Out-of-scope (one per line — always wins)", p.out_scope, "textarea")}
      ${field("guidelines", "Program guidelines (paste)", p.guidelines, "textarea")}
      ${field("scope_notes", "Scope notes", p.scope_notes, "textarea")}
      ${field("notes", "My notes", p.notes, "textarea")}
      <div class="row"><button class="primary" type="submit">Save</button>${p.id ? `<button type="button" class="danger ghost" id="pdel">Delete program</button>` : ""}</div>
    </form>`);
  $("#pf").onsubmit = async (e) => {
    e.preventDefault();
    try {
      const saved = p.id ? await PUT(`/api/programs/${p.id}`, formData(e.target)) : await POST("/api/programs", formData(e.target));
      closeModal(); toast("Saved ✓");
      location.hash === `#/program/${saved.id}` ? route() : (location.hash = `#/program/${saved.id}`);
    } catch (err) { toast(err.message, true); }
  };
  if (p.id) $("#pdel").onclick = async () => {
    if (!confirm(`Delete "${p.name}" and all its targets/checklists? Findings are kept.`)) return;
    await DEL(`/api/programs/${p.id}`); closeModal(); location.hash = "#/programs";
  };
}

// ---- simple work timer (UI state only → saved as a TimeLog when stopped)
const timer = {
  get() { try { return JSON.parse(localStorage.getItem("bg_timer")); } catch { return null; } },
  start(pid) { localStorage.setItem("bg_timer", JSON.stringify({ pid, t: Date.now() })); },
  clear() { localStorage.removeItem("bg_timer"); },
};

async function viewProgram(id) {
  const p = await GET(`/api/programs/${id}`);
  const t = timer.get();
  const running = t && String(t.pid) === String(id);
  const otherRunning = t && !running;
  view().innerHTML = `
    <div class="row between"><h1>${esc(p.name)}</h1><button class="sm" id="edit">✎ Edit</button></div>
    <div class="row">${autoBadge(p.automation)}<span class="badge b-${esc(p.status)}">${esc(p.status)}</span><span class="badge">${esc(p.platform)}</span>
      ${p.url ? `<a class="badge" href="${esc(p.url)}" target="_blank" rel="noopener">Program page ↗</a>` : ""}</div>
    <div class="kpis" style="margin-top:.8rem">
      <div class="card kpi good"><div class="v">${money(p.earned)}</div><div class="l">Earned</div></div>
      <div class="card kpi"><div class="v">${p.hours}h</div><div class="l">Hours</div></div>
      <div class="card kpi"><div class="v">${p.roi == null ? "—" : money(p.roi) + "/h"}</div><div class="l">ROI score</div></div>
      <div class="card kpi"><div class="v">${p.findings}</div><div class="l">Findings</div></div>
    </div>
    <div class="card" style="margin-top:.8rem">
      <div class="row between"><b>⏱ Time</b><span class="timer" id="tclock"></span></div>
      <div class="row" style="margin-top:.4rem">
        <button id="tbtn" class="${running ? "danger" : "primary"}">${running ? "■ Stop & log" : "▶ Start timer"}</button>
        <button class="sm" data-min="15">+15m</button><button class="sm" data-min="30">+30m</button><button class="sm" data-min="60">+1h</button><button class="sm" data-min="120">+2h</button>
      </div>
      ${otherRunning ? `<div class="small muted" style="margin-top:.3rem">A timer is running on another program.</div>` : ""}
    </div>

    <div class="tabs"><button class="on" data-tab="targets">Assets (${p.target_list.length})</button><button data-tab="scope">Scope & payouts</button><button data-tab="notes">Guidelines & notes</button></div>

    <section data-pane="targets">
      <div class="row between"><h3 style="margin:.2rem 0">Assets / recon</h3><button class="sm primary" id="reconbtn">📥 Import recon output</button></div>
      <div class="card">
        <label>Add assets — paste one per line (hosts, URLs, features). Scope is checked automatically.</label>
        <textarea id="tnew" placeholder="api.example.com&#10;https://app.example.com/settings/team"></textarea>
        <div id="tpreview" class="small" style="margin:.3rem 0"></div>
        <div class="row"><select id="tkind" style="max-width:160px">${["host", "url", "endpoint", "feature", "ip"].map((k) => opt(k, "host")).join("")}</select>
          <input id="ttech" placeholder="Tech (optional): React, GraphQL…" style="flex:1;min-width:160px"><button class="primary" id="tadd">Add</button></div>
      </div>
      <div class="chips" id="afilter" style="margin-top:.7rem">
        ${[["", "All"], ["flagged", "⚑ Interesting"], ["in", "✓ In scope"], ["out", "⛔ Out"], ["new", "New"], ["reviewed", "Reviewed"], ["dead", "Dead"]].map(([v, l], i) => `<button class="chip ${i ? "" : "on"}" data-af="${v}">${l}</button>`).join("")}
      </div>
      <div id="assetlist" class="stack" style="margin-top:.6rem"></div>
    </section>

    <section data-pane="scope" class="hidden">
      <div class="grid two">
        <div class="card"><b style="color:var(--good)">✓ In scope</b><pre class="scope-list">${esc(p.in_scope) || "—"}</pre></div>
        <div class="card"><b style="color:var(--bad)">⛔ Out of scope</b><pre class="scope-list">${esc(p.out_scope) || "—"}</pre></div>
      </div>
      <div class="card" style="margin-top:.8rem"><table>
        <tr><th>Low</th><th>Medium</th><th>High</th><th>Critical</th></tr>
        <tr><td>${esc(p.payout_low) || "—"}</td><td>${esc(p.payout_medium) || "—"}</td><td>${esc(p.payout_high) || "—"}</td><td>${esc(p.payout_critical) || "—"}</td></tr></table></div>
      <div class="card" style="margin-top:.8rem"><label>Quick scope check</label><div class="row"><input id="sc" placeholder="paste a host or URL"><span id="scr"></span></div></div>
    </section>

    <section data-pane="notes" class="hidden stack">
      <div class="card"><b>Guidelines</b><pre class="scope-list">${esc(p.guidelines) || "—"}</pre></div>
      <div class="card"><b>Scope notes</b><pre class="scope-list">${esc(p.scope_notes) || "—"}</pre></div>
      <div class="card"><b>My notes</b><pre class="scope-list">${esc(p.notes) || "—"}</pre></div>
      <div class="card"><b>Recent time logs</b>${p.timelogs.map((l) => `<div class="small">${esc(l.logged_at.slice(0, 10))} · ${l.minutes}m ${esc(l.note)}</div>`).join("") || `<div class="small muted">none</div>`}</div>
    </section>`;

  $("#edit").onclick = () => programForm(p);
  $$(".tabs button").forEach((b) => (b.onclick = () => {
    $$(".tabs button").forEach((x) => x.classList.toggle("on", x === b));
    $$("[data-pane]").forEach((s) => s.classList.toggle("hidden", s.dataset.pane !== b.dataset.tab));
  }));
  const logMin = async (m, note = "") => { await POST(`/api/programs/${id}/time`, { minutes: m, note }); toast(`Logged ${m} min ✓`); route(); };
  $$("[data-min]").forEach((b) => (b.onclick = () => logMin(+b.dataset.min)));
  $("#tbtn").onclick = async () => {
    if (running) { const m = Math.max(1, Math.round((Date.now() - t.t) / 60000)); timer.clear(); await logMin(m, "timer"); }
    else { if (otherRunning && !confirm("Another timer is running. Replace it (its time will be lost)?")) return; timer.start(id); route(); }
  };
  if (running) {
    const tick = () => { const el = $("#tclock"); if (!el) return clearInterval(iv); const s = Math.floor((Date.now() - t.t) / 1000); el.textContent = `${Math.floor(s / 3600)}:${String(Math.floor(s / 60) % 60).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`; };
    const iv = setInterval(tick, 1000); tick();
  }
  // live scope preview while pasting targets
  let deb;
  const preview = () => {
    clearTimeout(deb);
    deb = setTimeout(async () => {
      const lines = $("#tnew").value.split("\n").map((s) => s.trim()).filter(Boolean).slice(0, 30);
      const res = await Promise.all(lines.map((v) => POST("/api/scope-check", { program_id: id, value: v }).then((r) => [v, r])));
      $("#tpreview").innerHTML = res.map(([v, r]) => `<div>${scopeBadge(r.state)} <span class="mono">${esc(v)}</span>${r.rule ? ` <span class="muted">(${esc(r.rule)})</span>` : ""}</div>`).join("");
    }, 300);
  };
  $("#tnew").oninput = preview;
  $("#tadd").onclick = async () => {
    const value = $("#tnew").value.trim();
    if (!value) return;
    try {
      const created = await POST(`/api/programs/${id}/targets`, { value, kind: $("#tkind").value, tech: $("#ttech").value });
      const out = created.filter((c) => c.scope_state === "out").length;
      toast(`Added ${created.length} asset(s)` + (out ? ` — ⛔ ${out} OUT OF SCOPE` : ""), out > 0);
      $("#tnew").value = ""; $("#tpreview").innerHTML = ""; loadAssets();
    } catch (e) { toast(e.message, true); }
  };

  // ---- assets list + filters
  let af = "";
  const loadAssets = async () => {
    const qs = af === "flagged" ? "flagged=true" : af ? (["in", "out", "unknown"].includes(af) ? `scope=${af}` : `status=${af}`) : "";
    const assets = await GET(`/api/programs/${id}/assets${qs ? "?" + qs : ""}`);
    $("#assetlist").innerHTML = assets.map(assetCard).join("") || `<div class="empty">No assets${af ? " in this filter" : " yet — add or import some above"}.</div>`;
    $$("#assetlist [data-astatus]").forEach((sel) => (sel.onchange = async (e) => { e.preventDefault(); await PUT(`/api/targets/${sel.dataset.astatus}`, { status: sel.value }); toast("Updated ✓"); if (af) loadAssets(); }));
    $$("#assetlist [data-adel]").forEach((b) => (b.onclick = async (e) => { e.preventDefault(); if (confirm("Delete this asset and its checklist history?")) { await DEL(`/api/targets/${b.dataset.adel}`); loadAssets(); } }));
  };
  $$("#afilter [data-af]").forEach((b) => (b.onclick = () => { af = b.dataset.af; $$("#afilter [data-af]").forEach((x) => x.classList.toggle("on", x === b)); loadAssets(); }));
  loadAssets();
  $("#reconbtn").onclick = () => reconModal(id, loadAssets);
  $("#sc").oninput = async (e) => {
    const r = await POST("/api/scope-check", { program_id: id, value: e.target.value });
    $("#scr").innerHTML = e.target.value ? scopeBadge(r.state) : "";
  };
}

// =================================================================== TARGET
async function viewTarget(id) {
  const [t, cl] = await Promise.all([GET(`/api/targets/${id}`), GET(`/api/targets/${id}/checklist`)]);
  const scopeState = t.scope_state !== "unknown" ? t.scope_state : t.scope.state;
  const banner = {
    in: `✓ In scope${t.scope.rule ? ` — matches <span class="mono">${esc(t.scope.rule)}</span>` : " (confirmed manually)"}`,
    out: `⛔ OUT OF SCOPE${t.scope.rule ? ` — matches <span class="mono">${esc(t.scope.rule)}</span>` : ""}. Do NOT test this target.`,
    unknown: "? Scope not confirmed — check the program scope before testing anything here.",
  }[scopeState];

  view().innerHTML = `
    <div class="small"><a href="#/program/${t.program?.id}">← ${esc(t.program?.name || "program")}</a></div>
    <div class="row between"><h1 class="mono" style="word-break:break-all">${esc(t.value)}</h1><button class="sm" id="tedit">✎ Edit</button></div>
    <div class="scope-banner ${scopeState}">${banner}</div>
    <div class="row">${t.program ? autoBadge(t.program.automation) : ""}<span class="badge">${esc(t.kind)}</span>${t.tech ? `<span class="badge">${esc(t.tech)}</span>` : ""}</div>
    <div class="card" style="margin-top:.8rem"><div class="row between"><b>Overall progress</b><span>${cl.pct}%</span></div>${progress(cl.pct)}</div>

    <h2>🎯 Test this next</h2>
    <div class="grid three">${cl.next.map((n) => `
      <div class="card next-card"><b>${esc(n.title)}</b><div class="reasons">${n.reasons.map(esc).join(" · ")}</div>
      <div class="row" style="margin-top:.4rem"><button class="sm" data-jump="${esc(n.id)}">Open ↓</button></div></div>`).join("") || `<div class="empty">Everything covered — nice! Move on to the next target.</div>`}</div>

    <div class="tabs"><button class="on" data-tab="check">Checklist</button><button data-tab="assist">💡 Stuck? Next step</button><button data-tab="hist">History</button></div>

    <section data-pane="check">${cl.phases.map((ph) => `
      <details class="phase" ${ph.items.some((i) => i.status === "todo") && ph.pct < 100 ? "open" : ""}>
        <summary><b>${esc(ph.title)}</b><span class="small muted">${ph.pct}%</span>${progress(ph.pct)}</summary>
        <div class="small muted" style="padding:0 .9rem .6rem">${esc(ph.blurb)}</div>
        ${ph.items.map(itemHtml).join("")}
      </details>`).join("")}</section>

    <section data-pane="assist" class="hidden">
      <div class="card">
        <label>Paste what you see (a response, header, error, tool output, or your own note)</label>
        <textarea id="obs" placeholder='e.g. GET /api/v2/users/1234 → 403 {"error":"forbidden"}'></textarea>
        <div class="row" style="margin-top:.4rem"><select id="obc" style="max-width:220px">${bugClassOptions("", true)}</select>
          <button id="obr">⚡ Suggest (offline)</button><button class="primary" id="oba">🧠 Ask AI coach</button></div>
      </div>
      <div id="obout" class="stack" style="margin-top:.8rem"></div>
    </section>

    <section data-pane="hist" class="hidden"><div id="hist" class="card"><div class="loading">…</div></div></section>`;

  $$(".tabs button").forEach((b) => (b.onclick = async () => {
    $$(".tabs button").forEach((x) => x.classList.toggle("on", x === b));
    $$("[data-pane]").forEach((s) => s.classList.toggle("hidden", s.dataset.pane !== b.dataset.tab));
    if (b.dataset.tab === "hist") {
      const h = await GET(`/api/targets/${id}/history`);
      $("#hist").innerHTML = h.length ? `<table>${h.map((e) => `<tr><td class="small muted">${esc(e.at.slice(0, 16).replace("T", " "))}</td><td>${esc(e.title)}</td><td>${statusBadge(e.status)}</td></tr>`).join("")}</table>` : `<div class="muted">Nothing tested yet.</div>`;
    }
  }));
  $$("[data-jump]").forEach((b) => (b.onclick = () => {
    const el = $(`[data-item="${b.dataset.jump}"]`); el.closest("details").open = true; el.scrollIntoView({ behavior: "smooth", block: "center" });
    el.style.outline = "2px solid var(--accent2)"; setTimeout(() => (el.style.outline = ""), 1800);
  }));
  $("#tedit").onclick = () => targetForm(t);

  // checklist actions
  $$("[data-set]").forEach((b) => (b.onclick = () => setItem(id, b.dataset.item, b.dataset.set, t)));
  $$("[data-note]").forEach((b) => (b.onclick = async () => {
    const it = cl.phases.flatMap((p) => p.items).find((i) => i.id === b.dataset.note);
    const note = prompt("Note for this check (what you tried / saw):", it.note || "");
    if (note === null) return;
    await setItem(id, it.id, it.status === "todo" ? "done" : it.status, t, note);
  }));
  $$("[data-finding]").forEach((b) => (b.onclick = () => {
    sessionStorage.setItem("bg_prefill", JSON.stringify({ program_id: t.program?.id, target_id: t.id, asset: t.value, bug_class: b.dataset.finding }));
    location.hash = "#/finding/new";
  }));

  // assist
  $("#obr").onclick = async () => renderRules(await POST("/api/next-steps", { text: $("#obs").value, bug_class: $("#obc").value }), $("#obout"));
  $("#oba").onclick = async () => {
    $("#obout").innerHTML = `<div class="loading">🧠 Thinking…</div>`;
    const r = await POST("/api/ai/ask", { mode: "next_step", text: $("#obs").value, bug_class: $("#obc").value, target_id: id });
    renderAI(r, $("#obout"));
  };
}

function itemHtml(i) {
  const st = i.status;
  return `<div class="item ${st}" data-item="${esc(i.id)}">
    <div class="row between"><span class="title">${st === "done" ? "✓ " : st === "vuln" ? "⚑ " : ""}${esc(i.title)}</span>
      <span class="row"><span class="badge">${esc(bcLabel(i.bug_class))}</span><span class="badge" title="ROI for beginners">${"$".repeat(i.roi)}</span></span></div>
    <div class="hint">${esc(i.hint)}</div>
    <div class="example mono">${esc(i.example)}<button class="copy" data-copy="${esc(i.example)}">⧉</button></div>
    ${i.note ? `<div class="small" style="margin-top:.3rem">📝 ${esc(i.note)}</div>` : ""}
    <div class="actions">
      <button class="sm ${st === "done" ? "on-done" : ""}" data-set="${st === "done" ? "todo" : "done"}" data-item="${esc(i.id)}">✓ Tested</button>
      <button class="sm ${st === "vuln" ? "on-vuln" : ""}" data-set="${st === "vuln" ? "todo" : "vuln"}" data-item="${esc(i.id)}">⚑ Found something</button>
      <button class="sm ${st === "skip" ? "on-skip" : ""}" data-set="${st === "skip" ? "todo" : "skip"}" data-item="${esc(i.id)}">Skip / N/A</button>
      <button class="sm ghost" data-note="${esc(i.id)}">📝 Note</button>
      ${GUIDE_CLASSES.has(i.bug_class) ? `<a class="btn sm ghost" href="#/guide/${esc(i.bug_class)}">📚 Guide</a>` : `<a class="btn sm ghost" href="${esc(i.link)}" target="_blank" rel="noopener">Learn ↗</a>`}
      ${st === "vuln" ? `<button class="sm primary" data-finding="${esc(i.bug_class)}">+ Log finding</button>` : ""}
    </div>
    ${i.updated_at && st !== "todo" ? `<div class="small muted" style="margin-top:.3rem">${esc(st)} · ${esc(i.updated_at.slice(0, 16).replace("T", " "))}</div>` : ""}
  </div>`;
}

async function setItem(tid, item, status, t, note) {
  const body = { status }; if (note !== undefined) body.note = note;
  try { await POST(`/api/targets/${tid}/checklist/${item}`, body); }
  catch (e) {
    if (e.status !== 409) return toast(e.message, true);
    // SCOPE SAFETY prompt
    if (!confirm(`⚠ ${e.detail?.message || e.message}\n\nI have verified this target is in scope and want to record it anyway.`)) return;
    await POST(`/api/targets/${tid}/checklist/${item}`, { ...body, confirm_scope: true });
  }
  if (status === "vuln") toast("⚑ Nice! Tap “+ Log finding” to capture it while it's fresh.");
  const y = window.scrollY; const openIdx = $$("details.phase").map((d) => d.open);
  await viewTarget(tid);
  $$("details.phase").forEach((d, i) => (d.open = openIdx[i])); window.scrollTo(0, y);
}

function targetForm(t) {
  openModal(`<h2>Edit target</h2><form id="tf">
    ${field("value", "Value", t.value)}
    <div class="grid two">${selectField("kind", "Kind", ["host", "url", "endpoint", "feature", "ip"].map((k) => opt(k, t.kind)).join(""))}
    ${selectField("scope_state", "Scope (override)", [["unknown", "auto / unknown"], ["in", "In scope (I verified)"], ["out", "Out of scope"]].map(([v, l]) => opt(v, t.scope_state, l)).join(""))}</div>
    ${field("tech", "Tech / fingerprint", t.tech)}
    ${field("notes", "Notes (keywords here improve 'test next' ranking: graphql, upload, oauth…)", t.notes, "textarea")}
    <div class="row"><button class="primary">Save</button><button type="button" class="ghost danger" id="tdel">Delete target</button></div></form>`);
  $("#tf").onsubmit = async (e) => { e.preventDefault(); await PUT(`/api/targets/${t.id}`, formData(e.target)); closeModal(); route(); };
  $("#tdel").onclick = async () => { if (confirm("Delete this target and its checklist history?")) { await DEL(`/api/targets/${t.id}`); closeModal(); location.hash = `#/program/${t.program.id}`; } };
}

function renderRules(rules, el, title = "⚡ Offline suggestions") {
  el.innerHTML = `<h3>${title}</h3>` + rules.map((r) => `
    <div class="card next-card"><div class="row between"><b>${esc(r.label)}</b><a class="small" href="${esc(r.link)}" target="_blank" rel="noopener">Learn ↗</a></div>
    <div>${esc(r.tip)}</div>
    ${r.items.map((i) => `<div class="small" style="margin-top:.4rem"><b>${esc(i.title)}</b><div class="example mono">${esc(i.example)}<button class="copy" data-copy="${esc(i.example)}">⧉</button></div></div>`).join("")}
    </div>`).join("");
}
function renderAI(r, el) {
  if (!r.ok) {
    el.innerHTML = `<div class="card" style="border-color:var(--warn)">⚠ ${esc(r.error)} <a href="#/settings">Settings →</a></div><div id="rulesbox" class="stack"></div>`;
    if (r.rules?.length) renderRules(r.rules, $("#rulesbox"), "⚡ Offline suggestions instead");
    return;
  }
  el.innerHTML = `<div class="card"><div class="row between"><b>🧠 AI coach</b><span class="small muted">${esc(r.model)}${r.redacted ? " · domains redacted" : ""}</span></div>
    <div class="md" id="aiout">${md(r.text)}</div>
    <div class="row"><button class="sm" data-copy-from="#aiout">⧉ Copy</button><button class="sm" id="savelesson">💾 Save as lesson</button></div></div>`;
  $("#savelesson").onclick = async () => {
    const text = prompt("Save a short lesson to the AI's memory:", r.text.split("\n").find((l) => l.trim().length > 20)?.slice(0, 240) || "");
    if (text) { await POST("/api/lessons", { text }); toast("Saved to memory ✓"); }
  };
}

const ASSET_STATUS = ["new", "reviewed", "interesting", "dead"];
function assetCard(t) {
  return `<a class="card link" href="#/target/${t.id}">
    <div class="row between"><span class="mono" style="word-break:break-all">${esc(t.value)}</span>${scopeBadge(t.scope_state)}</div>
    <div class="row small muted" style="margin:.3rem 0">${esc(t.kind)}${t.http_status ? ` · <b>${esc(t.http_status)}</b>` : ""}${t.title ? " · " + esc(t.title) : ""}${t.tech ? " · " + esc(t.tech) : ""}${t.source && t.source !== "manual" ? ` · <span class="badge sm">${esc(t.source)}</span>` : ""}</div>
    ${(t.flag_list || []).map((f) => `<div class="small" style="color:var(--vuln)">⚑ ${esc(f)}</div>`).join("")}
    ${(t.cve_hits || []).length ? `<div class="small" style="color:var(--warn)">🔎 CVE note: ${t.cve_hits.map(esc).join(", ")}</div>` : ""}
    <div class="row between" style="margin-top:.4rem">
      <span class="small muted">${progress(t.progress)}</span>
      <span class="row" onclick="event.preventDefault()">
        <select class="sm" data-astatus="${t.id}" style="min-height:32px;width:auto">${ASSET_STATUS.map((s) => opt(s, t.status)).join("")}</select>
        <button class="sm ghost danger" data-adel="${t.id}">✕</button>
      </span>
    </div>
  </a>`;
}

function reconModal(pid, onDone) {
  openModal(`
    <h2>📥 Import recon output</h2>
    <div class="small muted">Paste raw output from tools <b>you ran yourself</b> — subfinder, httpx, nuclei, gau, katana… It's parsed, deduplicated and scope-checked. This app never runs tools or touches targets.</div>
    <textarea id="rtext" style="min-height:160px;margin-top:.5rem" placeholder="paste subfinder / httpx / nuclei / gau output…"></textarea>
    <label class="check"><input type="checkbox" id="rstatic" checked> Skip images/CSS/fonts and other static files</label>
    <div class="row"><button class="primary" id="rprev">Parse & preview</button></div>
    <div id="rout" style="margin-top:.6rem"></div>`);
  $("#rprev").onclick = async () => {
    $("#rout").innerHTML = `<div class="loading">Parsing…</div>`;
    const r = await POST(`/api/programs/${pid}/recon/preview`, { text: $("#rtext").value, skip_static: $("#rstatic").checked });
    if (!r.total) { $("#rout").innerHTML = `<div class="empty">Nothing recognised. Supported: subfinder, httpx (text/json), nuclei (text/jsonl), gau/katana URLs.</div>`; return; }
    const c = r.counts;
    $("#rout").innerHTML = `
      <div class="row small" style="margin-bottom:.4rem">
        <span class="badge b-in">${c.in} in</span><span class="badge b-out">${c.out} out</span><span class="badge b-unknown">${c.unknown} unknown</span>
        <span class="badge">${c.new} new · ${c.dup} dup</span><span class="badge" style="color:var(--vuln)">⚑ ${c.flagged}</span>
      </div>
      <div class="stack" style="max-height:38vh;overflow:auto">${r.rows.map((row, i) => `
        <label class="card" style="padding:.5rem;display:block;${row.duplicate ? "opacity:.5" : ""}">
          <div class="row"><input type="checkbox" class="rpick" value="${esc(row.value)}" ${row.scope_state !== "out" && !row.duplicate ? "checked" : ""} style="margin-right:.4rem">
            <span class="mono small" style="word-break:break-all;flex:1">${esc(row.value)}</span>${scopeBadge(row.scope_state)}</div>
          <div class="small muted">${esc(row.source)}${row.http_status ? " · " + esc(row.http_status) : ""}${row.tech ? " · " + esc(row.tech) : ""}${row.duplicate ? " · already added" : ""}</div>
          ${(row.flags || []).map((f) => `<div class="small" style="color:var(--vuln)">⚑ ${esc(f)}</div>`).join("")}
        </label>`).join("")}</div>
      <label class="check"><input type="checkbox" id="rincout"> Also import out-of-scope assets (not recommended)</label>
      <div class="row"><button class="primary" id="rimp">Import selected</button><span class="small muted" id="rcount"></span></div>`;
    const upd = () => $("#rcount") && ($("#rcount").textContent = `${$$(".rpick:checked").length} selected`);
    $$(".rpick").forEach((cb) => (cb.onchange = upd)); upd();
    $("#rimp").onclick = async () => {
      const values = $$(".rpick:checked").map((cb) => cb.value);
      if (!values.length) return toast("Nothing selected", true);
      const res = await POST(`/api/programs/${pid}/recon/import`, { text: $("#rtext").value, skip_static: $("#rstatic").checked, values, include_out: $("#rincout").checked });
      toast(`Imported ${res.added} asset(s)` + (res.skipped_out ? ` · skipped ${res.skipped_out} out-of-scope` : ""));
      closeModal(); onDone && onDone();
    };
  };
}

// ================================================================== LIBRARY
async function viewLibrary(tab) {
  tab = tab || (location.hash.split("/")[2]) || "guides";
  const sub = [["guides", "📚 Guides"], ["payloads", "🧪 Payloads"], ["cves", "🔎 CVE notes"]];
  view().innerHTML = `<h1>Library</h1>
    <div class="tabs">${sub.map(([v, l]) => `<button class="${v === tab ? "on" : ""}" onclick="location.hash='#/library/${v}'">${l}</button>`).join("")}</div>
    <div id="lib"><div class="loading">…</div></div>`;
  ({ guides: libGuides, payloads: libPayloads, cves: libCves }[tab] || libGuides)();
}

async function libGuides() {
  const g = await GET("/api/guides");
  $("#lib").innerHTML = `<div class="small muted">Pick a bug class for what to look for, how to test it, how to prove impact, and why reports get rejected — plus its payloads.</div>
    <div class="grid two" style="margin-top:.6rem">${Object.entries(g).map(([k, v]) => `
      <a class="card link" href="#/guide/${k}">
        <div class="row between"><h3>${esc(v.label)}</h3><span class="small">→</span></div>
        <div class="small">${esc(v.tagline)}</div>
        <div class="small muted" style="margin-top:.3rem">${esc(v.severity)}</div>
      </a>`).join("")}</div>`;
}

async function viewGuide(bc) {
  let g;
  try { g = await GET(`/api/guides/${bc}`); } catch { view().innerHTML = `<div class="empty">No guide for that bug class. <a href="#/library">← Library</a></div>`; return; }
  const sec = (title, items) => `<div class="card"><h3>${title}</h3><ul>${items.map((i) => `<li>${esc(i)}</li>`).join("")}</ul></div>`;
  view().innerHTML = `
    <div class="small"><a href="#/library/guides">← Guides</a></div>
    <div class="row between"><h1>${esc(g.label)}</h1><a class="btn sm" href="${esc(g.link)}" target="_blank" rel="noopener">PortSwigger ↗</a></div>
    <p class="muted">${esc(g.tagline)}</p>
    <div class="row"><span class="badge">Severity: ${esc(g.severity)}</span></div>
    <div class="grid two" style="margin-top:.8rem">
      ${sec("🔍 Where to look", g.look_for)}
      ${sec("🧭 How to test", g.steps)}
      ${sec("💥 Proving impact", [g.impact])}
      ${sec("⚠ Why it gets rejected", g.pitfalls)}
    </div>
    <h2>🧪 Payloads</h2>
    <div class="stack">${g.payloads.map(payloadCard).join("") || `<div class="empty small">none</div>`}</div>
    <div class="row" style="margin-top:.6rem"><button class="sm" onclick="location.hash='#/coach'">Ask the coach about this →</button></div>`;
  wirePayloadDelete();
}

function payloadCard(p) {
  return `<div class="card" data-pid="${p.id}">
    <div class="row between"><b>${esc(p.title)}</b><span class="row">${p.builtin ? "" : `<button class="sm ghost danger" data-pdel="${p.id}">✕</button>`}</span></div>
    <div class="example mono">${esc(p.payload)}<button class="copy" data-copy="${esc(p.payload)}">⧉</button></div>
    ${p.notes ? `<div class="small muted" style="margin-top:.3rem">${esc(p.notes)}</div>` : ""}</div>`;
}
function wirePayloadDelete() {
  $$("[data-pdel]").forEach((b) => (b.onclick = async () => { await DEL(`/api/payloads/${b.dataset.pdel}`); route(); }));
}

async function libPayloads() {
  const render = async (q = "", bc = "") => {
    const d = await GET(`/api/payloads?q=${encodeURIComponent(q)}&bug_class=${bc}`);
    $("#plist").innerHTML = d.groups.map((grp) => `
      <h2>${esc(grp.label)} <a class="small" href="#/guide/${grp.bug_class}">guide →</a></h2>
      <div class="stack">${grp.items.map(payloadCard).join("")}</div>`).join("") || `<div class="empty">No payloads match.</div>`;
    wirePayloadDelete();
  };
  $("#lib").innerHTML = `
    <div class="row"><input id="psearch" placeholder="🔎 Search payloads (idor, 403, redirect…)" style="flex:1"><button class="sm primary" id="padd">+ Add</button></div>
    <select id="pfilter" style="margin-top:.5rem">${bugClassOptions("", true)}</select>
    <div id="plist" style="margin-top:.6rem"></div>`;
  let q = "", bc = "";
  $("#psearch").oninput = (e) => { q = e.target.value; render(q, bc); };
  $("#pfilter").onchange = (e) => { bc = e.target.value; render(q, bc); };
  $("#padd").onclick = () => openModal(`<h2>Add payload</h2><form id="paf">
    ${selectField("bug_class", "Bug class", bugClassOptions("idor"))}
    ${field("title", "Title *", "", "text", "required")}
    ${field("payload", "Payload / snippet *", "", "textarea", "required")}
    ${field("notes", "Notes", "", "text")}
    <button class="primary">Save</button></form>`) || ($("#paf").onsubmit = async (e) => { e.preventDefault(); await POST("/api/payloads", formData(e.target)); closeModal(); render(q, bc); toast("Saved ✓"); });
  render();
}

async function libCves() {
  const cves = await GET("/api/cves");
  $("#lib").innerHTML = `
    <div class="small muted">Note a software + version you spotted. The app stores your note and gives you NVD / Exploit-DB search links — it never fetches or exploits anything. Assets whose tech mentions the software are flagged.</div>
    <div class="row" style="margin:.6rem 0"><button class="primary sm" id="cadd">+ Add CVE note</button></div>
    <div class="stack">${cves.map(cveCard).join("") || `<div class="empty">No CVE notes yet.</div>`}</div>`;
  $("#cadd").onclick = () => cveForm();
  $$("[data-cedit]").forEach((b) => (b.onclick = () => cveForm(cves.find((c) => c.id == b.dataset.cedit))));
  $$("[data-cdel]").forEach((b) => (b.onclick = async () => { if (confirm("Delete this note?")) { await DEL(`/api/cves/${b.dataset.cdel}`); libCves(); } }));
}
function cveCard(c) {
  return `<div class="card">
    <div class="row between"><b>${esc(c.software)} ${esc(c.version)}</b><span class="row"><button class="sm ghost" data-cedit="${c.id}">✎</button><button class="sm ghost danger" data-cdel="${c.id}">✕</button></span></div>
    ${c.cve_id ? `<div class="small"><span class="badge">${esc(c.cve_id)}</span></div>` : ""}
    ${c.note ? `<div class="small" style="margin:.3rem 0">${esc(c.note)}</div>` : ""}
    <div class="row small">
      <a class="btn sm" href="${esc(c.links.nvd)}" target="_blank" rel="noopener">Search NVD ↗</a>
      <a class="btn sm" href="${esc(c.links.exploitdb)}" target="_blank" rel="noopener">Exploit-DB ↗</a>
      ${c.links.cve ? `<a class="btn sm" href="${esc(c.links.cve)}" target="_blank" rel="noopener">${esc(c.cve_id)} ↗</a>` : ""}
    </div></div>`;
}
async function cveForm(c = {}) {
  const progs = await GET("/api/programs");
  openModal(`<h2>${c.id ? "Edit" : "Add"} CVE note</h2><form id="cf">
    <div class="grid two">${field("software", "Software *", c.software || "", "text", "required")}${field("version", "Version", c.version || "")}</div>
    ${field("cve_id", "CVE id (optional)", c.cve_id || "", "text", 'placeholder="CVE-2024-1234"')}
    ${selectField("program_id", "Program (optional)", opt("", c.program_id, "—") + progs.map((p) => opt(p.id, c.program_id, p.name)).join(""))}
    ${field("note", "Your note", c.note || "", "textarea")}
    <button class="primary">Save</button></form>`);
  $("#cf").onsubmit = async (e) => { e.preventDefault(); const d = formData(e.target); c.id ? await PUT(`/api/cves/${c.id}`, d) : await POST("/api/cves", d); closeModal(); libCves(); toast("Saved ✓"); };
}

// ================================================================= FINDINGS
let findingFilter = "";
async function viewFindings() {
  const [list, progs] = await Promise.all([GET("/api/findings"), GET("/api/programs")]);
  const counts = list.reduce((a, f) => ((a[f.status] = (a[f.status] || 0) + 1), a), {});
  const filters = [["", `All (${list.length})`], ["__open", "Open"], ["__stale", "⏰ Stale"], ...META.statuses.filter((s) => counts[s]).map((s) => [s, `${s} (${counts[s]})`])];
  const shown = list.filter((f) => !findingFilter || (findingFilter === "__open" ? !["paid", "duplicate", "n/a", "informative"].includes(f.status) : findingFilter === "__stale" ? f.stale : f.status === findingFilter));
  view().innerHTML = `
    <h1>Findings</h1>
    <div class="chips">${filters.map(([v, l]) => `<button class="chip ${v === findingFilter ? "on" : ""}" data-f="${esc(v)}">${esc(l)}</button>`).join("")}</div>
    <div class="stack" style="margin-top:.6rem">${shown.map((f) => `
      <a class="card link" href="#/finding/${f.id}">
        <div class="row between"><b>${esc(f.title)}</b>${f.stale ? `<span class="badge b-stale">⏰ ${f.days_in_status}d</span>` : ""}</div>
        <div class="row small" style="margin-top:.3rem">${statusBadge(f.status)}${sevBadge(f.severity)}<span class="badge">${esc(bcLabel(f.bug_class))}</span>
          <span class="muted">${esc(f.program_name)}</span><span style="margin-left:auto">${f.actual_usd ? `<b style="color:var(--good)">${money(f.actual_usd)}</b>` : f.expected_usd ? `<span class="muted">~${money(f.expected_usd)}</span>` : ""}</span></div>
      </a>`).join("") || `<div class="empty">${progs.length ? "No findings here yet." : "Add a program first."}</div>`}</div>
    <button class="primary fab" onclick="location.hash='#/finding/new'">+ Finding</button>`;
  $$("[data-f]").forEach((b) => (b.onclick = () => { findingFilter = b.dataset.f; viewFindings(); }));
}

async function viewFinding(id) {
  const isNew = id === "new";
  const [f, progs] = await Promise.all([isNew ? Promise.resolve({ severity: "medium", status: "draft", bug_class: "idor", ...JSON.parse(sessionStorage.getItem("bg_prefill") || "{}") }) : GET(`/api/findings/${id}`), GET("/api/programs")]);
  sessionStorage.removeItem("bg_prefill");
  const pipeline = ["draft", "submitted", "triaged", "accepted", "resolved", "paid"];
  view().innerHTML = `
    <div class="small"><a href="#/findings">← Findings</a></div>
    <h1>${isNew ? "New finding" : esc(f.title)}</h1>
    ${isNew ? "" : `<div class="row">${statusBadge(f.status)}${sevBadge(f.severity)}${f.stale ? `<span class="badge b-stale">⏰ No update for ${f.days_in_status} days — follow up</span>` : ""}</div>
    <div class="chips" style="margin:.6rem 0">${[...pipeline, "duplicate", "n/a", "informative"].map((s) => `<button class="chip ${s === f.status ? "on" : ""}" data-status="${s}">${s}</button>`).join("")}</div>
    <div class="row"><button class="primary" id="rep">📄 Generate report</button><button id="aiimp">🧠 AI: improve report</button></div>`}
    <form id="ff" class="card" style="margin-top:.8rem">
      ${field("title", "Title * — “[Bug] in [feature] allows [impact]”", f.title, "text", "required")}
      <div class="grid two">
        ${selectField("program_id", "Program", opt("", f.program_id, "—") + progs.map((p) => opt(p.id, f.program_id, p.name)).join(""))}
        ${selectField("target_id", "Target (optional)", opt("", "", "—"), 'id="tsel"')}
        ${selectField("bug_class", "Bug class", bugClassOptions(f.bug_class))}
        ${selectField("severity", "Severity", ["low", "medium", "high", "critical"].map((s) => opt(s, f.severity)).join(""))}
        ${selectField("status", "Status", META.statuses.map((s) => opt(s, f.status)).join(""))}
        ${field("asset", "Affected asset", f.asset)}
        ${field("expected_usd", "Expected $", f.expected_usd || "", "number", 'step="any" inputmode="decimal"')}
        ${field("actual_usd", "Actual $ paid", f.actual_usd || "", "number", 'step="any" inputmode="decimal"')}
        ${field("submit_date", "Submit date", f.submit_date || "", "date")}
        ${field("resolve_date", "Resolve date", f.resolve_date || "", "date")}
      </div>
      ${field("summary", "Summary", f.summary, "textarea")}
      ${field("steps", "Steps to reproduce / PoC (one step per line)", f.steps, "textarea", 'style="min-height:140px"')}
      ${field("impact", "Impact (what can an attacker do, to whom?)", f.impact, "textarea")}
      ${field("remediation", "Remediation (blank = smart default for the bug class)", f.remediation, "textarea")}
      ${field("references", "References (one per line)", f.references, "textarea")}
      ${field("screenshots", "Screenshot / video paths (one per line)", f.screenshots, "textarea")}
      <div class="card" style="background:var(--panel2)">
        <b>🔍 Dupe check before submitting</b>
        <label class="check"><input type="checkbox" name="dupe_checked_hacktivity" ${f.dupe_checked_hacktivity ? "checked" : ""}> Searched Hacktivity / disclosed reports</label>
        <label class="check"><input type="checkbox" name="dupe_checked_google" ${f.dupe_checked_google ? "checked" : ""}> Googled the endpoint + bug class</label>
        <label class="check"><input type="checkbox" name="dupe_checked_program_known" ${f.dupe_checked_program_known ? "checked" : ""}> Checked program's known issues / exclusions</label>
        <div class="row small"><a target="_blank" rel="noopener" id="dupeh" href="#">Search Hacktivity ↗</a><a target="_blank" rel="noopener" id="dupeg" href="#">Google it ↗</a></div>
        ${field("dupe_notes", "Dupe-check notes", f.dupe_notes, "textarea", 'style="min-height:60px"')}
      </div>
      ${field("notes", "Private notes", f.notes, "textarea")}
      <div class="row"><button class="primary" type="submit">Save</button>${isNew ? "" : `<button type="button" class="ghost danger" id="fdel">Delete</button>`}</div>
    </form>`;

  // targets dropdown follows program
  const loadTargets = async (pid, cur) => {
    if (!pid) { $("#tsel").innerHTML = opt("", "", "—"); return; }
    const p = await GET(`/api/programs/${pid}`);
    $("#tsel").innerHTML = opt("", cur, "—") + p.target_list.map((t) => opt(t.id, cur, `${t.value}${t.scope_state === "out" ? " ⛔" : ""}`)).join("");
  };
  loadTargets(f.program_id, f.target_id);
  $("[name=program_id]").onchange = (e) => loadTargets(e.target.value, "");
  $("#tsel").onchange = (e) => { if (!$("[name=asset]").value) $("[name=asset]").value = e.target.selectedOptions[0].text.replace(" ⛔", ""); };
  const updDupe = () => {
    const q = `${$("[name=asset]").value} ${bcLabel($("[name=bug_class]").value)}`.trim();
    $("#dupeh").href = `https://hackerone.com/hacktivity/overview?queryString=${encodeURIComponent($("[name=asset]").value.split("/")[0])}`;
    $("#dupeg").href = `https://www.google.com/search?q=${encodeURIComponent(q + " bug bounty report")}`;
  };
  updDupe(); $("[name=asset]").oninput = updDupe; $("[name=bug_class]").onchange = updDupe;

  const save = async (data) => {
    try { return isNew ? await POST("/api/findings", data) : await PUT(`/api/findings/${id}`, data); }
    catch (e) {
      if (e.status === 409 && confirm(`⚠ ${e.message}\n\nSubmit anyway?`)) return save({ ...data, confirm_dupe: true });
      if (e.status !== 409) toast(e.message, true);
      return null;
    }
  };
  $("#ff").onsubmit = async (e) => {
    e.preventDefault();
    const saved = await save(formData(e.target));
    if (!saved) return;
    toast(saved.status === "paid" ? "💰 Paid! Lesson saved to memory." : "Saved ✓");
    isNew ? (location.hash = `#/finding/${saved.id}`) : route();
  };
  if (isNew) return;
  $$("[data-status]").forEach((b) => (b.onclick = async () => {
    const data = { ...formData($("#ff")), status: b.dataset.status };
    if (b.dataset.status === "paid" && !+data.actual_usd) {
      const amt = prompt("How much were you paid? ($)", data.expected_usd || "");
      if (amt === null) return; data.actual_usd = amt;
    }
    if (await save(data)) { toast(["duplicate", "n/a", "informative", "paid"].includes(b.dataset.status) ? "Saved — the coach learned from this outcome 🧠" : "Status updated ✓"); route(); }
  }));
  $("#fdel").onclick = async () => { if (confirm("Delete this finding?")) { await DEL(`/api/findings/${id}`); location.hash = "#/findings"; } };
  $("#rep").onclick = async () => {
    await save(formData($("#ff")));
    const r = await GET(`/api/findings/${id}/report`);
    openModal(`<h2>Report (Markdown)</h2><pre class="report" id="mdrep">${esc(r.markdown)}</pre>
      <div class="row"><button class="primary" data-copy-from="#mdrep">⧉ Copy for HackerOne</button><button data-close>Close</button></div>`);
  };
  $("#aiimp").onclick = async () => {
    await save(formData($("#ff")));
    openModal(`<h2>🧠 AI-improved report</h2><div id="aiimpout"><div class="loading">Thinking…</div></div>`);
    renderAI(await POST("/api/ai/ask", { mode: "improve_report", finding_id: id }), $("#aiimpout"));
  };
}

// ==================================================================== COACH
async function viewCoach() {
  const [progs, lessons, settings] = await Promise.all([GET("/api/programs"), GET("/api/lessons"), GET("/api/settings")]);
  const modes = [["next_step", "💡 What should I test next?"], ["triage_recon", "🔭 Triage my recon output"], ["explain", "📚 Teach me a bug class"], ["chat", "💬 Ask anything"]];
  view().innerHTML = `
    <h1>🧠 Coach</h1>
    ${settings.enabled ? `<div class="small muted">Using <b>${esc(settings.ai_provider)}</b> · ${esc(settings.ai_model)}${settings.ai_redact === "true" ? " · in-scope domains are redacted before sending" : ""}</div>`
      : `<div class="card" style="border-color:var(--warn)">AI is off — you still get offline rule-based suggestions. <a href="#/settings">Add a free AI key →</a></div>`}
    <div class="card" style="margin-top:.8rem">
      <div class="chips" id="modes">${modes.map(([v, l], i) => `<button class="chip ${i ? "" : "on"}" data-mode="${v}">${l}</button>`).join("")}</div>
      <div class="grid two" style="margin-top:.6rem">
        ${selectField("bc", "Bug class", bugClassOptions("", true), 'id="cbc"')}
        ${selectField("pg", "Program (adds scope & rules as context)", opt("", "", "—") + progs.map((p) => opt(p.id, "", p.name)).join(""), 'id="cpg"')}
      </div>
      <textarea id="ctext" style="min-height:140px" placeholder="Paste an HTTP response, recon output, an error — or ask a question."></textarea>
      <div class="row" style="margin-top:.5rem"><button class="primary" id="cask">Ask coach</button><button id="crules">⚡ Offline suggestions</button></div>
    </div>
    <div id="cout" class="stack" style="margin-top:.8rem"></div>

    <h2>🧠 Memory — what the coach has learned (${lessons.length})</h2>
    <div class="small muted">Lessons are created automatically when a finding is paid / duplicate / N/A / informative, and are sent as context with every AI question. The offline ranker also learns which bug classes pay <i>you</i>.</div>
    <div class="row" style="margin:.5rem 0"><input id="lnew" placeholder="Add your own lesson, e.g. 'Program X: exports endpoint never checks role'" style="flex:1"><button id="ladd">Add</button></div>
    <div class="stack">${lessons.map((l) => `<div class="card row between"><div><span class="badge st-${esc(l.outcome)}">${esc(l.outcome)}</span> ${l.bug_class ? `<span class="badge">${esc(bcLabel(l.bug_class))}</span>` : ""}<div style="margin-top:.3rem">${esc(l.text)}</div></div><button class="sm ghost" data-ldel="${l.id}">✕</button></div>`).join("")}</div>`;

  let mode = "next_step";
  $$("[data-mode]").forEach((b) => (b.onclick = () => { mode = b.dataset.mode; $$("[data-mode]").forEach((x) => x.classList.toggle("on", x === b)); }));
  $("#cask").onclick = async () => {
    $("#cout").innerHTML = `<div class="loading">🧠 Thinking…</div>`;
    renderAI(await POST("/api/ai/ask", { mode, text: $("#ctext").value, bug_class: $("#cbc").value, program_id: $("#cpg").value || null }), $("#cout"));
  };
  $("#crules").onclick = async () => renderRules(await POST("/api/next-steps", { text: $("#ctext").value, bug_class: $("#cbc").value }), $("#cout"));
  $("#ladd").onclick = async () => { const text = $("#lnew").value.trim(); if (!text) return; await POST("/api/lessons", { text, bug_class: $("#cbc").value }); route(); };
  $$("[data-ldel]").forEach((b) => (b.onclick = async () => { await DEL(`/api/lessons/${b.dataset.ldel}`); route(); }));
}

// ================================================================= SETTINGS
async function viewSettings() {
  const s = await GET("/api/settings");
  const info = {
    none: "AI off. Everything still works with the offline rule engine.",
    ollama: "100% local & private. Install Ollama (ollama.com), then run: ollama pull llama3.1 — no key needed.",
    groq: "Free key, very fast. Get one at console.groq.com/keys",
    gemini: "Free key. Get one at aistudio.google.com/apikey",
    openrouter: "Free ':free' models. Get a key at openrouter.ai/keys",
    custom: "Any OpenAI-compatible endpoint (LM Studio: http://localhost:1234/v1).",
  };
  view().innerHTML = `
    <h1>⚙ Settings</h1>
    <h2>AI coach (free)</h2>
    <form id="sf" class="card">
      ${selectField("ai_provider", "Provider", Object.keys(s.presets).map((k) => opt(k, s.ai_provider, k === "none" ? "Off (offline rules only)" : k)).join(""), 'id="prov"')}
      <div class="small muted" id="pinfo" style="margin:-.3rem 0 .7rem">${esc(info[s.ai_provider])}</div>
      ${field("ai_base_url", "Base URL", s.ai_base_url, "url", 'id="burl"')}
      ${field("ai_model", "Model", s.ai_model, "text", 'id="mdl"')}
      ${field("ai_key", "API key (stored only in your local database)", s.ai_key, "password", 'autocomplete="off"')}
      <label class="check"><input type="checkbox" name="ai_redact" ${s.ai_redact === "true" ? "checked" : ""}> Redact in-scope domains before sending to a cloud AI (recommended)</label>
      <div class="row"><button class="primary">Save</button><button type="button" id="test">Test connection</button><span id="tres" class="small"></span></div>
    </form>
    <div class="card small muted" style="margin-top:.8rem">
      <b>Privacy</b><br>All data lives in <span class="mono">data/bountyguide.db</span> on this machine. Nothing is sent anywhere unless you pick a cloud AI provider — then only the text of the question you ask (plus your lessons and the program scope) is sent. Use <b>Ollama</b> for fully offline AI.<br><br>
      <b>Safety</b><br>This app never sends traffic to targets. The AI only writes advice and is instructed to stay in scope and avoid destructive testing.
    </div>
    <h2>Keyboard shortcuts</h2>
    <div class="card small"><span class="mono">g</span> home · <span class="mono">p</span> programs · <span class="mono">f</span> findings · <span class="mono">l</span> library · <span class="mono">c</span> coach · <span class="mono">s</span> settings · <span class="mono">n</span> new · <span class="mono">Esc</span> close</div>`;

  $("#prov").onchange = (e) => {
    const p = s.presets[e.target.value];
    $("#burl").value = p.base_url; $("#mdl").value = p.model; $("#pinfo").textContent = info[e.target.value];
  };
  $("#sf").onsubmit = async (e) => {
    e.preventDefault();
    const d = formData(e.target); d.ai_redact = d.ai_redact ? "true" : "false";
    await PUT("/api/settings", d); toast("Saved ✓");
  };
  $("#test").onclick = async () => {
    const d = formData($("#sf")); d.ai_redact = d.ai_redact ? "true" : "false";
    await PUT("/api/settings", d);
    $("#tres").textContent = "Testing…";
    const r = await POST("/api/ai/test");
    $("#tres").innerHTML = r.ok ? `<span style="color:var(--good)">✓ ${esc(r.text.slice(0, 80))}</span>` : `<span style="color:var(--bad)">✕ ${esc(r.error)}</span>`;
  };
}

// --------------------------------------------------------------------- boot
(async function boot() {
  try {
    const [m, fm, guides] = await Promise.all([GET("/api/methodology"), GET("/api/findings/meta"), GET("/api/guides")]);
    Object.assign(META, m, { statuses: fm.statuses });
    Object.keys(guides).forEach((k) => GUIDE_CLASSES.add(k));
  } catch (e) { view().innerHTML = `<div class="empty">Cannot reach the server: ${esc(e.message)}</div>`; return; }
  route();
})();
