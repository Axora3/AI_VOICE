"use strict";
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
  ($("#aislot") || ed.parentElement).append(box);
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
    S.setText(rebuild(diff.a, diff.b, sel));
    toast(`${sel.size} өөрчлөлт хэрэглэлээ (Буцаах: Ctrl+Z)`); $("[data-in]", box).value = ""; render();
  };
}
window.__mvs = { splitSeps, diffSeps, rebuild, readingRules };

// ---------------------------------------------------------------- history page
async function historyPage() {
  setRight(null);
  $("#page").innerHTML = `<h2>Үүсгэлтийн түүх</h2><div class="filters"><input type="search" id="hq" placeholder="Нэр, бичвэрээр хайх…" style="width:260px">
    <select id="hs"><option value="">Бүх төлөв</option><option value="done">Бэлэн</option><option value="failed">Алдаа</option><option value="paused">Түр зогссон</option><option value="cancelled">Цуцалсан</option></select>
    <button class="btn sm" id="hdel" disabled>${I("trash", 12)} Сонгосныг устгах</button><button class="btn sm ghost" id="hexp">Жагсаалтыг JSON-оор татах</button></div>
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
  $("#page").innerHTML = `<div style="max-width:720px"><h2>Хоолой хувилах</h2>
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
  $("#page").innerHTML = `<div style="max-width:760px"><h2>Хоолой бүтээх</h2>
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
  $("#page").innerHTML = `<h2>Загварын удирдлага</h2><p class="muted small">Model татах бүрд хэмжээг харуулж зөвшөөрөл авна. Татсан model-уудыг давхар татахгүй (VoiceStudio-ийн cache-ийг дахин ашиглана).</p>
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
  $("#page").innerHTML = `<div style="max-width:760px"><h2>Хөгжүүлэгчдэд: локал API</h2><p class="muted">Зөвхөн <code>http://127.0.0.1:${location.port}</code>. Authentication байхгүй тул LAN/интернэтэд нээхгүй.</p>
  <div class="row"><a class="btn" href="/docs" target="_blank">OpenAPI (Swagger)</a><a class="btn" href="/openapi.json" target="_blank">openapi.json</a></div>
  <pre class="card small" style="white-space:pre-wrap">curl -X POST http://127.0.0.1:${location.port}/api/generate -H "Content-Type: application/json" \\
  -d '{"text":"Сайн байна уу","voice_id":"${S.voiceId || "VOICE_ID"}"}'
curl http://127.0.0.1:${location.port}/api/jobs/JOB_ID
curl -o out.wav "http://127.0.0.1:${location.port}/api/history/JOB_ID/audio"</pre></div>`;
}
// ---------------------------------------------------------------- batch studio
async function batchPage() {
  setRight(null); await loadVoices();
  $("#page").innerHTML = `<div style="max-width:1000px"><h2>Багцаар үүсгэх</h2>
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
  if (!hs.length) { $("#page").innerHTML = `<div class="empty"><p>Засварлах аудио алга.</p><a class="btn primary" style="margin-top:16px" data-r="studio" href="#studio">Аудио үүсгэх</a></div>`; return; }
  const src0 = hs.some(g => g.id === LS("editSel")) ? LS("editSel") : hs[0].id;
  $("#page").innerHTML = `<div class="wide"><h2>Аудио засварлагч</h2><p class="muted">Эх аудио хэзээ ч өөрчлөгдөхгүй. Долгион дээр чирж хэсгээ сонгоно.</p>
    <div class="row wrap" style="margin:16px 0"><select id="es" style="flex:1;min-width:220px;width:auto;max-width:520px" aria-label="Засах аудио">${hs.map(g => `<option value="${g.id}" ${g.id === src0 ? "selected" : ""}>${esc(g.name)}, ${fmtT(g.duration_s)}</option>`).join("")}</select>
      <button class="icon-btn" id="eu" title="Буцаах" aria-label="Буцаах">${I("undo", 18)}</button><button class="icon-btn" id="er" title="Дахих" aria-label="Дахих">${I("redo", 18)}</button><button class="btn" id="eab" aria-pressed="false">Эхтэй харьцуулах</button><span class="sp"></span><button class="btn primary" id="ek">Хадгалах</button></div>
    <div class="card" id="ep"></div>
    <div class="row wrap" style="margin-top:12px"><span class="small muted" id="esel" role="status" style="min-width:190px"></span><button class="btn" data-op="keep">Зөвхөн үүнийг үлдээх</button><button class="btn" data-op="cut">Таслах</button><button class="btn" data-op="duplicate">Давхарлах</button><button class="btn" data-op="split">Энд хуваах</button></div>
    <div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(260px,1fr));margin-top:20px;gap:20px">
      <div class="card"><b>Дуу</b>${[["gain_db", "Түвшин", -20, 12, .5, 0, "dB"], ["tempo", "Хурд, өндрийг хадгална", .5, 2, .05, 1, "×"], ["fade_in", "Аажим эхлэх", 0, 5, .1, 0, "с"], ["fade_out", "Аажим дуусах", 0, 5, .1, 0, "с"]].map(R).join("")}</div>
      <div class="card"><b>Өнгө</b>${[["eq_low", "Нам", -12, 12, 1, 0, "dB"], ["eq_mid", "Дунд", -12, 12, 1, 0, "dB"], ["eq_high", "Өндөр", -12, 12, 1, 0, "dB"], ["denoise", "Чимээ бууруулах", 0, 30, 1, 0, "dB"]].map(R).join("")}</div>
      <div class="card"><b>Бэлтгэх</b><label class="row" style="margin-top:18px"><input type="checkbox" data-c="remove_silence"> Урт чимээгүйг хасах</label><label class="row" style="margin-top:12px"><input type="checkbox" data-c="loudnorm"> Дууг жигдрүүлэх (-16 LUFS)</label><label class="row" style="margin-top:12px"><input type="checkbox" data-c="limiter" checked> Дээд түвшнийг хязгаарлах</label><button class="btn" id="eap" style="margin-top:24px;width:100%">Тохируулгыг хэрэглэх</button></div></div>
    <h3>Олон аудио нэгтгэх</h3><div class="card"><select id="em" multiple size="6" aria-label="Нэгтгэх аудио">${hs.map(g => `<option value="${g.id}">${esc(g.name)}, ${fmtT(g.duration_s)}</option>`).join("")}</select><p class="help">Ctrl дарж хэд хэдийг сонгоно.</p>
      <div class="row wrap" style="margin-top:12px"><label class="row small">Уусгах, сек <input type="number" id="ecf" value="0" step="0.1" min="0" max="3" style="width:80px"></label><label class="row small">Завсар, мс <input type="number" id="egp" value="300" step="50" min="0" max="5000" style="width:90px"></label><button class="btn" id="emg">Нэгтгэх</button></div></div></div>`;
  function R([k, l, a, b, s, v, u]) { return `<div class="lab"><label for="e_${k}">${l}</label></div><div class="range"><input type="range" id="e_${k}" data-e="${k}" data-d="${v}" data-u="${u}" min="${a}" max="${b}" step="${s}" value="${v}"><output>${v} ${u}</output></div>`; }
  let st = [src0], at = 0, reg = null, ab = false, p = null; const cur = () => st[at];
  const err = f => async e => { const b = e?.currentTarget; if (b) b.disabled = true; try { await f(e); } catch (x) { toast(x.message, true); } finally { if (b?.isConnected) b.disabled = false; ui(); } };
  const ui = () => { if (!$("#eu")) return; $("#eu").disabled = at === 0; $("#er").disabled = at >= st.length - 1; $("#eab").disabled = at === 0; $("#ek").disabled = at === 0; $("#eab").setAttribute("aria-pressed", ab); $("#eab").classList.toggle("on", ab); $("#esel").textContent = reg ? `Сонгосон: ${reg[0].toFixed(2)}–${reg[1].toFixed(2)} сек` : "Хэсэг сонгоогүй"; $$("[data-op]").forEach(b => b.disabled = ab || (b.dataset.op !== "split" && !reg)); };
  const load = async () => { const id = ab ? st[0] : cur(), g = await api("/api/jobs/" + id), old = p; reg = null; p = player(g, { onregion: r => { reg = r; ui(); } }); old?._audio.pause(); $("#ep").innerHTML = ""; $("#ep").append(p); window._activePlayer = p._audio; ui(); };
  const push = async g => { st = st.slice(0, at + 1).concat(g.id); at++; ab = false; await load(); };
  const post = b => api("/api/edit", { method: "POST", body: { source_id: cur(), limiter: false, ...b } });
  $("#es").onchange = err(async () => { st = [$("#es").value]; at = 0; ab = false; SS("editSel", st[0]); await load(); });
  $("#eu").onclick = err(async () => { at--; ab = false; await load(); }); $("#er").onclick = err(async () => { at++; ab = false; await load(); }); $("#eab").onclick = err(async () => { ab = !ab; await load(); });
  $$("[data-op]").forEach(b => b.onclick = err(async () => { const op = b.dataset.op; if (op === "split") { const r = await post({ op, trim_start: p._audio.currentTime }); toast("Хоёр бичлэг болгож түүхэнд хадгаллаа"); $("#es").insertAdjacentHTML("afterbegin", r.parts.map(g => `<option value="${g.id}">${esc(g.name)}, ${fmtT(g.duration_s)}</option>`).join("")); return; } await push(await post({ op, trim_start: reg[0], trim_end: reg[1], draft: true })); }));
  $$("[data-e]").forEach(r => r.oninput = () => r.nextElementSibling.textContent = `${r.value} ${r.dataset.u}`);
  $("#eap").onclick = err(async () => { const b = Object.fromEntries([...$$("[data-e]").map(r => [r.dataset.e, +r.value]), ...$$("[data-c]").map(c => [c.dataset.c, c.checked])]); await push(await post({ ...b, draft: true })); $$("[data-e]").forEach(r => { r.value = r.dataset.d; r.oninput(); }); $$("[data-c]").forEach(c => c.checked = c.dataset.c === "limiter"); toast("Хэрэглэлээ. Буцаах боломжтой"); });
  $("#ek").onclick = err(async () => { const id = cur(); await api(`/api/edit/${id}/keep`, { method: "POST" }).catch(() => { }); SS("editSel", id); toast("Түүхэнд хадгаллаа"); });
  $("#emg").onclick = err(async () => { const ids = [...$("#em").selectedOptions].map(o => o.value); if (ids.length < 2) throw new Error("Хоёроос олон аудио сонгоно уу"); const g = await api("/api/merge", { method: "POST", body: { ids, crossfade: +$("#ecf").value, gap_ms: +$("#egp").value } }); st = [g.id]; at = 0; ab = false; SS("editSel", g.id); await editorPage(); toast("Нэгтгэж, түүхэнд хадгаллаа"); });
  await load();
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
  <div class="tabs" style="border:0"><button data-m="quick" class="on">Хурдан үнэлгээ</button><button data-m="sum">Хураангуй</button><button data-m="ab">Blind A/B</button><button data-m="grid">Бүх клип</button></div></div>
  <div id="lab"></div></div>`;
  $("#lset").onchange = e => { SS("labSet", e.target.value); labPage(); };
  const tabs = $$(".tabs button", $("#page"));
  tabs.forEach(b => b.onclick = () => { tabs.forEach(x => x.classList.toggle("on", x === b)); ({ quick: labQuick, sum: labSummary, ab: labAB, grid: labGrid })[b.dataset.m](set); });
  labQuick();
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

const PAGES = { studio: studioPage, voices: voicesPage, history: historyPage, clone: clonePage, design: designPage, projects: projectsPage, dict: dictPage,
  models: modelsPage, multi: multiPage, lab: labPage, toon: toonPage, batch: batchPage, editor: editorPage, device: devicePage, settings: settingsPage, help: helpPage, dev: devPage, subs: subsPage, train: trainPage, dub: dubPage };

// ---------------------------------------------------------------- theme, layout, start
function applyTheme() {
  const t = LS("theme", "dark"), eff = t === "system" ? (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark") : t;
  document.documentElement.dataset.theme = eff; $("#themeBtn").innerHTML = I(eff === "dark" ? "sun" : "moon", 18);
}
matchMedia("(prefers-color-scheme: light)").addEventListener("change", applyTheme);
$("#themeBtn").onclick = () => { SS("theme", document.documentElement.dataset.theme === "dark" ? "light" : "dark"); applyTheme(); };
$("#collapse").innerHTML = I("menu", 18); $("#rightBtn").innerHTML = I("panel", 18); $("#gearBtn").innerHTML = I("gear", 18); $("#gearBtn").onclick = () => go("settings");
$("#collapse").onclick = () => { if (innerWidth <= 820) return document.body.classList.toggle("nav-open"); $("#app").classList.toggle("collapsed"); SS("collapsed", $("#app").classList.contains("collapsed")); };
$("#scrim").onclick = () => document.body.classList.remove("nav-open");
$("#rightBtn").onclick = () => { const hid = !$("#right").classList.contains("hidden"); SS("rightHidden", hid); $("#right").classList.toggle("hidden", hid); };
$("#engPill").onclick = e => statusPop(e.currentTarget); $("#gpuPill").onclick = e => statusPop(e.currentTarget);
$("#projectSel").onchange = e => { S.project = e.target.value; SS("project", S.project); if ($("#rproj")) $("#rproj").value = S.project; if (S.route === "dict") go("dict"); schedulePrep(); };
if (LS("collapsed", innerWidth < 1200)) $("#app").classList.add("collapsed");
(() => { const rz = $("#resizer"), r = $("#right"); rz.onpointerdown = e => { const x0 = e.clientX, w0 = r.offsetWidth; rz.setPointerCapture(e.pointerId); rz.onpointermove = ev => { const w = Math.min(520, Math.max(280, w0 - (ev.clientX - x0))); r.style.setProperty("--rw", w + "px"); SS("rw", w); }; rz.onpointerup = () => rz.onpointermove = null; }; if (LS("rw")) r.style.setProperty("--rw", LS("rw") + "px"); })();

applyTheme(); renderNav(); pollStatus(); setInterval(() => document.hidden || pollStatus(), 5000);
loadProjects().catch(() => { }).finally(() => go(location.hash.slice(1) || S.route));
