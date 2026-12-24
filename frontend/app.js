/* MONGOL VOICE STUDIO — frontend (vanilla JS, no build step, offline) */
"use strict";
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const h = (html) => { const t = document.createElement("template"); t.innerHTML = html.trim(); return t.content.firstElementChild; };

// ---------------------------------------------------------------- icons (one stroke set, 16px)
const P = {
  mic: "M12 3a3 3 0 0 1 3 3v6a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3zM5 11a7 7 0 0 0 14 0M12 18v3",
  lib: "M4 4h4v16H4zM10 4h4v16h-4zM16 5l4 1-3 14-4-1z",
  hist: "M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5M12 7v5l3 2",
  copy: "M8 8h11v11H8zM5 16V5h11",
  spark: "M12 3l2 6 6 2-6 2-2 6-2-6-6-2 6-2z",
  train: "M4 19h16M6 16V9M10 16V5M14 16v-6M18 16V8",
  users: "M8 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM2 20a6 6 0 0 1 12 0M16 11a3 3 0 1 0 0-6M22 20a6 6 0 0 0-5-5.9",
  batch: "M4 6h16M4 12h16M4 18h10",
  sub: "M3 6h18v12H3zM7 14h4M13 14h4M7 10h10",
  dub: "M4 5h16v10H4zM8 19h8M12 15v4",
  edit: "M3 12h3l2-5 3 10 3-7 2 4h5",
  folder: "M3 6h6l2 2h10v11H3z",
  film: "M4 4h16v16H4zM8 4v16M16 4v16M4 8h4M16 8h4M4 16h4M16 16h4",
  exp: "M12 3v12M7 10l5 5 5-5M4 21h16",
  box: "M12 3l8 4.5v9L12 21l-8-4.5v-9zM12 12l8-4.5M12 12v9M12 12L4 7.5",
  gear: "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19.4 15a1.6 1.6 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.6 1.6 0 0 0-2.7 1.1V21a2 2 0 1 1-4 0v-.1a1.6 1.6 0 0 0-2.7-1.1l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1A1.6 1.6 0 0 0 3.6 15H3a2 2 0 1 1 0-4h.1a1.6 1.6 0 0 0 1.1-2.7l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1A1.6 1.6 0 0 0 9.7 4.6V3a2 2 0 1 1 4 0v.1a1.6 1.6 0 0 0 2.7 1.1l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.6 1.6 0 0 0 1.1 2.7H21a2 2 0 1 1 0 4h-.1a1.6 1.6 0 0 0-1.5 1.3z",
  chip: "M7 7h10v10H7zM9 3v4M15 3v4M9 17v4M15 17v4M3 9h4M3 15h4M17 9h4M17 15h4",
  help: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.7M12 17h.01",
  code: "M8 8l-4 4 4 4M16 8l4 4-4 4M14 5l-4 14",
  book: "M4 5a2 2 0 0 1 2-2h14v16H6a2 2 0 0 0-2 2zM4 19V5",
  play: "M7 5l12 7-12 7z", pause: "M7 5h4v14H7zM13 5h4v14h-4z",
  star: "M12 3l2.8 5.7 6.2.9-4.5 4.4 1 6.2L12 17.3 6.5 20.2l1-6.2L3 9.6l6.2-.9z",
  trash: "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13", dl: "M12 3v12M7 10l5 5 5-5M4 21h16",
  menu: "M4 6h16M4 12h16M4 18h16", panel: "M3 4h18v16H3zM15 4v16", sun: "M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10zM12 1v2M12 21v2M4.2 4.2l1.4 1.4M18.4 18.4l1.4 1.4M1 12h2M21 12h2M4.2 19.8l1.4-1.4M18.4 5.6l1.4-1.4",
  tag: "M3 12V3h9l9 9-9 9zM7.5 7.5h.01", upload: "M12 21V9M7 14l5-5 5 5M4 3h16", loop: "M17 2l4 4-4 4M3 11V9a3 3 0 0 1 3-3h15M7 22l-4-4 4-4M21 13v2a3 3 0 0 1-3 3H3",
  vol: "M4 9h4l5-4v14l-5-4H4zM16 9a4 4 0 0 1 0 6", x: "M6 6l12 12M18 6L6 18", refresh: "M21 12a9 9 0 1 1-3-6.7L21 8M21 3v5h-5",
};
const I = (n, s = 16) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${P[n] || ""}"/></svg>`;

// ---------------------------------------------------------------- api
async function api(path, opts = {}) {
  const o = { ...opts, headers: { ...(opts.body && !(opts.body instanceof FormData) ? { "Content-Type": "application/json" } : {}), ...(opts.headers || {}) } };
  if (o.body && typeof o.body !== "string" && !(o.body instanceof FormData)) o.body = JSON.stringify(o.body);
  const r = await fetch(path, o);
  if (!r.ok) {
    let msg = r.statusText;
    try { const j = await r.json(); msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail); } catch { }
    throw new Error(msg);
  }
  const ct = r.headers.get("content-type") || "";
  return ct.includes("json") ? r.json() : r.text();
}
function toast(msg, err = false) {
  const t = h(`<div class="toast ${err ? "err" : ""}" role="status">${esc(msg)}</div>`);
  document.body.append(t); setTimeout(() => t.remove(), err ? 7000 : 3500);
}

// ---------------------------------------------------------------- state
const LS = (k, d) => { try { return JSON.parse(localStorage.getItem("mvs." + k)) ?? d; } catch { return d; } };
const SS = (k, v) => localStorage.setItem("mvs." + k, JSON.stringify(v));
const DEFAULTS = { pace_cps: 0, speed: 0.9, num_step: 32, guidance_scale: 2.0, seed: "", variants: 1, sentence_pause_ms: 250, paragraph_pause_ms: 700, volume_db: 0, max_chars: 260, commercial: false, name: "" };
const S = {
  route: LS("route", "studio"), voices: [], voiceId: LS("voiceId", null), settings: { ...DEFAULTS, ...LS("settings", {}) },
  project: LS("project", ""), tags: null, activeJobs: new Set(LS("activeJobs", [])), lastResult: LS("lastResult", null),
  undo: [], redo: [],
};

// ---------------------------------------------------------------- nav
const NAV = [
  ["Дуу хоолой", [["studio", "mic", "Хоолойн студи"], ["voices", "lib", "Хоолойн сан"], ["history", "hist", "Үүсгэлтийн түүх"], ["lab", "star", "Сонсголын лаборатори"]]],
  ["AI хэрэгслүүд", [["clone", "copy", "Хоолой хувилах"], ["design", "spark", "Хоолой бүтээх"], ["train", "train", "Хоолой сургах", "soon"],
    ["multi", "users", "Олон яригч"], ["batch", "batch", "Batch Studio"], ["subs", "sub", "Subtitle Studio"],
    ["dub", "dub", "Dubbing Studio", "soon"], ["editor", "edit", "Audio Editor"]]],
  ["Workspace", [["projects", "folder", "Миний төслүүд"], ["dict", "book", "Дуудлагын толь"], ["toon", "film", "TOON ARCHIVE"], ["exports", "exp", "Экспорт"]]],
  ["Систем", [["models", "box", "Model Manager"], ["settings", "gear", "Тохиргоо"], ["device", "chip", "Төхөөрөмж"], ["help", "help", "Тусламж"], ["dev", "code", "Developers"]]],
];
const TITLES = Object.fromEntries(NAV.flatMap(g => g[1].map(i => [i[0], i[2]])));
function renderNav() {
  $("#side").innerHTML = `<div class="brand"><div class="logo">${I("mic", 14)}</div><span>MONGOL VOICE STUDIO</span></div>` +
    NAV.map(([t, items]) => `<div class="nav-group"><div class="nav-title">${t}</div><nav class="nav">${items.map(([id, ic, label, soon]) =>
      `<a data-r="${id}" class="${S.route === id ? "active" : ""} ${soon ? "soon" : ""}" title="${esc(label)}${soon ? " — хараахан хэрэгжээгүй" : ""}" ${soon ? 'aria-disabled="true"' : 'href="#' + id + '"'}>${I(ic)}<span>${label}</span>${soon ? '<span class="badge">удахгүй</span>' : ""}</a>`).join("")}</nav></div>`).join("") +
    `<div class="side-foot dim small">Local · offline · $0</div>`;
}
function go(r) { if (!TITLES[r]) r = "studio"; S.route = r; SS("route", r); location.hash = r; renderNav(); $("#pageTitle").textContent = TITLES[r]; PAGES[r] ? PAGES[r]() : soonPage(r); }
window.addEventListener("hashchange", () => { const r = location.hash.slice(1); if (r && r !== S.route) go(r); });
document.addEventListener("click", e => { const a = e.target.closest("a[data-r]"); if (a && !a.classList.contains("soon")) { e.preventDefault(); go(a.dataset.r); } });

function soonPage(r) {
  setRight(null);
  $("#page").innerHTML = `<div class="empty"><h2>${esc(TITLES[r])}</h2><p>Энэ хэсэг хараахан хэрэгжээгүй. Хуурамч товч харуулахгүйн тулд идэвхгүй байна.</p><p class="small dim">Явцыг docs/FEATURE_MATRIX.md дээрээс харна уу.</p></div>`;
}

// ---------------------------------------------------------------- top bar status
async function pollStatus() {
  try {
    const [hw, he] = await Promise.all([api("/api/hardware"), api("/api/health")]);
    const e = hw.engine;
    $("#engPill").innerHTML = `<i class="dot ${e.loaded ? "ok" : ""}"></i><span>OmniVoice · ${e.loaded ? esc(e.device + "/" + e.dtype) : "ачаалаагүй"}</span>`;
    $("#engPill").title = e.loaded ? `Ачаалсан хугацаа ${e.load_seconds}с` : "Анхны үүсгэлтэд автоматаар ачаална";
    if (hw.gpu) $("#gpuPill").innerHTML = `<i class="dot ${hw.gpu.util > 90 ? "warn" : "ok"}"></i><span>${esc(hw.gpu.name.replace("NVIDIA GeForce ", ""))} · ${(hw.gpu.vram_used_mb / 1024).toFixed(1)}/${(hw.gpu.vram_total_mb / 1024).toFixed(0)} GB</span>`;
    else $("#gpuPill").innerHTML = `<i class="dot"></i><span>GPU олдсонгүй</span>`;
    const jp = $("#jobPill");
    if (he.current_job || he.queue) { jp.hidden = false; jp.querySelector("span").textContent = `Ажил: ${(he.current_job ? 1 : 0) + he.queue}`; } else jp.hidden = true;
  } catch { $("#engPill").innerHTML = `<i class="dot err"></i><span>Backend холбогдохгүй</span>`; }
}

// ---------------------------------------------------------------- right panel
function setRight(fn) {
  const r = $("#right");
  if (!fn) { r.classList.add("hidden"); return; }
  r.classList.toggle("hidden", LS("rightHidden", false));
  fn($("#rightInner"));
}

async function loadVoices() { S.voices = await api("/api/voices"); if (!S.voices.find(v => v.id === S.voiceId)) S.voiceId = S.voices[0]?.id || null; }
async function loadProjects() {
  const ps = await api("/api/projects");
  $("#projectSel").innerHTML = `<option value="">Төсөлгүй</option>` + ps.map(p => `<option value="${p.id}" ${p.id === S.project ? "selected" : ""}>${esc(p.name)}</option>`).join("");
  return ps;
}
$("#projectSel").onchange = e => { S.project = e.target.value; SS("project", S.project); };

const PRESETS = {
  "Байгалийн уншлага": { speed: 0.9, sentence_pause_ms: 250, paragraph_pause_ms: 700 },
  "Аудио ном": { speed: 0.88, sentence_pause_ms: 320, paragraph_pause_ms: 900 },
  "Мэдээ": { speed: 1.0, sentence_pause_ms: 200, paragraph_pause_ms: 600 },
  "Сургалт": { speed: 0.9, sentence_pause_ms: 300, paragraph_pause_ms: 800 },
  "Зар сурталчилгаа": { speed: 1.05, sentence_pause_ms: 150, paragraph_pause_ms: 400 },
  "Подкаст": { speed: 0.95, sentence_pause_ms: 220, paragraph_pause_ms: 600 },
  "Cinematic": { speed: 0.85, sentence_pause_ms: 400, paragraph_pause_ms: 1200 },
  "Manhwa Recap": { speed: 1.05, sentence_pause_ms: 180, paragraph_pause_ms: 500 },
  "Дүрийн яриа": { speed: 0.95, sentence_pause_ms: 250, paragraph_pause_ms: 600 },
  "Тайван үлгэр": { speed: 0.85, sentence_pause_ms: 350, paragraph_pause_ms: 1000 },
};

function studioRight(el) {
  const s = S.settings;
  const v = S.voices.find(x => x.id === S.voiceId);
  const rng = (k, label, min, max, step, help, fmt = x => x) => `<label class="f" for="r_${k}">${label}</label>
    <div class="range"><input type="range" id="r_${k}" data-k="${k}" min="${min}" max="${max}" step="${step}" value="${s[k]}"><output>${fmt(s[k])}</output></div><div class="help">${help}</div>`;
  el.innerHTML = `<div class="tabs" role="tablist"><button class="on" data-t="set">Тохиргоо</button><button data-t="hist">Түүх</button></div>
  <div class="sec" id="rset">
    <label class="f">Хоолой</label>
    <select id="voiceSel">${S.voices.map(x => `<option value="${x.id}" ${x.id === S.voiceId ? "selected" : ""}>${esc(x.name_mn)}${x.verification === "verified" ? "" : " (шалгаагүй)"}</option>`).join("")}</select>
    <div class="row" style="margin-top:6px"><button class="btn sm" id="pv">${I("play", 12)} Сонсох</button><span class="small dim">${v ? esc(v.license) : ""}</span></div>
    <label class="f">Engine</label><select disabled><option>OmniVoice (PyTorch, локал)</option></select>
    <div class="help">GGUF хувилбар: Windows binary байхгүй тул идэвхгүй (Model Manager-ийг үз)</div>
    <label class="f">Хэл</label><select disabled><option>Монгол (Халх, кирилл)</option></select>
    <label class="f">Preset</label><select id="preset"><option value="">—</option>${Object.keys(PRESETS).map(p => `<option>${p}</option>`).join("")}</select>
    <h3>Үүсгэх параметр</h3>
    ${rng("speed", "Хурд", 0.6, 1.5, 0.01, "Engine-ийн бодит speed параметр", x => (+x).toFixed(2) + "×")}
    ${rng("pace_cps", "Хэмнэл (тэмдэгт/сек)", 0, 18, 0.5, "0 = engine өөрөө (хэмжилтээр ≈19 тэмд/с, хурдан). Хэмжсэн бодит хэмнэл ≈ тохиргоо × 1.23 (engine чимээгүйг тайрдаг): 11.5 → ≈14 тэмд/с", x => +x ? x : "авто")}
    ${rng("num_step", "Inference алхам", 8, 48, 1, "Их = чанар сайн ч удаан (GTX 1660 FP32: 32 алхам ≈ RTF 1.5, 16 ≈ 0.7)")}
    ${rng("guidance_scale", "Guidance", 1, 4, 0.1, "Бичвэрт хэр нягт баригдах (classifier-free guidance)")}
    <label class="f" for="seed">Seed</label><input type="number" id="seed" data-k="seed" placeholder="Санамсаргүй" value="${s.seed}">
    <label class="f">Хувилбарын тоо</label><select id="variants" data-k="variants">${[1, 2, 3, 4].map(n => `<option ${+s.variants === n ? "selected" : ""}>${n}</option>`).join("")}</select>
    <div class="help">GPU нэг тул дарааллаар үүсгэнэ</div>
    <h3>Гаралт</h3>
    ${rng("sentence_pause_ms", "Өгүүлбэр хоорондын завсар", 0, 1500, 10, "Chunk хооронд оруулах чимээгүй (мс)")}
    ${rng("paragraph_pause_ms", "Догол мөр хоорондын завсар", 0, 3000, 10, "мс")}
    ${rng("volume_db", "Дууны түвшин", -12, 6, 0.5, "Peak -1 dBFS дээр normalize хийсний дараах нэмэлт gain", x => x + " dB")}
    ${rng("max_chars", "Chunk-ийн хамгийн их урт", 80, 500, 10, "Урт бичвэрийг утгын хэсгээр хуваана", x => x + " тэмд.")}
    <label class="f" for="fname">Аудио файлын нэр</label><input type="text" id="fname" data-k="name" maxlength="120" value="${esc(s.name)}" placeholder="Автоматаар">
    <label class="row small" style="margin-top:12px;gap:8px"><input type="checkbox" id="commercial" ${s.commercial ? "checked" : ""}> Арилжааны хэрэглээ (commercial-safe шүүлтүүр)</label>
    <div class="help">OmniVoice weights нь CC-BY-NC тул арилжааны горимд үүсгэх боломжгүй — систем татгалзаж шалтгааныг харуулна.</div>
    <div class="row" style="margin-top:14px"><button class="btn sm" id="reset">${I("refresh", 12)} Анхдагч утга</button></div>
  </div><div class="sec" id="rhist" hidden></div>`;
  $$(".tabs button", el).forEach(b => b.onclick = () => { $$(".tabs button", el).forEach(x => x.classList.toggle("on", x === b)); $("#rset").hidden = b.dataset.t !== "set"; $("#rhist").hidden = b.dataset.t !== "hist"; if (b.dataset.t === "hist") miniHistory($("#rhist")); });
  $$("input[type=range]", el).forEach(r => r.oninput = () => { S.settings[r.dataset.k] = +r.value; r.nextElementSibling.textContent = { pace_cps: x => +x ? x : "авто", speed: x => (+x).toFixed(2) + "×", volume_db: x => x + " dB", max_chars: x => x + " тэмд." }[r.dataset.k]?.(r.value) ?? r.value; SS("settings", S.settings); });
  $("#seed").oninput = e => { S.settings.seed = e.target.value; SS("settings", S.settings); };
  $("#fname").oninput = e => { S.settings.name = e.target.value; SS("settings", S.settings); };
  $("#variants").onchange = e => { S.settings.variants = +e.target.value; SS("settings", S.settings); };
  $("#commercial").onchange = e => { S.settings.commercial = e.target.checked; SS("settings", S.settings); };
  $("#voiceSel").onchange = e => { S.voiceId = e.target.value; SS("voiceId", S.voiceId); studioRight(el); };
  $("#pv").onclick = () => v?.preview_url && playUrl(v.preview_url);
  $("#preset").onchange = e => { Object.assign(S.settings, PRESETS[e.target.value] || {}); SS("settings", S.settings); studioRight(el); };
  $("#reset").onclick = () => { S.settings = { ...DEFAULTS }; SS("settings", S.settings); studioRight(el); };
}
let _pv;
function playUrl(u) { _pv?.pause(); _pv = new Audio(u); _pv.play().catch(e => toast("Тоглуулж чадсангүй: " + e.message, true)); }

async function miniHistory(el) {
  const hs = await api("/api/history?limit=20");
  el.innerHTML = hs.length ? hs.map(g => `<div class="row" style="padding:6px 0;border-bottom:1px solid var(--bd)"><button class="icon-btn" ${g.audio_url ? `data-play="${g.audio_url}"` : "disabled"}>${I("play", 12)}</button><div style="min-width:0;flex:1"><div style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(g.name)}</div><div class="small dim">${statusMn(g.status)} · ${g.duration_s ? g.duration_s + "с" : ""}</div></div></div>`).join("") : `<p class="dim small">Түүх хоосон</p>`;
  $$("[data-play]", el).forEach(b => b.onclick = () => playUrl(b.dataset.play));
}
const statusMn = s => ({ queued: "Дараалалд", running: "Үүсгэж байна", done: "Бэлэн", failed: "Алдаа", cancelled: "Цуцалсан", paused: "Түр зогссон" }[s] || s);

// ---------------------------------------------------------------- studio page
let prepTimer;
async function studioPage() {
  await loadVoices();
  setRight(studioRight);
  const draft = LS("draft", "Сайн байна уу? Өнөөдөр бид Монголын түүхийн нэгэн сонирхолтой үйл явдлын тухай ярих болно.");
  $("#page").innerHTML = `<div class="editor-wrap">
    <div class="toolbar">
      <button class="btn sm" id="tagBtn" title="Өнгө аяс оруулах (Ctrl+K)">${I("tag", 12)} Өнгө аяс</button>
      <label class="btn sm" title="TXT, DOCX, SRT импорт">${I("upload", 12)} Импорт<input type="file" id="imp" accept=".txt,.docx,.srt" hidden></label>
      <button class="btn sm ghost" id="undoB" title="Буцаах (Ctrl+Z)">Буцаах</button><button class="btn sm ghost" id="redoB" title="Дахих (Ctrl+Y)">Дахих</button>
      <button class="btn sm ghost" id="cpO">Эх бичвэр хуулах</button><button class="btn sm ghost" id="cpN">Normalize хийсэн хуулах</button>
      <button class="btn sm ghost" id="aiB" title="ChatGPT-д өгөх prompt бэлтгэх">${I("spark", 12)} AI туслах</button>
      <span style="flex:1"></span><label class="row small muted"><input type="checkbox" id="showNorm" ${LS("showNorm", false) ? "checked" : ""}> Normalize харах</label>
    </div>
    <textarea class="editor" id="ed" spellcheck="false" aria-label="Бичвэр">${esc(draft)}</textarea>
    <div class="stats" id="stats"></div>
    <div id="warn"></div>
    <div class="cmp" id="cmp" hidden><div><div class="small dim">Эх бичвэр</div><pre id="cmpO"></pre></div><div><div class="small dim">Synthesis бичвэр (normalize + толь)</div><pre id="cmpN"></pre></div></div>
    <div class="row"><button class="btn primary" id="genB">${I("play", 14)} Үүсгэх <span class="kbd" style="color:#1a1410;border-color:#0003">Ctrl+Enter</span></button>
      <span class="small dim" id="genInfo"></span></div>
    <div id="jobs"></div>
    <div id="result"></div>
  </div>`;
  const ed = $("#ed");
  let last = ed.value;
  ed.oninput = () => { S.undo.push(last); S.redo = []; last = ed.value; SS("draft", ed.value); schedulePrep(); };
  $("#undoB").onclick = () => { if (S.undo.length) { S.redo.push(ed.value); ed.value = last = S.undo.pop(); SS("draft", ed.value); schedulePrep(); } };
  $("#redoB").onclick = () => { if (S.redo.length) { S.undo.push(ed.value); ed.value = last = S.redo.pop(); SS("draft", ed.value); schedulePrep(); } };
  $("#imp").onchange = async e => {
    const f = e.target.files[0]; if (!f) return; const fd = new FormData(); fd.append("file", f);
    try { const r = await api("/api/import/text", { method: "POST", body: fd }); S.undo.push(ed.value); ed.value = last = r.text; SS("draft", r.text); schedulePrep(); toast(`${f.name}: ${r.chars} тэмдэгт импортлов`); } catch (er) { toast(er.message, true); }
    e.target.value = "";
  };
  $("#cpO").onclick = () => navigator.clipboard.writeText(ed.value).then(() => toast("Хуулав"));
  $("#cpN").onclick = async () => { const p = await api("/api/text/prepare", { method: "POST", body: { text: ed.value, project_id: S.project || null } }); navigator.clipboard.writeText(p.normalized).then(() => toast("Normalize хийсэн бичвэр хуулав")); };
  $("#showNorm").onchange = e => { SS("showNorm", e.target.checked); $("#cmp").hidden = !e.target.checked; };
  $("#cmp").hidden = !LS("showNorm", false);
  $("#tagBtn").onclick = () => tagPicker(ed, $("#tagBtn"));
  $("#aiB").onclick = () => aiAssistant(ed);
  $("#genB").onclick = () => generate(ed.value);
  ed.addEventListener("keydown", e => {
    if (e.ctrlKey && e.key === "Enter") { e.preventDefault(); generate(ed.value); }
    if (e.ctrlKey && e.key.toLowerCase() === "k") { e.preventDefault(); tagPicker(ed, $("#tagBtn")); }
    if (e.ctrlKey && e.key.toLowerCase() === "z") { e.preventDefault(); $("#undoB").click(); }
    if (e.ctrlKey && e.key.toLowerCase() === "y") { e.preventDefault(); $("#redoB").click(); }
  });
  schedulePrep(0);
  renderJobs();
  if (S.lastResult) showResult(S.lastResult);
}
function schedulePrep(ms = 400) { clearTimeout(prepTimer); prepTimer = setTimeout(prep, ms); }
async function prep() {
  const ed = $("#ed"); if (!ed) return;
  const t = ed.value;
  try {
    const p = await api("/api/text/prepare", { method: "POST", body: { text: t, project_id: S.project || null } });
    const st = p.stats, est = st.estimated_seconds, eta = est * (S.settings.num_step / 32) * 1.5;
    $("#stats").innerHTML = `<span>${st.chars.toLocaleString()} тэмдэгт</span><span>${st.words.toLocaleString()} үг</span><span>≈ ${fmtT(est)} аудио (тооцоолол)</span><span>≈ ${fmtT(eta)} үүсгэх хугацаа (GTX 1660 хэмжилтээр)</span><span>${p.changes.length} normalize өөрчлөлт</span>`;
    $("#warn").innerHTML = p.warnings.length ? `<div class="warnbox">${p.warnings.slice(0, 8).map(esc).join("<br>")}${p.warnings.length > 8 ? `<br>… +${p.warnings.length - 8}` : ""}</div>` : "";
    $("#cmpO").textContent = t; $("#cmpN").textContent = p.normalized;
  } catch (e) { $("#stats").textContent = "Backend холбогдохгүй: " + e.message; }
}
const fmtT = s => { s = Math.round(s); const m = Math.floor(s / 60); return m ? `${m}м ${s % 60}с` : `${s}с`; };

async function generate(text) {
  if (!S.voiceId) return toast("Хоолой сонгоно уу", true);
  const s = S.settings;
  const body = { text, voice_id: S.voiceId, project_id: S.project || null, name: s.name || null, variants: +s.variants, speed: +s.speed, num_step: +s.num_step,
    guidance_scale: +s.guidance_scale, seed: s.seed === "" ? null : +s.seed, sentence_pause_ms: +s.sentence_pause_ms, paragraph_pause_ms: +s.paragraph_pause_ms,
    volume_db: +s.volume_db, max_chars: +s.max_chars, pace_cps: +s.pace_cps || 0, commercial: !!s.commercial };
  try {
    const r = await api("/api/generate", { method: "POST", body });
    r.ids.forEach(id => S.activeJobs.add(id)); SS("activeJobs", [...S.activeJobs]);
    toast(`${r.ids.length} ажил дараалалд нэмэгдлээ`); renderJobs();
  } catch (e) { toast(e.message, true); }
}
let jobTimer;
async function renderJobs() {
  clearTimeout(jobTimer);
  const box = $("#jobs"); if (!box) return;
  if (!S.activeJobs.size) { box.innerHTML = ""; return; }
  const js = await Promise.all([...S.activeJobs].map(id => api("/api/jobs/" + id).catch(() => null)));
  box.innerHTML = js.filter(j => j && j.status !== "done").map(j => `<div class="card" style="margin-bottom:8px">
    <div class="row"><b style="flex:1">${esc(j.name)}</b><span class="small muted">${statusMn(j.status)} · ${Math.round(j.progress * 100)}%</span>
    ${["queued", "running"].includes(j.status) ? `<button class="btn sm" data-cancel="${j.id}">Цуцлах</button>` : ""}
    ${["failed", "cancelled", "paused"].includes(j.status) ? `<button class="btn sm" data-retry="${j.id}">Дахин оролдох</button>` : ""}
    <button class="icon-btn" data-dismiss="${j.id}" title="Хаах">${I("x", 12)}</button></div>
    <div class="prog" style="margin-top:8px"><i style="width:${j.progress * 100}%"></i></div>
    <div class="chunks" title="Chunk бүрийн төлөв">${j.chunks.map(c => `<b class="${c.status}" title="#${c.idx + 1} ${esc(c.status)} ${esc(c.text.slice(0, 60))}"></b>`).join("")}</div>
    ${j.error ? `<div class="errbox small" style="margin-top:8px">${esc(j.error)}</div>` : ""}</div>`).join("");
  $$("[data-cancel]", box).forEach(b => b.onclick = async () => { await api(`/api/jobs/${b.dataset.cancel}/cancel`, { method: "POST" }); renderJobs(); });
  $$("[data-retry]", box).forEach(b => b.onclick = async () => { await api(`/api/jobs/${b.dataset.retry}/retry`, { method: "POST", body: {} }); renderJobs(); });
  $$("[data-dismiss]", box).forEach(b => b.onclick = () => { S.activeJobs.delete(b.dataset.dismiss); SS("activeJobs", [...S.activeJobs]); renderJobs(); });
  for (const j of js.filter(Boolean)) if (j.status === "done") { S.activeJobs.delete(j.id); S.lastResult = j.id; SS("lastResult", j.id); showResult(j.id); }
  SS("activeJobs", [...S.activeJobs]);
  if ([...js].some(j => j && ["queued", "running"].includes(j.status))) jobTimer = setTimeout(renderJobs, 1500);
}

// ---------------------------------------------------------------- player
async function showResult(id) {
  const box = $("#result"); if (!box) return;
  let g; try { g = await api("/api/jobs/" + id); } catch { return; }
  if (g.status !== "done") return;
  box.innerHTML = ""; box.append(player(g));
}
function player(g) {
  const el = h(`<div class="player"><div class="row" style="margin-bottom:8px"><b style="flex:1">${esc(g.name)}</b><span class="small dim">${g.duration_s}с · seed ${g.seed ?? "—"} · ${(g.file_size / 1e6).toFixed(1)} MB · ${g.gen_seconds}с үүсгэсэн</span></div>
  <canvas class="wave" height="64"></canvas>
  <div class="row wrap" style="margin-top:8px">
    <button class="icon-btn" data-a="play" title="Тоглуулах (Space)">${I("play")}</button>
    <span class="time"><span data-t="cur">0:00</span> / <span data-t="dur">0:00</span></span>
    <button class="icon-btn" data-a="loop" title="Давтах">${I("loop")}</button>
    <select data-a="rate" style="width:auto" title="Тоглуулах хурд (экспортод нөлөөлөхгүй)">${[0.75, 1, 1.2, 1.3, 1.5, 2].map(r => `<option value="${r}" ${r === 1 ? "selected" : ""}>${r}×</option>`).join("")}</select>
    <span class="row" style="gap:4px">${I("vol", 14)}<input type="range" data-a="vol" min="0" max="1" step="0.01" value="1" style="width:80px;accent-color:var(--ac)"></span>
    <span style="flex:1"></span>
    <a class="btn sm" href="${g.audio_url}&download=1" download>${I("dl", 12)} WAV</a>
    <a class="btn sm" href="/api/history/${g.id}/audio?fmt=mp3&download=1">MP3</a>
    <a class="btn sm" href="/api/history/${g.id}/audio?fmt=flac&download=1">FLAC</a>
    <a class="btn sm" href="/api/history/${g.id}/subtitles?fmt=srt" title="Chunk түвшний цаг (word-level биш)">SRT</a>
  </div></div>`.replace(`${g.audio_url}&download`, `${g.audio_url}?download`));
  const a = new Audio(g.audio_url); a.preload = "auto";
  const cv = $("canvas", el), pb = $("[data-a=play]", el);
  const fmt = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
  let peaks = null;
  fetch(g.audio_url).then(r => r.arrayBuffer()).then(b => new (window.AudioContext || window.webkitAudioContext)().decodeAudioData(b)).then(buf => {
    const d = buf.getChannelData(0), n = 600, step = Math.floor(d.length / n); peaks = [];
    for (let i = 0; i < n; i++) { let m = 0; for (let j = i * step; j < (i + 1) * step; j++) m = Math.max(m, Math.abs(d[j])); peaks.push(m); }
    draw();
  }).catch(() => { });
  function draw() {
    const w = cv.width = cv.clientWidth * devicePixelRatio, hh = cv.height = 64 * devicePixelRatio, c = cv.getContext("2d");
    c.clearRect(0, 0, w, hh); if (!peaks) return;
    const css = getComputedStyle(document.documentElement), prog = a.duration ? a.currentTime / a.duration : 0;
    peaks.forEach((p, i) => { const x = i / peaks.length * w, bh = Math.max(1, p * hh * 0.9); c.fillStyle = i / peaks.length < prog ? css.getPropertyValue("--ac") : css.getPropertyValue("--t3"); c.fillRect(x, (hh - bh) / 2, Math.max(1, w / peaks.length - 1), bh); });
  }
  a.onloadedmetadata = () => $("[data-t=dur]", el).textContent = fmt(a.duration);
  a.ontimeupdate = () => { $("[data-t=cur]", el).textContent = fmt(a.currentTime); draw(); };
  a.onplay = () => pb.innerHTML = I("pause"); a.onpause = a.onended = () => pb.innerHTML = I("play");
  pb.onclick = () => a.paused ? a.play() : a.pause();
  cv.onclick = e => { if (a.duration) a.currentTime = e.offsetX / cv.clientWidth * a.duration; };
  $("[data-a=loop]", el).onclick = e => { a.loop = !a.loop; e.currentTarget.style.color = a.loop ? "var(--ac)" : ""; };
  $("[data-a=rate]", el).onchange = e => { a.playbackRate = +e.target.value; a.preservesPitch = true; };
  $("[data-a=vol]", el).oninput = e => a.volume = +e.target.value;
  el._audio = a; window._activePlayer = a;
  window.addEventListener("resize", draw);
  return el;
}
document.addEventListener("keydown", e => {
  if (e.target.matches("input,textarea,select")) return;
  const a = window._activePlayer; if (!a) return;
  if (e.code === "Space") { e.preventDefault(); a.paused ? a.play() : a.pause(); }
  if (e.key === "ArrowRight") a.currentTime += 5; if (e.key === "ArrowLeft") a.currentTime -= 5;
});

// ---------------------------------------------------------------- tag picker
async function tagPicker(ed, anchor) {
  S.tags = S.tags || await api("/api/tags");
  $(".pop")?.remove();
  const r = anchor.getBoundingClientRect();
  const pop = h(`<div class="pop" style="left:${r.left}px;top:${r.bottom + 6}px"><div style="padding:8px"><input type="search" placeholder="Өнгө аяс хайх…" aria-label="Tag хайх"></div>
    <div class="row wrap small" style="padding:0 8px 6px;gap:4px">${Object.entries(S.tags.categories).map(([k, v]) => `<button class="btn sm ghost" data-c="${k}">${v}</button>`).join("")}</div><div class="list"></div>
    <div class="small dim" style="padding:6px 10px;border-top:1px solid var(--bd)">Ногоон = engine-д бодит дэмжлэгтэй. Саарал = энэ engine дээр хасагдана (уншигдахгүй).</div></div>`);
  document.body.append(pop);
  let cat = "", q = "";
  const list = $(".list", pop), inp = $("input", pop);
  const render = () => {
    const items = S.tags.tags.filter(t => (!cat || t.category === cat) && (!q || t.tag.includes(q)));
    list.innerHTML = items.map(t => `<div class="tag-item" data-tag="${esc(t.tag)}" title="${esc(t.description)} — ${esc(S.tags.status_labels[t.omnivoice])}"><span style="flex:1">[${esc(t.tag)}]</span><span class="st ${t.omnivoice}">${esc(S.tags.status_labels[t.omnivoice].split(" ")[0])}</span></div>`).join("") || `<div class="dim small" style="padding:8px">Олдсонгүй</div>`;
    $$(".tag-item", list).forEach(it => it.onclick = () => { insertAt(ed, `[${it.dataset.tag}] `); pop.remove(); });
  };
  inp.oninput = () => { q = inp.value.trim().toLowerCase(); render(); };
  $$("[data-c]", pop).forEach(b => b.onclick = () => { cat = cat === b.dataset.c ? "" : b.dataset.c; $$("[data-c]", pop).forEach(x => x.style.color = x.dataset.c === cat ? "var(--ac)" : ""); render(); });
  render(); inp.focus();
  setTimeout(() => document.addEventListener("mousedown", function off(e) { if (!pop.contains(e.target)) { pop.remove(); document.removeEventListener("mousedown", off); } }), 0);
  pop.addEventListener("keydown", e => { if (e.key === "Escape") { pop.remove(); ed.focus(); } });
}
function insertAt(ed, s) {
  S.undo.push(ed.value); const a = ed.selectionStart, b = ed.selectionEnd;
  ed.value = ed.value.slice(0, a) + s + ed.value.slice(b); ed.selectionStart = ed.selectionEnd = a + s.length; ed.focus(); SS("draft", ed.value); schedulePrep();
}

// ---------------------------------------------------------------- AI assistant: emotion tags + reading improvement
// Safety core: text = sep0 word0 sep1 word1 ... sepN. Words (letters/digits) must stay identical;
// every change lives in a separator (spaces, punctuation, [tags]) so each one can be accepted alone.
function splitSeps(t) {
  const words = [], seps = []; let cur = "";
  for (const m of t.matchAll(/\[[^\[\]\n]{1,40}\]|[\p{L}\p{N}]+|[^\p{L}\p{N}\[]+|\[/gu)) {
    const s = m[0];
    if (/^[\p{L}\p{N}]+$/u.test(s)) { seps.push(cur); cur = ""; words.push(s); } else cur += s;
  }
  seps.push(cur); return { words, seps };
}
function diffSeps(orig, cand) {
  const a = splitSeps(orig), b = splitSeps(cand);
  if (a.words.length !== b.words.length || a.words.some((w, i) => w !== b.words[i])) {
    let i = 0; while (i < a.words.length && a.words[i] === b.words[i]) i++;
    return { ok: false, at: i, expected: a.words[i], got: b.words[i] };
  }
  const changes = [];
  a.seps.forEach((s, i) => { if (s !== b.seps[i]) changes.push({ i, from: s, to: b.seps[i], before: a.words[i - 1] || "", after: a.words[i] || "" }); });
  return { ok: true, a, b, changes };
}
function rebuild(a, b, selected) {
  let out = "";
  a.seps.forEach((s, i) => { out += selected.has(i) ? b.seps[i] : s; if (i < a.words.length) out += a.words[i]; });
  return out;
}
function readingRules(t) {
  // punctuation/spacing only (+ permitted pause tags); never touches words
  return t.split("\n").map(line => {
    let l = line.replace(/[ \t]{2,}/g, " ").replace(/\s+([,.!?;:…])/g, "$1").replace(/([,!?;:])(?=[\p{L}])/gu, "$1 ")
      .replace(/\.{3,}/g, "…").replace(/(\p{L})\s+(гэвч|харин|тиймээс|учир нь|гэтэл)\s/gu, "$1, $2 ");
    if (/[\p{L}\p{N}]$/u.test(l.trim()) && l.trim().split(/\s+/).length > 3) l = l.replace(/\s*$/, ".");
    l = l.replace(/([^.!?…]{170,}?,)\s/gu, "$1 [богино завсарлага] ");
    return l;
  }).join("\n");
}
async function aiAssistant(ed) {
  S.tags = S.tags || await api("/api/tags");
  const supported = S.tags.tags.filter(t => ["native", "post_processing", "experimental"].includes(t.omnivoice)).map(t => t.tag);
  $(".pop")?.remove(); $("#aibox")?.remove();
  const intens = LS("aiIntensity", "Байгалийн");
  const box = h(`<div class="card" id="aibox" style="margin-top:4px"><div class="row"><b style="flex:1">AI туслах</b><button class="icon-btn" data-x>${I("x", 12)}</button></div>
    <div class="tabs" style="padding:0;margin-bottom:8px"><button class="on" data-mode="emo">Өнгө аяс</button><button data-mode="read">Уншлага сайжруулах</button></div>
    <p class="small muted">Горим A: prompt-ийг хуулж <b>ChatGPT</b>-д өгөөд хариултыг энд буулгана. Таны бичвэр автоматаар гадагш илгээгдэхгүй. Систем <b>үг, тоо, нэр өөрчлөгдөөгүйг</b> шалгаж, өөрчлөлт бүрийг тусад нь сонгох боломж олгоно.</p>
    <div class="row wrap"><label class="small muted row" data-only="emo">Түвшин <select data-int style="width:auto">${["Байгалийн", "Илэрхий", "Жүжигчилсэн"].map(x => `<option ${x === intens ? "selected" : ""}>${x}</option>`).join("")}</select></label>
    <button class="btn sm" data-copy>Prompt хуулах</button><a class="btn sm" href="https://chatgpt.com/" target="_blank" rel="noopener noreferrer">ChatGPT нээх</a>
    <button class="btn sm" data-rule title="AI биш — энгийн дүрэм">Дүрмээр санал болгох</button></div>
    <label class="f">ChatGPT-ийн хариулт (JSON эсвэл бичвэр)</label><textarea rows="4" data-in></textarea>
    <div data-res class="small" style="margin-top:8px"></div><div data-list style="max-height:260px;overflow:auto;margin-top:6px"></div>
    <div class="row" style="margin-top:8px"><button class="btn sm" data-all disabled>Бүгдийг сонгох</button><button class="btn sm primary" data-apply disabled>Сонгосныг хэрэглэх</button></div></div>`);
  ed.after(box);
  let mode = "emo", diff = null;
  const promptFor = () => mode === "emo"
    ? `Чи Монгол хэлний аудио найруулагч. Доорх бичвэрийн ҮГ, ТОО, НЭР, ЦЭГ ТЭМДЭГИЙГ ӨӨРЧЛӨХГҮЙГЭЭР зөвхөн өнгө аясын tag оруул.
Зөвхөн дараах tag ашигла (дөрвөлжин хаалтанд): ${supported.map(t => "[" + t + "]").join(", ")}
Илэрхийллийн түвшин: ${$("[data-int]", box).value}. Tag-ийг хэт олон бүү хэрэглэ.
Хариултаа ЗӨВХӨН JSON-оор өг: {"tagged_text": "..."}

Бичвэр:
"""${ed.value}"""`
    : `Чи Монгол хэлний редактор. Доорх бичвэрийг чангаар уншихад тохиромжтой болго.
ЗӨВХӨН цэг тэмдэг, зай, мөр шилжилт өөрчилж болно; уншлагын завсар хэрэгтэй бол [богино завсарлага] эсвэл [завсарлах] оруулж болно.
ҮГ, ТОО, НЭР, URL-ыг огт өөрчлөхгүй, үг нэмэхгүй, хасахгүй.
Хариултаа ЗӨВХӨН JSON-оор өг: {"text": "..."}

Бичвэр:
"""${ed.value}"""`;
  const parseResp = txt => { let t = txt.trim(); try { const j = JSON.parse(t.replace(/^```(json)?\s*|\s*```$/g, "")); t = j.tagged_text ?? j.text ?? t; } catch { } return t; };
  const render = () => {
    const t = parseResp($("[data-in]", box).value);
    const res = $("[data-res]", box), list = $("[data-list]", box);
    if (!t) { res.innerHTML = ""; list.innerHTML = ""; diff = null; return; }
    diff = diffSeps(ed.value, t);
    if (!diff.ok) {
      res.innerHTML = `<span style="color:var(--err)">✗ Үг өөрчлөгдсөн байна (${diff.at + 1}-р үг: “${esc(diff.expected ?? "—")}” → “${esc(diff.got ?? "—")}”). Хэрэглэх боломжгүй.</span>`;
      list.innerHTML = ""; $("[data-apply]", box).disabled = $("[data-all]", box).disabled = true; return;
    }
    const tagsOf = s => [...s.matchAll(/\[([^\[\]\n]{1,40})\]/g)].map(m => m[1]);
    res.innerHTML = `<span style="color:var(--ok)">✓ Үг, тоо, нэр өөрчлөгдөөгүй</span> · ${diff.changes.length} өөрчлөлт`;
    list.innerHTML = diff.changes.map((c, k) => {
      const bad = tagsOf(c.to).filter(x => !supported.includes(x.toLowerCase()) && !/^(laughter|sigh)$/.test(x));
      return `<label class="row small" style="padding:4px 0;border-bottom:1px solid var(--bd);align-items:flex-start"><input type="checkbox" data-c="${c.i}" ${bad.length ? "" : "checked"}>
      <span>…${esc(c.before.slice(-12))}<del style="color:var(--err)">${esc(c.from) || "·"}</del><ins style="color:var(--ok);text-decoration:none">${esc(c.to) || "·"}</ins>${esc(c.after.slice(0, 12))}…
      ${bad.length ? `<span class="st">дэмжигдээгүй tag: ${bad.map(esc).join(", ")}</span>` : ""}</span></label>`;
    }).join("");
    $("[data-apply]", box).disabled = $("[data-all]", box).disabled = !diff.changes.length;
  };
  $$("[data-mode]", box).forEach(b => b.onclick = () => { mode = b.dataset.mode; $$("[data-mode]", box).forEach(x => x.classList.toggle("on", x === b)); $$("[data-only]", box).forEach(x => x.hidden = x.dataset.only !== mode); $("[data-in]", box).value = ""; render(); });
  $("[data-int]", box).onchange = e => SS("aiIntensity", e.target.value);
  $("[data-x]", box).onclick = () => box.remove();
  $("[data-copy]", box).onclick = () => navigator.clipboard.writeText(promptFor()).then(() => toast("Prompt хуулагдлаа"));
  $("[data-in]", box).oninput = render;
  $("[data-all]", box).onclick = () => $$("[data-c]", box).forEach(c => c.checked = true);
  $("[data-rule]", box).onclick = () => {
    const out = mode === "read" ? readingRules(ed.value)
      : ed.value.split(/\n\s*\n/).map(p => p.replace(/([.!?…])\s+(?=[—–-]|")/g, "$1 [богино завсарлага] ").replace(/(…)\s/g, "$1 [богино завсарлага] ")).join("\n\n[завсарлах]\n\n");
    $("[data-in]", box).value = out; render();
  };
  $("[data-apply]", box).onclick = () => {
    if (!diff?.ok) return;
    const sel = new Set($$("[data-c]:checked", box).map(c => +c.dataset.c));
    if (!sel.size) return toast("Өөрчлөлт сонгоогүй байна", true);
    S.undo.push(ed.value); ed.value = rebuild(diff.a, diff.b, sel); SS("draft", ed.value); schedulePrep();
    toast(`${sel.size} өөрчлөлт хэрэглэлээ (Буцаах: Ctrl+Z)`); $("[data-in]", box).value = ""; render();
  };
}
window.__mvs = { splitSeps, diffSeps, rebuild, readingRules };

// ---------------------------------------------------------------- voices page
async function voicesPage() {
  setRight(null);
  await loadVoices();
  const all = await api("/api/voices?include_quarantined=true");
  const cats = [...new Set(all.flatMap(v => v.categories))];
  const nId = new Set(S.voices.map(v => v.identity_id).filter(Boolean)).size;
  $("#page").innerHTML = `<h2>Хоолойн сан <span class="dim small">${nId} ялгаатай identity · ${S.voices.length} идэвхтэй хоолой (style preset орно) · ${all.length - S.voices.length} quarantine</span></h2>
  <div class="filters"><input type="search" id="vq" placeholder="Хайх…" style="width:220px"><select id="vg"><option value="">Бүх хүйс</option><option>эрэгтэй</option><option>эмэгтэй</option></select>
  <select id="vc"><option value="">Бүх ангилал</option>${cats.map(c => `<option>${esc(c)}</option>`).join("")}</select>
  <label class="row small"><input type="checkbox" id="vf"> Дуртай</label><label class="row small"><input type="checkbox" id="vco"> Зөвхөн арилжааны</label>
  <label class="row small"><input type="checkbox" id="vqq"> Quarantine харуулах</label><label class="row small"><input type="checkbox" id="vid"> Зөвхөн үндсэн identity</label><button class="btn sm ghost" id="vclr">Цэвэрлэх</button></div>
  <div class="vgrid" id="vg2"></div>
  <p class="small dim" style="margin-top:14px">Хоолой бүр энэ компьютер дээр бодитоор үүсгэсэн reference аудиотой. "Синтетик" = OmniVoice voice design (бодит хүний хоолой биш). Арилжааны хэрэглээ: OmniVoice CC-BY-NC тул одоогоор 0.</p>`;
  const render = async () => {
    const qs = new URLSearchParams({ q: $("#vq").value, gender: $("#vg").value, category: $("#vc").value, favorite: $("#vf").checked, commercial_only: $("#vco").checked, include_quarantined: $("#vqq").checked });
    let vs = await api("/api/voices?" + qs); if ($("#vid").checked) vs = vs.filter(v => v.voice_role === "identity");
    $("#vg2").innerHTML = vs.map(v => `<div class="vcard ${v.id === S.voiceId ? "sel" : ""}">
      <div class="row"><b style="flex:1">${esc(v.name_mn)}</b><button class="icon-btn" data-fav="${v.id}" title="Дуртай" style="${v.favorite ? "color:var(--ac)" : ""}">${I("star", 14)}</button></div>
      <div>${v.categories.map(c => `<span class="chip">${esc(c)}</span>`).join("")}</div>
      <div class="small muted">${esc(v.gender || "")} · ${esc(v.kind === "cloned" ? "Хувилсан" : "Синтетик")} · ${v.verification === "verified" ? '<span style="color:var(--ok)">шалгасан</span>' : v.verification === "quarantined" ? '<span style="color:var(--err)">quarantine</span>' : "шалгаагүй"}${v.quality_score != null ? ` · чанар ${v.quality_score}` : ""}</div>
      <div class="small dim">${v.identity_id ? `Identity: <code>${esc(v.identity_id)}</code> · ${v.voice_role === "identity" ? "<b>үндсэн identity</b>" : "style preset"}` : "Identity: тодорхойлогдоогүй"} · Engine: OmniVoice</div>
      <div class="small dim">${esc(v.license)}</div>
      <div class="row"><button class="btn sm" data-pv="${v.preview_url || ""}" ${v.preview_url ? "" : "disabled"}>${I("play", 12)} Сонсох</button>
      <button class="btn sm ${v.id === S.voiceId ? "primary" : ""}" data-sel="${v.id}" ${v.verification === "quarantined" ? "disabled" : ""}>Сонгох</button>
      <span style="flex:1"></span>${v.kind === "cloned" ? `<button class="icon-btn" data-del="${v.id}" title="Устгах">${I("trash", 14)}</button>` : ""}</div></div>`).join("") || `<div class="empty">Тохирох хоолой алга</div>`;
    $$("[data-pv]", $("#vg2")).forEach(b => b.onclick = () => playUrl(b.dataset.pv));
    $$("[data-sel]", $("#vg2")).forEach(b => b.onclick = () => { S.voiceId = b.dataset.sel; SS("voiceId", S.voiceId); toast("Хоолой сонгогдлоо"); render(); });
    $$("[data-fav]", $("#vg2")).forEach(b => b.onclick = async () => { const v = vs.find(x => x.id === b.dataset.fav); await api("/api/voices/" + v.id, { method: "PATCH", body: { favorite: !v.favorite } }); render(); });
    $$("[data-del]", $("#vg2")).forEach(b => b.onclick = async () => { if (confirm("Энэ хоолойг устгах уу?")) { await api("/api/voices/" + b.dataset.del, { method: "DELETE" }); render(); } });
  };
  ["vq", "vg", "vc", "vf", "vco", "vqq", "vid"].forEach(id => $("#" + id).addEventListener("input", render));
  $("#vclr").onclick = () => { $("#vq").value = $("#vg").value = $("#vc").value = ""; $("#vf").checked = $("#vco").checked = $("#vqq").checked = false; render(); };
  render();
}

// ---------------------------------------------------------------- history page
async function historyPage() {
  setRight(null);
  $("#page").innerHTML = `<h2>Үүсгэлтийн түүх</h2><div class="filters"><input type="search" id="hq" placeholder="Нэр, бичвэрээр хайх…" style="width:260px">
    <select id="hs"><option value="">Бүх төлөв</option><option value="done">Бэлэн</option><option value="failed">Алдаа</option><option value="paused">Түр зогссон</option><option value="cancelled">Цуцалсан</option></select>
    <button class="btn sm" id="hdel" disabled>${I("trash", 12)} Сонгосныг устгах</button><button class="btn sm ghost" id="hexp">Metadata экспорт (JSON)</button></div>
    <div id="hplayer"></div><table class="t"><thead><tr><th><input type="checkbox" id="hall"></th><th></th><th>Нэр</th><th>Төлөв</th><th>Хугацаа</th><th>Seed</th><th>Огноо</th><th></th></tr></thead><tbody id="hb"></tbody></table>`;
  let rows = [];
  const render = async () => {
    rows = await api(`/api/history?q=${encodeURIComponent($("#hq").value)}&status=${$("#hs").value}`);
    $("#hb").innerHTML = rows.map(g => `<tr><td><input type="checkbox" data-id="${g.id}"></td><td><button class="icon-btn" data-play="${g.id}" ${g.audio_url ? "" : "disabled"}>${I("play", 14)}</button></td>
      <td><div contenteditable="true" data-ren="${g.id}" spellcheck="false" title="Засаж нэр өөрчлөх">${esc(g.name)}</div><div class="small dim" style="max-width:420px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(g.original_text)}</div></td>
      <td class="small">${statusMn(g.status)}</td><td class="small">${g.duration_s ? g.duration_s + "с" : "—"}</td><td class="small dim">${g.seed ?? ""}</td>
      <td class="small dim">${new Date(g.created * 1000).toLocaleString("mn-MN")}</td>
      <td class="row" style="gap:2px">${g.audio_url ? `<a class="btn sm" href="/api/history/${g.id}/audio?download=1">WAV</a><a class="btn sm" href="/api/history/${g.id}/audio?fmt=mp3&download=1">MP3</a>` : ""}
      <button class="btn sm ghost" data-reuse="${g.id}" title="Студид дахин ашиглах">Студи</button>${["failed", "paused", "cancelled"].includes(g.status) ? `<button class="btn sm" data-retry="${g.id}">Дахин</button>` : ""}</td></tr>`).join("") || `<tr><td colspan="8" class="empty">Түүх хоосон</td></tr>`;
    $$("[data-play]", $("#hb")).forEach(b => b.onclick = async () => { const g = await api("/api/jobs/" + b.dataset.play); $("#hplayer").innerHTML = ""; $("#hplayer").append(player(g)); window._activePlayer.play(); });
    $$("[data-reuse]", $("#hb")).forEach(b => b.onclick = () => { const g = rows.find(x => x.id === b.dataset.reuse); SS("draft", g.original_text); if (g.voice_id) { S.voiceId = g.voice_id; SS("voiceId", g.voice_id); } Object.assign(S.settings, g.settings); SS("settings", S.settings); go("studio"); });
    $$("[data-retry]", $("#hb")).forEach(b => b.onclick = async () => { await api(`/api/jobs/${b.dataset.retry}/retry`, { method: "POST", body: {} }); S.activeJobs.add(b.dataset.retry); SS("activeJobs", [...S.activeJobs]); toast("Дахин дараалалд орлоо"); render(); });
    $$("[data-ren]", $("#hb")).forEach(d => d.onblur = () => api("/api/history/" + d.dataset.ren, { method: "PATCH", body: { name: d.textContent.trim().slice(0, 120) } }).catch(e => toast(e.message, true)));
    $$("input[data-id]", $("#hb")).forEach(c => c.onchange = () => $("#hdel").disabled = !$$("input[data-id]:checked").length);
  };
  $("#hq").oninput = render; $("#hs").onchange = render;
  $("#hall").onchange = e => { $$("input[data-id]").forEach(c => c.checked = e.target.checked); $("#hdel").disabled = !e.target.checked; };
  $("#hdel").onclick = async () => { const ids = $$("input[data-id]:checked").map(c => c.dataset.id); if (!confirm(`${ids.length} бичлэг болон аудио файлыг устгах уу? Буцаах боломжгүй.`)) return; const r = await api("/api/history/delete", { method: "POST", body: { ids } }); toast(`${r.deleted} устгалаа`); render(); };
  $("#hexp").onclick = () => { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([JSON.stringify(rows, null, 2)], { type: "application/json" })); a.download = "history.json"; a.click(); };
  render();
}

// ---------------------------------------------------------------- clone page
function clonePage() {
  setRight(null);
  $("#page").innerHTML = `<div style="max-width:720px"><h2>Хоолой хувилах (zero-shot)</h2>
  <p class="muted">3–20 секундийн цэвэр бичлэгээс хоолойн профайл үүсгэнэ. Энэ нь сургалт (LoRA) биш — reference дээр суурилсан zero-shot clone.</p>
  <div class="card grid">
    <label class="f">Аудио файл (WAV, MP3, FLAC, M4A) эсвэл микрофон</label>
    <div class="row"><input type="file" id="cf" accept=".wav,.mp3,.flac,.m4a,.ogg,.webm"><button class="btn sm" id="rec">${I("mic", 12)} Бичих</button><span id="recst" class="small dim"></span></div>
    <label class="f" for="cn">Хоолойн нэр</label><input type="text" id="cn" maxlength="80" placeholder="Жишээ: Миний өгүүлэгч хоолой">
    <label class="f" for="cg">Хүйс</label><select id="cg"><option value="">—</option><option>эрэгтэй</option><option>эмэгтэй</option></select>
    <label class="f" for="ct">Бичлэгт хэлсэн яг бичвэр (заавал)</label><textarea id="ct" rows="3" placeholder="Бичлэгт юу хэлснийг үгчлэн бичнэ үү — clone-ийн чанарт шууд нөлөөлнө"></textarea>
    <label class="f">Зөвшөөрөл</label>
    <label class="row small"><input type="radio" name="cons" value="own"> Энэ бол миний өөрийн хоолой</label>
    <label class="row small"><input type="radio" name="cons" value="owner_permission"> Хоолойн эзэмшигч надад бичгээр зөвшөөрөл өгсөн</label>
    <div class="help">Бусдын хоолойг (YouTube, кино г.м.) зөвшөөрөлгүй хувилахыг хориглоно.</div>
    <div class="row" style="margin-top:10px"><button class="btn primary" id="cgo">Хоолой үүсгэх</button></div>
    <div id="cres"></div></div></div>`;
  let recBlob = null, mr = null;
  $("#rec").onclick = async () => {
    if (mr && mr.state === "recording") { mr.stop(); return; }
    try {
      const st = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, sampleRate: 48000 } });
      const ch = []; mr = new MediaRecorder(st); mr.ondataavailable = e => ch.push(e.data);
      mr.onstop = () => { recBlob = new Blob(ch, { type: mr.mimeType }); st.getTracks().forEach(t => t.stop()); $("#rec").innerHTML = `${I("mic", 12)} Дахин бичих`; $("#recst").textContent = "Бичлэг бэлэн"; };
      mr.start(); $("#rec").textContent = "■ Зогсоох"; $("#recst").textContent = "Бичиж байна…";
    } catch (e) { toast("Микрофон нээгдсэнгүй: " + e.message, true); }
  };
  $("#cgo").onclick = async () => {
    const cons = $("input[name=cons]:checked")?.value;
    if (!cons) return toast("Зөвшөөрлийг баталгаажуулна уу", true);
    if (!$("#ct").value.trim()) return toast("Бичлэгийн бичвэрийг оруулна уу", true);
    const f = $("#cf").files[0] || (recBlob && new File([recBlob], "recording.webm"));
    if (!f) return toast("Аудио сонгоно уу", true);
    const fd = new FormData(); fd.append("file", f);
    const qs = new URLSearchParams({ name_mn: $("#cn").value, ref_text: $("#ct").value, consent: cons, gender: $("#cg").value });
    $("#cgo").disabled = true;
    try {
      const r = await api("/api/voices/clone?" + qs, { method: "POST", body: fd });
      const i = r.inspection;
      $("#cres").innerHTML = `<div class="card" style="margin-top:10px"><b>Хоолой хадгалагдлаа: ${esc(r.voice.name_mn)}</b>
        <div class="small muted">Үргэлжлэх: ${i.duration_s}с · SNR ≈ ${i.snr_estimate_db} dB · peak ${i.peak} · clipping ${(i.clipped_ratio * 100).toFixed(2)}%</div>
        ${i.warnings.length ? `<div class="warnbox" style="margin-top:6px">${i.warnings.map(esc).join("<br>")}</div>` : ""}
        ${(i.similar_voices || []).length ? `<div class="warnbox" style="margin-top:6px">Төстэй хоолой: ${i.similar_voices.map(s => esc(s.name_mn) + " (" + s.similarity + ")").join(", ")}</div>` : ""}
        <div class="row" style="margin-top:8px"><button class="btn sm" id="ccons">Тогтвортой байдлын тест (3 өгүүлбэр)</button><span class="small dim" id="cconsr"></span></div>
        <p class="small">Тест нь 3 шинэ өгүүлбэр үүсгээд WavLM-ээр reference-тэй харьцуулна. Дараа нь сонсож шалгана уу.</p></div>`;
      $("#ccons").onclick = async () => { await api(`/api/voices/${r.voice.id}/consistency`, { method: "POST" }); const poll = async () => { const c = await api(`/api/voices/${r.voice.id}/consistency`); $("#cconsr").textContent = c.items.map(x => x.similarity ?? statusMn(x.status)).join(" · ") + (c.mean != null ? ` → дундаж ${c.mean} (босго ${c.threshold})` : ""); if (c.consistent === undefined) setTimeout(poll, 3000); }; poll(); };
      S.voiceId = r.voice.id; SS("voiceId", S.voiceId);
    } catch (e) { toast(e.message, true); } finally { $("#cgo").disabled = false; }
  };
}

// ---------------------------------------------------------------- design page
function designPage() {
  setRight(null);
  $("#page").innerHTML = `<div style="max-width:760px"><h2>Хоолой бүтээх (voice design)</h2>
  <p class="muted">OmniVoice нь зөвхөн дараах шинж чанараар хоолой бүтээдэг: хүйс, нас, дууны өндөр, шивнээ. "Гүн, тайван" гэх мэт чөлөөт тайлбарыг дэмждэггүй — хуурамчаар дэмжиж буй мэт харуулахгүй.</p>
  <div class="card"><div class="grid" style="grid-template-columns:1fr 1fr 1fr">
  <div><label class="f">Хүйс</label><select id="dg"><option value="male">Эрэгтэй</option><option value="female">Эмэгтэй</option></select></div>
  <div><label class="f">Нас</label><select id="da"><option value="child">Хүүхэд</option><option value="teenager">Өсвөр</option><option value="young adult" selected>Залуу</option><option value="middle-aged">Дунд нас</option><option value="elderly">Ахмад</option></select></div>
  <div><label class="f">Дууны өндөр</label><select id="dp"><option value="very low pitch">Маш нам</option><option value="low pitch">Нам</option><option value="moderate pitch" selected>Дунд</option><option value="high pitch">Өндөр</option><option value="very high pitch">Маш өндөр</option></select></div></div>
  <label class="row small" style="margin-top:10px"><input type="checkbox" id="dw"> Шивнээ</label>
  <label class="f">Туршилтын бичвэр</label><textarea id="dt" rows="2">Сайн байна уу. Би танд өнөөдрийн хамгийн сонирхолтой түүхийг ярьж өгье. Анхааралтай сонсоорой.</textarea>
  <div class="row" style="margin-top:10px"><label class="small muted">Хувилбар</label><select id="dn" style="width:auto"><option>1</option><option selected>2</option><option>3</option><option>4</option></select>
  <button class="btn primary" id="dgo">Үүсгэх</button><span class="small dim">Seed бүр өөр тембр гаргана. Таалагдсаныг хоолойн санд хадгална.</span></div></div>
  <div id="djobs" style="margin-top:12px"></div></div>`;
  $("#dgo").onclick = async () => {
    const instruct = [$("#dg").value, $("#da").value, $("#dp").value, $("#dw").checked ? "whisper" : ""].filter(Boolean).join(", ");
    try {
      const r = await api("/api/voices/design", { method: "POST", body: { instruct, text: $("#dt").value, variants: +$("#dn").value } });
      pollDesign(r.ids);
    } catch (e) { toast(e.message, true); }
  };
  async function pollDesign(ids) {
    const js = await Promise.all(ids.map(id => api("/api/jobs/" + id)));
    $("#djobs").innerHTML = js.map(j => `<div class="card" style="margin-bottom:8px"><div class="row"><b style="flex:1">seed ${j.seed}</b><span class="small muted">${statusMn(j.status)}</span>
      ${j.audio_url ? `<button class="btn sm" data-p="${j.audio_url}">${I("play", 12)} Сонсох</button><button class="btn sm primary" data-save="${j.id}">Санд хадгалах</button>` : ""}</div>${j.error ? `<div class="errbox small">${esc(j.error)}</div>` : ""}</div>`).join("");
    $$("[data-p]").forEach(b => b.onclick = () => playUrl(b.dataset.p));
    $$("[data-save]").forEach(b => b.onclick = async () => { const n = prompt("Хоолойн нэр:", "Шинэ хоолой"); if (!n) return; await api("/api/voices/from-generation", { method: "POST", body: { generation_id: b.dataset.save, name_mn: n } }); toast("Хоолойн санд нэмэгдлээ"); });
    if (js.some(j => ["queued", "running"].includes(j.status))) setTimeout(() => pollDesign(ids), 1500);
  }
}

// ---------------------------------------------------------------- projects, dict, models, device, settings, help, dev
async function projectsPage() {
  setRight(null);
  const ps = await api("/api/projects?include_archived=true");
  $("#page").innerHTML = `<h2>Миний төслүүд</h2><div class="row" style="margin-bottom:12px"><input type="text" id="pn" placeholder="Шинэ төслийн нэр" style="width:260px" maxlength="120"><button class="btn primary" id="pc">Үүсгэх</button></div>
  <table class="t"><thead><tr><th>Нэр</th><th>Үүсгэлт</th><th>Төлөв</th><th></th></tr></thead><tbody>${ps.map(p => `<tr><td><div contenteditable="true" data-ren="${p.id}">${esc(p.name)}</div><div class="small dim">${esc(p.description)}</div></td><td>${p.generations}</td><td class="small">${p.archived ? "Архивласан" : "Идэвхтэй"}</td>
  <td class="row"><button class="btn sm" data-arc="${p.id}" data-v="${p.archived ? 0 : 1}">${p.archived ? "Сэргээх" : "Архивлах"}</button><button class="btn sm ghost" data-del="${p.id}" data-n="${p.generations}">${I("trash", 12)}</button></td></tr>`).join("") || `<tr><td colspan="4" class="empty">Төсөл алга</td></tr>`}</tbody></table>`;
  $("#pc").onclick = async () => { const n = $("#pn").value.trim(); if (!n) return; await api("/api/projects", { method: "POST", body: { name: n } }); await loadProjects(); projectsPage(); };
  $$("[data-ren]").forEach(d => d.onblur = () => api("/api/projects/" + d.dataset.ren, { method: "PATCH", body: { name: d.textContent.trim() } }).then(loadProjects));
  $$("[data-arc]").forEach(b => b.onclick = async () => { await api("/api/projects/" + b.dataset.arc, { method: "PATCH", body: { archived: b.dataset.v === "1" } }); projectsPage(); });
  $$("[data-del]").forEach(b => b.onclick = async () => {
    if (!confirm("Төслийг устгах уу?")) return;
    const delAudio = +b.dataset.n > 0 && confirm(`Энэ төслийн ${b.dataset.n} аудио файлыг мөн устгах уу?\n\nOK = аудиог устгана (буцаах боломжгүй)\nCancel = аудиог түүхэнд үлдээнэ`);
    await api(`/api/projects/${b.dataset.del}?delete_audio=${delAudio}`, { method: "DELETE" }); await loadProjects(); projectsPage();
  });
}
async function dictPage() {
  setRight(null);
  const pid = S.project;
  const rows = await api("/api/dictionary" + (pid ? "?project_id=" + pid : ""));
  $("#page").innerHTML = `<div style="max-width:860px"><h2>Дуудлагын толь <span class="small dim">${pid ? "Төслийн толь" : "Ерөнхий толь"} · дээд мөрөөс төсөл сонгож солино</span></h2>
  <p class="muted small">Эх бичвэрийг өөрчлөхгүй — зөвхөн уншуулах (synthesis) бичвэрт хэрэглэнэ. Төслийн толь ерөнхий тольноос давуу.</p>
  <div class="row" style="margin-bottom:10px"><input type="text" id="dw" placeholder="Үг (ж: Sung Jin-Woo)" maxlength="100"><input type="text" id="ds" placeholder="Дуудлага (ж: Сон Жин Ү)" maxlength="200"><button class="btn primary" id="dadd">Нэмэх</button></div>
  <div class="row" style="margin-bottom:10px"><label class="btn sm">${I("upload", 12)} CSV/JSON импорт<input type="file" id="dimp" accept=".csv,.json" hidden></label>
  <a class="btn sm" href="/api/dictionary/export?fmt=csv${pid ? "&project_id=" + pid : ""}">CSV экспорт</a><a class="btn sm" href="/api/dictionary/export?fmt=json${pid ? "&project_id=" + pid : ""}">JSON экспорт</a></div>
  <table class="t"><thead><tr><th>Үг</th><th>Дуудлага</th><th>Тэмдэглэл</th><th></th></tr></thead><tbody>${rows.map(r => `<tr><td>${esc(r.word)}</td><td>${esc(r.say)}</td><td class="small dim">${esc(r.note)}</td><td><button class="icon-btn" data-del="${esc(r.word)}">${I("trash", 14)}</button></td></tr>`).join("") || `<tr><td colspan="4" class="empty">Толь хоосон</td></tr>`}</tbody></table></div>`;
  const q = pid ? "?project_id=" + pid : "";
  $("#dadd").onclick = async () => { try { await api("/api/dictionary" + q, { method: "POST", body: { word: $("#dw").value, say: $("#ds").value } }); dictPage(); } catch (e) { toast(e.message, true); } };
  $$("[data-del]").forEach(b => b.onclick = async () => { await api("/api/dictionary/" + encodeURIComponent(b.dataset.del) + q, { method: "DELETE" }); dictPage(); });
  $("#dimp").onchange = async e => { const fd = new FormData(); fd.append("file", e.target.files[0]); try { const r = await api("/api/dictionary/import" + q, { method: "POST", body: fd }); toast(`${r.imported} мөр импортлов`); dictPage(); } catch (er) { toast(er.message, true); } };
}
async function modelsPage() {
  setRight(null);
  const ms = await api("/api/models");
  $("#page").innerHTML = `<h2>Model Manager</h2><p class="muted small">Model татах бүрд хэмжээг харуулж зөвшөөрөл авна. Татсан model-уудыг давхар татахгүй (VoiceStudio-ийн cache-ийг дахин ашиглана).</p>
  <table class="t"><thead><tr><th>Model</th><th>Үүрэг</th><th>Хэмжээ</th><th>Лиценз</th><th>Арилжаа</th><th>Төлөв</th></tr></thead><tbody>${ms.map(m => `<tr><td><a href="${esc(m.source)}" target="_blank" rel="noopener noreferrer">${esc(m.id)}</a></td><td class="small">${esc(m.role)}</td><td class="small">${m.size_gb} GB</td><td class="small">${esc(m.license)}</td>
  <td>${m.commercial_use ? '<span style="color:var(--ok)">✓</span>' : '<span style="color:var(--err)">✗</span>'}</td><td class="small">${m.installed ? '<span style="color:var(--ok)">Суусан</span> · ' : ""}${esc(m.status)}</td></tr>`).join("")}</tbody></table>
  <div class="row" style="margin-top:12px"><button class="btn" id="ml">Engine ачаалах</button><button class="btn" id="mu">Engine буулгах (VRAM чөлөөлөх)</button></div>`;
  $("#ml").onclick = async () => { toast("Ачаалж байна…"); try { await api("/api/engine/load", { method: "POST" }); toast("Ачааллаа"); pollStatus(); } catch (e) { toast(e.message, true); } };
  $("#mu").onclick = async () => { try { await api("/api/engine/unload", { method: "POST" }); toast("Буулгалаа"); pollStatus(); } catch (e) { toast(e.message, true); } };
}
async function devicePage() {
  setRight(null);
  const hw = await api("/api/hardware");
  $("#page").innerHTML = `<h2>Төхөөрөмжийн мэдээлэл</h2><div class="grid" style="grid-template-columns:repeat(auto-fill,minmax(220px,1fr))">
  ${[["GPU", hw.gpu ? hw.gpu.name : "—"], ["VRAM", hw.gpu ? `${(hw.gpu.vram_used_mb / 1024).toFixed(1)} / ${(hw.gpu.vram_total_mb / 1024).toFixed(1)} GB` : "—"], ["GPU ачаалал", hw.gpu ? hw.gpu.util + "%" : "—"],
    ["Температур", hw.gpu ? hw.gpu.temp_c + "°C" : "—"], ["CPU", (hw.cpu_percent ?? "—") + "%"], ["RAM", `${hw.ram_used_gb ?? "—"} / ${hw.ram_total_gb ?? "—"} GB`], ["Диск сул", (hw.disk_free_gb ?? "—") + " GB"],
    ["Engine", hw.engine.loaded ? `${hw.engine.device} / ${hw.engine.dtype}` : "ачаалаагүй"]].map(([k, v]) => `<div class="card"><div class="small dim">${k}</div><div style="font-size:16px;margin-top:4px">${esc(v)}</div></div>`).join("")}</div>
  <h3>Хэмжсэн гүйцэтгэл (OmniVoice, GTX 1660)</h3><table class="t" style="max-width:600px"><tr><th>Inference алхам</th><th>FP32 RTF</th><th>FP16 RTF</th></tr>
  <tr><td>32</td><td>1.48</td><td>5.60</td></tr><tr><td>16</td><td>0.70</td><td>2.72</td></tr><tr><td>8</td><td>0.33</td><td>1.27</td></tr></table><p class="small dim">Эх сурвалж: samples/bench/results.json · peak VRAM FP32 3.31 GB, FP16 2.16 GB. GTX 16xx-д tensor core байхгүй тул FP32 хурдан.</p>`;
}
function settingsPage() {
  setRight(null);
  $("#page").innerHTML = `<div style="max-width:640px"><h2>Тохиргоо</h2><div class="card">
  <label class="f">Өнгө</label><select id="th"><option value="dark">Бараан</option><option value="light">Цайвар</option><option value="system">Системийн</option></select>
  <label class="f">Хэл</label><select disabled><option>Монгол</option></select><div class="help">Англи UI хараахан ороогүй.</div>
  <label class="f">Анхдагч хоолой</label><select id="dv">${S.voices.map(v => `<option value="${v.id}" ${v.id === S.voiceId ? "selected" : ""}>${esc(v.name_mn)}</option>`).join("")}</select>
  <h3>Нууцлал</h3><p class="small muted">Telemetry, analytics байхгүй. Backend зөвхөн 127.0.0.1 дээр сонсоно. Таны бичвэр, хоолой, аудио гаднын сервер рүү илгээгдэхгүй.</p>
  <h3>Сэргээх</h3><button class="btn" id="rp">Тохиргоог анхдагч болгох</button></div></div>`;
  $("#th").value = LS("theme", "dark"); $("#th").onchange = e => { SS("theme", e.target.value); applyTheme(); };
  $("#dv").onchange = e => { S.voiceId = e.target.value; SS("voiceId", S.voiceId); };
  $("#rp").onclick = () => { if (confirm("UI тохиргоог (бичвэрийн ноорог орно) анхдагч болгох уу?")) { Object.keys(localStorage).filter(k => k.startsWith("mvs.")).forEach(k => localStorage.removeItem(k)); location.reload(); } };
}
function helpPage() {
  setRight(null);
  $("#page").innerHTML = `<div style="max-width:760px"><h2>Тусламж</h2><div class="card small" style="line-height:1.8">
  <b>Товчлол:</b> <span class="kbd">Ctrl+Enter</span> үүсгэх · <span class="kbd">Ctrl+K</span> өнгө аяс · <span class="kbd">Space</span> тоглуулах · <span class="kbd">←/→</span> 5с гүйлгэх · <span class="kbd">Ctrl+Z/Y</span> буцаах/дахих<br>
  <b>Өнгө аяс:</b> Ногоон tag (жишээ [инээх], [санаа алдах], [шивнэх], [удаан ярих], [завсарлах]) бодитоор ажиллана. Бусад tag энэ engine дээр хасагдаж, анхааруулга харагдана.<br>
  <b>Урт бичвэр:</b> 10,000+ тэмдэгтийг автоматаар хэсэглэж, chunk бүрийг тусад нь үүсгэнэ. Алдаа гарвал зөвхөн алдаатай хэсгийг дахин үүсгэнэ.<br>
  <b>Лиценз:</b> OmniVoice weights CC-BY-NC — арилжааны (monetized YouTube) хэрэглээнд зөвшөөрөгдөөгүй.<br>
  <b>Дэлгэрэнгүй:</b> docs/USER_GUIDE_MN.md</div></div>`;
}
function devPage() {
  setRight(null);
  $("#page").innerHTML = `<div style="max-width:760px"><h2>Developers — Local API</h2><p class="muted">Зөвхөн <code>http://127.0.0.1:${location.port}</code>. Authentication байхгүй тул LAN/интернэтэд нээхгүй.</p>
  <div class="row"><a class="btn" href="/docs" target="_blank">OpenAPI (Swagger)</a><a class="btn" href="/openapi.json" target="_blank">openapi.json</a></div>
  <pre class="card small" style="white-space:pre-wrap">curl -X POST http://127.0.0.1:${location.port}/api/generate -H "Content-Type: application/json" \\
  -d '{"text":"Сайн байна уу","voice_id":"${S.voiceId || "VOICE_ID"}"}'
curl http://127.0.0.1:${location.port}/api/jobs/JOB_ID
curl -o out.wav "http://127.0.0.1:${location.port}/api/history/JOB_ID/audio"</pre></div>`;
}
async function subsPage() {
  setRight(null);
  const hs = (await api("/api/history?status=done&limit=100"));
  $("#page").innerHTML = `<div style="max-width:820px"><h2>Subtitle Studio</h2><p class="muted small">Цаг хугацааг бодит үүсгэсэн chunk-уудын хугацаа + завсраас тооцно (chunk/өгүүлбэр түвшин). Word-level alignment хараахан баталгаажаагүй — тэмдэгтийн тоогоор таамаглахгүй.</p>
  <table class="t"><thead><tr><th>Аудио</th><th>Хугацаа</th><th>Экспорт</th></tr></thead><tbody>${hs.map(g => `<tr><td>${esc(g.name)}</td><td>${g.duration_s}с</td><td class="row"><a class="btn sm" href="/api/history/${g.id}/subtitles?fmt=srt">SRT</a><a class="btn sm" href="/api/history/${g.id}/subtitles?fmt=vtt" download="${esc(g.name)}.vtt">VTT</a><a class="btn sm" href="/api/history/${g.id}/subtitles?fmt=json" download="${esc(g.name)}.json">JSON</a></td></tr>`).join("") || `<tr><td colspan="3" class="empty">Бэлэн аудио алга</td></tr>`}</tbody></table></div>`;
}
// ---------------------------------------------------------------- batch studio
async function batchPage() {
  setRight(null); await loadVoices();
  $("#page").innerHTML = `<div style="max-width:1000px"><h2>Batch Studio</h2>
  <p class="muted small">Олон бичвэрийг дараалалд оруулна. Файл бүр (TXT/DOCX/SRT) эсвэл <code>---</code> мөрөөр тусгаарласан хэсэг бүр тусдаа аудио болно. Давхардсан ажлыг автоматаар алгасна.</p>
  <div class="card"><div class="row wrap"><label class="btn sm">${I("upload", 12)} Файлууд нэмэх<input type="file" id="bf" multiple accept=".txt,.docx,.srt" hidden></label>
  <select id="bv" style="width:auto">${S.voices.map(v => `<option value="${v.id}" ${v.id === S.voiceId ? "selected" : ""}>${esc(v.name_mn)}</option>`).join("")}</select>
  <label class="small muted row">Алхам <input type="number" id="bs" value="${S.settings.num_step}" min="8" max="48" style="width:64px"></label></div>
  <textarea id="bt" rows="8" style="margin-top:8px" placeholder="Нэгдүгээр хэсэг...\n---\nХоёрдугаар хэсэг..."></textarea>
  <div class="row" style="margin-top:8px"><button class="btn primary" id="bgo">Дараалалд нэмэх</button><span id="bcount" class="small dim"></span></div></div>
  <h3>Дараалал</h3><div class="row" style="margin-bottom:8px"><button class="btn sm" id="qp"></button><span class="small dim" id="qinfo"></span></div><table class="t"><thead><tr><th>Нэр</th><th>Төлөв</th><th>Явц</th><th></th></tr></thead><tbody id="qb"></tbody></table></div>`;
  let files = [];
  $("#bf").onchange = async e => {
    for (const f of e.target.files) { const fd = new FormData(); fd.append("file", f); try { const r = await api("/api/import/text", { method: "POST", body: fd }); files.push({ name: f.name.replace(/\.\w+$/, ""), text: r.text }); } catch (er) { toast(`${f.name}: ${er.message}`, true); } }
    $("#bcount").textContent = `${files.length} файл бэлэн`; e.target.value = "";
  };
  $("#bgo").onclick = async () => {
    const parts = $("#bt").value.split(/^\s*---\s*$/m).map(s => s.trim()).filter(Boolean).map((t, i) => ({ name: `Batch хэсэг ${i + 1}`, text: t }));
    const items = [...files, ...parts]; if (!items.length) return toast("Бичвэр алга", true);
    try { const r = await api("/api/batch", { method: "POST", body: { items, voice_id: $("#bv").value, project_id: S.project || null, num_step: +$("#bs").value, speed: +S.settings.speed, pace_cps: +S.settings.pace_cps || 0 } });
      toast(`${r.ids.length} ажил нэмэгдлээ${r.skipped_duplicates ? `, ${r.skipped_duplicates} давхардал алгаслаа` : ""}`); files = []; $("#bcount").textContent = ""; poll(); } catch (e) { toast(e.message, true); }
  };
  async function poll() {
    if (!$("#qb")) return;
    const q = await api("/api/queue");
    $("#qp").textContent = q.paused ? "▶ Дарааллыг үргэлжлүүлэх" : "⏸ Дарааллыг түр зогсоох";
    $("#qp").onclick = async () => { await api("/api/queue", { method: "POST", body: { paused: !q.paused } }); poll(); };
    $("#qinfo").textContent = q.paused ? "Түр зогссон — одоогийн chunk дууссаны дараа зогсоно" : `${q.jobs.length} ажил`;
    $("#qb").innerHTML = q.jobs.map(j => `<tr><td>${esc(j.name)}</td><td class="small">${statusMn(j.status)}</td><td style="width:200px"><div class="prog"><i style="width:${j.progress * 100}%"></i></div></td>
      <td class="row">${["queued", "running"].includes(j.status) ? `<button class="btn sm" data-c="${j.id}">Цуцлах</button>` : `<button class="btn sm" data-r="${j.id}">Дахин оролдох</button>`}</td></tr>`).join("") || `<tr><td colspan="4" class="empty">Дараалал хоосон</td></tr>`;
    $$("[data-c]", $("#qb")).forEach(b => b.onclick = async () => { await api(`/api/jobs/${b.dataset.c}/cancel`, { method: "POST" }); poll(); });
    $$("[data-r]", $("#qb")).forEach(b => b.onclick = async () => { await api(`/api/jobs/${b.dataset.r}/retry`, { method: "POST", body: {} }); poll(); });
    setTimeout(poll, 2000);
  }
  poll();
}

// ---------------------------------------------------------------- audio editor
async function editorPage() {
  setRight(null);
  const hs = await api("/api/history?status=done&limit=300");
  const sel = LS("editSel", hs[0]?.id);
  $("#page").innerHTML = `<div style="max-width:1000px"><h2>Audio Editor</h2><p class="muted small">Non-destructive: үр дүн нь түүхэнд <b>шинэ бичлэг</b> болж хадгалагдана. Эх аудио хэзээ ч өөрчлөгдөхгүй.</p>
  <div class="row"><select id="es">${hs.map(g => `<option value="${g.id}" ${g.id === sel ? "selected" : ""}>${esc(g.name)} · ${g.duration_s}с</option>`).join("")}</select></div>
  <div id="ep" style="margin-top:10px"></div>
  <div class="card" style="margin-top:10px"><div class="small dim">Waveform дээр чирж хэсэг сонгоно (trim / сонгосон хэсгийг экспортлох)</div>
  <div class="grid" style="grid-template-columns:repeat(4,1fr);margin-top:8px">
  <label class="small">Эхлэл (с)<input type="number" id="et0" step="0.01" min="0" value="0"></label><label class="small">Төгсгөл (с)<input type="number" id="et1" step="0.01" min="0"></label>
  <label class="small">Fade in (с)<input type="number" id="efi" step="0.1" min="0" max="10" value="0"></label><label class="small">Fade out (с)<input type="number" id="efo" step="0.1" min="0" max="10" value="0"></label>
  <label class="small">Gain (dB)<input type="number" id="eg" step="0.5" min="-30" max="20" value="0"></label><label class="small">Хурд (pitch хадгална)<input type="number" id="etm" step="0.05" min="0.5" max="2" value="1"></label>
  <label class="small row" style="margin-top:18px"><input type="checkbox" id="esr"> Чимээгүй хэсэг хасах</label><label class="small row" style="margin-top:18px"><input type="checkbox" id="eln"> Loudness -16 LUFS</label></div>
  <div class="row" style="margin-top:10px"><button class="btn primary" id="ego">Засварыг хадгалах</button></div></div>
  <div class="card" style="margin-top:10px"><b class="small">Нэгтгэх (merge)</b><div class="small dim">Түүхээс олон бичлэгийг дарааллаар нь нэгтгэнэ</div>
  <select id="em" multiple size="6" style="margin-top:6px">${hs.map(g => `<option value="${g.id}">${esc(g.name)} · ${g.duration_s}с</option>`).join("")}</select>
  <div class="row" style="margin-top:6px"><label class="small">Crossfade (с) <input type="number" id="ecf" value="0" step="0.1" min="0" max="3" style="width:70px"></label><label class="small">Завсар (мс) <input type="number" id="egp" value="300" step="50" min="0" style="width:80px"></label><button class="btn" id="emg">Нэгтгэх</button></div></div>
  <div id="eres" style="margin-top:10px"></div></div>`;
  const load = async id => {
    SS("editSel", id); const g = await api("/api/jobs/" + id); $("#ep").innerHTML = ""; const p = player(g); $("#ep").append(p); $("#et1").value = g.duration_s;
    const cv = $("canvas", p); let x0 = null;
    cv.onmousedown = e => { x0 = e.offsetX; }; cv.onmouseup = e => { if (x0 == null) return; const a = Math.min(x0, e.offsetX), b = Math.max(x0, e.offsetX); x0 = null; if (b - a < 4) return;
      $("#et0").value = (a / cv.clientWidth * g.duration_s).toFixed(2); $("#et1").value = (b / cv.clientWidth * g.duration_s).toFixed(2); toast(`Сонгосон: ${$("#et0").value}–${$("#et1").value} с`); };
  };
  if (sel) load(sel);
  $("#es").onchange = e => load(e.target.value);
  const show = async g => { $("#eres").innerHTML = `<div class="small" style="margin-bottom:6px">Шинэ бичлэг: <b>${esc(g.name)}</b></div>`; $("#eres").append(player(await api("/api/jobs/" + g.id))); };
  $("#ego").onclick = async () => {
    try { const g = await api("/api/edit", { method: "POST", body: { source_id: $("#es").value, trim_start: +$("#et0").value, trim_end: +$("#et1").value || null, fade_in: +$("#efi").value, fade_out: +$("#efo").value,
      gain_db: +$("#eg").value, tempo: +$("#etm").value, remove_silence: $("#esr").checked, loudnorm: $("#eln").checked } }); toast("Хадгаллаа"); show(g); } catch (e) { toast(e.message, true); }
  };
  $("#emg").onclick = async () => {
    const ids = [...$("#em").selectedOptions].map(o => o.value); if (ids.length < 2) return toast("2-оос олныг сонгоно уу", true);
    try { const g = await api("/api/merge", { method: "POST", body: { ids, crossfade: +$("#ecf").value, gap_ms: +$("#egp").value } }); toast("Нэгтгэлээ"); show(g); } catch (e) { toast(e.message, true); }
  };
}

// ---------------------------------------------------------------- TOON ARCHIVE
async function toonPage() {
  setRight(null);
  const hs = await api("/api/history?status=done&limit=200");
  $("#page").innerHTML = `<div style="max-width:980px"><h2>TOON ARCHIVE</h2>
  <div class="warnbox" style="margin-bottom:12px">Арилжааны (monetized YouTube) хэрэглээ: <b>хориглогдсон</b>. OmniVoice weights CC-BY-NC тул систем арилжааны экспортоос татгалзана. Доорх bundle-ууд зөвхөн арилжааны бус, туршилт, preview зориулалттай.</div>
  <p class="muted small">Bundle: master.wav, master.mp3, subtitles.srt/.vtt, scene бүрийн WAV, Remotion/HyperFrames-д зориулсан scenes.json (секунд + 30fps frame), LICENSE.txt. Цаг нь chunk/өгүүлбэр түвшний (word-level биш).</p>
  <table class="t"><thead><tr><th>Нэр</th><th>Хугацаа</th><th></th></tr></thead><tbody>${hs.map(g => `<tr><td>${esc(g.name)}</td><td class="small">${g.duration_s}с</td>
  <td class="row"><a class="btn sm" href="/api/history/${g.id}/bundle">Bundle (арилжааны бус)</a><button class="btn sm ghost" data-com="${g.id}">Арилжааны экспорт шалгах</button></td></tr>`).join("") || `<tr><td colspan="3" class="empty">Бэлэн аудио алга</td></tr>`}</tbody></table></div>`;
  $$("[data-com]").forEach(b => b.onclick = async () => { try { await api(`/api/history/${b.dataset.com}/bundle?commercial=true`); toast("Зөвшөөрөгдсөн"); } catch (e) { toast(e.message, true); } });
}
// ---------------------------------------------------------------- listening lab
async function labPage() {
  setRight(null);
  const sets = await api("/api/lab/sets");
  const set = LS("labSet", "eval20");
  $("#page").innerHTML = `<div style="max-width:1200px"><h2>Сонсголын лаборатори</h2>
  <p class="muted small">Чанарыг зөвхөн CER-ээр баталгаажуулахгүй. Сонсоод байгалийн байдал, дуудлага, хэмнэл, өнгө аясыг 1–5-аар үнэлж, blind A/B харьцуулалт хийнэ үү. Үнэлгээ SQLite-д (data/studio.db) хадгалагдана.</p>
  <div class="row" style="margin-bottom:10px"><select id="lset" style="width:auto">${sets.map(s => `<option value="${s.id}" ${s.id === set ? "selected" : ""}>${s.id} (${s.count})</option>`).join("")}</select>
  <div class="tabs" style="border:0"><button data-m="sum" class="on">Хураангуй</button><button data-m="ab">Blind A/B</button><button data-m="grid">Бүх клип</button></div></div>
  <div id="lab"></div></div>`;
  $("#lset").onchange = e => { SS("labSet", e.target.value); labPage(); };
  const tabs = $$(".tabs button", $("#page"));
  tabs.forEach(b => b.onclick = () => { tabs.forEach(x => x.classList.toggle("on", x === b)); ({ sum: labSummary, ab: labAB, grid: labGrid })[b.dataset.m](set); });
  labSummary(set);
}
const pct = x => x == null ? "—" : (x * 100).toFixed(1) + "%";
const num = x => x == null ? "—" : x;
async function labSummary(set) {
  const rows = await api("/api/lab/summary?set=" + set);
  const vs = await api("/api/voices?include_quarantined=true");
  $("#lab").innerHTML = `<table class="t"><thead><tr><th>Хоолой</th><th>Клип</th><th title="Монгол wav2vec2 — илүү найдвартай">CER (Монгол ASR)</th><th title="Whisper large-v3, normalize хийсэн">CER (Whisper)</th><th title="Whisper, normalize хийгээгүй">Whisper raw</th><th>RTF</th><th>Байгалийн</th><th>Дуудлага</th><th>Хэмнэл</th><th>Өнгө аяс</th><th>A/B хожил</th><th></th></tr></thead><tbody>
  ${rows.map(r => { const v = vs.find(x => x.id === r.voice); return `<tr><td><b>${esc(r.name_mn)}</b><div class="small dim">${esc(r.voice)}</div></td><td>${r.clips}</td><td><b>${pct(r.cer2_norm)}</b></td><td>${pct(r.cer_norm)}</td><td class="dim">${pct(r.cer_raw)}</td><td>${num(r.rtf)}</td>
    <td>${num(r.naturalness)}</td><td>${num(r.pronunciation)}</td><td>${num(r.rhythm)}</td><td>${num(r.emotion)}</td><td>${r.ab_games ? pct(r.ab_winrate) + ` <span class="dim small">(${r.ab_games})</span>` : "—"}</td>
    <td>${v ? `<button class="icon-btn" data-fav="${v.id}" title="Дуртай хоолой" style="${v.favorite ? "color:var(--ac)" : ""}">${I("star", 14)}</button>` : ""}</td></tr>`; }).join("") || `<tr><td colspan="12" class="empty">Өгөгдөл алга</td></tr>`}</tbody></table>
  <p class="small dim" style="margin-top:8px">CER нь ASR-ийн өөрийн алдааг агуулна. Whisper Монгол хэлэнд сул тул Монгол wav2vec2-ийг гол үзүүлэлт болгосон. Байгалийн сонсогдох эсэхийг зөвхөн таны сонсгол шийднэ. Үнэлгээний тоо: ${rows.reduce((a, r) => a + r.ratings, 0)}.</p>`;
  $$("[data-fav]", $("#lab")).forEach(b => b.onclick = async () => { const v = vs.find(x => x.id === b.dataset.fav); await api("/api/voices/" + v.id, { method: "PATCH", body: { favorite: !v.favorite } }); labSummary(set); });
}
const RATE_KEYS = [["naturalness", "Байгалийн"], ["pronunciation", "Дуудлага"], ["rhythm", "Хэмнэл"], ["emotion", "Өнгө аяс"]];
function rateWidget(it, set) {
  const r = it.rating || {};
  const el = h(`<div class="row wrap small" style="gap:10px">${RATE_KEYS.map(([k, l]) => `<label class="row" style="gap:4px">${l}<select data-k="${k}" style="width:auto;padding:2px 4px"><option value="">—</option>${[1, 2, 3, 4, 5].map(n => `<option ${r[k] === n ? "selected" : ""}>${n}</option>`).join("")}</select></label>`).join("")}</div>`);
  $$("select", el).forEach(s => s.onchange = async () => {
    const body = { set, file: it.file, voice: it.voice, note: "" };
    $$("select", el).forEach(x => body[x.dataset.k] = x.value ? +x.value : null);
    await api("/api/lab/rate", { method: "POST", body }); it.rating = body;
  });
  return el;
}
async function labGrid(set) {
  const items = await api("/api/lab/items?set=" + set);
  const byIdx = {}; items.forEach(i => (byIdx[i.idx] = byIdx[i.idx] || []).push(i));
  $("#lab").innerHTML = "";
  for (const [idx, group] of Object.entries(byIdx)) {
    const card = h(`<div class="card" style="margin-bottom:10px"><div class="small dim">#${idx} · ${esc(group[0].category || "")}</div><div style="margin:4px 0 8px"><b>${esc(group[0].text)}</b></div>
      ${group[0].normalized && group[0].normalized !== group[0].text ? `<div class="small muted">Normalize: ${esc(group[0].normalized)}</div>` : ""}<table class="t"></table></div>`);
    for (const it of group) {
      const tr = h(`<tr><td style="width:150px"><button class="icon-btn">${I("play", 14)}</button> <span class="small">${esc(it.voice.replace(/^d_/, ""))}</span></td>
        <td class="small"><div>Монгол ASR: <i>${esc(it.asr2_text ?? "— (хэмжээгүй)")}</i> <b>${pct(it.cer2_norm)}</b></div><div class="dim">Whisper: <i>${esc(it.asr_text ?? "—")}</i> norm ${pct(it.cer_norm)} · raw ${pct(it.cer)}</div><div class="dim"> ${it.duration_s}с · gen ${it.gen_s}с · RTF ${it.rtf}</div></td><td class="rt"></td></tr>`);
      $("button", tr).onclick = () => playUrl(it.url);
      $(".rt", tr).append(rateWidget(it, set));
      $("table", card).append(tr);
    }
    $("#lab").append(card);
  }
  if (!items.length) $("#lab").innerHTML = `<div class="empty">Клип алга</div>`;
}
async function labAB(set) {
  const items = await api("/api/lab/items?set=" + set);
  const byIdx = {}; items.forEach(i => (byIdx[i.idx] = byIdx[i.idx] || []).push(i));
  const idxs = Object.keys(byIdx).filter(k => byIdx[k].length >= 2);
  if (!idxs.length) { $("#lab").innerHTML = `<div class="empty">A/B хийх хангалттай клип алга</div>`; return; }
  const k = idxs[Math.floor(Math.random() * idxs.length)], g = byIdx[k];
  const sh = [...g].sort(() => Math.random() - .5), A = sh[0], B = sh[1];
  $("#lab").innerHTML = `<div class="card" style="max-width:680px"><div class="small dim">Blind A/B · хоолойн нэр нуугдсан</div><p><b>${esc(A.text)}</b></p>
    <div class="row" style="gap:16px;margin:12px 0"><button class="btn" id="pa">${I("play", 14)} A</button><button class="btn" id="pb">${I("play", 14)} B</button></div>
    <div class="row"><button class="btn primary" data-w="a">A илүү</button><button class="btn" data-w="tie">Ялгаагүй</button><button class="btn primary" data-w="b">B илүү</button></div>
    <div id="rev" class="small" style="margin-top:10px"></div></div>`;
  $("#pa").onclick = () => playUrl(A.url); $("#pb").onclick = () => playUrl(B.url);
  $$("[data-w]", $("#lab")).forEach(b => b.onclick = async () => {
    await api("/api/lab/ab", { method: "POST", body: { set, idx: +k, a_voice: A.voice, b_voice: B.voice, winner: b.dataset.w } });
    $("#rev").innerHTML = `A = <b>${esc(A.voice)}</b> (CER ${pct(A.cer2_norm)}), B = <b>${esc(B.voice)}</b> (CER ${pct(B.cer2_norm)}). <button class="btn sm" id="nx">Дараагийн хос</button>`;
    $$("[data-w]", $("#lab")).forEach(x => x.disabled = true);
    $("#nx").onclick = () => labAB(set);
  });
}

// ---------------------------------------------------------------- multi-speaker
async function multiPage() {
  setRight(null);
  await loadVoices();
  const st = LS("dialogue", {
    speakers: [{ name: "Өгүүлэгч", voice_id: S.voices[0]?.id, speed: 0.9, volume_db: 0, pause_ms: 500 },
      { name: "Тэмүүлэн", voice_id: S.voices[1]?.id, speed: 0.95, volume_db: 0, pause_ms: 400 },
      { name: "Өвгөн", voice_id: S.voices[2]?.id, speed: 0.85, volume_db: 0, pause_ms: 400 }],
    script: "Өгүүлэгч: Тэр орой хотын төв талбай дээр нэгэн өвгөн хүлээж зогсож байв.\nӨвгөн: Чи эцэст нь ирлээ. Би чамайг гучин жил хүлээсэн юм.\nТэмүүлэн: Та хэн юм бэ? Энэ ном юу гэсэн үг вэ?\nӨгүүлэгч: Өвгөн гүнзгий амьсгаа аваад тайлбарлаж эхлэв.",
    lastId: null,
  });
  const save = () => SS("dialogue", st);
  const vopts = sel => S.voices.map(v => `<option value="${v.id}" ${v.id === sel ? "selected" : ""}>${esc(v.name_mn)}</option>`).join("");
  $("#page").innerHTML = `<div style="max-width:1000px"><h2>Олон яригч</h2>
  <p class="muted small">Мөр бүрийг <b>Нэр: бичвэр</b> хэлбэрээр бичнэ. Нэргүй мөр өмнөх яригчид хамаарна. Яригч бүр өөрийн хоолой, хурд, түвшинтэй. Нэг яригчийг дахин үүсгэхэд бусдынх өөрчлөгдөхгүй.</p>
  <table class="t" id="spk"><thead><tr><th>#</th><th>Яригч</th><th>Хоолой</th><th>Хурд</th><th>Түвшин dB</th><th>Дараах завсар мс</th><th></th></tr></thead><tbody></tbody></table>
  <div class="row" style="margin:8px 0 14px"><button class="btn sm" id="addSp">+ Яригч нэмэх</button></div>
  <textarea class="editor" id="script" style="min-height:220px">${esc(st.script)}</textarea>
  <div class="row" style="margin-top:10px"><button class="btn primary" id="dGo">${I("play", 14)} Харилцан яриа үүсгэх</button><span class="small dim" id="dInfo"></span></div>
  <div id="dJob" style="margin-top:12px"></div></div>`;
  const renderSp = () => {
    $("#spk tbody").innerHTML = st.speakers.map((s, i) => `<tr data-i="${i}"><td class="dim">${i + 1}</td>
      <td><input type="text" data-f="name" value="${esc(s.name)}" maxlength="60" style="width:130px"></td>
      <td><select data-f="voice_id">${vopts(s.voice_id)}</select></td>
      <td><input type="number" data-f="speed" value="${s.speed}" min="0.6" max="1.5" step="0.05" style="width:70px"></td>
      <td><input type="number" data-f="volume_db" value="${s.volume_db}" min="-20" max="6" step="0.5" style="width:70px"></td>
      <td><input type="number" data-f="pause_ms" value="${s.pause_ms}" min="0" max="5000" step="50" style="width:80px"></td>
      <td class="row" style="gap:0"><button class="icon-btn" data-a="pv" title="Хоолой сонсох">${I("play", 12)}</button><button class="icon-btn" data-a="up" title="Дээш">↑</button><button class="icon-btn" data-a="dn" title="Доош">↓</button>
      <button class="icon-btn" data-a="dup" title="Хувилах">${I("copy", 12)}</button><button class="icon-btn" data-a="rm" title="Хасах">${I("trash", 12)}</button></td></tr>`).join("");
    $$("#spk [data-f]").forEach(inp => inp.onchange = () => { const i = +inp.closest("tr").dataset.i, f = inp.dataset.f; st.speakers[i][f] = f === "name" || f === "voice_id" ? inp.value : +inp.value; save(); });
    $$("#spk [data-a]").forEach(b => b.onclick = () => {
      const i = +b.closest("tr").dataset.i, sp = st.speakers;
      if (b.dataset.a === "rm") sp.splice(i, 1);
      if (b.dataset.a === "dup") sp.splice(i + 1, 0, { ...sp[i], name: sp[i].name + " 2" });
      if (b.dataset.a === "up" && i > 0) [sp[i - 1], sp[i]] = [sp[i], sp[i - 1]];
      if (b.dataset.a === "dn" && i < sp.length - 1) [sp[i + 1], sp[i]] = [sp[i], sp[i + 1]];
      if (b.dataset.a === "pv") { const v = S.voices.find(x => x.id === sp[i].voice_id); v?.preview_url && playUrl(v.preview_url); return; }
      save(); renderSp();
    });
  };
  renderSp();
  $("#addSp").onclick = () => { st.speakers.push({ name: "Яригч " + (st.speakers.length + 1), voice_id: S.voices[st.speakers.length % S.voices.length]?.id, speed: 0.9, volume_db: 0, pause_ms: 400 }); save(); renderSp(); };
  $("#script").oninput = e => { st.script = e.target.value; save(); };
  const parse = () => {
    const names = new Set(st.speakers.map(s => s.name)); let cur = st.speakers[0]?.name; const lines = [], unknown = new Set();
    for (const raw of st.script.split(/\n/)) {
      const l = raw.trim(); if (!l) continue;
      const m = l.match(/^([^:：]{1,60})[:：]\s*(.+)$/);
      if (m && names.has(m[1].trim())) { cur = m[1].trim(); lines.push({ speaker: cur, text: m[2] }); }
      else { if (m && !names.has(m[1].trim()) && m[1].length < 25) unknown.add(m[1].trim()); lines.push({ speaker: cur, text: l }); }
    }
    return { lines, unknown: [...unknown] };
  };
  $("#dGo").onclick = async () => {
    const { lines, unknown } = parse();
    if (unknown.length && !confirm(`Бүртгэлгүй нэр: ${unknown.join(", ")} — эдгээр мөр өмнөх яригчид хамаарна. Үргэлжлүүлэх үү?`)) return;
    const speakers = Object.fromEntries(st.speakers.map(s => [s.name, { voice_id: s.voice_id, speed: s.speed, volume_db: s.volume_db, pause_ms: s.pause_ms }]));
    try {
      const r = await api("/api/dialogue", { method: "POST", body: { lines, speakers, project_id: S.project || null, name: "Харилцан яриа", num_step: +S.settings.num_step, commercial: !!S.settings.commercial } });
      st.lastId = r.id; save(); poll();
    } catch (e) { toast(e.message, true); }
  };
  async function poll() {
    if (!st.lastId) return;
    let j; try { j = await api("/api/jobs/" + st.lastId); } catch { return; }
    const box = $("#dJob"); if (!box) return;
    const spk = [...new Set(j.chunks.map(c => c.speaker).filter(Boolean))];
    box.innerHTML = `<div class="card"><div class="row"><b style="flex:1">${esc(j.name)}</b><span class="small muted">${statusMn(j.status)} · ${Math.round(j.progress * 100)}%</span></div>
      <div class="prog" style="margin-top:8px"><i style="width:${j.progress * 100}%"></i></div>
      <div class="chunks">${j.chunks.map(c => `<b class="${c.status}" title="${esc(c.speaker)}: ${esc(c.text.slice(0, 60))}"></b>`).join("")}</div>
      ${j.error ? `<div class="errbox small" style="margin-top:8px">${esc(j.error)}</div>` : ""}
      <div id="dPl" style="margin-top:10px"></div>
      ${j.status === "done" ? `<h3>Тусдаа track ба яригчийг дахин үүсгэх</h3><table class="t">${spk.map(sp => { const tr = j.tracks.find(t => t.speaker === sp); return `<tr><td>${esc(sp)}</td><td class="small dim">${j.chunks.filter(c => c.speaker === sp).length} хэсэг</td>
        <td class="row">${tr ? `<button class="btn sm" data-p="${tr.url}">${I("play", 12)}</button><a class="btn sm" href="${tr.url}?download=1">Track WAV</a>` : ""}<button class="btn sm" data-regen="${esc(sp)}">Зөвхөн энэ яригчийг дахин үүсгэх</button></td></tr>`; }).join("")}</table>` : ""}</div>`;
    if (j.status === "done") { $("#dPl").append(player(j)); }
    $$("[data-p]", box).forEach(b => b.onclick = () => playUrl(b.dataset.p));
    $$("[data-regen]", box).forEach(b => b.onclick = async () => {
      const idx = j.chunks.filter(c => c.speaker === b.dataset.regen).map(c => c.idx);
      await api(`/api/jobs/${j.id}/retry`, { method: "POST", body: { chunks: idx } }); toast(`${b.dataset.regen}: ${idx.length} хэсгийг дахин үүсгэж байна`); poll();
    });
    if (["queued", "running"].includes(j.status)) setTimeout(poll, 1500);
  }
  poll();
}
const exportsPage = async () => { await historyPage(); $("#pageTitle").textContent = "Экспорт"; };

const PAGES = { studio: studioPage, voices: voicesPage, history: historyPage, clone: clonePage, design: designPage, projects: projectsPage, dict: dictPage,
  models: modelsPage, multi: multiPage, lab: labPage, toon: toonPage, batch: batchPage, editor: editorPage, device: devicePage, settings: settingsPage, help: helpPage, dev: devPage, subs: subsPage, exports: exportsPage };

// ---------------------------------------------------------------- theme, layout
function applyTheme() {
  const t = LS("theme", "dark"), eff = t === "system" ? (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark") : t;
  document.documentElement.dataset.theme = eff; $("#themeBtn").innerHTML = I(eff === "dark" ? "sun" : "spark");
}
$("#themeBtn").onclick = () => { SS("theme", document.documentElement.dataset.theme === "dark" ? "light" : "dark"); applyTheme(); };
$("#collapse").innerHTML = I("menu"); $("#rightBtn").innerHTML = I("panel");
$("#collapse").onclick = () => { $("#app").classList.toggle("collapsed"); SS("collapsed", $("#app").classList.contains("collapsed")); };
$("#rightBtn").onclick = () => { const hid = !$("#right").classList.contains("hidden"); SS("rightHidden", hid); $("#right").classList.toggle("hidden", hid); };
if (LS("collapsed", false)) $("#app").classList.add("collapsed");
(() => { const rz = $("#resizer"), r = $("#right"); let x0, w0; rz.onmousedown = e => { x0 = e.clientX; w0 = r.offsetWidth; const mv = ev => { const w = Math.min(560, Math.max(260, w0 - (ev.clientX - x0))); r.style.setProperty("--rw", w + "px"); SS("rw", w); }; const up = () => { removeEventListener("mousemove", mv); removeEventListener("mouseup", up); }; addEventListener("mousemove", mv); addEventListener("mouseup", up); }; if (LS("rw")) r.style.setProperty("--rw", LS("rw") + "px"); })();

applyTheme(); renderNav(); loadProjects().catch(() => { }); pollStatus(); setInterval(pollStatus, 5000);
go(location.hash.slice(1) || S.route);
