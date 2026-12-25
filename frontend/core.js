/* MONGOL VOICE STUDIO — frontend (vanilla JS, no build step, offline) */
"use strict";
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const h = (html) => { const t = document.createElement("template"); t.innerHTML = html.trim(); return t.content.firstElementChild; };

// ---------------------------------------------------------------- icons (one stroke set, 16px)
const P = {
  pen: "M4 20l1-4L16 5l3 3L8 19zM14 7l3 3", lock: "M6 11h12v9H6zM8.5 11V8a3.5 3.5 0 0 1 7 0v3", unlock: "M6 11h12v9H6zM8.5 11V8a3.5 3.5 0 0 1 6.8-1.2", clock: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3.5 2", bars: "M5 20V10M12 20V4M19 20v-7", list: "M9 6h11M9 12h11M9 18h11M4 6l1 1 2-2M4 12l1 1 2-2M4 18l1 1 2-2",
  moon: "M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5z",
  check: "M5 12l5 5 9-11", down: "M6 9l6 6 6-6", more: "M5 11v2M5 12h.01M12 11v2M19 11v2", search: "M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM20 20l-4-4",
  undo: "M9 14L4 9l5-5M4 9h10a6 6 0 0 1 0 12h-3", redo: "M15 14l5-5-5-5M20 9H10a6 6 0 0 0 0 12h3", full: "M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5",
  wave: "M3 10v4M7.5 6v12M12 3v18M16.5 7.5v9M21 10.5v3", back: "M11 6l-7 6 7 6zM20 6l-7 6 7 6z", fwd: "M13 6l7 6-7 6zM4 6l7 6-7 6z", mute: "M4 9h4l5-4v14l-5-4H4zM17 9l5 6M22 9l-5 6",
  grid: "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z", cut: "M6 9a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM6 21a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM20 4L8.5 15.5M14.5 14.5L20 20M8.5 8.5L12 12",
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
  const page = !o.method && !o.bg && !path.startsWith("/api/jobs") && S.loading;
  const r = await fetch(path, o);
  if (page && page !== S.nav) return new Promise(() => { });  // it was for a page the user has left: that page stops here instead of drawing over the new one
  if (!r.ok) {
    let msg = r.statusText;
    try { const j = await r.json(); msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail); } catch { }
    throw new Error(msg);
  }
  const ct = r.headers.get("content-type") || "";
  const out = await (ct.includes("json") ? r.json() : r.text());
  return page && page !== S.nav ? new Promise(() => { }) : out;
}
function toast(msg, err = false) {
  const t = h(`<div class="toast ${err ? "err" : ""}" role="status">${esc(msg)}</div>`);
  document.body.append(t); setTimeout(() => t.remove(), err ? 7000 : 3500);
}

// ---------------------------------------------------------------- state
const LS = (k, d) => { try { return JSON.parse(localStorage.getItem("mvs." + k)) ?? d; } catch { return d; } };
const SS = (k, v) => localStorage.setItem("mvs." + k, JSON.stringify(v));
const DEFAULTS = { pace_cps: 0, speed: 0.9, num_step: 32, guidance_scale: 2.0, seed: "", variants: 1, sentence_pause_ms: 430, paragraph_pause_ms: 780, volume_db: 0, max_chars: 260, commercial: false, name: "", preset: "", format: "wav", language: "mn", temperature: 5, pitch: 0, lufs: "", verify: false, quality: "off", master: "", retakes: 1, reuse: true, pv: 24 };
/* until V2.4 about 0.4 s of silence was heard on top of every pause that was set; the sliders now mean what is heard. A slider the user had moved keeps the pause it used to give */
{ const o = (() => { try { return JSON.parse(localStorage.getItem("mvs.settings")); } catch { return null; } })(); if (o && o.pv !== 24) { const keep = { ...o, pv: 24 }; for (const [k, was, now, max] of [["sentence_pause_ms", 250, 430, 1500], ["paragraph_pause_ms", 700, 780, 3000]]) keep[k] = o[k] == null || o[k] === was || o.preset ? now : Math.min(max, o[k] + 400); if (o.quality == null) { keep.quality = o.verify ? "critical" : "off"; keep.retakes = Math.max(1, +o.retakes || 1); } if (o.lufs && o.master == null) keep.master = "natural"; localStorage.setItem("mvs.settings", JSON.stringify(keep)); } }
const S = {
  route: LS("route", "studio"), voices: [], voiceId: LS("voiceId", null), settings: { ...DEFAULTS, ...LS("settings", {}) },
  project: LS("project", ""), tags: null, activeJobs: new Set(LS("activeJobs", [])), lastResult: LS("lastGroup", []),
  undo: [], redo: [], hw: null, rtf: null,
};
const voice = id => S.voices.find(v => v.id === id);
// engine of a voice: only its real settings and tags are offered
const engineOf = v => (S.engines || []).find(e => e.id === (v?.engine || "omnivoice")), can = (k, v = voice(S.voiceId)) => engineOf(v)?.capabilities?.[k] !== false, engId = (v = voice(S.voiceId)) => v?.engine || "omnivoice";
const TAG_OK = ["native", "post_processing", "experimental"], tagSt = t => t[engId()] || t.omnivoice;
// Commercial Mode shows only voices whose voice and model licenses both allow it
const usable = () => S.voices.filter(v => !S.settings.commercial || v.sellable), KIND = { donated: "Хандивласан", designed: "Синтетик", cloned: "Миний хоолой", native: "Монгол яригч", trained: "Миний сургасан" };
function setMode(on) {
  if (on && !S.voices.some(v => v.sellable)) return S.voices.some(v => v.rights === "review_required") ? askRights() : toast("Арилжаанд ашиглах эрхтэй хоолой алга", true);
  S.settings.commercial = on; SS("settings", S.settings); if (on && !voice(S.voiceId)?.sellable) { S.voiceId = usable()[0].id; SS("voiceId", S.voiceId); toast(`Арилжааны горим: ${usable()[0].name_mn} сонгогдлоо`); }
  modePill(); go(S.route);
}
const modePill = () => { const p = $("#modePill"); if (p) p.hidden = !S.settings.commercial; };
const modeSeg = () => `<div class="seg full" role="group" aria-label="Зориулалт">${[[false, "Хувийн"], [true, "Арилжааны"]].map(([k, l]) => `<button data-mode="${k}" aria-pressed="${!!S.settings.commercial === k}">${l}</button>`).join("")}</div>`;
const bindMode = el => $$("[data-mode]", el).forEach(b => b.onclick = () => setMode(b.dataset.mode === "true"));

// ---------------------------------------------------------------- navigation
const NAV = [
  ["Дуу хоолой", [["studio", "mic", "Хоолойн студи"], ["voices", "lib", "Хоолойн сан"], ["history", "hist", "Үүсгэлтийн түүх"], ["ab", "copy", "Өмнөх ба шинэ"], ["lab", "star", "Сонсголын лаборатори"]]],
  ["Бүтээх", [["clone", "copy", "Хоолой хувилах"], ["design", "spark", "Хоолой бүтээх"], ["train", "train", "Хоолой сургах"], ["multi", "users", "Олон яригч"], ["batch", "batch", "Багцаар үүсгэх"]]],
  ["Боловсруулах", [["timeline", "wave", "Өгүүлэмжийн timeline"], ["editor", "edit", "Аудио засварлагч"], ["subs", "sub", "Хадмалын студи"], ["dub", "dub", "Дуу оруулгын студи"], ["toon", "film", "TOON ARCHIVE"]]],
  ["Ажлын талбар", [["projects", "folder", "Миний төслүүд"], ["dict", "book", "Дуудлагын толь"], ["quality", "bars", "Чанарын хуудас"], ["checks", "list", "Миний 5 шалгалт"]]],
  ["Систем", [["models", "box", "Загварын удирдлага"], ["device", "chip", "Төхөөрөмж"], ["settings", "gear", "Тохиргоо"], ["help", "help", "Тусламж"], ["dev", "code", "Хөгжүүлэгчдэд"]]],
];
const TITLES = Object.fromEntries(NAV.flatMap(g => g[1].map(i => [i[0], i[2]])));
const LOGO = `<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><path d="M3 10v4M7.5 6v12M12 3v18M16.5 7.5v9M21 10.5v3"/></svg>`;
function renderNav() {
  const top = $(".navs")?.scrollTop || 0;
  $("#side").innerHTML = `<div class="brand">${LOGO}<span>Mongol Voice Studio</span></div><div class="navs">` + NAV.map(([t, items]) => `<div class="nav-group"><div class="nav-title">${t}</div><nav class="nav" aria-label="${t}">${items.map(([id, ic, label]) =>
    `<a data-r="${id}" href="#${id}" class="${S.route === id ? "active" : ""}" ${S.route === id ? 'aria-current="page"' : ""} title="${label}">${I(ic, 18)}<span>${label}</span></a>`).join("")}</nav></div>`).join("") + `</div>`;
  $(".navs").scrollTop = top;
}
function go(r) {
  if (!TITLES[r]) r = "studio";
  S.route = r; SS("route", r); if (location.hash.slice(1) !== r) history.replaceState(null, "", "#" + r);
  document.body.classList.remove("nav-open", "zen"); closePop(); PV.stop(); window._activePlayer?.pause(); window._activePlayer = null; $$("dialog[open]").forEach(d => d.close());
  renderNav(); $("#pageTitle").textContent = TITLES[r]; document.title = TITLES[r] + " | Mongol Voice Studio";
  $("#page").className = "page" + (r === "studio" ? " studio" : ""); $("#page").scrollTop = 0; $("#page").innerHTML = `<p class="empty loading" role="status">Ачаалж байна…</p>`;
  const nav = S.loading = S.nav = (S.nav || 0) + 1;
  Promise.resolve(PAGES[r]()).finally(() => { if (S.loading === nav) S.loading = 0; }).catch(e => { if (S.nav === nav) $("#page").innerHTML = `<div class="empty"><p>Хуудсыг ачаалж чадсангүй: ${esc(e.message)}</p><button class="btn" style="margin-top:16px" onclick="go('${r}')">Дахин ачаалах</button></div>`; });
}
window.addEventListener("hashchange", () => { const r = location.hash.slice(1); if (r && r !== S.route) go(r); });
document.addEventListener("click", e => { const a = e.target.closest("a[data-r]"); if (a) { e.preventDefault(); go(a.dataset.r); } });

// ---------------------------------------------------------------- popover: one at a time, Escape and outside click close it
let _pop = null;
function closePop(focus) { if (!_pop) return; const p = _pop; _pop = null; p.el.remove(); document.removeEventListener("mousedown", p.off, true); if (focus) p.anchor?.focus(); }
function openPop(anchor, html, cls = "") {
  const same = _pop?.anchor === anchor; closePop(); if (same) return null;
  const el = h(`<div class="pop ${cls}">${html}</div>`); document.body.append(el);
  const r = anchor.getBoundingClientRect(), w = el.offsetWidth, hh = el.offsetHeight;
  el.style.left = Math.max(8, Math.min(r.left, innerWidth - w - 8)) + "px";
  el.style.top = (r.bottom + 6 + hh > innerHeight && r.top - hh - 6 > 8 ? r.top - hh - 6 : Math.min(r.bottom + 6, Math.max(8, innerHeight - hh - 8))) + "px";
  const off = e => { if (!el.contains(e.target) && !anchor.contains(e.target)) closePop(); };
  _pop = { el, anchor, off }; document.addEventListener("mousedown", off, true);
  el.addEventListener("keydown", e => { if (e.key === "Escape") { e.stopPropagation(); closePop(true); } });
  if (cls.includes("menu")) el.addEventListener("click", e => { if (e.target.closest("button,a")) closePop(); });
  return el;
}

// ---------------------------------------------------------------- status
async function pollStatus() {
  try {
    const [hw, he] = await Promise.all([api("/api/hardware", { bg: 1 }), api("/api/health", { bg: 1 })]); S.hw = { ...hw, he }; if (he.notice && he.notice.at !== S.noticeAt) { S.noticeAt = he.notice.at; if (Date.now() / 1000 - he.notice.at < 60) toast(he.notice.text, true); }
    if (S.build && he.build !== S.build && !$("#newver")) { document.body.append(h(`<div class="toast" id="newver" role="status" style="display:flex;align-items:center;gap:12px">Студи шинэчлэгдсэн. Бичлэгээ дуусгаад хуудсаа дахин ачаална уу <button class="btn sm">Дахин ачаалах</button></div>`)); $("#newver button").onclick = () => location.reload(); } S.build ||= he.build; // never by itself: a recording may be going on
    const n = (he.current_job ? 1 : 0) + he.queue, e = hw.engine, held = Object.values(he.gpu_line?.holds || {})[0]; missedNotice();
    $("#engPill").innerHTML = `<i class="dot ${n || held ? "warn" : "ok"}"></i><span>${held ? "Түр зогссон" : he.gpu_line?.owner === "training" ? "Хоолой сургаж байна" : n ? `${n} ажил явж байна` : e.loaded ? "Бэлэн" : "Бэлэн, загвар ачаалаагүй"}</span>`;
    $("#gpuPill").innerHTML = hw.gpu ? `${I("chip", 16)}<span style="${hw.gpu_hot || hw.gpu_warn ? "color:var(--warn)" : ""}">${hw.gpu.vram_used_mb == null ? "GPU" : `${(hw.gpu.vram_used_mb / 1024).toFixed(1)} / ${(hw.gpu.vram_total_mb / 1024).toFixed(0)} GB`}${hw.gpu.temp_c == null ? "" : `, ${hw.gpu.temp_c}°C`}</span>` : `${I("chip", 16)}<span>CPU горим</span>`;
  } catch { S.hw = null; $("#engPill").innerHTML = `<i class="dot err"></i><span>Сервер холбогдохгүй байна</span>`; }
}
function statusPop(a) {
  const w = S.hw; if (!w) return openPop(a, `<p>Сервер ажиллахгүй байна. Start-Studio.cmd файлыг ажиллуулна уу.</p>`, "info");
  openPop(a, `<dl><dt>Загвар</dt><dd>${w.engine.loaded ? "OmniVoice, " + esc(w.engine.dtype) : "Анхны үүсгэлтэд ачаална"}</dd><dt>Төхөөрөмж</dt><dd>${w.gpu ? esc(w.gpu.name.replace("NVIDIA GeForce ", "")) : "CPU"}</dd>${w.gpu ? `<dt>GPU ачаалал</dt><dd>${w.gpu.util == null ? "Мэдээлэл алга" : w.gpu.util + "%"}, ${w.gpu.temp_c == null ? "температур уншигдахгүй" : w.gpu.temp_c + "°C"}</dd>` : ""}<dt>Санах ой</dt><dd>${w.ram_used_gb ?? "?"} / ${w.ram_total_gb ?? "?"} GB</dd><dt>Дискний сул зай</dt><dd>${w.disk_free_gb ?? "?"} GB</dd><dt>Дараалал</dt><dd>${w.he.queue + (w.he.current_job ? 1 : 0)}</dd><dt>Интернэт</dt><dd>Шаардахгүй</dd></dl>${Object.values(w.he.gpu_line?.holds || {}).map(x => `<p class="small" style="color:var(--warn);margin-top:10px">${esc(x)}</p>`).join("")}<div class="row" style="margin-top:14px"><a class="btn sm" data-r="device" href="#device">Дэлгэрэнгүй</a><a class="btn sm" data-r="batch" href="#batch">Дараалал харах</a></div>`, "info");
}

// ---------------------------------------------------------------- right panel
function setRight(fn) { const r = $("#right"); $("#rightBtn").hidden = !fn; if (!fn) return r.classList.add("hidden"); r.classList.toggle("hidden", LS("rightHidden", innerWidth <= 1180)); fn($("#rightInner")); }
async function loadVoices() { S.engines = S.engines || await api("/api/engines"); S.voices = (await api("/api/voices?include_quarantined=true")); const ok = v => v && v.verification !== "quarantined"; if (!ok(voice(S.voiceId))) { S.voiceId = (S.voices.find(v => v.favorite && ok(v)) || S.voices.find(v => ok(v) && v.voice_role === "identity") || S.voices.find(ok))?.id || null; SS("voiceId", S.voiceId); } S.voicesAll = S.voices; S.voices = S.voices.filter(ok); }
async function loadProjects() {
  const ps = await api("/api/projects"); S.projects = ps; if (!ps.some(p => p.id === S.project)) S.project = "";
  $("#projectSel").innerHTML = `<option value="">Төсөлгүй</option>` + ps.map(p => `<option value="${p.id}" ${p.id === S.project ? "selected" : ""}>${esc(p.name)}</option>`).join(""); return ps;
}

// ---------------------------------------------------------------- voice print + previews (always the real audio)
function voicePrint(v, size = 44) {
  const p = v?.peaks; if (!p) return `<svg class="vp" width="${size}" height="${size}" viewBox="0 0 44 44" aria-hidden="true"></svg>`;
  let hash = 0; for (const c of v.id) hash = (hash * 31 + c.charCodeAt(0)) >>> 0;
  const col = ["#F2B880", "#E79A7B", "#D9C38A", "#9DBFA8", "#8FB3C9", "#B7A5CF"][hash % 6], n = p.length;
  const d = p.map((x, i) => { const a = i / n * 2 * Math.PI + hash % 628 / 100, r1 = 8, r2 = 9 + x / 100 * 10.5; return `M${(22 + Math.cos(a) * r1).toFixed(1)} ${(22 + Math.sin(a) * r1).toFixed(1)}L${(22 + Math.cos(a) * r2).toFixed(1)} ${(22 + Math.sin(a) * r2).toFixed(1)}`; }).join("");
  return `<svg class="vp" width="${size}" height="${size}" viewBox="0 0 44 44" aria-hidden="true"><path d="${d}" stroke="${col}" stroke-width="1.5"/></svg>`;
}
const miniWave = p => p ? `<svg class="mini" viewBox="0 0 ${p.length * 4} 32" preserveAspectRatio="none" aria-hidden="true">${p.map((x, i) => { const y = Math.max(2, x * .3); return `<rect x="${i * 4}" y="${16 - y / 2}" width="2.4" height="${y}" rx="1"/>`; }).join("")}</svg>` : "";
const PV = { // single shared preview: starting one stops the other
  a: null, btn: null,
  stop() { if (this.a) { this.a.pause(); this.a = null; } if (this.btn) { this.btn.innerHTML = this.btn._idle; this.btn.classList.remove("on"); this.btn = null; } $$(".mini rect.p").forEach(r => r.classList.remove("p")); },
  toggle(url, btn, wave, at = 0) {
    const same = this.btn === btn && btn && !at; this.stop(); if (same) return; window._activePlayer?.pause();
    const a = this.a = new Audio(url);
    if (btn) { this.btn = btn; btn._idle = btn.innerHTML; btn.innerHTML = btn.innerHTML.replace(I("play", 16), I("pause", 16)); btn.classList.add("on"); }
    const bars = wave ? $$("rect", wave) : [];
    a.onloadedmetadata = () => { if (at) a.currentTime = at * a.duration; };
    a.ontimeupdate = () => bars.forEach((r, i) => r.classList.toggle("p", i / bars.length < a.currentTime / a.duration));
    a.onended = () => { if (this.a === a) this.stop(); };
    a.play().catch(e => { if (e.name !== "AbortError") { toast("Тоглуулж чадсангүй: " + e.message, true); this.stop(); } });
  },
};
let _pv = { pause() { PV.stop(); } };
function playUrl(u, btn) { PV.toggle(u, btn); }
const playBtn = (label = "Сонсох") => `<button class="icon-btn" data-pv aria-label="${label}" title="${label}">${I("play", 16)}</button>`;

// ---------------------------------------------------------------- inspector
const PRESETS = { // pauses as they are heard
  "Байгалийн": { speed: 0.9, sentence_pause_ms: 430, paragraph_pause_ms: 780 }, "Аудио ном": { speed: 0.88, sentence_pause_ms: 500, paragraph_pause_ms: 950 },
  "Мэдээ": { speed: 1.0, sentence_pause_ms: 380, paragraph_pause_ms: 700 }, "Сургалт": { speed: 0.9, sentence_pause_ms: 520, paragraph_pause_ms: 900 },
  "Зар сурталчилгаа": { speed: 1.05, sentence_pause_ms: 320, paragraph_pause_ms: 600 }, "Подкаст": { speed: 0.95, sentence_pause_ms: 400, paragraph_pause_ms: 720 },
  "Кино өгүүлэмж": { speed: 0.85, sentence_pause_ms: 580, paragraph_pause_ms: 1150 }, "Манхва тойм": { speed: 1.05, sentence_pause_ms: 360, paragraph_pause_ms: 650 },
  "Дүрийн яриа": { speed: 0.95, sentence_pause_ms: 420, paragraph_pause_ms: 700 }, "Тайван үлгэр": { speed: 0.85, sentence_pause_ms: 560, paragraph_pause_ms: 1050 },
};
const QUALITY = { "Хурдан": 16, "Дунд": 24, "Чанартай": 32 };
const tip = t => `<button type="button" class="tip" data-tip="${esc(t)}" aria-label="${esc(t)}">${I("help", 14)}</button>`;
function studioRight(el) {
  const s = S.settings, v = voice(S.voiceId), F = { speed: x => (+x).toFixed(2) + "×", volume_db: x => (x > 0 ? "+" : "") + x + " dB", pitch: x => signed(+x), pace_cps: x => +x ? x : "Авто", sentence_pause_ms: x => (x / 1000).toFixed(2) + " с", paragraph_pause_ms: x => (x / 1000).toFixed(2) + " с" };
  const rng = (k, label, min, max, step, t) => `<div class="lab"><label for="r_${k}">${label}</label>${t ? tip(t) : ""}</div><div class="range"><input type="range" id="r_${k}" data-k="${k}" min="${min}" max="${max}" step="${step}" value="${s[k]}"><output>${(F[k] || String)(s[k])}</output></div>`;
  el.innerHTML = `<div class="insp"><div class="seg full"><button data-t="set" aria-pressed="true">Тохиргоо</button><button data-t="hist" aria-pressed="false">Түүх</button></div>
  <div id="rset"><div class="lab">Хоолой</div><div class="row"><button class="vcardlet" id="rv">${voicePrint(v, 40)}<div><b>${esc(v?.name_mn || "Хоолой сонгох")}</b><span class="small muted">${esc(v ? [v.gender, ...v.categories].filter(Boolean).slice(0, 2).join(", ") : "")}</span></div>${I("down", 16)}</button>${v?.preview_url ? playBtn("Жишээ сонсох") : ""}</div>
    <div class="lab"><label for="preset">Уншлагын хэв маяг</label></div><select id="preset"><option value="">Өөрийн тохиргоо</option>${styleOptions(s.preset)}</select><div class="row" style="align-items:flex-start;gap:6px"><p class="help" id="sty" style="flex:1;margin-top:6px">${styleLine(s)}</p>${s.preset ? `<button class="icon-btn ${favStyles().includes(s.preset) ? "on" : ""}" id="stf" aria-label="Дуртай хэв маяг болгох" title="Дуртай хэв маяг болгох">${I("star", 16)}</button>` : ""}</div>
    ${rng("speed", "Хурд", 0.6, 1.5, 0.05)}
    ${can("num_step") ? `<div class="lab">Чанар ${tip("Чанартай нь 32 алхам. Хурдан нь 16 алхам, хоёр дахин хурдан үүсгэнэ, нооргоо сонсоход тохиромжтой.")}</div><div class="seg full" id="qual">${Object.entries(QUALITY).map(([n, q]) => `<button data-q="${q}" aria-pressed="${s.num_step === q}">${n}</button>`).join("")}</div>` : ""}
    ${qualityBox(s)}${masterBox(s)}<label class="row small" style="margin-top:10px"><input type="checkbox" id="rus" ${s.reuse ? "checked" : ""}> Өөрчлөгдөөгүй хэсгийг хэвээр ашиглах ${tip("Бичвэрээ бага зэрэг засаад дахин үүсгэхэд зөвхөн өөрчилсөн хэсэг шинээр уншигдана. Бичвэр хэвээр байвал бүгдийг шинээр уншина.")}</label>
    <h3>Хадгалах</h3><div class="lab"><label for="fname">Аудионы нэр</label></div><input type="text" id="fname" maxlength="120" value="${esc(s.name)}" placeholder="Бичвэрийн эхлэлээр нэрлэнэ">
    <div class="lab"><label for="rproj">Төсөл</label></div><select id="rproj">${$("#projectSel").innerHTML}</select>
    <div class="lab">Татах формат</div><div class="seg full" id="fmt">${["wav", "mp3", "flac"].map(f => `<button data-f="${f}" aria-pressed="${s.format === f}">${f.toUpperCase()}</button>`).join("")}</div>
    <div class="lab">Зориулалт ${tip("Арилжааны горимд хоолой, загвар, сургалтын өгөгдлийн лиценз нь бүгд зөвшөөрсөн хоолой л харагдана.")}</div>${modeSeg()}
    <details ${LS("adv", false) ? "open" : ""} id="adv"><summary>Нарийвчилсан тохиргоо</summary>
      ${can("num_step") ? rng("num_step", "Боловсруулалтын алхам", 8, 48, 1, "Их бол чанар сайн, удаан. 32 нь анхдагч, 16 нь хоёр дахин хурдан.") : ""}
      ${can("guidance_scale") ? rng("guidance_scale", "Бичвэрт баригдах", 1, 4, 0.1, "Өндөр бол бичвэрээ нягт дагана, хэт өндөр бол яриа хатуу сонсогдоно.") : ""}
      ${can("pace_cps") ? rng("pace_cps", "Секундэд уншуулах тэмдэгт", 0, 18, 0.5, "0 бол загвар өөрөө тооцно. Хэмжсэн бодит хэмнэл тавьсан утгаас 1.2 дахин хурдан гардаг: 11.5 нь 14 орчим.") : ""}
      ${rng("sentence_pause_ms", "Өгүүлбэр хоорондын завсар", 0, 1500, 10, "Сонсогдох завсар. Асуулт, олон цэгийн дараа өөрөө уртсана, таслал дээр богиносно.")}${rng("paragraph_pause_ms", "Догол мөрийн завсар", 0, 3000, 10)}
      ${rng("pitch", "Дууны өндөр", -6, 6, 0.5, "Бэлэн болсон аудионы өндрийг хагас өнгөөр шилжүүлнэ. Их шилжүүлбэл хиймэл сонсогдоно.")}
      ${can("num_step") ? rng("temperature", "Хувиралт", 0, 10, 1, "Бага бол тогтвортой, жигд. Их бол уншлага бүр арай өөр гарна. 5 нь анхдагч.") + `<div class="lab"><label for="lng">Бичвэрийн хэл</label>${tip("OmniVoice эдгээр хэлээр мөн уншина. Монгол дүрэм, толь зөвхөн Монгол бичвэрт үйлчилнэ.")}</div><select id="lng">${Object.entries(LANGS).map(([k, l]) => `<option value="${k}" ${s.language === k ? "selected" : ""}>${l}</option>`).join("")}</select>` : ""}
      ${rng("volume_db", "Дууны түвшин", -12, 6, 0.5)}${rng("max_chars", "Нэг хэсгийн урт", 80, 500, 10, "Урт бичвэрийг өгүүлбэрээр нь ийм хэмжээтэй хэсэгт хувааж үүсгэнэ.")}
      <div class="lab"><label for="seed">Seed</label>${tip("Ижил seed, ижил тохиргоо бол ижил аудио гарна.")}</div><input type="number" id="seed" min="0" placeholder="Санамсаргүй" value="${s.seed}">
      <p class="help" style="margin-top:16px">Загвар: ${engId() === "vits_mn" ? "Монгол VITS, CPU" : "OmniVoice, " + (S.hw?.engine?.device === "cuda" || S.hw?.gpu ? "GPU, float32" : "CPU")}. Гаралт 24 кГц.</p><button class="btn sm" id="reset" style="margin-top:12px">Анхдагч утга сэргээх</button></details></div>
  <div id="rhist" hidden></div></div>`;
  const save = () => SS("settings", S.settings);
  $$("[data-t]", el).forEach(b => b.onclick = () => { $$("[data-t]", el).forEach(x => x.setAttribute("aria-pressed", x === b)); $("#rset").hidden = b.dataset.t !== "set"; $("#rhist").hidden = b.dataset.t !== "hist"; if (b.dataset.t === "hist") miniHistory($("#rhist")); });
  $$("input[type=range]", el).forEach(r => r.oninput = () => { const k = r.dataset.k; s[k] = +r.value; r.nextElementSibling.textContent = (F[k] || String)(r.value); if (["speed", "sentence_pause_ms", "paragraph_pause_ms", "pitch", "temperature"].includes(k)) { s.preset = ""; $("#preset").value = ""; if ($("#stf")) $("#stf").hidden = true; } $("#sty").textContent = styleLine(s); save(); if (k === "num_step") { loadSpeed(); $$("[data-q]", el).forEach(x => x.setAttribute("aria-pressed", +x.dataset.q === s.num_step)); } schedulePrep(); });
  $("#rv").onclick = () => voicePicker($("#rv")); const pb = $("[data-pv]", el); if (pb) pb.onclick = () => PV.toggle(v.preview_url, pb);
  $("#preset").onchange = e => { Object.assign(s, PRESETS[e.target.value] || {}, { preset: e.target.value }); save(); studioRight(el); schedulePrep(); };
  $$("[data-q]", el).forEach(b => b.onclick = () => { s.num_step = +b.dataset.q; save(); studioRight(el); loadSpeed().then(schedulePrep); $(`[data-q="${s.num_step}"]`, el).focus(); });
  $("#fname").oninput = e => { s.name = e.target.value; save(); }; $("#seed").oninput = e => { s.seed = e.target.value; save(); };
  $("#rproj").value = S.project; $("#rproj").onchange = e => { S.project = $("#projectSel").value = e.target.value; SS("project", S.project); };
  $$("[data-f]", el).forEach(b => b.onclick = () => { s.format = b.dataset.f; save(); $$("[data-f]", el).forEach(x => x.setAttribute("aria-pressed", x === b)); });
  bindQuality(el, s, save); $("#rus").onchange = e => { s.reuse = e.target.checked; save(); };
  if ($("#lng")) $("#lng").onchange = e => { s.language = e.target.value; save(); schedulePrep(); };
  if ($("#stf")) $("#stf").onclick = () => { const f = favStyles(); SS("favStyles", f.includes(s.preset) ? f.filter(x => x !== s.preset) : [...f, s.preset]); studioRight(el); };
  bindMode(el); $("#adv").ontoggle = e => SS("adv", e.target.open);
  $("#reset").onclick = () => { S.settings = { ...DEFAULTS, name: s.name }; save(); studioRight(el); loadSpeed(); toast("Анхдагч утгыг сэргээлээ"); };
}
async function miniHistory(el) {
  const hs = await api("/api/history?limit=25");
  el.innerHTML = hs.length ? hs.map((g, i) => `<div class="row" style="padding:8px 0;border-bottom:1px solid var(--bd)">${g.audio_url ? `<button class="icon-btn" data-u="${g.audio_url}" aria-label="Сонсох">${I("play", 16)}</button>` : `<span class="icon-btn">${I("hist", 16)}</span>`}<div style="min-width:0;flex:1"><div style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(g.name)}</div><div class="small dim">${statusMn(g.status)}${g.duration_s ? ", " + fmtT(g.duration_s) : ""}</div></div>${g.audio_url ? `<button class="btn sm ghost" data-open="${g.id}">Нээх</button>` : ""}</div>`).join("") : `<p class="empty">Үүсгэсэн аудио энд харагдана.</p>`;
  $$("[data-u]", el).forEach(b => b.onclick = () => PV.toggle(b.dataset.u, b)); $$("[data-open]", el).forEach(b => b.onclick = () => showResult([b.dataset.open]));
}
const statusMn = s => ({ queued: "Дараалалд", running: "Үүсгэж байна", done: "Бэлэн", failed: "Алдаа гарсан", cancelled: "Цуцалсан", paused: "Түр зогссон", scheduled: "Хуваарьтай" }[s] || s);
function voicePicker(anchor, onpick) {
  const el = openPop(anchor, `<div style="padding:10px"><input type="search" placeholder="Хоолой хайх" aria-label="Хоолой хайх"></div><div class="list"></div><div style="padding:8px;border-top:1px solid var(--bd)"><a class="btn sm ghost" data-r="voices" href="#voices">Хоолойн сан нээх</a></div>`); if (!el) return;
  const inp = $("input", el), list = $(".list", el), rec = recents(), rk = v => { const i = rec.indexOf(v.id); return i < 0 ? 99 : i; }, order = usable().sort((a, b) => rk(a) - rk(b) || b.favorite - a.favorite || (b.voice_role === "identity") - (a.voice_role === "identity"));
  const draw = () => {
    const q = inp.value.trim().toLowerCase(), vs = order.filter(v => q ? (v.name_mn + " " + (v.gender || "") + " " + v.categories.join(" ")).toLowerCase().includes(q) : v.voice_role === "identity" || v.favorite || ["cloned", "trained"].includes(v.kind) || v.id === S.voiceId || rec.includes(v.id)).slice(0, 80);
    list.innerHTML = vs.map(v => `<div class="row" style="padding-right:6px"><button class="tag-item" data-id="${v.id}">${voicePrint(v, 32)}<span style="flex:1">${esc(v.name_mn)}</span>${v.id === S.voiceId ? I("check", 16) : ""}</button>${playBtn()}</div>`).join("") || `<p class="empty">Ийм хоолой олдсонгүй.</p>`;
    $$("[data-id]", list).forEach((b, i) => { b.onclick = () => { closePop(); PV.stop(); if (onpick) return onpick(vs[i].id); setVoice(vs[i].id); }; b.nextElementSibling.onclick = e => PV.toggle(vs[i].preview_url, e.currentTarget); });
  };
  inp.oninput = draw; draw(); inp.focus();
}
function setVoice(id) { S.voiceId = id; SS("voiceId", id); if (S.route === "studio") { studioRight($("#rightInner")); drawChip(); loadSpeed().then(() => { schedulePrep(); }); } }
function drawChip() { const v = voice(S.voiceId), c = $("#vchip"); if (c) c.innerHTML = `${voicePrint(v, 34)}<b>${esc(v?.name_mn || "Хоолой сонгох")}</b>${I("down", 14)}`; }

// ---------------------------------------------------------------- studio
let prepTimer, prepLast = null;
async function loadSpeed() { try { S.rtf = (await api(`/api/speed?num_step=${S.settings.num_step}&engine=${engId()}`)).rtf; } catch { S.rtf = null; } }
async function studioPage() {
  await Promise.all([loadVoices(), loadSpeed(), (async () => S.tags = S.tags || await api("/api/tags"))()]);
  if (S.route !== "studio") return;
  setRight(studioRight);
  $("#page").innerHTML = `<div class="etool" role="toolbar" aria-label="Бичвэрийн хэрэгсэл">
      <button class="btn sm ghost" id="tagBtn" title="Ctrl+K">${I("tag", 16)} Өнгө аяс</button><button class="btn sm ghost" id="aiB">${I("spark", 16)} AI туслах</button><button class="btn sm ghost" id="smB">${I("gear", 16)} Ухаалаг тохиргоо</button><button class="btn sm ghost" id="prB">${I("vol", 16)} Дуудлага шалгах</button><button class="btn sm ghost" id="cmpB">${I("book", 16)} Уншлагын хувилбар</button>
      <span class="sp"></span><button class="icon-btn" id="undoB" title="Буцаах (Ctrl+Z)" aria-label="Буцаах">${I("undo", 18)}</button><button class="icon-btn" id="redoB" title="Дахих (Ctrl+Y)" aria-label="Дахих">${I("redo", 18)}</button>
      <button class="icon-btn" id="zenB" title="Бүтэн дэлгэцээр бичих (F9)" aria-label="Бүтэн дэлгэцээр бичих">${I("full", 18)}</button><button class="icon-btn" id="moreB" title="Бусад" aria-label="Бусад үйлдэл">${I("more", 18)}</button><input type="file" id="imp" accept=".txt,.docx,.srt" hidden></div>
    <div class="find" id="find" hidden><input type="search" id="fq" placeholder="Хайх үг" aria-label="Хайх үг"><input type="text" id="fr" placeholder="Солих үг" aria-label="Солих үг"><span class="small muted" id="fn" role="status"></span><button class="btn sm" id="fnext">Дараагийн</button><button class="btn sm" id="fall">Бүгдийг солих</button><button class="icon-btn" id="fx" aria-label="Хайлтыг хаах">${I("x", 16)}</button></div>
    <div class="edbox"><div class="hl" id="hl" aria-hidden="true"></div><textarea id="ed" spellcheck="false" aria-label="Уншуулах бичвэр" placeholder="Уншуулах бичвэрээ энд бичих эсвэл хуулж тавина уу."></textarea></div>
    <div id="aislot" style="padding:0 24px;overflow:auto;flex:0 1 auto"></div>
    <div class="estat" id="stats"></div><div class="dock" id="dock"></div>
    <div class="gbar"><button class="vchip" id="vchip" aria-label="Хоолой солих"></button><button class="btn ghost" id="spk">${I("users", 16)} Яригч нэмэх</button><span class="sp"></span>
      <div class="row"><span class="small muted" id="vlab">Хувилбар</span><div class="seg" role="group" aria-labelledby="vlab">${[1, 2, 3, 4].map(n => `<button data-n="${n}" aria-pressed="${+S.settings.variants === n}">${n}</button>`).join("")}</div></div>
      <button class="icon-btn" id="schB" title="Дараа үүсгэх" aria-label="Дараа үүсгэх">${I("clock", 20)}</button><button class="btn primary go" id="genB">${I("wave", 18)} Яриа үүсгэх <span class="kbd">Ctrl Enter</span></button></div>`;
  const ed = $("#ed"); ed.value = LS("draft", "Сайн байна уу? Өнөөдөр бид Монголын түүхийн нэгэн сонирхолтой үйл явдлын тухай ярих болно."); let last = ed.value;
  const set = v => { ed.value = last = v; SS("draft", v); paint(); schedulePrep(); };
  S.setText = v => { S.undo.push(ed.value); S.redo = []; set(v); };
  ed.oninput = () => { if (S.undo.length > 300) S.undo.shift(); S.undo.push(last); S.redo = []; last = ed.value; SS("draft", ed.value); paint(); schedulePrep(); };
  ed.onscroll = () => $("#hl").scrollTop = ed.scrollTop;
  $("#undoB").onclick = () => { if (S.undo.length) { S.redo.push(ed.value); set(S.undo.pop()); } }; $("#redoB").onclick = () => { if (S.redo.length) { S.undo.push(ed.value); set(S.redo.pop()); } };
  $("#tagBtn").onclick = () => tagPicker(ed, $("#tagBtn")); $("#aiB").onclick = () => $("#aibox") ? $("#aibox").remove() : aiAssistant(ed); $("#cmpB").onclick = readingDialog; $("#smB").onclick = smartDialog; $("#prB").onclick = pronDialog; $("#schB").onclick = () => ed.value.trim() ? scheduleDialog(w => generate(ed.value, {}, w)) : toast("Уншуулах бичвэрээ бичнэ үү", true);
  const zen = () => { document.body.classList.toggle("zen"); paint(); ed.focus(); }; $("#zenB").onclick = zen;
  $("#imp").onchange = async e => { const f = e.target.files[0]; if (!f) return; const fd = new FormData(); fd.append("file", f); try { const r = await api("/api/import/text", { method: "POST", body: fd }); S.setText(r.text); toast(`${f.name} файлыг нээлээ`); } catch (er) { toast(er.message, true); } e.target.value = ""; };
  $("#moreB").onclick = () => {
    const m = openPop($("#moreB"), `<button data-a="imp">${I("upload", 16)} Файл нээх (TXT, DOCX, SRT)</button><button data-a="find">${I("search", 16)} Хайж солих</button><button data-a="copy">${I("copy", 16)} Бичвэр хуулах</button><button data-a="copyn">${I("copy", 16)} Уншлагын хувилбар хуулах</button><button data-a="hear">${I("vol", 16)} Сонгосон хэсгийг уншуулах</button><button data-a="clear" class="danger">${I("trash", 16)} Бичвэр арилгах</button>`, "menu"); if (!m) return;
    m.onclick = async e => { const a = e.target.closest("[data-a]")?.dataset.a; if (a === "imp") $("#imp").click(); if (a === "find") openFind(); if (a === "copy") copyText(ed.value, "Бичвэрийг хууллаа"); if (a === "copyn") copyText((await prepNow()).normalized, "Уншлагын хувилбарыг хууллаа"); if (a === "clear" && ed.value) { S.setText(""); toast("Арилгалаа. Ctrl+Z дарж буцаана"); } if (a === "hear") { const t = ed.value.slice(ed.selectionStart, ed.selectionEnd).trim(); t ? generate(t, { variants: 1, name: "Дуудлага: " + t.slice(0, 40) }) : toast("Эхлээд бичвэрээс үг эсвэл өгүүлбэр сонгоно уу", true); } };
  };
  // find and replace
  let hits = [], hi = -1; const scan = () => { const q = $("#fq").value; hits = []; if (q) { const t = ed.value.toLowerCase(), k = q.toLowerCase(); for (let i = t.indexOf(k); i >= 0; i = t.indexOf(k, i + k.length)) hits.push(i); } $("#fn").textContent = q ? `${hits.length} олдлоо` : ""; S.find = $("#find").hidden ? "" : q; paint(); };
  const openFind = () => { $("#find").hidden = false; const s = ed.value.slice(ed.selectionStart, ed.selectionEnd); if (s && s.length < 60) $("#fq").value = s; $("#fq").focus(); scan(); };
  $("#fq").oninput = () => { hi = -1; scan(); }; $("#fnext").onclick = () => { scan(); if (!hits.length) return; hi = (hi + 1) % hits.length; ed.focus(); ed.setSelectionRange(hits[hi], hits[hi] + $("#fq").value.length); };
  $("#fall").onclick = () => { scan(); if (!hits.length) return; const n = hits.length, k = $("#fq").value.length; let o = "", p = 0; for (const i of hits) { o += ed.value.slice(p, i) + $("#fr").value; p = i + k; } S.setText(o + ed.value.slice(p)); scan(); toast(`${n} газар солилоо`); };
  $("#fx").onclick = () => { $("#find").hidden = true; S.find = ""; paint(); ed.focus(); }; $("#find").onkeydown = e => { if (e.key === "Escape") $("#fx").click(); if (e.key === "Enter" && e.target.id === "fq") $("#fnext").click(); };
  $("#page").onkeydown = e => {
    if (S.route !== "studio") return; const k = e.key.toLowerCase(), c = e.ctrlKey || e.metaKey;
    const hit = c && e.key === "Enter" ? () => generate(ed.value) : c && k === "k" ? () => tagPicker(ed, $("#tagBtn")) : c && (k === "f" || k === "h") ? openFind : e.target === ed && c && k === "z" ? () => $(e.shiftKey ? "#redoB" : "#undoB").click() : e.target === ed && c && k === "y" ? () => $("#redoB").click() : e.key === "F9" || (e.key === "Escape" && document.body.classList.contains("zen")) ? zen : null;
    if (hit) { e.preventDefault(); hit(); }
  };
  $("#vchip").onclick = () => voicePicker($("#vchip")); $("#spk").onclick = () => { const d = LS("dialogue"); if (d) { d.script = ed.value; SS("dialogue", d); } else SS("dialogueSeed", ed.value); go("multi"); };
  $$(".gbar [data-n]").forEach(b => b.onclick = () => { S.settings.variants = +b.dataset.n; SS("settings", S.settings); $$(".gbar [data-n]").forEach(x => x.setAttribute("aria-pressed", x === b)); });
  $("#genB").onclick = () => generate(ed.value);
  drawChip(); paint(); schedulePrep(0); renderJobs(); if (S.lastResult.length) showResult(S.lastResult, true);
}
const copyText = (t, m) => navigator.clipboard.writeText(t).then(() => toast(m), () => toast("Хуулж чадсангүй", true));
function paint() { // highlight layer behind the textarea: tags, unsupported tags, search hits
  const ed = $("#ed"), hl = $("#hl"); if (!ed || !hl) return; const ok = new Set([...(S.tags?.tags || []).filter(t => TAG_OK.includes(tagSt(t))).map(t => t.tag), ...(voice(S.voiceId)?.emotions || [])]);
  const q = S.find ? S.find.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") : null;
  hl.innerHTML = ed.value.split(/(\[[^\[\]\n]{1,40}\])/).map((p, i) => i % 2 ? `<mark class="${ok.has(p.slice(1, -1).trim().toLowerCase()) || /^\[(laughter|sigh)\]$/.test(p) ? "" : "bad"}">${esc(p)}</mark>` : q ? p.split(new RegExp(`(${q})`, "gi")).map((x, j) => j % 2 ? `<mark class="hit">${esc(x)}</mark>` : esc(x)).join("") : esc(p)).join("") + "\n"; hl.scrollTop = ed.scrollTop;
}
function schedulePrep(ms = 400) { clearTimeout(prepTimer); prepTimer = setTimeout(prep, ms); }
const prepNow = () => api("/api/text/prepare", { method: "POST", body: { text: $("#ed").value, project_id: S.project || null, engine: engId(), voice_id: S.voiceId || "", language: can("num_step") ? S.settings.language : "mn" } });
async function prep() {
  if (!$("#ed")) return; const t = $("#ed").value;
  try {
    const p = prepLast = await prepNow(); if (!$("#stats") || $("#ed").value !== t) return; const st = p.stats;
    $("#stats").innerHTML = t.trim() ? `<span>${st.words.toLocaleString("mn")} үг</span><span>${st.chars.toLocaleString("mn")} тэмдэгт</span><span>Аудио ойролцоогоор ${fmtT(st.estimated_seconds)}</span><span id="eta0"></span><span class="sp"></span>${p.warnings.length ? `<button class="link small warnlink" id="wb">${p.warnings.length} анхааруулга</button>` : ""}<span>Ноорог хадгалагдсан</span>` : `<span>Бичвэр хоосон байна</span>`;
    if (t.trim() && S.voiceId) api("/api/estimate", { method: "POST", body: { text: t, voice_id: S.voiceId, project_id: S.project || null, settings: { ...S.settings, lufs: S.settings.lufs || null, seed: null, name: null } } }).then(e => { const x = $("#eta0"), n = +S.settings.variants; if (x && $("#ed")?.value === t) { x.textContent = `${e.wait_s > 5 ? `Хүлээх ${span(e.wait_s, e.wait_s)}, ` : ""}Үүсгэхэд ${span(e.low_s * n, e.high_s * n)}`; x.title = BASIS[e.basis] + restText(e); } }).catch(() => { });
    if ($("#wb")) $("#wb").onclick = () => openPop($("#wb"), p.warnings.slice(0, 12).map(w => `<p style="margin-bottom:8px">${esc(w)}</p>`).join(""), "info");
  } catch (e) { if ($("#stats")) $("#stats").innerHTML = `<span style="color:var(--err)">Сервертэй холбогдож чадсангүй: ${esc(e.message)}</span>`; }
}
async function readingDialog() {
  let p; try { p = await prepNow(); } catch (e) { return toast(e.message, true); } const src = $("#ed").value, ch = p.changes.filter(c => c.original && c.replacement);
  const mk = (t, k) => { let o = esc(t); for (const w of [...new Set(ch.map(c => c[k].trim()).filter(x => x.length > 1))].sort((a, b) => b.length - a.length).slice(0, 200)) o = o.replaceAll(esc(w), m => `\u0001${m}\u0002`); return o.replace(/\u0001+/g, "<mark>").replace(/\u0002+/g, "</mark>"); };
  const d = h(`<dialog class="wide-d" aria-label="Уншлагын хувилбар"><div class="row"><h2 style="margin:0">Уншлагын хувилбар</h2><span class="sp"></span><button class="icon-btn" data-x aria-label="Хаах">${I("x", 18)}</button></div><p class="muted">Тоо, огноо, товчлол, гадаад үгийг ингэж уншина. Таны бичвэр өөрчлөгдөхгүй.</p><div class="cmp" style="margin-top:20px"><div><div class="small dim">Таны бичвэр</div><pre>${mk(src, "original")}</pre></div><div><div class="small dim">Уншиж байгаа нь</div><pre>${mk(p.normalized, "replacement")}</pre></div></div>${ch.length ? "" : `<p class="muted" style="margin-top:16px">Өөрчлөх зүйл байсангүй.</p>`}<div class="row" style="margin-top:24px"><a class="btn" data-r="dict" href="#dict">Дуудлага засах</a></div></dialog>`);
  document.body.append(d); d.showModal(); d.onclose = () => d.remove(); d.onclick = e => { if (e.target === d || e.target.closest("[data-x],[data-r]")) d.close(); };
}
const fmtT = s => { s = Math.round(s); const m = Math.floor(s / 60); return m ? `${m} мин ${s % 60} сек` : `${s} сек`; };

async function generate(text, over = {}, when = {}) {
  if (!text.trim()) return toast("Уншуулах бичвэрээ бичнэ үү", true); if (!S.voiceId) return toast("Хоолой сонгоно уу", true);
  const s = { ...S.settings, ...over }, body = { text, voice_id: S.voiceId, project_id: S.project || null, name: s.name || null, variants: +s.variants, speed: +s.speed, num_step: +s.num_step, guidance_scale: +s.guidance_scale, seed: s.seed === "" ? null : +s.seed, sentence_pause_ms: +s.sentence_pause_ms, paragraph_pause_ms: +s.paragraph_pause_ms, volume_db: +s.volume_db, max_chars: +s.max_chars, pace_cps: +s.pace_cps || 0, commercial: !!s.commercial, pitch: +s.pitch || 0, quality: modeOf(s), retakes: +(s.retakes ?? 1), master: s.master || "", ...when, ...(s.lufs ? { lufs: +s.lufs } : {}), ...(can("num_step") ? { temperature: +s.temperature, language: s.language } : {}) };
  const b = $("#genB"); if (b) b.disabled = true;
  if (s.reuse && s.seed === "" && +s.variants === 1 && S.lastResult[0]) { const o = await api("/api/jobs/" + S.lastResult[0]).catch(() => null); if (o && o.voice_id === S.voiceId && o.original_text !== text) body.reuse_from = o.id; } // only parts whose words and settings are the same come back
  try { const r = await api("/api/generate", { method: "POST", body }); usedVoice(S.voiceId); if (when.start) { toast("Хуваарьт орлоо. «Багцаар үүсгэх» хуудсанд харагдана"); return; } S.group = r.ids; r.ids.forEach(id => S.activeJobs.add(id)); SS("activeJobs", [...S.activeJobs]); $("#dock")?.scrollTo(0, 0); renderJobs(); pollStatus(); } catch (e) { if (when.start) throw e; toast(e.message, true); } finally { if (b) b.disabled = false; }
}
let jobTimer;
async function renderJobs() {
  clearTimeout(jobTimer); const dock = $("#dock"); if (!dock) return; let box = $("#jobs"); if (!box) { box = h(`<div id="jobs"></div>`); dock.prepend(box); }
  const js = (await Promise.all([...S.activeJobs].map(id => api("/api/jobs/" + id).catch(() => null)))).filter(Boolean); if (!$("#jobs")) return;
  const live = js.filter(j => j.status !== "done"), cur = live.find(j => j.status === "running") || live[0]; box.hidden = !live.length;
  box.innerHTML = live.map(j => {
    const done = j.chunks.filter(c => c.status === "done"), next = j.chunks.find(c => c.status !== "done"), held = j.status === "paused" && Object.keys(S.hw?.he?.gpu_line?.holds || {}).length && j.error, act = ["queued", "running"].includes(j.status) || held;
    return `<div class="job" style="margin-bottom:14px"><div class="row"><b style="flex:1;font-weight:600;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(j.name)}</b><span class="small muted" style="font-variant-numeric:tabular-nums">${j.status === "running" ? `${done.length} / ${j.chunks.length} хэсэг${j.elapsed_s ? ", " + fmtT(j.elapsed_s) + " өнгөрлөө" : ""}${j.left ? `. Үлдсэн ${span(j.left.low_s, j.left.high_s)}` : ""}` : j.status === "queued" && j.left ? leftText(j.left) : statusMn(j.status)}</span>
      ${act ? `<button class="btn sm" data-cancel="${j.id}">Цуцлах</button>` : `<button class="btn sm primary" data-retry="${j.id}">Үргэлжлүүлэх</button><button class="icon-btn" data-dismiss="${j.id}" aria-label="Жагсаалтаас хасах">${I("x", 16)}</button>`}</div>
      <div class="prog" role="progressbar" aria-valuenow="${Math.round(j.progress * 100)}" aria-valuemin="0" aria-valuemax="100"><i style="width:${j.progress * 100}%"></i></div>${j === cur && j.status === "running" && next ? `<div class="now">${S.hw?.engine?.loaded === false && !done.length ? "Загварыг ачаалж байна, 25 секунд орчим" : "Уншиж байна: " + esc(next.shown || next.text)}</div>` : ""}${j.error ? `<div class="${held ? "warnbox" : "errbox"}">${esc(j.error)}</div>` : ""}</div>`;
  }).join("");
  $$("[data-cancel]", box).forEach(b => b.onclick = async () => { b.disabled = true; await api(`/api/jobs/${b.dataset.cancel}/cancel`, { method: "POST" }); renderJobs(); });
  $$("[data-retry]", box).forEach(b => b.onclick = async () => { await api(`/api/jobs/${b.dataset.retry}/retry`, { method: "POST", body: {} }); renderJobs(); });
  $$("[data-dismiss]", box).forEach(b => b.onclick = () => { S.activeJobs.delete(b.dataset.dismiss); SS("activeJobs", [...S.activeJobs]); renderJobs(); });
  const fin = js.filter(j => j.status === "done").map(j => j.id);
  if (fin.length) { fin.forEach(id => { S.activeJobs.delete(id); }); const g = (S.group || []).filter(id => !S.activeJobs.has(id)); showResult(g.length && fin.some(id => g.includes(id)) ? g : fin); loadSpeed(); }
  SS("activeJobs", [...S.activeJobs]); if (live.some(j => ["queued", "running"].includes(j.status) || j.status === "paused" && j.error)) jobTimer = setTimeout(renderJobs, 900);
}

// ---------------------------------------------------------------- result dock: one player, variants switch at the same moment (A/B)
async function showResult(ids, quiet) {
  const gs = (await Promise.all(ids.map(id => api("/api/jobs/" + id).catch(() => null)))).filter(g => g?.status === "done"), dock = $("#dock"); if (!gs.length || !dock) return;
  S.lastResult = gs.map(g => g.id); SS("lastGroup", S.lastResult); $("#res")?.remove(); const box = h(`<div id="res"></div>`); dock.append(box); let k = 0;
  const draw = at => { const old = box._p; box.innerHTML = ""; const p = box._p = player(gs[k], { onclose: () => { box.remove(); S.lastResult = []; SS("lastGroup", []); }, onchange: () => showResult(S.lastResult) });
    if (gs.length > 1) { const s = h(`<div class="seg" role="group" aria-label="Хувилбар">${gs.map((g, i) => `<button aria-pressed="${i === k}" title="Seed ${g.seed}">${i + 1}</button>`).join("")}</div>`); $$("button", s).forEach((b, i) => b.onclick = () => { const a = box._p._audio; k = i; draw({ t: a.currentTime, play: !a.paused }); }); $(".hd", p).prepend(s); }
    old?._audio.pause(); box.append(p); if (at) { p._audio.addEventListener("loadedmetadata", () => { p._audio.currentTime = Math.min(at.t, p._audio.duration - .05); if (at.play) p._audio.play(); }, { once: true }); } };
  draw(); if (!quiet && !document.hidden && LS("autoplay", false)) box._p._audio.play().catch(() => { });
}
function player(g, opt = {}) {
  const f = S.settings.format, dl = x => `/api/history/${g.id}/audio?fmt=${x}&download=1`, clock = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
  const el = h(`<div class="player"><div class="hd"><b style="flex:1" title="${esc(g.original_text || g.name)}">${esc(g.name)}</b>
      <a class="btn sm" data-dl href="${dl(f)}">${I("dl", 16)} ${f.toUpperCase()} татах</a><button class="icon-btn" data-a="more" aria-label="Аудионы бусад үйлдэл">${I("more", 18)}</button>${opt.onclose ? `<button class="icon-btn" data-a="close" aria-label="Тоглуулагчийг хаах">${I("x", 18)}</button>` : ""}</div>
    <canvas class="wave" tabindex="0" role="slider" aria-label="Аудионы байрлал. Чирвэл давтах хэсэг сонгоно" aria-valuemin="0" aria-valuemax="${g.duration_s}" aria-valuenow="0"></canvas>
    <div class="row wrap"><button class="icon-btn pbtn" data-a="play" title="Тоглуулах (Space)" aria-label="Тоглуулах">${I("play", 20)}</button><button class="icon-btn" data-a="b5" title="5 секунд ухраах" aria-label="5 секунд ухраах">${I("back", 18)}</button><button class="icon-btn" data-a="f5" title="5 секунд урагшлуулах" aria-label="5 секунд урагшлуулах">${I("fwd", 18)}</button>
      <span class="time"><span data-t>0:00</span> / ${clock(g.duration_s)}</span><button class="icon-btn" data-a="loop" title="Давтах" aria-label="Давтах" aria-pressed="false">${I("loop", 18)}</button><span class="sp"></span>
      <button class="icon-btn" data-a="mute" aria-label="Дууг хаах">${I("vol", 18)}</button><input type="range" data-a="vol" min="0" max="1" step="0.02" value="${LS("vol", 1)}" aria-label="Дууны түвшин"><select data-a="rate" aria-label="Сонсох хурд" title="Зөвхөн сонсох хурд. Татах файлд нөлөөлөхгүй">${[0.75, 1, 1.2, 1.3, 1.5, 2].map(r => `<option value="${r}" ${r === 1 ? "selected" : ""}>${r}×</option>`).join("")}</select></div></div>`);
  const a = el._audio = new Audio(`${g.audio_url}?v=${g.updated || 0}`), cv = $("canvas", el), pb = $("[data-a=play]", el); a.preload = "auto"; a.volume = LS("vol", 1); let peaks = null, reg = null, raf = 0;
  api(`/api/history/${g.id}/peaks?n=600`).then(p => { peaks = p; draw(); }).catch(() => { });
  function draw() {
    if (!cv.clientWidth) return; const r = devicePixelRatio, w = cv.width = cv.clientWidth * r, hh = cv.height = cv.clientHeight * r, c = cv.getContext("2d"), css = getComputedStyle(document.documentElement), d = a.duration || g.duration_s, pos = a.currentTime / d;
    if (reg) { c.fillStyle = css.getPropertyValue("--acs"); c.fillRect(reg[0] / d * w, 0, (reg[1] - reg[0]) / d * w, hh); }
    if (peaks) { const n = Math.min(peaks.length, Math.floor(w / (3 * r))), bw = w / n; for (let i = 0; i < n; i++) { const x = Math.max(...peaks.slice(Math.floor(i * peaks.length / n), Math.max(Math.floor(i * peaks.length / n) + 1, Math.floor((i + 1) * peaks.length / n)))) / 100, bh = Math.max(2 * r, x * hh * .84); c.fillStyle = css.getPropertyValue(i / n < pos ? "--ac" : "--bd2"); c.fillRect(i * bw, (hh - bh) / 2, bw * .62, bh); } }
    c.fillStyle = css.getPropertyValue("--tx"); c.fillRect(pos * w, 0, 1.5 * r, hh); $("[data-t]", el).textContent = clock(a.currentTime); cv.setAttribute("aria-valuenow", a.currentTime.toFixed(1));
  }
  const tick = () => { if (reg && a.currentTime >= reg[1]) a.loop || $("[data-a=loop]", el).classList.contains("on") ? a.currentTime = reg[0] : (a.pause(), a.currentTime = reg[0]); draw(); if (!a.paused && el.isConnected) raf = requestAnimationFrame(tick); };
  a.onplay = () => { PV.stop(); if (window._activePlayer && window._activePlayer !== a) window._activePlayer.pause(); window._activePlayer = a; pb.innerHTML = I("pause", 20); pb.setAttribute("aria-label", "Зогсоох"); tick(); }; a.onpause = a.onended = () => { cancelAnimationFrame(raf); pb.innerHTML = I("play", 20); pb.setAttribute("aria-label", "Тоглуулах"); draw(); }; a.onloadedmetadata = a.onseeked = draw;
  a.onerror = () => toast("Аудио файл олдсонгүй. Түүхээс дахин үүсгэнэ үү.", true);
  const at = e => Math.max(0, Math.min(1, (e.clientX - cv.getBoundingClientRect().left) / cv.clientWidth)) * (a.duration || g.duration_s); let x0 = null;
  cv.onpointerdown = e => { x0 = at(e); cv.setPointerCapture(e.pointerId); }; cv.onpointermove = e => { if (x0 == null) return; const t = at(e); if (Math.abs(t - x0) > .15) { reg = [Math.min(x0, t), Math.max(x0, t)]; draw(); } }; cv.onpointerup = e => { const t = at(e); if (x0 != null && Math.abs(t - x0) <= .15) { reg = null; a.currentTime = t; } else if (reg) a.currentTime = reg[0]; x0 = null; el._region = reg; opt.onregion?.(reg); draw(); };
  cv.onkeydown = e => { const s = { ArrowRight: 5, ArrowLeft: -5 }[e.key]; if (s) { e.preventDefault(); e.stopPropagation(); a.currentTime += s; } };
  const act = { play: () => a.paused ? a.play().catch(() => { }) : a.pause(), b5: () => a.currentTime -= 5, f5: () => a.currentTime += 5, loop: e => { const on = e.currentTarget.classList.toggle("on"); a.loop = on && !reg; e.currentTarget.setAttribute("aria-pressed", on); }, mute: e => { a.muted = !a.muted; e.currentTarget.classList.toggle("on", a.muted); e.currentTarget.innerHTML = I(a.muted ? "mute" : "vol", 18); }, close: () => { a.pause(); opt.onclose(); }, more: e => playerMenu(e.currentTarget, g, opt) };
  $$("button[data-a]", el).forEach(b => b.onclick = e => act[b.dataset.a](e)); $("[data-a=rate]", el).onchange = e => { a.playbackRate = +e.target.value; a.preservesPitch = true; }; $("[data-a=vol]", el).oninput = e => { a.volume = +e.target.value; a.muted = false; SS("vol", a.volume); };
  new ResizeObserver(draw).observe(cv); window._activePlayer = window._activePlayer || a; return el;
}
function playerMenu(btn, g, opt) {
  const gen = ["omnivoice", "vits_mn", "mixed"].includes(g.engine), dl = x => `/api/history/${g.id}/audio?fmt=${x}&download=1`;
  const m = openPop(btn, `${["wav", "mp3", "flac"].filter(x => x !== S.settings.format).map(x => `<a href="${dl(x)}">${I("dl", 16)} ${x.toUpperCase()} татах</a>`).join("")}<a href="${dl("wav")}&rate=48000">${I("dl", 16)} WAV 48 кГц, видеонд</a><button data-m="name">${I("edit", 16)} Нэр солих</button><button data-m="proj">${I("folder", 16)} Төсөлд хадгалах</button><button data-m="edit">${I("cut", 16)} Засварлагчаар нээх</button>${gen ? `<button data-m="tl">${I("wave", 16)} Хэсэгчлэн засах</button><button data-m="sub">${I("sub", 16)} Хадмал гаргах</button><button data-m="again">${I("refresh", 16)} Өөрөөр дахин үүсгэх</button>` : ""}<button data-m="del" class="danger">${I("trash", 16)} Устгах</button>`, "menu"); if (!m) return;
  const run = { name: async () => { const n = prompt("Аудионы нэр", g.name); if (n?.trim()) { await api("/api/history/" + g.id, { method: "PATCH", body: { name: n.trim().slice(0, 120) } }); opt.onchange?.(); } }, edit: () => { SS("editSel", g.id); go("editor"); }, sub: () => { SS("subSel", g.id); go("subs"); }, tl: () => { SS("tlSel", g.id); go("timeline"); },
    again: async () => { await api(`/api/jobs/${g.id}/retry`, { method: "POST", body: { chunks: g.chunks.map(c => c.idx) } }); S.activeJobs.add(g.id); S.group = [g.id]; SS("activeJobs", [...S.activeJobs]); S.route === "studio" ? renderJobs() : toast("Дахин үүсгэж байна"); },
    proj: () => { const ps = S.projects || []; if (!ps.length) return toast("Эхлээд «Миний төслүүд» хэсэгт төсөл үүсгэнэ үү", true); setTimeout(() => { const q = openPop(btn, ps.map(p => `<button data-p="${p.id}">${I("folder", 16)} ${esc(p.name)}</button>`).join(""), "menu"); if (q) $$("[data-p]", q).forEach(b => b.onclick = async () => { await api("/api/history/" + g.id, { method: "PATCH", body: { project_id: b.dataset.p } }); toast("Төсөлд хадгаллаа"); }); }); },
    del: async () => { if (confirm("Энэ аудиог устгах уу? Буцаах боломжгүй.")) { await api("/api/history/delete", { method: "POST", body: { ids: [g.id] } }); opt.onclose?.(); opt.onchange?.(); toast("Устгалаа"); } } };
  $$("[data-m]", m).forEach(b => b.onclick = () => run[b.dataset.m]()?.catch?.(e => toast(e.message, true)));
}
document.addEventListener("keydown", e => {
  if (e.key === "Escape") { closePop(true); document.body.classList.remove("nav-open"); } if (e.target.matches("input,textarea,select,button,a,[contenteditable],canvas") || $("dialog[open]")) return; const a = window._activePlayer; if (!a) return;
  if (e.code === "Space") { e.preventDefault(); a.paused ? a.play() : a.pause(); } if (e.key === "ArrowRight") a.currentTime += 5; if (e.key === "ArrowLeft") a.currentTime -= 5;
});

// ---------------------------------------------------------------- emotion tags
async function tagPicker(ed, anchor) {
  S.tags = S.tags || await api("/api/tags"); const L = S.tags.status_labels, works = t => TAG_OK.includes(tagSt(t)) || (voice(S.voiceId)?.emotions || []).includes(t.tag);
  const el = openPop(anchor, `<div style="padding:12px 12px 8px"><input type="search" placeholder="Өнгө аяс хайх" aria-label="Өнгө аяс хайх"><div class="row wrap" style="margin-top:10px"><select aria-label="Ангилал" style="flex:1;width:auto"><option value="">Бүх ангилал</option><option value="_fav">Дуртай</option><option value="_rec">Сүүлд хэрэглэсэн</option>${Object.entries(S.tags.categories).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join("")}</select><label class="row small"><input type="checkbox" ${LS("tagAll", false) ? "" : "checked"}> Зөвхөн ажилладаг</label></div></div><div class="list"></div>`); if (!el) return;
  const inp = $("input[type=search]", el), sel = $("select", el), only = $("input[type=checkbox]", el), list = $(".list", el);
  const short = { native: "Загвар дэмждэг", post_processing: "Завсар нэмнэ", experimental: "Туршилтын", reference: "Дэмжихгүй", separate_sfx: "Дууны эффект хэрэгтэй", unsupported: "Дэмжихгүй" };
  const draw = () => {
    const q = inp.value.trim().toLowerCase(), fav = LS("tagFav", []), rec = LS("tagRec", []); let ts = S.tags.tags.filter(t => (!only.checked || works(t)) && (!q || (t.tag + " " + t.description).toLowerCase().includes(q)));
    if (sel.value === "_fav") ts = ts.filter(t => fav.includes(t.tag)); else if (sel.value === "_rec") ts = rec.map(r => ts.find(t => t.tag === r)).filter(Boolean); else if (sel.value) ts = ts.filter(t => t.category === sel.value);
    list.innerHTML = ts.map(t => `<div class="row"><button class="tag-item" data-tag="${esc(t.tag)}" title="${esc(L[tagSt(t)])}"><span style="flex:1">${esc(t.tag)}${t.description !== t.tag ? `<span class="small dim"> ${esc(t.description)}</span>` : ""}</span><span class="st ${tagSt(t)}">${short[tagSt(t)]}</span></button>${works(t) ? `<button class="icon-btn" data-hear="${esc(t.tag)}" aria-label="${esc(t.tag)}, жишээг сонсох" title="Жишээг сонсох">${I("play", 16)}</button>` : ""}<button class="icon-btn ${fav.includes(t.tag) ? "on" : ""}" data-fav="${esc(t.tag)}" aria-label="Дуртайд нэмэх">${I("star", 16)}</button></div>`).join("") || `<p class="empty">Олдсонгүй.${only.checked ? " «Зөвхөн ажилладаг» шүүлтийг болиод үзээрэй." : ""}</p>`;
    $$("[data-tag]", list).forEach(b => b.onclick = () => { SS("tagRec", [b.dataset.tag, ...rec.filter(x => x !== b.dataset.tag)].slice(0, 12)); closePop(); insertAt(ed, `[${b.dataset.tag}] `); });
    $$("[data-hear]", list).forEach(b => b.onclick = () => hearTag(b.dataset.hear, b));
    $$("[data-fav]", list).forEach(b => b.onclick = () => { SS("tagFav", fav.includes(b.dataset.fav) ? fav.filter(x => x !== b.dataset.fav) : [...fav, b.dataset.fav]); draw(); });
  };
  inp.oninput = sel.onchange = draw; only.onchange = () => { SS("tagAll", !only.checked); draw(); }; draw(); inp.focus();
}
function insertAt(ed, s) { const a = ed.selectionStart, b = ed.selectionEnd, v = ed.value.slice(0, a) + s + ed.value.slice(b); if (ed.id === "ed") S.setText(v); else { ed.value = v; ed.dispatchEvent(new Event("input")); } ed.focus(); ed.setSelectionRange(a + s.length, a + s.length); }

// ---------------------------------------------------------------- voice library
async function voicesPage(full) {
  if (!full && LS("cdTab", "listen") !== "all") return cardsPage(); setRight(null); await loadVoices(); if (S.route !== "voices") return; const f = { q: "", g: "", c: "", k: "", fav: false, com: false, rec: false, e: "", l: "", u: "", t: "", sec: "main", view: LS("vview", "grid"), ...LS("vfilter", {}) };
  const all = S.voicesAll, base = v => v.voice_role === "identity" || ["cloned", "trained"].includes(v.kind) || !v.identity_id, sib = v => S.voices.filter(x => x.identity_id && x.identity_id === v.identity_id && x.id !== v.id);
  const ids = new Set(S.voices.filter(v => v.identity_id).map(v => v.identity_id)).size, cats = [...new Set(S.voices.flatMap(v => v.categories))].sort();
  $("#page").innerHTML = `<div class="lhead"><div><h2>Хоолойн сан</h2><p class="muted">${ids} ялгаатай хоолой, ${S.voices.filter(v => v.voice_role === "style_preset").length} төстэй хувилбар</p></div><span class="sp"></span><a class="btn" data-r="design" href="#design">Хоолой бүтээх</a><a class="btn primary" data-r="clone" href="#clone">Хоолой нэмэх</a></div>
    <div class="tabs" id="cdt2" role="tablist" style="margin-bottom:14px">${[["listen", "Сонсож үнэлэх"], ["best", "Шилдэг хоолой"], ["all", "Бүх хоолой"]].map(([k, l]) => `<button role="tab" data-t="${k}" class="${k === "all" ? "on" : ""}" aria-selected="${k === "all"}">${l}</button>`).join("")}</div>
    <div class="filters"><input type="search" class="search" id="vq" placeholder="Нэр, ангиллаар хайх" aria-label="Хоолой хайх" value="${esc(f.q)}"><div class="seg" id="vg" role="group" aria-label="Хүйс">${[["", "Бүгд"], ["эрэгтэй", "Эрэгтэй"], ["эмэгтэй", "Эмэгтэй"]].map(([k, l]) => `<button data-v="${k}">${l}</button>`).join("")}</div>
      <select id="vc" aria-label="Ангилал"><option value="">Бүх ангилал</option>${cats.map(c => `<option>${esc(c)}</option>`).join("")}</select><select id="vk" aria-label="Гарал"><option value="">Бүх гарал</option><option value="native">Монгол яригч</option><option value="donated">Хандивласан</option><option value="designed">Синтетик</option><option value="cloned">Миний хоолой</option><option value="trained">Миний сургасан</option></select>
      <button class="btn" id="vf">${I("star", 16)} Дуртай</button><button class="btn" id="vrec">${I("hist", 16)} Сүүлд ашигласан</button><button class="btn" id="vcom">Арилжаанд</button><button class="btn" id="vmf" aria-expanded="false">Бусад шүүлтүүр</button></div>
      <div class="filters more"><select id="vu" aria-label="Зориулалтаар санал болгох"><option value="">Юунд ашиглах вэ?</option>${Object.keys(USES).map(u => `<option>${u}</option>`).join("")}</select><select id="vt" aria-label="Дууны өнгө"><option value="">Бүх өнгө</option>${Object.keys(TONES).map(u => `<option>${u}</option>`).join("")}</select><select id="ve" aria-label="Загвар"><option value="">Бүх загвар</option><option value="omnivoice">OmniVoice</option><option value="vits_mn">Монгол VITS</option></select><select id="vl" aria-label="Унших хэл"><option value="">Бүх хэл</option>${Object.entries(LANGS).map(([k, l]) => `<option value="${k}">${l}</option>`).join("")}</select></div>
    <div class="row" style="border-bottom:1px solid var(--bd);margin-bottom:16px"><div class="tabs" id="vs" role="tablist" style="border:0;overflow-x:auto;overflow-y:hidden"></div><span class="sp"></span><div class="seg" id="vv" role="group" aria-label="Харагдац"><button data-v="grid" aria-label="Картаар" title="Картаар">${I("grid", 16)}</button><button data-v="list" aria-label="Жагсаалтаар" title="Жагсаалтаар">${I("batch", 16)}</button></div></div>
    <div id="vout"></div><p class="small dim" style="margin-top:24px;max-width:75ch">Хандивласан хоолойг насанд хүрэгчид өөрсдөө нээлттэй нөхцөлөөр өгсөн. Синтетик нь бодит хүнийх биш. «Монгол яригч»-ийн загвар нээлттэй лицензтэй ч сургалтын бичлэгийг нь зохиогч албан ёсоор зарлаагүй тул арилжаанд ашиглахын өмнө шалгана. Бусад хоолой OmniVoice загвараар ярьдаг тул арилжаанд болохгүй.</p>`;
  $$("#cdt2 [data-t]").forEach(b => b.onclick = () => { if (b.dataset.t !== "all") { SS("cdTab", b.dataset.t); cardsPage(b.dataset.t); } });
  const draw = () => {
    SS("vfilter", { ...f, q: "" }); $$("#vg button").forEach(b => b.setAttribute("aria-pressed", b.dataset.v === f.g)); $$("#vv button").forEach(b => b.setAttribute("aria-pressed", b.dataset.v === f.view)); $("#vf").classList.toggle("on", f.fav); $("#vcom").classList.toggle("on", f.com || !!S.settings.commercial); $("#vrec").classList.toggle("on", f.rec); for (const [i, k] of [["#vu", "u"], ["#vt", "t"], ["#ve", "e"], ["#vl", "l"]]) $(i).value = f[k]; $("#vcom").disabled = !!S.settings.commercial; $("#vc").value = f.c; $("#vk").value = f.k;
    const secs = { main: v => v.verification !== "quarantined" && base(v) && (v.verification === "verified" || ["cloned", "trained"].includes(v.kind)), preset: v => v.verification === "verified" && !base(v), exp: v => v.verification === "unverified" && !["cloned", "trained"].includes(v.kind), bad: v => v.verification === "quarantined" }; if (!secs[f.sec]) f.sec = "main"; const sec = secs[f.sec], q = f.q.toLowerCase();
    $("#vs").innerHTML = [["main", "Үндсэн сан"], ["preset", "Төстэй хувилбар"], ["exp", "Шалгаагүй"], ["bad", "Шалгалтад тэнцээгүй"]].map(([k, l]) => [k, l, all.filter(secs[k]).length]).filter(x => x[2] || x[0] === f.sec).map(([k, l, n]) => `<button role="tab" data-v="${k}" class="${f.sec === k ? "on" : ""}" aria-selected="${f.sec === k}">${l} <span class="dim">${n}</span></button>`).join(""); $$("#vs button").forEach(b => b.onclick = () => { f.sec = b.dataset.v; draw(); });
    const vs = all.filter(v => sec(v) && (!f.g || v.gender === f.g) && (!f.c || v.categories.includes(f.c)) && (!f.k || v.kind === f.k) && (!f.fav || v.favorite) && (!f.com || v.rights !== "non_commercial") && (!S.settings.commercial || v.sellable) && (!f.rec || recents().includes(v.id)) && (!f.e || v.engine === f.e) && (!f.l || f.l === "mn" || v.engine === "omnivoice") && (!f.t || TONES[f.t](v)) && (!f.u || fits(v, f.u)) && (!q || (v.name_mn + " " + v.description + " " + v.categories.join(" ")).toLowerCase().includes(q))).sort((a, b) => (f.u ? fits(b, f.u).score - fits(a, f.u).score : 0) || (f.rec ? recents().indexOf(a.id) - recents().indexOf(b.id) : 0) || b.favorite - a.favorite || (a.kind === "cloned" ? -1 : 0) - (b.kind === "cloned" ? -1 : 0) || a.name_mn.localeCompare(b.name_mn, "mn", { numeric: true }));
    $("#vout").innerHTML = `<div class="row" style="margin-bottom:12px"><span class="small muted" role="status">${vs.length} хоолой</span>${f.u ? `<span class="small dim">Хэмжсэн дууны өндөр, дуудлагын оноогоор эрэмбэлсэн</span>` : ""}${f.q || f.g || f.c || f.k || f.fav || f.com || f.rec || f.e || f.l || f.u || f.t ? `<button class="link small" id="vclr">Шүүлтүүр цэвэрлэх</button>` : ""}</div>` + (vs.length ? `<div class="${f.view === "grid" ? "vgrid" : "vlist"}">${vs.map(v => { const n = sib(v).length; return `<div class="vcard ${v.id === S.voiceId ? "sel" : ""}" data-id="${v.id}"><div class="id">${voicePrint(v, 48)}<div style="min-width:0;flex:1"><button class="nm">${esc(v.name_mn)}</button><div class="small muted">${KIND[v.kind]}${n && f.sec === "main" ? `, ${n} хувилбар` : ""}</div></div>${f.view === "grid" ? `<button class="icon-btn ${v.favorite ? "on" : ""}" data-fav aria-label="Дуртайд нэмэх" aria-pressed="${v.favorite}">${I("star", 18)}</button>` : ""}</div>
      <div class="tags">${[v.gender, ...v.categories].filter(Boolean).slice(0, 2).map(c => `<span class="chip">${esc(c)}</span>`).join("")}${rightsBadge(v)}</div>${f.u ? `<div class="small muted">${fits(v, f.u).why}</div>` : ""}${miniWave(v.peaks)}
      <div class="row">${v.preview_url ? `<button class="btn sm" data-pv>${I("play", 16)} Сонсох</button>` : ""}<span class="sp"></span>${f.view === "list" ? `<button class="icon-btn ${v.favorite ? "on" : ""}" data-fav aria-label="Дуртайд нэмэх" aria-pressed="${v.favorite}">${I("star", 18)}</button>` : ""}<button class="icon-btn ${cmpSet().includes(v.id) ? "on" : ""}" data-cmp aria-label="Харьцуулахаар сонгох" title="Харьцуулахаар сонгох" aria-pressed="${cmpSet().includes(v.id)}">${I("copy", 16)}</button><button class="icon-btn" data-more aria-label="Дэлгэрэнгүй">${I("more", 18)}</button><button class="btn sm ${v.id === S.voiceId ? "on" : ""}" data-sel ${v.verification === "quarantined" ? "disabled" : ""}>${v.id === S.voiceId ? "Сонгосон" : "Сонгох"}</button></div></div>`; }).join("")}</div>` : `<div class="empty"><p>${f.com ? "Ийм хоолой арилжаанд нээлттэй сангаас олдсонгүй." : "Тохирох хоолой олдсонгүй."}</p></div>`);
    if ($("#vclr")) $("#vclr").onclick = () => { Object.assign(f, { q: "", g: "", c: "", k: "", fav: false, com: false, rec: false, e: "", l: "", u: "", t: "" }); $("#vq").value = ""; draw(); };
    $$(".vcard", $("#vout")).forEach(c => { const v = all.find(x => x.id === c.dataset.id), w = $(".mini", c), b = $("[data-pv]", c); if (b) b.onclick = () => PV.toggle(v.preview_url, b, w); if (w) w.onclick = e => PV.toggle(v.preview_url, b, w, e.offsetX / w.clientWidth); $(".nm", c).onclick = $("[data-more]", c).onclick = () => voiceDrawer(v, sib(v), draw); $("[data-fav]", c).onclick = async e => { v.favorite = !v.favorite; e.currentTarget.classList.toggle("on", v.favorite); await api("/api/voices/" + v.id, { method: "PATCH", body: { favorite: v.favorite } }); };
      $("[data-cmp]", c).onclick = e => { toggleCompare(v.id); const on = cmpSet().includes(v.id); e.currentTarget.classList.toggle("on", on); e.currentTarget.setAttribute("aria-pressed", on); };
      $("[data-sel]", c).onclick = () => { S.voiceId = v.id; SS("voiceId", v.id); usedVoice(v.id); PV.stop(); toast(`${v.name_mn} сонгогдлоо`); draw(); }; });
  };
  let t; $("#vq").oninput = e => { clearTimeout(t); t = setTimeout(() => { f.q = e.target.value.trim(); draw(); }, 150); }; $$("#vg button").forEach(b => b.onclick = () => { f.g = b.dataset.v; draw(); }); $$("#vv button").forEach(b => b.onclick = () => { f.view = b.dataset.v; SS("vview", f.view); draw(); });
  $("#vc").onchange = e => { f.c = e.target.value; draw(); }; $("#vk").onchange = e => { f.k = e.target.value; draw(); }; $("#vf").onclick = () => { f.fav = !f.fav; draw(); }; $("#vcom").onclick = () => { f.com = !f.com; draw(); }; $("#vrec").onclick = () => { f.rec = !f.rec; draw(); }; for (const [i, k] of [["#vu", "u"], ["#vt", "t"], ["#ve", "e"], ["#vl", "l"]]) $(i).onchange = e => { f[k] = e.target.value; draw(); };
  $("#vmf").onclick = e => { const o = $("#page").classList.toggle("fopen"); e.currentTarget.setAttribute("aria-expanded", o); };
  const onCmp = () => { if (!$("#vout")) return document.removeEventListener("cmpchange", onCmp); draw(); }; document.addEventListener("cmpchange", onCmp); draw(); compareTray();
}
function voiceDrawer(v, sibs, redraw) {
  PV.stop(); const dash = x => x ?? "Хэмжээгүй", status = { verified: "Шалгалт давсан", quarantined: "Шалгалтад тэнцээгүй", unverified: "Шалгаагүй" }[v.verification];
  const d = h(`<dialog class="drawer" aria-label="${esc(v.name_mn)}"><div class="row" style="align-items:flex-start">${voicePrint(v, 72)}<div style="flex:1;min-width:0;padding-left:8px"><h2 style="margin:0">${esc(v.name_mn)}</h2><p class="muted">${esc([v.gender, ...v.categories].filter(Boolean).join(", "))}</p></div><button class="icon-btn" data-x aria-label="Хаах">${I("x", 18)}</button></div>
    <p style="margin:20px 0 12px">${esc(v.description)}</p>${miniWave(v.peaks).replace('class="mini"', 'class="mini" style="height:64px"')}<div class="row wrap" style="margin:12px 0">${v.preview_url ? `<button class="btn" data-pv>${I("play", 16)} Сонсох</button>` : ""}<button class="btn primary" data-use ${v.verification === "quarantined" ? "disabled" : ""}>Студид ашиглах</button></div>
    <h3>Өөр өгүүлбэрээр сонсох</h3><div class="row"><input type="text" id="vt" maxlength="200" value="Тэр орой хотын гудамжаар бороо асгарч, гэрлүүд нэг нэгээрээ унтарч эхлэв." aria-label="Туршилтын өгүүлбэр"><button class="btn" id="vtry">Уншуулах</button></div><div class="samples" id="vsam" style="margin-top:10px"></div>
    <h3>Өөр хоолойтой харьцуулах</h3><div class="row"><button class="btn" id="vcmp">Хоолой сонгох</button><div class="samples" id="vcout"></div></div>
    ${sibs.length ? `<h3>Төстэй хувилбар (${sibs.length})</h3><div class="samples">${sibs.slice(0, 40).map((x, i) => `<div>${playBtn()}<span style="flex:1">${esc(x.name_mn)}</span><button class="btn sm ghost" data-s="${i}">Ашиглах</button></div>`).join("")}</div>` : ""}
    <h3>Мэдээлэл</h3><div class="pop info" style="position:static;width:auto;box-shadow:none;max-height:none;background:none;border:0;padding:0"><dl><dt>Төлөв</dt><dd>${status}</dd><dt>Өнгө аяс</dt><dd>${engId(v) === "vits_mn" ? "Хурд, завсар, эффект" : ["Шивнээ, инээд, санаа алдах, хурд, завсар, эффект", ...(v.emotions || [])].join(", ")}</dd><dt>Загвар</dt><dd>${esc(engineOf(v)?.name || v.engine)}</dd><dt>Гарал</dt><dd>${KIND[v.kind] || ""}</dd><dt>Зөвшөөрөл</dt><dd>${{ synthetic: "Бодит хүнийх биш", common_voice_cc0: "Common Voice, CC0 хандив", recorded_for_voice_cloning: "Хоолой хувилах судалгаанд зориулж бичүүлсэн, CC BY 4.0", own: "Миний өөрийн хоолой", owner_permission: "Эзэн нь зөвшөөрсөн" }[v.consent] || "CC0 хандив, насанд хүрэгч"}</dd><dt>Сүүлд шалгасан</dt><dd>${v.verified_at ? new Date(v.verified_at * 1000).toLocaleDateString("sv") : "Тэмдэглээгүй"}</dd><dt>Арилжааны хэрэглээ</dt><dd>${{ cleared: "Болно", review_required: "Ашиглахын өмнө эрхийг нь шалгана", non_commercial: "Болохгүй" }[v.rights]}</dd><dt>Лиценз</dt><dd>${esc(v.license)}</dd></dl>
    <details style="margin-top:12px"><summary class="muted" style="cursor:pointer">Техникийн мэдээлэл</summary><dl style="margin-top:10px"><dt>Дуудлагын оноо</dt><dd>${dash(v.quality_score)}</dd><dt>Тогтвортой байдал</dt><dd>${dash(v.embedding_sim)}</dd><dt>Identity</dt><dd>${esc(v.identity_id || "Тогтоогоогүй")}</dd><dt>ID</dt><dd>${esc(v.id)}</dd><dt>Seed</dt><dd>${v.seed ?? "Байхгүй"}</dd>${v.engine_voice ? `<dt>Яригчийн дугаар</dt><dd>${esc(v.engine_voice)}</dd>` : ""}<dt>Эх сурвалж</dt><dd style="overflow-wrap:anywhere">${esc(v.source || "")}</dd></dl></details></div>
    ${["cloned", "trained"].includes(v.kind) ? `<div id="vemo"></div>` : ""}${v.preview_url ? `<div class="row wrap" style="margin-top:28px"><button class="btn sm" id="vren">Мэдээлэл засах</button>${S.project ? `<button class="btn sm" id="vprj">Төслийн анхдагч хоолой болгох</button>` : ""}<button class="btn sm ghost" id="vdel" style="color:var(--err)">Сангаас устгах</button></div>` : ""}</dialog>`);
  document.body.append(d); d.showModal(); d.onclose = () => { PV.stop(); d.remove(); }; d.onclick = e => { if (e.target === d) d.close(); }; $("[data-x]", d).onclick = () => d.close();
  const w = $(".mini", d), b = $("[data-pv]", d); if (b) b.onclick = () => PV.toggle(v.preview_url, b, w); const use = x => { S.voiceId = x.id; SS("voiceId", x.id); d.close(); go("studio"); }; $("[data-use]", d).onclick = () => use(v);
  $$("[data-s]", d).forEach(x => { const o = sibs[+x.dataset.s]; x.onclick = () => use(o); const pb = $("[data-pv]", x.parentElement); pb.onclick = () => PV.toggle(o.preview_url, pb); });
  $("#vcmp").onclick = () => { const s = h(`<select aria-label="Харьцуулах хоолой">${S.voices.filter(x => x.voice_role === "identity" && x.id !== v.id).map(x => `<option value="${x.id}">${esc(x.name_mn)}</option>`).join("")}</select>`), two = h(`<div>${playBtn("Энэ хоолойг сонсох")}<span>Энэ</span>${playBtn("Нөгөөг сонсох")}<span>Нөгөө</span></div>`), [x, y] = $$("[data-pv]", two); $("#vcmp").replaceWith(s); $("#vcout").append(two); x.onclick = () => PV.toggle(v.preview_url, x); y.onclick = () => PV.toggle(voice(s.value).preview_url, y); };
  $("#vtry").onclick = async () => { const text = $("#vt").value.trim(); if (!text) return; const row = h(`<div class="muted">Үүсгэж байна…</div>`); $("#vsam").prepend(row); try { const { ids } = await api("/api/generate", { method: "POST", body: { text, voice_id: v.id, name: "Туршилт: " + v.name_mn } }); const wait = async () => { if (!d.isConnected) return; const j = await api("/api/jobs/" + ids[0]); if (j.status === "done") { row.className = ""; row.innerHTML = playBtn() + `<span style="flex:1">${esc(text)}</span>`; $("button", row).onclick = e => PV.toggle(j.audio_url, e.currentTarget); $("button", row).click(); } else if (j.status === "failed") row.textContent = j.error; else setTimeout(wait, 800); }; wait(); } catch (e) { row.textContent = e.message; } };
  if ($("#vren")) { $("#vren").onclick = () => editVoice(v, () => { d.close(); voicesPage(); }); if ($("#vemo")) emotionBox($("#vemo"), v); if ($("#vprj")) $("#vprj").onclick = async () => { const p = (S.projects || []).find(x => x.id === S.project), cur = JSON.parse(p?.settings || "{}"); try { await api(`/api/projects/${S.project}/defaults`, { method: "PUT", body: { settings: { ...cur, voice_id: v.id } } }); await loadProjects(); toast(`${p.name}: анхдагч хоолой ${v.name_mn}`); } catch (e) { toast(e.message, true); } }; $("#vdel").onclick = async () => { if (confirm(`${v.name_mn} хоолойг сангаас устгах уу? Буцаах боломжгүй.`)) { try { await api("/api/voices/" + v.id, { method: "DELETE" }); d.close(); voicesPage(); } catch (e) { toast(e.message, true); } } }; }
}

