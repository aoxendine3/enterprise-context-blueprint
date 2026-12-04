"use strict";
/* Sophia-Labs web client. No framework, no external requests. */

const $ = (sel) => document.querySelector(sel);
const state = {
  token: sessionStorage.getItem("sophia-token") || "",
  status: null, curriculum: null, module: null, index: 0, exercise: null,
  history: [], lastResult: null, speak: localStorage.getItem("sophia-speak") === "1",
  drafts: JSON.parse(localStorage.getItem("sophia-drafts") || "{}"),
};

async function api(path, body) {
  const opts = { headers: { "Content-Type": "application/json" } };
  if (state.token) opts.headers["X-Sophia-Token"] = state.token;
  if (body !== undefined) { opts.method = "POST"; opts.body = JSON.stringify(body); }
  const res = await fetch(path, opts);
  if (res.status === 401) { await pair(); return api(path, body); }
  const data = res.headers.get("Content-Type")?.includes("json") ? await res.json() : await res.blob();
  if (!res.ok && res.status !== 202) throw Object.assign(new Error(data.error || res.statusText), { status: res.status, data });
  return data;
}

/* ---------- pairing (phones and tablets) ---------- */
function pair() {
  return new Promise((resolve) => {
    const dlg = $("#pairing");
    $("#pair-form").onsubmit = async (e) => {
      e.preventDefault();
      const res = await fetch("/api/pair", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pin: $("#pin").value.trim() }) });
      const data = await res.json();
      if (!res.ok) { $("#pair-error").textContent = data.error || "Try again"; return; }
      state.token = data.token || ""; sessionStorage.setItem("sophia-token", state.token);
      dlg.close(); resolve();
    };
    if (!dlg.open) dlg.showModal();
    $("#pin").focus();
  });
}

/* ---------- status ---------- */
async function loadStatus() {
  const s = state.status = await api("/api/status");
  const pill = $("#model-pill");
  const m = s.model;
  pill.className = "pill";
  if (m.provider === "none") { pill.textContent = "Guided mode: no AI model"; pill.classList.add("warn"); }
  else if (m.provider === "ollama" && !m.reachable) { pill.textContent = "Ollama not running: guided mode"; pill.classList.add("warn"); }
  else if (m.provider === "ollama" && !m.has_model) { pill.textContent = `Model ${m.model} not downloaded`; pill.classList.add("warn"); }
  else if (m.provider === "gemini" && !m.has_key) { pill.textContent = "Gemini key missing: guided mode"; pill.classList.add("warn"); }
  else { pill.textContent = `AI teacher: ${m.model}`; pill.classList.add("ok"); }
  const sel = $("#teacher");
  if (sel.options.length === 1) for (const [id, name] of Object.entries(s.teachers || {})) sel.add(new Option(name, id));
  return s;
}

/* ---------- curriculum ---------- */
async function loadCurriculum() {
  const c = state.curriculum = await api("/api/curriculum");
  const list = $("#modules"); list.innerHTML = "";
  c.modules.forEach((m, i) => {
    const li = document.createElement("li");
    const done = c.completed.includes(m.id), ready = c.next.includes(m.id);
    li.className = done ? "done" : ready ? "ready" : "";
    const b = document.createElement("button");
    b.innerHTML = `<strong>${i + 1}. ${esc(m.title)}</strong><span class="meta">${
      m.exercises.length ? `${m.passed.length}/${m.exercises.length} passed` : "reviewed by a person"}${
      done ? " · done" : ready ? " · ready" : ""}</span>`;
    b.onclick = () => { openExercise(m.id, firstOpen(m)); showTab("learn"); };
    if (m.id === state.module) b.setAttribute("aria-current", "true");
    li.append(b); list.append(li);
  });
  const passed = c.modules.reduce((n, m) => n + m.passed.length, 0), total = c.modules.reduce((n, m) => n + m.exercises.length, 0);
  $("#path-summary").textContent = `${passed} of ${total} exercises passed. Modules unlock as their prerequisites are done; you can open any of them.`;
  return c;
}
const firstOpen = (m) => { for (let i = 0; i < m.exercises.length; i++) if (!m.passed.includes(i)) return i; return 0; };

async function openExercise(module, index) {
  saveDraft();
  state.module = module; state.index = index; state.lastResult = null;
  const ex = state.exercise = await api(`/api/exercise?module=${encodeURIComponent(module)}&index=${index}`);
  $("#ex-module").textContent = ex.title;
  $("#ex-title").textContent = ex.exercise_title || ex.title;
  $("#ex-goal").textContent = ex.goal;
  $("#exercise").innerHTML = codeify(ex.prompt);
  $("#ex-decl").hidden = !ex.declarations;
  $("#ex-decl").textContent = ex.declarations ? `Declared for you: ${ex.declarations}` : "";
  $("#hint").textContent = ex.hint || "No hint for this one.";
  $("#hint-box").open = false;
  $("#ex-count").textContent = ex.count ? `${index + 1} / ${ex.count}` : "";
  $("#prev-ex").disabled = index <= 0; $("#next-ex").disabled = !ex.count || index >= ex.count - 1;
  const ed = $("#editor");
  ed.disabled = ex.kind === "review"; $("#check").disabled = ex.kind === "review";
  ed.value = state.drafts[`${module}:${index}`] || "";
  ed.placeholder = ex.kind === "logic" ? "Write an SMT-LIB formula, for example (or (not a) (not b))"
    : "Write your Python here. Ctrl+Enter (⌘+Enter on Mac) checks it.";
  $("#result").hidden = true;
  localStorage.setItem("sophia-last", JSON.stringify({ module, index }));
  document.querySelectorAll("#modules button").forEach((b, i) =>
    b.toggleAttribute("aria-current", state.curriculum.modules[i].id === module));
}

function saveDraft() {
  if (!state.module) return;
  state.drafts[`${state.module}:${state.index}`] = $("#editor").value;
  localStorage.setItem("sophia-drafts", JSON.stringify(state.drafts));
}

/* ---------- checking ---------- */
async function runCheck() {
  const btn = $("#check"); btn.disabled = true; btn.textContent = "Checking…";
  saveDraft();
  try {
    const r = state.lastResult = await api("/api/check", { module: state.module, index: state.index, submission: $("#editor").value });
    showResult(r);
    await loadCurriculum();
  } catch (err) { showResult({ error: err.message }); }
  finally { btn.disabled = false; btn.textContent = "Check my answer"; }
}

function showResult(r) {
  const box = $("#result"); box.hidden = false;
  if (r.error) { box.className = "result fail"; box.innerHTML = `<h3>Couldn't check</h3><p>${esc(r.error)}</p>`; return; }
  const ev = r.evidence || {}, receipt = (r.source_sha256 || "").slice(0, 12);
  const pass = r.passed === true;
  box.className = `result ${pass ? "pass" : "fail"}`;
  let detail = "";
  if (!pass) {
    const raw = (ev.stderr || "").trim() || ev.meaning || "";
    const last = raw.split("\n").filter(Boolean).slice(-6).join("\n");
    detail = `<pre>${esc(last || "No details")}</pre>`;
    if (ev.model) detail += `<p class="small">Counterexample: <code>${esc(JSON.stringify(ev.model))}</code></p>`;
  }
  const next = pass && state.exercise.count && state.index < state.exercise.count - 1
    ? `<button class="btn ghost" id="go-next">Next exercise →</button>` : "";
  box.innerHTML = `<h3>${pass ? "Passed" : ev.verdict === "timeout" ? "Stopped: took too long" : "Not yet"}</h3>
    <p class="small muted">${ev.verdict ? "Ran your code against hidden tests" : "Asked the Z3 solver whether your formula is equivalent"}.</p>
    ${detail}<p class="receipt">Receipt ${esc(receipt)} · SHA-256 of exactly what was checked</p>${next}`;
  const gn = $("#go-next"); if (gn) gn.onclick = () => openExercise(state.module, state.index + 1);
  if (state.speak) speak(pass ? "Passed." : "Not yet. Check the details.");
}

/* ---------- chat ---------- */
function addMsg(role, text, who, note) {
  const div = document.createElement("div");
  div.className = `msg ${role === "user" ? "user" : "bot"}`;
  div.innerHTML = (who ? `<span class="who">${esc(who)}</span>` : "") + esc(text) + (note ? `<span class="note">${esc(note)}</span>` : "");
  const box = $("#messages"); box.append(div); box.scrollTop = box.scrollHeight;
  return div;
}

async function sendChat(text) {
  text = text.trim(); if (!text) return;
  addMsg("user", text);
  const pending = addMsg("bot", "…", "Thinking");
  try {
    const r = await api("/api/chat", { message: text, history: state.history, teacher: $("#teacher").value,
      module: state.module, index: state.index, last_result: state.lastResult });
    pending.remove();
    const notes = [];
    if (r.notice) notes.push(r.notice);
    if (r.flags?.length) notes.push(`Flagged as possibly overstated: ${[...new Set(r.flags.map((f) => f.phrase))].join(", ")}`);
    const checks = (r.tool_calls || []).filter((c) => c.name === "check_exercise" && c.result?.source_sha256);
    checks.forEach((c) => notes.push(`Checked: ${c.result.passed ? "pass" : "fail"} · receipt ${c.result.source_sha256.slice(0, 12)}`));
    addMsg("bot", r.reply, r.teacher_name + (r.mode === "guided" ? " · guided mode" : ""), notes.join("\n"));
    state.history.push({ role: "user", content: text }, { role: "assistant", content: r.reply });
    state.history = state.history.slice(-16);
    if (checks.length) loadCurriculum();
    if (state.speak) speak(r.reply);
  } catch (err) { pending.remove(); addMsg("bot", `Something went wrong on our side: ${err.message}`, "Sophia-Labs"); }
}

/* ---------- voice ---------- */
let audio = null;
async function speak(text) {
  if (audio) { audio.pause(); audio = null; }
  speechSynthesis?.cancel();
  const clean = text.replace(/[`*_#>]/g, "").slice(0, 1500);
  if (state.status?.speech?.kokoro_ready) {
    try {
      const blob = await api("/api/tts", { text: clean, voice: state.status.settings.voice });
      audio = new Audio(URL.createObjectURL(blob)); await audio.play(); return;
    } catch { /* fall back to the browser voice */ }
  }
  if ("speechSynthesis" in window) {
    const u = new SpeechSynthesisUtterance(clean); u.rate = 1; speechSynthesis.speak(u);
  }
}

function setupMic() {
  const Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
  const mic = $("#mic");
  if (!Rec) { mic.disabled = true; mic.title = "Voice input isn't available in this browser. Typing works."; return; }
  let rec = null;
  mic.onclick = () => {
    if (rec) { rec.stop(); return; }
    if (!localStorage.getItem("sophia-mic-ok")) {
      const ok = confirm("Your browser's speech recognition may send audio to the browser maker's online service " +
        "(Chrome and Edge do). Spoken replies from Sophia-Labs stay on this computer. Use voice input?");
      if (!ok) return; localStorage.setItem("sophia-mic-ok", "1");
    }
    rec = new Rec(); rec.lang = "en-US"; rec.interimResults = false;
    rec.onresult = (e) => { const t = e.results[0][0].transcript; $("#chat-input").value = t; sendChat(t); $("#chat-input").value = ""; };
    rec.onend = () => { rec = null; mic.classList.remove("listening"); };
    rec.onerror = () => { rec = null; mic.classList.remove("listening"); };
    mic.classList.add("listening"); rec.start();
  };
}

/* ---------- settings ---------- */
async function openSettings() {
  const s = await loadStatus();
  $("#s-provider").value = s.settings.provider;
  $("#s-ollama-url").value = s.settings.ollama_url;
  $("#s-ollama-model").value = s.settings.ollama_model;
  const vs = $("#s-voice"); vs.innerHTML = "";
  s.speech.voices.forEach((v) => vs.add(new Option(v + (v === "af_heart" ? " (default)" : ""), v)));
  vs.value = s.settings.voice;
  const m = s.model;
  $("#model-help").textContent = m.provider !== "ollama" ? "" : !m.reachable
    ? "Ollama isn't answering at that address. Install it from ollama.com and open it, or point this at another computer running Ollama."
    : m.has_model ? `Ready. Installed models: ${m.models.join(", ")}` : `Ollama is running, but ${m.model} isn't downloaded yet.`;
  $("#pull-model").hidden = !(m.provider === "ollama" && m.reachable && !m.has_model);
  if (s.pull.state !== "idle") $("#model-help").textContent += ` Download: ${s.pull.detail}`;
  const sp = s.speech;
  $("#voice-help").textContent = sp.kokoro_ready ? "Natural voice is set up and runs on this computer."
    : !sp.package_installed ? "Using the browser's voice. The natural voice needs the Kokoro package, which the launcher installs when it can."
    : sp.download.state === "downloading" ? `Downloading voice models… ${(sp.download.done_bytes / 1e6).toFixed(0)} MB`
    : sp.download.state === "failed" ? `Voice download failed: ${sp.download.detail}` : "Using the browser's voice until the natural voice is downloaded.";
  $("#voice-setup").hidden = sp.kokoro_ready || !sp.package_installed;
  $("#lan-help").textContent = s.lan.enabled ? `Phones and tablets: open ${s.lan.url} on the same Wi-Fi and enter the pairing code shown on this computer.`
    : "Phones and tablets: restart Sophia-Labs with phone access turned on (see the README) to use it from other devices on your Wi-Fi.";
  $("#limits-help").textContent = `Code checks: ${s.runner_limits.note}.`;
  $("#data-help").textContent = `Your progress is saved in ${s.data_dir}.`;
  if (!$("#settings").open) $("#settings").showModal();
}

async function saveSettings(e) {
  e.preventDefault();
  try {
    await api("/api/settings", { provider: $("#s-provider").value, ollama_url: $("#s-ollama-url").value,
      ollama_model: $("#s-ollama-model").value, voice: $("#s-voice").value });
    $("#settings").close(); await loadStatus();
  } catch (err) { alert(err.message); }
}

/* ---------- helpers ---------- */
function esc(s) { return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }
function codeify(s) { return esc(s).replace(/`([^`]+)`/g, "<code>$1</code>"); }
function showTab(name) {
  window.scrollTo(0, 0);
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.dataset.tab === name));
  document.querySelectorAll(".pane").forEach((p) => p.classList.toggle("active", p.id === name));
}

/* ---------- start ---------- */
async function start() {
  document.querySelectorAll(".tab").forEach((t) => (t.onclick = () => showTab(t.dataset.tab)));
  $("#check").onclick = runCheck;
  $("#editor").addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") { e.preventDefault(); runCheck(); }
    if (e.key === "Tab" && !e.shiftKey) { e.preventDefault(); const t = e.target, p = t.selectionStart;
      t.setRangeText("    ", p, t.selectionEnd, "end"); }
  });
  $("#editor").addEventListener("input", () => { clearTimeout(state.saveT); state.saveT = setTimeout(saveDraft, 400); });
  $("#prev-ex").onclick = () => openExercise(state.module, state.index - 1);
  $("#next-ex").onclick = () => openExercise(state.module, state.index + 1);
  $("#ask-help").onclick = () => { showTab("chat"); sendChat(state.lastResult && state.lastResult.passed === false
    ? "My last check failed. What should I look at?" : "Explain this exercise and how to start."); };
  $("#chat-form").onsubmit = (e) => { e.preventDefault(); const t = $("#chat-input").value; $("#chat-input").value = ""; sendChat(t); };
  $("#chat-input").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("#chat-form").requestSubmit(); } });
  const sp = $("#speak-toggle"); sp.setAttribute("aria-pressed", String(state.speak)); sp.textContent = state.speak ? "🔊" : "🔈";
  sp.onclick = () => { state.speak = !state.speak; localStorage.setItem("sophia-speak", state.speak ? "1" : "0");
    sp.setAttribute("aria-pressed", String(state.speak)); sp.textContent = state.speak ? "🔊" : "🔈"; if (!state.speak) speechSynthesis?.cancel(); };
  $("#open-settings").onclick = openSettings;
  $("#save-settings").onclick = saveSettings;
  $("#pull-model").onclick = async () => { await api("/api/ollama/pull", {}); openSettings(); };
  $("#voice-setup").onclick = async () => { try { await api("/api/voice/setup", {}); } catch (err) { alert(err.message); } openSettings(); };
  setupMic();

  await loadStatus();
  const c = await loadCurriculum();
  const last = JSON.parse(localStorage.getItem("sophia-last") || "null");
  const first = c.next[0] || c.modules[0].id;
  if (last && c.modules.some((m) => m.id === last.module)) await openExercise(last.module, last.index);
  else await openExercise(first, firstOpen(c.modules.find((m) => m.id === first)));
  if (!state.history.length) addMsg("bot", "Hi. Open an exercise, write your answer, and press Check: real tools grade it and give you a receipt. "
    + "Ask me anything here, or say 'hint'.", "Sophia-Labs");
  setInterval(loadStatus, 30000);
}
start().catch((err) => addMsg("bot", `Couldn't start: ${err.message}`, "Sophia-Labs"));
