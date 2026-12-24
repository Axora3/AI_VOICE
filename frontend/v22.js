"use strict";
// V2.2: choosing among many voices, comparison, voice details, downloads, rights, multitrack, narration workspace, training workshop.

// ---------------------------------------------------------------- narration styles: every one shows exactly what it changes
const STYLE = (speed, sp, pp, pitch = 0, temperature = 5) => ({ speed, sentence_pause_ms: sp, paragraph_pause_ms: pp, pitch, temperature });
Object.assign(PRESETS, {
  "Байгалийн": STYLE(.9, 250, 700), "Аудио ном": STYLE(.88, 320, 900), "Мэдээ": STYLE(1, 200, 600, 0, 3), "Сургалт": STYLE(.9, 300, 800, 0, 3), "Зар сурталчилгаа": STYLE(1.05, 150, 400, .5, 6), "Подкаст": STYLE(.95, 220, 600, 0, 6),
  "Кино өгүүлэмж": STYLE(.85, 400, 1200, -1), "Манхва тойм": STYLE(1.05, 180, 500, 0, 6), "Дүрийн яриа": STYLE(.95, 250, 600, 0, 7), "Тайван үлгэр": STYLE(.85, 350, 1000, 0, 4),
  "Нууцлаг": STYLE(.82, 450, 1300, -1.5, 5), "Түгшүүртэй": STYLE(.92, 520, 1100, -1, 6), "Эрч хүчтэй тойм": STYLE(1.12, 140, 380, .5, 7), "Баримтат кино": STYLE(.88, 330, 900, -.5, 3),
  "Сэтгэл хөдөлгөм яриа": STYLE(.88, 380, 900, 0, 8), "Оргил төгсгөл": STYLE(.8, 600, 1600, -1, 6),
});
const sec = ms => (ms / 1000).toFixed(2), signed = x => (x > 0 ? "+" : "") + x;
const styleLine = s => `Хурд ${(+s.speed).toFixed(2)}×. Хэсэг хооронд ${sec(s.sentence_pause_ms)} с, догол мөрт ${sec(s.paragraph_pause_ms)} с${+s.pitch ? `. Өндөр ${signed(s.pitch)}` : ""}${can("num_step") && +s.temperature !== 5 ? `. Хувиралт ${s.temperature}` : ""}`;
const favStyles = () => LS("favStyles", []), styleOptions = cur => [...Object.keys(PRESETS)].sort((a, b) => favStyles().includes(b) - favStyles().includes(a)).map(p => `<option value="${p}" ${cur === p ? "selected" : ""}>${favStyles().includes(p) ? "★ " : ""}${p}</option>`).join("");
const LANGS = { mn: "Монгол", en: "Англи", ru: "Орос", ko: "Солонгос", ja: "Япон", zh: "Хятад" };

// ---------------------------------------------------------------- commercial rights
const RIGHT = { cleared: ["okc", "Арилжаанд болно"], review_required: ["nc", "Эрхийг шалгах"], non_commercial: ["nc", "Арилжааны бус"] };
const rightsBadge = v => `<span class="${RIGHT[v.rights][0]}">${v.rights === "review_required" && v.sellable ? "Та зөвшөөрсөн" : RIGHT[v.rights][1]}</span>`;
async function askRights() {
  const r = await api("/api/rights"), d = h(`<dialog class="ask" aria-label="Арилжааны эрх"><h2>Арилжааны эрх бүрэн баталгаажаагүй</h2><p>${esc(r.open_point)}</p><p>Энэ нь хуулийн зөвлөгөө биш. Орлоготой төсөлд ашиглахын өмнө зохиогчоос нь бичгээр лавлах эсвэл хуульчаас асуухыг зөвлөж байна.</p>
    <label class="row" style="margin:16px 0"><input type="checkbox" id="rack"> Үүнийг ойлгосон, эрсдэлийг өөрөө хариуцна</label><div class="row"><span class="sp"></span><button class="btn" data-x>Болих</button><button class="btn primary" id="rgo" disabled>Арилжааны горим асаах</button></div></dialog>`);
  document.body.append(d); d.showModal(); d.onclose = () => d.remove(); $("[data-x]", d).onclick = () => d.close(); $("#rack", d).onchange = e => $("#rgo", d).disabled = !e.target.checked;
  $("#rgo", d).onclick = async () => { await api("/api/prefs", { method: "PUT", body: { acknowledge_rights: true } }); d.close(); await loadVoices(); setMode(true); };
}

// ---------------------------------------------------------------- finding a voice
const USES = { // ranges are the measured fundamental frequency in Hz, [low voice, high voice]
  "Аудио ном": [[90, 135], [165, 210]], "Үлгэр": [[78, 120], [160, 200]], "Подкаст": [[105, 150], [175, 220]], "Манхва тойм": [[110, 165], [190, 260]], "Мэдээ": [[100, 140], [180, 215]], "Дүрийн яриа": [[60, 95], [205, 320]],
};
const TONES = { "Гүн": v => v.f0 && (v.f0 < 105 || v.f0 >= 165 && v.f0 < 180), "Зөөлөн": v => v.categories.includes("Зөөлөн хоолой") || v.f0 >= 165 && v.f0 < 195, "Эрч хүчтэй": v => v.categories.includes("Эрч хүчтэй") || v.f0 >= 195 || v.f0 >= 140 && v.f0 < 165, "Тайван": v => v.f0 && v.f0 >= 85 && v.f0 < 130, "Өгүүлэгч": v => v.categories.some(c => ["Өгүүлэгч", "Үлгэр", "Аудио ном"].includes(c)) };
function fits(v, use) { // null: not measured, so not recommended rather than guessed
  if (!v.f0 || v.quality_score == null) return v.categories.includes(use) || v.use_cases?.includes(use) ? { score: 50, why: "Ангиллаар нь" } : null; const [a, b] = USES[use][v.f0 < 165 ? 0 : 1]; if (v.f0 < a || v.f0 > b) return null;
  return { score: v.quality_score - Math.abs(v.f0 - (a + b) / 2) / 5, why: `Дуудлага ${Math.round(v.quality_score)}%, дууны өндөр ${Math.round(v.f0)} Гц` };
}
const recents = () => LS("vrec", []), usedVoice = id => SS("vrec", [id, ...recents().filter(x => x !== id)].slice(0, 12));

// ---------------------------------------------------------------- compare up to four voices with one sentence
const cmpSet = () => LS("cmp", []).filter(voice);
function toggleCompare(id) { const c = cmpSet(); if (c.includes(id)) SS("cmp", c.filter(x => x !== id)); else if (c.length >= 4) return toast("Нэг удаад дөрвөн хоолой хүртэл харьцуулна", true); else SS("cmp", [...c, id]); compareTray(); }
function compareTray() {
  $("#cmptray")?.remove(); const c = cmpSet(); if (S.route !== "voices" || !c.length) return;
  const t = h(`<div id="cmptray" role="region" aria-label="Харьцуулах хоолой">${c.map(id => `<span class="chip">${esc(voice(id).name_mn)}<button class="icon-btn" data-rm="${id}" aria-label="${esc(voice(id).name_mn)} хасах">${I("x", 14)}</button></span>`).join("")}<span class="sp"></span><button class="btn sm ghost" data-clr>Цэвэрлэх</button><button class="btn sm primary" data-go ${c.length < 2 ? "disabled" : ""}>Харьцуулах</button></div>`);
  $("#page").append(t); $$("[data-rm]", t).forEach(b => b.onclick = () => { toggleCompare(b.dataset.rm); document.dispatchEvent(new Event("cmpchange")); }); $("[data-clr]", t).onclick = () => { SS("cmp", []); compareTray(); document.dispatchEvent(new Event("cmpchange")); }; $("[data-go]", t).onclick = () => compareDialog(c);
}
function compareDialog(ids) {
  PV.stop(); let blind = false, made = [], order = [...ids], picked = null; const past = LS("cmpHist", []);
  const d = h(`<dialog class="wide-d" aria-label="Хоолой харьцуулах"><div class="row"><h2 style="margin:0">Хоолой харьцуулах</h2><span class="sp"></span><button class="icon-btn" data-x aria-label="Хаах">${I("x", 18)}</button></div>
    <label class="f" for="cmt">Бүх хоолойгоор уншуулах өгүүлбэр</label><textarea id="cmt" rows="2" maxlength="300">${esc(LS("cmpText", "Тэр орой хотын гудамжаар бороо асгарч, гэрлүүд нэг нэгээрээ унтарч эхлэв."))}</textarea>
    <div class="row wrap" style="margin:12px 0"><button class="btn primary" id="cmgo">Уншуулах</button><label class="row small"><input type="checkbox" id="cmb"> Нэрийг нууж сонсох</label><span class="small muted" role="status" id="cms"></span></div><div class="vgrid" id="cml"></div>
    ${past.length ? `<h3>Өмнө харьцуулсан</h3><div class="row wrap">${past.map((p, i) => `<button class="btn sm" data-past="${i}">${p.map(x => esc(voice(x)?.name_mn || "Устгасан хоолой")).join(", ")}</button>`).join("")}</div>` : ""}</dialog>`);
  document.body.append(d); d.showModal(); $("[data-x]", d).onclick = () => d.close();
  d.onclose = () => { PV.stop(); d.remove(); if (made.length) api("/api/history/delete", { method: "POST", body: { ids: made.map(m => m.gid) } }).catch(() => { }); };
  const name = (id, i) => blind && !picked ? `${"АБВГ"[i]} хоолой` : voice(id).name_mn;
  const draw = () => {
    $("#cml", d).innerHTML = order.map((id, i) => { const m = made.find(x => x.id === id), hide = blind && !picked; return `<div class="card ${picked === id ? "pick" : ""}"><div class="row">${hide ? "" : voicePrint(voice(id), 36)}<b style="flex:1;overflow:hidden;text-overflow:ellipsis">${esc(name(id, i))}</b></div><div class="row wrap" style="margin-top:12px">${m?.url ? `<button class="btn sm" data-p="${i}">${I("play", 16)} Сонсох</button>` : `<span class="small muted">${m ? m.err || "Үүсгэж байна…" : hide ? "" : "Жишээг нь:"}</span>${!m && !hide && voice(id).preview_url ? `<button class="btn sm" data-pv0="${i}">${I("play", 16)} Сонсох</button>` : ""}`}
      ${m?.url ? `<button class="btn sm ${picked === id ? "on" : ""}" data-best="${i}">${picked === id ? "Сонгосон" : "Энэ нь илүү"}</button>` : ""}</div>${picked === id ? `<div class="row wrap" style="margin-top:10px"><button class="btn sm primary" data-use="${i}">Студид ашиглах</button><button class="btn sm" data-fav="${i}">Дуртайд нэмэх</button></div>` : ""}</div>`; }).join("");
    $$("[data-p]", d).forEach(b => b.onclick = () => PV.toggle(made.find(x => x.id === order[+b.dataset.p]).url, b)); $$("[data-pv0]", d).forEach(b => b.onclick = () => PV.toggle(voice(order[+b.dataset.pv0]).preview_url, b));
    $$("[data-best]", d).forEach(b => b.onclick = () => { picked = order[+b.dataset.best]; draw(); }); $$("[data-use]", d).forEach(b => b.onclick = () => { setVoice(picked); usedVoice(picked); d.close(); go("studio"); });
    $$("[data-fav]", d).forEach(b => b.onclick = async () => { await api("/api/voices/" + picked, { method: "PATCH", body: { favorite: true } }); voice(picked).favorite = true; toast("Дуртайд нэмлээ"); });
  };
  $("#cmb", d).onchange = e => { blind = e.target.checked; picked = null; if (blind) order = order.map(x => [Math.random(), x]).sort((a, b) => a[0] - b[0]).map(x => x[1]); else order = [...ids]; draw(); };
  $$("[data-past]", d).forEach(b => b.onclick = () => { const p = past[+b.dataset.past].filter(voice); d.close(); if (p.length > 1) { SS("cmp", p); compareDialog(p); } else toast("Эдгээр хоолой санд алга", true); });
  $("#cmgo", d).onclick = async e => {
    const text = $("#cmt", d).value.trim(), b = e.currentTarget; if (!text) return; b.disabled = true; picked = null; SS("cmpText", text); if (made.length) api("/api/history/delete", { method: "POST", body: { ids: made.map(m => m.gid) } }).catch(() => { }); made = [];
    SS("cmpHist", [ids, ...past.filter(p => p.join() !== ids.join())].slice(0, 6));
    try { for (const id of order) { const r = await api("/api/generate", { method: "POST", body: { text, voice_id: id, name: "Харьцуулалт", num_step: Math.min(+S.settings.num_step, 24), speed: .9, seed: 7 } }); made.push({ id, gid: r.ids[0] }); } draw();
      while (d.isConnected && made.some(m => !m.url && !m.err)) { await new Promise(r => setTimeout(r, 900)); let ch = false; for (const m of made.filter(m => !m.url && !m.err)) { const j = await api("/api/jobs/" + m.gid); if (j.status === "done") { m.url = j.audio_url; ch = true; } else if (["failed", "cancelled"].includes(j.status)) { m.err = j.error || "Цуцалсан"; ch = true; } } if (ch && d.isConnected) draw(); if (d.isConnected) $("#cms", d).textContent = `${made.filter(m => m.url).length} / ${made.length} бэлэн`; }
    } catch (x) { toast(x.message, true); } finally { b.disabled = false; }
  };
  draw();
}

// ---------------------------------------------------------------- voice details: edit, emotion recordings
function editVoice(v, done) {
  const d = h(`<dialog class="ask" aria-label="Хоолойн мэдээлэл засах"><h2>Мэдээлэл засах</h2><label class="f" for="ev1">Нэр</label><input type="text" id="ev1" maxlength="80" value="${esc(v.name_mn)}"><label class="f" for="ev2">Хүйс</label><select id="ev2">${["", "эрэгтэй", "эмэгтэй"].map(g => `<option value="${g}" ${(v.gender || "") === g ? "selected" : ""}>${g || "Заахгүй"}</option>`).join("")}</select>
    <label class="f" for="ev3">Тайлбар</label><textarea id="ev3" rows="3" maxlength="500">${esc(v.description)}</textarea><label class="f" for="ev4">Ангилал, таслалаар тусгаарлана</label><input type="text" id="ev4" value="${esc(v.categories.join(", "))}"><div class="lab">Юунд тохирох вэ</div><div class="row wrap">${Object.keys(USES).map(u => `<label class="row small"><input type="checkbox" value="${u}" ${v.use_cases?.includes(u) ? "checked" : ""}> ${u}</label>`).join("")}</div>
    <div class="row" style="margin-top:20px"><span class="sp"></span><button class="btn" data-x>Болих</button><button class="btn primary" data-ok>Хадгалах</button></div></dialog>`);
  document.body.append(d); d.showModal(); d.onclose = () => d.remove(); $("[data-x]", d).onclick = () => d.close();
  $("[data-ok]", d).onclick = async () => { const b = { name_mn: $("#ev1", d).value.trim() || v.name_mn, gender: $("#ev2", d).value, description: $("#ev3", d).value.trim(), categories: [...new Set($("#ev4", d).value.split(",").map(x => x.trim()).filter(Boolean))].slice(0, 8), use_cases: $$("input:checked", d).map(x => x.value) }; try { Object.assign(v, await api("/api/voices/" + v.id, { method: "PATCH", body: b })); d.close(); toast("Хадгаллаа"); done(); } catch (e) { toast(e.message, true); } };
}
async function emotionBox(el, v) {
  S.tags = S.tags || await api("/api/tags"); const have = v.emotions || [], opt = S.tags.tags.filter(t => t.omnivoice === "reference" && !have.includes(t.tag));
  el.innerHTML = `<h3>Өнгө аясын жишээ</h3><p class="small muted">Энэ хүний ууртай, гунигтай гэх мэт ярьсан 3–10 секундийн бичлэг нэмбэл тэр тэмдэглэгээ энэ хоолойд бодитоор ажиллана.</p>${have.map(t => `<div class="row" style="margin-top:8px"><span class="chip">${esc(t)}</span><span class="sp"></span><button class="icon-btn" data-ed="${esc(t)}" aria-label="${esc(t)} жишээг устгах">${I("trash", 16)}</button></div>`).join("")}
    <div class="card" style="margin-top:12px;padding:14px"><select id="em1" aria-label="Өнгө аяс">${opt.map(t => `<option>${esc(t.tag)}</option>`).join("")}</select><textarea id="em2" rows="2" style="margin-top:8px" placeholder="Бичлэгт хэлсэн үг" aria-label="Бичлэгт хэлсэн үг"></textarea><label class="btn sm" style="margin-top:8px">${I("upload", 16)} Бичлэг сонгох<input type="file" id="em3" accept=".wav,.mp3,.flac,.m4a,.ogg,.webm" hidden></label></div>`;
  $$("[data-ed]", el).forEach(b => b.onclick = async () => { await api(`/api/voices/${v.id}/emotions/${encodeURIComponent(b.dataset.ed)}`, { method: "DELETE" }); v.emotions = have.filter(x => x !== b.dataset.ed); emotionBox(el, v); });
  $("#em3", el).onchange = async e => { const f = e.target.files[0], t = $("#em1", el).value, x = $("#em2", el).value.trim(); e.target.value = ""; if (!x) return toast("Эхлээд бичлэгт хэлсэн үгээ бичнэ үү", true); const fd = new FormData(); fd.append("file", f); try { await api(`/api/voices/${v.id}/emotions?` + new URLSearchParams({ tag: t, ref_text: x }), { method: "POST", body: fd }); v.emotions = [...have, t]; toast(`[${t}] энэ хоолойд ажиллах боллоо`); emotionBox(el, v); } catch (er) { toast(er.message, true); } };
}

// ---------------------------------------------------------------- downloads (model manager)
async function downloadsBox(el) {
  const ds = await api("/api/downloads"); if (!el.isConnected) return;
  el.innerHTML = `<div class="vgrid">${ds.map(d => { const run = d.state === "running"; return `<div class="card" data-id="${d.id}"><div class="row"><b style="flex:1">${esc(d.name)}</b><span class="small" style="color:var(--${d.installed ? "ok" : "t2"})">${d.installed ? "Суусан" : run ? "Татаж байна" : d.partial ? "Дутуу татсан" : "Суугаагүй"}</span></div><p class="small muted" style="margin:4px 0 12px">${esc(d.use)}</p><dl class="kv"><dt>Хэмжээ</dt><dd>${d.gb} GB</dd><dt>Лиценз</dt><dd>${esc(d.license)}</dd></dl>
    ${run && d.progress ? `<div class="prog" style="margin-top:12px" role="progressbar" aria-valuenow="${Math.round(d.progress * 100)}" aria-valuemin="0" aria-valuemax="100"><i style="width:${d.progress * 100}%"></i></div><p class="small muted" style="margin:6px 0 0">${d.progress >= 1 ? "Бэлтгэж байна…" : `${Math.round(d.progress * 100)}%${d.mb_per_s ? `, ${d.mb_per_s} MB/с` : ""}`}</p>` : ""}${d.error ? `<div class="errbox" style="margin-top:12px">${esc(d.error)}</div>` : ""}
    <div class="row wrap" style="margin-top:14px">${run ? `<button class="btn sm" data-a="pause">Түр зогсоох</button>` : d.installed ? `<button class="btn sm ghost" data-a="del" style="color:var(--err)">Устгах</button>` : `<button class="btn sm primary" data-a="start">${d.partial ? "Үргэлжлүүлэх" : "Татах"}</button>${d.partial ? `<button class="btn sm ghost" data-a="del">Дутуу файлыг устгах</button>` : ""}`}</div></div>`; }).join("")}</div>`;
  $$("[data-a]", el).forEach(b => b.onclick = async () => { const d = ds.find(x => x.id === b.closest("[data-id]").dataset.id), a = b.dataset.a; if (a === "start" && !d.partial && !confirm(`${d.name}: ${d.gb} GB татна. Үргэлжлүүлэх үү?`)) return; if (a === "del" && !confirm(`${d.name} загварын ${Math.round(d.on_disk_mb)} MB файлыг устгах уу? Дахин хэрэгтэй бол дахин татна.`)) return; try { await api(`/api/downloads/${d.id}${a === "del" ? "" : "/" + a}`, { method: a === "del" ? "DELETE" : "POST" }); } catch (e) { toast(e.message, true); } setTimeout(() => downloadsBox(el), 300); });
  if (ds.some(d => d.state === "running")) setTimeout(() => el.isConnected && downloadsBox(el), 1500);
}

// ---------------------------------------------------------------- settings: rights and extra folder
async function prefsBox(el) {
  const [p, r] = await Promise.all([api("/api/prefs"), api("/api/rights")]); if (!el.isConnected) return; const c = r.counts;
  el.innerHTML = `<h3>Арилжааны эрх</h3><div class="card"><dl class="kv"><dt>Бүрэн баталгаатай</dt><dd>${c.cleared} хоолой</dd><dt>Шалгах шаардлагатай</dt><dd>${c.review_required} хоолой</dd><dt>Арилжааны бус</dt><dd>${c.non_commercial} хоолой</dd></dl><p class="help" style="margin-top:12px">${esc(r.open_point)}</p>
      ${r.acknowledged_at ? `<p class="small">Та ${new Date(r.acknowledged_at * 1000).toLocaleDateString("sv")}-нд энэ эрсдэлийг хүлээн зөвшөөрсөн.</p><button class="btn sm" id="rno">Зөвшөөрлөө буцаах</button>` : ""}</div>
    <h3>Аудиог өөр фолдерт бас хадгалах</h3><div class="card"><label class="f" for="pdir" style="margin-top:0">Фолдерын бүтэн зам</label><div class="row"><input type="text" id="pdir" value="${esc(p.export_dir)}" placeholder="D:\\Audio"><button class="btn" id="psave">Хадгалах</button></div><p class="help">Бэлэн болсон аудио бүрийн WAV хуулбар тэнд орно. Хоосон бол хуулахгүй. Байгаа файлыг дарж бичихгүй.</p></div>`;
  if ($("#rno", el)) $("#rno", el).onclick = async () => { await api("/api/prefs", { method: "PUT", body: { acknowledge_rights: false } }); if (S.settings.commercial) { S.settings.commercial = false; SS("settings", S.settings); modePill(); } await loadVoices(); prefsBox(el); };
  $("#psave", el).onclick = async () => { try { const q = await api("/api/prefs", { method: "PUT", body: { export_dir: $("#pdir", el).value } }); toast(q.export_dir ? "Хадгаллаа" : "Нэмэлт хуулбар хийхээ больлоо"); prefsBox(el); } catch (e) { toast(e.message, true); } };
}

// ---------------------------------------------------------------- multitrack mix
function mixBox(el, hs) {
  const st = LS("mix", { lanes: 3, items: [] }); st.items = st.items.filter(t => hs.some(g => g.id === t.id)); let sel = 0; const G = id => hs.find(g => g.id === id), save = () => SS("mix", st);
  const total = () => Math.max(20, ...st.items.map(t => t.start + G(t.id).duration_s)) * 1.05;
  el.innerHTML = `<h3>Олон замт холимог</h3><div class="card"><p class="small muted" style="margin-top:0">Яриа, эффект, хөгжмөө зам зам дээр байрлуулна. Блокийг чирж эсвэл сумтай товчоор хөдөлгөнө. Шинэ аудио үүснэ, эх файлууд хэвээр.</p><div class="row wrap"><select id="mxs" aria-label="Нэмэх аудио" style="flex:1 1 200px;width:100%;min-width:0;max-width:100%">${hs.map(g => `<option value="${g.id}">${esc(g.name)}, ${fmtT(g.duration_s)}</option>`).join("")}</select><button class="btn" id="mxa">Зам дээр нэмэх</button></div><div class="mix" id="mxt"></div><div id="mxe"></div><div class="row" style="margin-top:14px"><button class="btn sm ghost" id="mxc">Цэвэрлэх</button><span class="sp"></span><button class="btn primary" id="mxg">Холимог үүсгэх</button></div></div>`;
  const draw = () => {
    const T = total(), t = $("#mxt", el); t.innerHTML = Array.from({ length: st.lanes }, (_, l) => `<div class="lane" data-l="${l}">${st.items.map((x, i) => x.lane !== l ? "" : `<button class="blk ${i === sel ? "on" : ""}" data-i="${i}" style="left:${x.start / T * 100}%;width:${Math.max(2, G(x.id).duration_s / T * 100)}%" aria-label="${esc(G(x.id).name)}, ${x.start.toFixed(1)} секундээс">${esc(G(x.id).name)}</button>`).join("")}</div>`).join("") + `<div class="row small dim"><span>0</span><span class="sp"></span><span>${fmtT(T)}</span></div>`;
    const x = st.items[sel], f = (k, l, a, b, s) => `<label class="small muted">${l}<input type="number" data-k="${k}" min="${a}" max="${b}" step="${s}" value="${x[k]}"></label>`; $("#mxe", el).innerHTML = x ? `<div class="row wrap mixe"><b style="flex:1 1 160px;overflow:hidden;text-overflow:ellipsis">${esc(G(x.id).name)}</b>${f("start", "Эхлэх, сек", 0, 36000, .1)}${f("gain_db", "Түвшин, dB", -40, 12, 1)}${f("fade_in", "Аажим эхлэх", 0, 20, .1)}${f("fade_out", "Аажим дуусах", 0, 20, .1)}<button class="icon-btn" id="mxr" aria-label="Замаас хасах">${I("trash", 16)}</button></div>` : `<p class="empty">Зам хоосон байна. Дээрээс аудио сонгож нэмнэ үү.</p>`;
    $$("[data-k]", $("#mxe", el)).forEach(i => i.onchange = () => { x[i.dataset.k] = Math.min(+i.max, Math.max(+i.min, +i.value || 0)); save(); draw(); }); if (x) $("#mxr", el).onclick = () => { st.items.splice(sel, 1); sel = 0; save(); draw(); }; $("#mxg", el).disabled = !st.items.length;
    $$(".blk", t).forEach(b => { const i = +b.dataset.i, it = st.items[i]; b.onkeydown = e => { const s = { ArrowRight: .5, ArrowLeft: -.5 }[e.key], l = { ArrowDown: 1, ArrowUp: -1 }[e.key]; if (!s && !l) return; e.preventDefault(); e.stopPropagation(); sel = i; if (s) it.start = Math.max(0, +(it.start + s).toFixed(2)); else it.lane = Math.min(st.lanes - 1, Math.max(0, it.lane + l)); save(); draw(); $(`.blk[data-i="${i}"]`, t).focus(); };
      b.onpointerdown = e => { sel = i; const x0 = e.clientX, s0 = it.start, w = t.clientWidth; b.setPointerCapture(e.pointerId); b.onpointermove = m => { it.start = Math.max(0, +(s0 + (m.clientX - x0) / w * T).toFixed(2)); b.style.left = it.start / T * 100 + "%"; }; b.onpointerup = u => { b.onpointermove = null; const L = $$(".lane", t).findIndex(l => { const r = l.getBoundingClientRect(); return u.clientY >= r.top && u.clientY <= r.bottom; }); if (L >= 0) it.lane = L; save(); draw(); }; }; });
  };
  $("#mxa", el).onclick = () => { const id = $("#mxs", el).value; st.items.push({ id, start: 0, gain_db: 0, fade_in: 0, fade_out: 0, lane: Math.min(st.lanes - 1, st.items.length) }); sel = st.items.length - 1; save(); draw(); }; $("#mxc", el).onclick = () => { st.items = []; save(); draw(); };
  $("#mxg", el).onclick = async e => { const b = e.currentTarget; b.disabled = true; try { const g = await api("/api/mixdown", { method: "POST", body: { tracks: st.items } }); SS("editSel", g.id); toast("Холимог үүсч, түүхэнд хадгалагдлаа"); editorPage(); } catch (x) { toast(x.message, true); b.disabled = false; } }; draw();
}

// ---------------------------------------------------------------- free-text voice description
function describeBox(el, apply) {
  el.innerHTML = `<div class="card" style="margin-top:20px"><label class="f" for="dsc" style="margin-top:0">Хоолойгоо үгээр тодорхойлох</label><div class="row"><input type="text" id="dsc" maxlength="300" placeholder="Жишээ нь: гүн, намуухан дуутай хөгшин эрэгтэй"><button class="btn" id="dsg">Хэрэглэх</button></div><div id="dsr" class="small" role="status" style="margin-top:10px"></div></div>`;
  const run = async () => { const t = $("#dsc", el).value.trim(); if (t.length < 2) return; try { const r = await api("/api/voices/describe", { method: "POST", body: { text: t } }); $("#dsr", el).innerHTML = `Ойлгосон: ${r.understood.map(x => `<span class="chip">${esc(x)}</span>`).join(" ")}${r.guessed_gender ? " Хүйсийг бичээгүй тул эрэгтэй гэж авлаа." : ""}${r.ignored.length ? `<p class="muted" style="margin:8px 0 0">Загвар дэмждэггүй тул ашиглахгүй: ${r.ignored.map(esc).join(", ")}</p>` : ""}`; apply(r.instruct.split(", ")); } catch (e) { toast(e.message, true); } };
  $("#dsg", el).onclick = run; $("#dsc", el).onkeydown = e => { if (e.key === "Enter") run(); };
}

// ---------------------------------------------------------------- TOON ARCHIVE narration workspace
const SCENE = { "Энгийн": [null, 700], "Hook": [1.0, 1100], "Тайван": [.82, 1000], "Түгшүүр": [.9, 1500], "Хурдан тойм": [1.12, 400], "Оргил": [.8, 1800] };
async function toonPage() {
  setRight(null); await loadVoices(); const st = { title: "", text: "", voices: {}, styles: {}, last: null, ...LS("toon", {}) }, save = () => SS("toon", st), N = "Өгүүлэгч";
  const HEAD = /^(#+\s+.+|(\d+\s*[-.]?\s*р?\s*)?бүлэг([\s.:,-].*)?)$/iu;
  const parse = () => { // scenes are paragraphs; a heading on its own belongs to the scene after it
    const names = Object.keys(st.voices), out = []; let ch = "", wait = [];
    for (const p of st.text.split(/\n\s*\n/).map(x => x.trim()).filter(Boolean)) {
      const rows = [...wait]; let body = false; wait = [];
      for (const l of p.split("\n").map(x => x.trim()).filter(Boolean)) {
        if (HEAD.test(l) && l.length < 80) { ch = l.replace(/^#+\s*/, ""); rows.push([N, ch + (/[.!?]$/.test(ch) ? "" : ".")]); continue; }
        const m = l.match(/^([^:：]{1,40})[:：]\s*(.+)$/); body = true; rows.push(m && (names.includes(m[1].trim()) || /^\p{Lu}/u.test(m[1])) ? [m[1].trim(), m[2]] : [N, l]);
      }
      if (body) out.push({ ch, rows }); else wait = rows;
    }
    if (wait.length) out.push({ ch, rows: wait }); return out;
  };
  $("#page").innerHTML = `<div class="wide"><h2>TOON ARCHIVE</h2><p class="muted">Нэг хоосон мөр нь шинэ үзэгдэл. «Бүлэг 1» эсвэл «# Нэр» нь бүлэг эхлүүлнэ. «Нэр: үг» гэвэл өөр дүр ярина.</p>
    <div class="toon"><div><input type="text" id="tt1" maxlength="100" placeholder="Бичлэгийн нэр" aria-label="Бичлэгийн нэр" value="${esc(st.title)}"><textarea class="editor" id="tt2" aria-label="Өгүүлэмжийн бичвэр" style="min-height:340px;margin-top:10px" placeholder="Бичвэрээ энд буулгана уу">${esc(st.text)}</textarea><div class="row wrap" style="margin-top:12px"><span class="small muted" id="tt3" role="status"></span><span class="sp"></span><button class="btn primary" id="tt4">Бүх үзэгдлийг үүсгэх</button></div></div><div id="tt5"></div></div><div id="tt6" style="margin-top:24px"></div><h3>Бэлэн аудиог видеонд бэлдэх</h3><p class="small muted">Багцад бүтэн аудио, үзэгдэл бүрийн WAV, MP3, SRT, VTT, JSON хугацаа, HyperFrames (index.html), Remotion (Narration.tsx) орно.</p><div id="tt7"></div></div>`;
  const side = () => { const sc = parse(), who = [...new Set([N, ...sc.flatMap(s => s.rows.map(r => r[0]))])], n = st.text.replace(/\s+/g, " ").length; for (const w of who) if (!usable().some(v => v.id === st.voices[w])) st.voices[w] = w === N ? (usable().some(v => v.id === S.voiceId) ? S.voiceId : usable()[0]?.id) : usable()[(who.indexOf(w) * 7) % usable().length]?.id;
    $("#tt3").textContent = `${sc.length} үзэгдэл, ${new Set(sc.map(s => s.ch).filter(Boolean)).size} бүлэг, ${fmtT(n / 13.5)} орчим`; $("#tt5").innerHTML = `<div class="card"><b>Хоолой</b>${who.map((w, i) => `<label class="f" for="tv${i}">${esc(w)}</label><select id="tv${i}" data-w="${esc(w)}">${usable().map(v => `<option value="${v.id}" ${v.id === st.voices[w] ? "selected" : ""}>${esc(v.name_mn)}</option>`).join("")}</select>`).join("")}</div><div class="card" style="margin-top:12px"><b>Үзэгдлийн хэмнэл</b><p class="help">Хурд, дараах завсарыг л өөрчилнө. Дууны өнгө хэвээр.</p><div class="scn">${sc.slice(0, 200).map((s, i) => `<div class="row"><span class="small" style="flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${i + 1}. ${esc(s.rows[0][1])}</span><select data-s="${i}" aria-label="${i + 1}-р үзэгдлийн хэмнэл" style="width:auto">${Object.keys(SCENE).map(k => `<option ${st.styles[i] === k ? "selected" : ""}>${k}</option>`).join("")}</select></div>`).join("") || `<p class="empty">Бичвэр хоосон байна.</p>`}</div></div>`;
    $$("[data-w]", $("#tt5")).forEach(x => x.onchange = () => { st.voices[x.dataset.w] = x.value; save(); }); $$("[data-s]", $("#tt5")).forEach(x => x.onchange = () => { st.styles[x.dataset.s] = x.value; save(); }); save(); };
  let tm; $("#tt2").oninput = e => { st.text = e.target.value; clearTimeout(tm); tm = setTimeout(side, 350); }; $("#tt1").oninput = e => { st.title = e.target.value; save(); }; side();
  $("#tt4").onclick = async e => { clearTimeout(tm); side(); const sc = parse(), b = e.currentTarget; if (!sc.length) return toast("Эхлээд бичвэрээ оруулна уу", true); const who = [...new Set(sc.flatMap(s => s.rows.map(r => r[0])))], lines = sc.flatMap((s, i) => s.rows.map(([speaker, text], k) => { const [speed, pause] = SCENE[st.styles[i]] || SCENE["Энгийн"]; return { speaker, text, line: i, ...(speed ? { speed } : {}), pause_ms: k === s.rows.length - 1 ? pause : 350 }; }));
    b.disabled = true; try { const r = await api("/api/dialogue", { method: "POST", body: { lines, speakers: Object.fromEntries(who.map(w => [w, { voice_id: st.voices[w], speed: .92 }])), name: st.title.trim() || "TOON өгүүлэмж", project_id: S.project || null, num_step: +S.settings.num_step, lufs: -16, verify: !!S.settings.verify, scenes: true, commercial: !!S.settings.commercial } }); st.last = r.id; save(); poll(); } catch (x) { toast(x.message, true); } finally { b.disabled = false; } };
  async function poll() { if (!st.last || !$("#tt6")) return; let j; try { j = await api("/api/jobs/" + st.last); } catch { return; } const box = $("#tt6"); if (!box) return; const busy = ["queued", "running"].includes(j.status); let t = 0; const by = {}; for (const c of j.chunks) { const e = t + (c.duration_s || 0), k = c.line ?? c.idx; (by[k] = by[k] || { a: t, idx: [], text: "", ok: true }).idx.push(c.idx); by[k].b = e; by[k].text += " " + c.text; by[k].ok &&= c.status === "done"; t = e + (c.pause_after_ms || 0) / 1000; }
    box.innerHTML = `<div class="card"><div class="row wrap"><b style="flex:1">${esc(j.name)}</b><span class="small muted">${statusMn(j.status)}${busy ? `, ${Math.round(j.progress * 100)}%` : ""}</span>${busy ? `<button class="btn sm" data-c>Цуцлах</button>` : j.status === "done" ? `<button class="btn sm" data-al>Үг бүрийн хугацаа</button><a class="btn sm primary" href="/api/history/${j.id}/bundle">Багц татах</a>` : `<button class="btn sm primary" data-r>Үргэлжлүүлэх</button>`}</div>${busy ? `<div class="prog" style="margin-top:10px"><i style="width:${j.progress * 100}%"></i></div>` : ""}${j.error ? `<div class="errbox">${esc(j.error)}</div>` : ""}<div id="ttp" style="margin-top:12px"></div><div class="scn">${Object.entries(by).map(([k, s], i) => `<div class="row"><span class="small" style="flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${i + 1}. ${esc(s.text.trim())}</span><span class="small dim">${(s.b - s.a).toFixed(1)} с</span><button class="icon-btn" data-pl="${k}" aria-label="${i + 1}-р үзэгдлийг сонсох" ${j.status === "done" ? "" : "disabled"}>${I("play", 16)}</button><button class="icon-btn" data-re="${k}" aria-label="${i + 1}-р үзэгдлийг дахин үүсгэх" title="Дахин үүсгэх" ${busy ? "disabled" : ""}>${I("refresh", 16)}</button></div>`).join("")}</div></div>`;
    if (j.status === "done") { const p = player(j); $("#ttp").append(p); $$("[data-pl]", box).forEach(b => b.onclick = () => { const s = by[b.dataset.pl], a = p._audio; clearInterval(a._t); a.currentTime = s.a; a.play().catch(() => { }); a._t = setInterval(() => { if (a.paused || a.currentTime >= s.b) { if (a.currentTime >= s.b) a.pause(); clearInterval(a._t); } }, 60); }); $("[data-al]", box).onclick = async () => { await api(`/api/history/${j.id}/align`, { method: "POST" }); toast("Үг бүрийн хугацааг тооцоолж байна. Дуусахад багцад words.json орно"); }; }
    const act = (q, f) => { const b = $(q, box); if (b) b.onclick = async () => { try { await f(); } catch (e) { toast(e.message, true); } poll(); }; }; act("[data-c]", () => api(`/api/jobs/${j.id}/cancel`, { method: "POST" })); act("[data-r]", () => api(`/api/jobs/${j.id}/retry`, { method: "POST", body: {} })); $$("[data-re]", box).forEach(b => b.onclick = async () => { await api(`/api/jobs/${j.id}/retry`, { method: "POST", body: { chunks: by[b.dataset.re].idx } }); toast("Зөвхөн энэ үзэгдлийг дахин үүсгэж байна"); poll(); }); if (busy) setTimeout(poll, 1500); }
  const hs = await api("/api/history?status=done&limit=60"); if (!$("#tt7")) return;
  $("#tt7").innerHTML = hs.length ? `<div class="scroll-x"><table class="t"><tbody>${hs.map(g => `<tr><td>${esc(g.name)}</td><td class="small" style="white-space:nowrap">${fmtT(g.duration_s)}</td><td class="row" style="justify-content:flex-end"><a class="btn sm" href="/api/history/${g.id}/bundle">Багц татах</a><a class="btn sm ghost" data-com href="/api/history/${g.id}/bundle?commercial=true">Арилжаанд</a></td></tr>`).join("")}</tbody></table></div>` : `<p class="empty">Бэлэн аудио алга.</p>`;
  $$("[data-com]").forEach(a => a.onclick = async e => { e.preventDefault(); const r = await fetch(a.href); if (!r.ok) return toast((await r.json()).detail, true); const u = URL.createObjectURL(await r.blob()), x = h(`<a href="${u}" download="commercial_bundle.zip"></a>`); x.click(); setTimeout(() => URL.revokeObjectURL(u), 9000); }); poll();
}

// ---------------------------------------------------------------- hear a tag with the chosen voice before using it
async function hearTag(tag, b) {
  const t = S.tags.tags.find(x => x.tag === tag); if (t.mapping?.sfx) return PV.toggle(`/api/tags/${encodeURIComponent(tag)}/sample`, b); if (b.dataset.url) return PV.toggle(b.dataset.url, b);
  if (!S.voiceId) return toast("Хоолой сонгоно уу", true); b.disabled = true; const text = t.category === "pause" ? `Тэр хаалгыг нээв. [${tag}] Дотор нь хэн ч байсангүй.` : `[${tag}] Тэр хаалгыг нээхэд дотор нь хэн ч байсангүй.`; let id;
  try { id = (await api("/api/generate", { method: "POST", body: { text, voice_id: S.voiceId, name: "Жишээ: " + tag, num_step: 16, seed: 5 } })).ids[0]; for (;;) { const j = await api("/api/jobs/" + id); if (j.status === "done") { b.dataset.url = URL.createObjectURL(await (await fetch(j.audio_url)).blob()); break; } if (["failed", "cancelled"].includes(j.status)) throw new Error(j.error || "Цуцалсан"); if (!b.isConnected) return; await new Promise(r => setTimeout(r, 600)); } b.disabled = false; PV.toggle(b.dataset.url, b); }
  catch (e) { toast(e.message, true); } finally { b.disabled = false; if (id) api("/api/history/delete", { method: "POST", body: { ids: [id] } }).catch(() => { }); }
}

// each heading with its content becomes one block, so wide screens can show two columns
function sections(el) { let s = null; for (const n of [...el.childNodes]) { if (n.nodeName === "H2") continue; if (n.nodeName === "H3" || !s) { s = document.createElement("section"); el.append(s); } s.append(n); } }
