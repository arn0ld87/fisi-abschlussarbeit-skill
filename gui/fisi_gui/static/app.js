"use strict";

// Token comes in the URL fragment (never sent to the server in requests or logs).
const TOKEN = (() => {
  const m = location.hash.match(/t=([\w-]+)/);
  if (m) { sessionStorage.setItem("fisi-token", m[1]); history.replaceState(null, "", "/"); }
  return sessionStorage.getItem("fisi-token") || "";
})();

const $ = (sel, root = document) => root.querySelector(sel);
const state = { info: null, mode: null, job: null, since: 0, session: null, timer: null };

async function api(path, body) {
  const opts = { headers: { "X-Fisi-Token": TOKEN } };
  if (body !== undefined) {
    opts.method = "POST";
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(path, opts);
  const data = await res.json().catch(() => ({ error: `HTTP ${res.status}` }));
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

// ------------------------------------------------------------------ markdown (small, safe subset)
function esc(s) {
  return s.replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function inline(s) {
  return esc(s)
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[\s(])\*([^*\s][^*]*)\*/g, "$1<em>$2</em>")
    .replace(/\[\[(OFFEN|NACHWEIS|QUELLE|PRÜFEN):([^\]]*)\]\]/g, '<span class="marker">[[$1:$2]]</span>');
}
function renderMarkdown(src) {
  const lines = src.replace(/\r/g, "").split("\n");
  const out = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (/^```/.test(line)) {
      const buf = [];
      i++;
      while (i < lines.length && !/^```/.test(lines[i])) buf.push(lines[i++]);
      i++;
      out.push(`<pre><code>${esc(buf.join("\n"))}</code></pre>`);
      continue;
    }
    const h = line.match(/^(#{1,4})\s+(.*)$/);
    if (h) { out.push(`<h${h[1].length}>${inline(h[2])}</h${h[1].length}>`); i++; continue; }
    if (/^\s*\|.*\|\s*$/.test(line) && i + 1 < lines.length && /^\s*\|[\s:|-]+\|\s*$/.test(lines[i + 1])) {
      const cells = l => l.trim().replace(/^\||\|$/g, "").split("|").map(c => inline(c.trim()));
      let html = "<table><thead><tr>" + cells(line).map(c => `<th>${c}</th>`).join("") + "</tr></thead><tbody>";
      i += 2;
      while (i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i])) {
        html += "<tr>" + cells(lines[i++]).map(c => `<td>${c}</td>`).join("") + "</tr>";
      }
      out.push(html + "</tbody></table>");
      continue;
    }
    if (/^\s*([-*]|\d+\.)\s+/.test(line)) {
      const ordered = /^\s*\d+\./.test(line);
      const items = [];
      while (i < lines.length && /^\s*([-*]|\d+\.)\s+/.test(lines[i])) {
        items.push(`<li>${inline(lines[i++].replace(/^\s*([-*]|\d+\.)\s+/, ""))}</li>`);
      }
      out.push(`<${ordered ? "ol" : "ul"}>${items.join("")}</${ordered ? "ol" : "ul"}>`);
      continue;
    }
    if (/^>\s?/.test(line)) {
      const buf = [];
      while (i < lines.length && /^>\s?/.test(lines[i])) buf.push(lines[i++].replace(/^>\s?/, ""));
      out.push(`<blockquote>${inline(buf.join(" "))}</blockquote>`);
      continue;
    }
    if (/^\s*(---|\*\*\*)\s*$/.test(line)) { out.push("<hr>"); i++; continue; }
    if (!line.trim()) { i++; continue; }
    const buf = [];
    while (i < lines.length && lines[i].trim() && !/^(#{1,4}\s|```|\s*\||\s*([-*]|\d+\.)\s|>)/.test(lines[i])) buf.push(lines[i++]);
    if (!buf.length) buf.push(lines[i++]);
    out.push(`<p>${buf.map(inline).join("<br>")}</p>`);
  }
  return out.join("\n");
}

// ------------------------------------------------------------------ log
function addEvent(kind, content, { md = false } = {}) {
  const div = document.createElement("div");
  div.className = `ev ${kind}`;
  if (md) { div.classList.add("md"); div.innerHTML = renderMarkdown(content); }
  else if (content instanceof Node) div.appendChild(content);
  else div.textContent = content;
  const log = $("#log");
  log.appendChild(div);
  log.scrollTop = log.scrollHeight;
}

function showScriptResult(r) {
  const wrap = document.createElement("div");
  const head = document.createElement("div");
  head.className = `exit e${r.exit_code}`;
  head.textContent = `Exit ${r.exit_code} · ${r.meaning}`;
  wrap.appendChild(head);
  const cmd = document.createElement("div");
  cmd.className = "muted";
  cmd.textContent = r.cmd.map(a => (/\s/.test(a) ? `"${a}"` : a)).join(" ");
  wrap.appendChild(cmd);
  for (const part of [r.stdout, r.stderr]) {
    if (part && part.trim()) {
      const pre = document.createElement("pre");
      pre.textContent = part;
      wrap.appendChild(pre);
    }
  }
  addEvent("script", wrap);
}

// ------------------------------------------------------------------ modes
function renderModes() {
  const ul = $("#mode-list");
  ul.innerHTML = "";
  for (const m of state.info.modes) {
    const li = document.createElement("li");
    const b = document.createElement("button");
    b.type = "button";
    b.dataset.mode = m.key;
    b.innerHTML = `<span>${esc(m.label)}</span><code>/fisi-${esc(m.key)}</code>`;
    b.addEventListener("click", () => selectMode(m.key));
    li.appendChild(b);
    ul.appendChild(li);
  }
}

function selectMode(key) {
  const m = state.info.modes.find(x => x.key === key);
  state.mode = m;
  document.querySelectorAll("#mode-list button").forEach(b => b.classList.toggle("active", b.dataset.mode === key));
  $("#mode-kicker").textContent = `/fisi-${m.key}`;
  $("#mode-title").textContent = m.label;
  $("#mode-purpose").textContent = m.purpose;
  $("#file-hint").textContent = `(${m.file_hint})`;
  $("#prompt-preview").hidden = true;
  const box = $("#local-actions");
  box.innerHTML = "";
  for (const action of m.local_actions) {
    const tpl = document.getElementById(`tpl-${action}`);
    if (tpl) box.appendChild(tpl.content.cloneNode(true));
  }
  $("#local-card").hidden = !m.local_actions.length;
  box.querySelectorAll("form.local").forEach(bindLocalForm);
  history.replaceState(null, "", `/?mode=${key}`);
}

function bindLocalForm(form) {
  const sub = form.querySelector("select[name=sub]");
  if (sub) {
    const sync = () => form.querySelectorAll(".sub").forEach(el => { el.hidden = el.dataset.sub !== sub.value; });
    sub.addEventListener("change", sync);
    sync();
  }
  form.addEventListener("submit", async ev => {
    ev.preventDefault();
    const params = { file: $("#file").value.trim() };
    for (const el of form.elements) {
      if (!el.name) continue;
      if (el.closest(".sub") && el.closest(".sub").hidden) continue;
      params[el.name] = el.type === "checkbox" ? el.checked : el.value;
    }
    const btn = form.querySelector("button[type=submit]");
    btn.disabled = true;
    try {
      const r = await api("/api/script", { action: form.dataset.action, params });
      showScriptResult(r);
    } catch (e) {
      addEvent("error", e.message);
    } finally {
      btn.disabled = false;
    }
  });
}

// ------------------------------------------------------------------ Claude runs
function formPayload() {
  return {
    mode: state.mode.key,
    file: $("#file").value.trim(),
    request: $("#request").value,
    permission: document.querySelector("input[name=perm]:checked").value,
    model: $("#model").value.trim(),
  };
}

async function startRun(payload, echo) {
  if (state.job) return;
  try {
    const { job } = await api("/api/claude", payload);
    if (echo) addEvent("user", echo);
    state.job = job;
    state.since = 0;
    setRunning(true);
    poll();
  } catch (e) {
    addEvent("error", e.message);
  }
}

async function poll() {
  if (!state.job) return;
  try {
    const snap = await api(`/api/job/${state.job}?since=${state.since}`);
    state.since = snap.next;
    for (const ev of snap.events) handleEvent(ev);
    if (snap.session_id) state.session = snap.session_id;
    if (snap.done) {
      if (snap.exit_code && snap.exit_code !== 0) addEvent("log", `Claude beendet mit Exit ${snap.exit_code}.`);
      state.job = null;
      setRunning(false);
      return;
    }
  } catch (e) {
    addEvent("error", e.message);
    state.job = null;
    setRunning(false);
    return;
  }
  state.timer = setTimeout(poll, 700);
}

function handleEvent(ev) {
  switch (ev.kind) {
    case "session": addEvent("log", `Sitzung gestartet${ev.model ? ` · ${ev.model}` : ""}`); break;
    case "text": addEvent("text", ev.text, { md: true }); break;
    case "tool": addEvent("tool", ev.text); break;
    case "result": {
      if (ev.is_error) addEvent("error", ev.text || "Claude meldet einen Fehler.");
      const bits = [];
      if (ev.duration_ms) bits.push(`${(ev.duration_ms / 1000).toFixed(0)} s`);
      if (typeof ev.cost_usd === "number") bits.push(`${ev.cost_usd.toFixed(3)} USD`);
      if (ev.denials && ev.denials.length) bits.push(`verweigert: ${[...new Set(ev.denials)].join(", ")}`);
      if (bits.length) addEvent("meta", bits.join(" · "));
      break;
    }
    case "error": addEvent("error", ev.text); break;
    default: addEvent("log", ev.text || JSON.stringify(ev));
  }
}

function setRunning(on) {
  $("#run").disabled = on;
  $("#cancel").hidden = !on;
  $("#job-state").textContent = on ? "Claude arbeitet …" : "";
  $("#followup").hidden = on || !state.session;
  $("#followup button").disabled = on;
}

// ------------------------------------------------------------------ setup
async function refreshFiles() {
  try {
    const { files } = await api("/api/files");
    $("#file-options").innerHTML = files.map(f => `<option value="${esc(f)}">`).join("");
  } catch (e) {
    addEvent("error", e.message);
  }
}

function renderStatus() {
  const s = $("#claude-status");
  const tools = Object.entries(state.info.tools).filter(([, ok]) => !ok).map(([n]) => n);
  if (state.info.claude) {
    s.textContent = `claude: ${state.info.claude}` + (tools.length ? ` · fehlt: ${tools.join(", ")}` : "");
    s.classList.remove("bad");
  } else {
    s.textContent = "Claude Code nicht gefunden – nur lokale Prüfungen und Prompt kopieren";
    s.classList.add("bad");
  }
  $("#project-path").value = state.info.project_dir;
}

function bindUi() {
  $("#run").addEventListener("click", () => {
    state.session = null;
    const p = formPayload();
    startRun(p, `/fisi-${p.mode}${p.file ? ` · ${p.file}` : ""}${p.request.trim() ? `\n${p.request.trim()}` : ""}`);
  });
  $("#followup").addEventListener("submit", ev => {
    ev.preventDefault();
    const text = $("#followup-text").value.trim();
    if (!text) return;
    $("#followup-text").value = "";
    startRun({ ...formPayload(), request: text, session_id: state.session, followup: true }, text);
  });
  $("#followup-text").addEventListener("keydown", ev => {
    if (ev.key === "Enter" && (ev.ctrlKey || ev.metaKey)) $("#followup").requestSubmit();
  });
  $("#cancel").addEventListener("click", () => state.job && api(`/api/job/${state.job}/cancel`, {}).catch(e => addEvent("error", e.message)));
  $("#clear").addEventListener("click", () => { $("#log").innerHTML = ""; state.session = null; $("#followup").hidden = true; });
  $("#show-prompt").addEventListener("click", async () => {
    try {
      const { prompt } = await api("/api/prompt", formPayload());
      const pre = $("#prompt-preview");
      pre.textContent = prompt;
      pre.hidden = false;
    } catch (e) { addEvent("error", e.message); }
  });
  $("#copy-prompt").addEventListener("click", async () => {
    try {
      const { prompt } = await api("/api/prompt", formPayload());
      await navigator.clipboard.writeText(prompt);
      $("#job-state").textContent = "Prompt kopiert.";
      setTimeout(() => { if (!state.job) $("#job-state").textContent = ""; }, 2000);
    } catch (e) { addEvent("error", e.message); }
  });
  $("#reload-files").addEventListener("click", refreshFiles);
  $("#project-form").addEventListener("submit", async ev => {
    ev.preventDefault();
    try {
      state.info = await api("/api/project", { path: $("#project-path").value.trim() });
      renderStatus();
      refreshFiles();
      addEvent("log", `Projektordner: ${state.info.project_dir}`);
    } catch (e) { addEvent("error", e.message); }
  });
}

(async function init() {
  if (!TOKEN) {
    document.body.textContent = "Token fehlt. Bitte die Adresse aus dem Terminal öffnen.";
    return;
  }
  bindUi();
  try {
    state.info = await api("/api/state");
  } catch (e) {
    addEvent("error", `Server nicht erreichbar: ${e.message}`);
    return;
  }
  renderStatus();
  renderModes();
  const wanted = new URLSearchParams(location.search).get("mode");
  selectMode(state.info.modes.some(m => m.key === wanted) ? wanted : state.info.modes[0].key);
  refreshFiles();
})();
