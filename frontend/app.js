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
// Story editing may change words, so it gets a word-level diff: every hunk is accepted alone and changed numbers or names are flagged.
function wordDiff(orig, cand) {
  const tok = t => t.match(/\[[^\[\]\n]{1,40}\]|\s+|[\p{L}\p{N}]+(?:[.,:-]\p{N}+)*|[^\s]/gu) || [], A = tok(orig), B = tok(cand);
  let s = 0, ea = A.length, eb = B.length; while (s < ea && s < eb && A[s] === B[s]) s++; while (ea > s && eb > s && A[ea - 1] === B[eb - 1]) { ea--; eb--; }
  const n = ea - s, m = eb - s; if (n * m > 25e6) return null; const W = m + 1, L = new Uint16Array((n + 1) * W);
  for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--) L[i * W + j] = A[s + i] === B[s + j] ? L[(i + 1) * W + j + 1] + 1 : Math.max(L[(i + 1) * W + j], L[i * W + j + 1]);
  const raw = []; let i = 0, j = 0, h = null;
  while (i < n || j < m) { if (i < n && j < m && A[s + i] === B[s + j]) { if (h) { raw.push(h); h = null; } i++; j++; continue; } h = h || { a: s + i, a2: s + i, b: s + j, b2: s + j }; if (j >= m || (i < n && L[(i + 1) * W + j] >= L[i * W + j + 1])) h.a2 = s + ++i; else h.b2 = s + ++j; }
  if (h) raw.push(h);
  const hunks = []; for (const x of raw) { const q = hunks.at(-1); if (q && A.slice(q.a2, x.a).every(t => /^\s+$/.test(t))) { q.a2 = x.a2; q.b2 = x.b2; } else hunks.push(x); }
  const names = (T, k0, k1) => T.slice(k0, k1).filter((t, k) => { if (!/^\p{Lu}/u.test(t)) return false; const before = T.slice(0, k0 + k).filter(x => x.trim() && !/^["«“(]$/.test(x)).at(-1); return before && !/[.!?…—–\]:]$/.test(before); }), nums = (T, k0, k1) => T.slice(k0, k1).filter(t => /\p{N}/u.test(t));
  for (const x of hunks) { x.from = A.slice(x.a, x.a2).join(""); x.to = B.slice(x.b, x.b2).join(""); x.before = A.slice(Math.max(0, x.a - 5), x.a).join(""); x.after = A.slice(x.a2, x.a2 + 5).join(""); x.risk = nums(A, x.a, x.a2).join() !== nums(B, x.b, x.b2).join() ? "тоо" : names(A, x.a, x.a2).join() !== names(B, x.b, x.b2).join() ? "нэр" : ""; }
  return { A, B, hunks };
}
function applyHunks(d, sel) { let out = "", k = 0; d.hunks.forEach((x, i) => { out += d.A.slice(k, x.a).join("") + (sel.has(i) ? x.to : x.from); k = x.a2; }); return out + d.A.slice(k).join(""); }
async function aiAssistant(ed) {
  S.tags = S.tags || await api("/api/tags"); const local = await api("/api/assist").catch(() => null); closePop(); $("#aibox")?.remove();
  const supported = S.tags.tags.filter(t => TAG_OK.includes(tagSt(t))).map(t => t.tag);
  const MODES = { emo: ["Өнгө аяс", "Үгийг өөрчлөхгүй, зөвхөн инээх, шивнэх, завсарлах тэмдэглэгээ нэмнэ."], read: ["Уншлага", "Үгийг өөрчлөхгүй, зөвхөн цэг таслал, завсарлагыг засна."], story: ["Найруулга", "Өгүүлбэрийг илүү сонирхолтой болгоно. Үг өөрчлөгддөг тул засвар бүрийг хянаж зөвшөөрнө."], spell: ["Зөв бичих", "Үсгийн алдаа, цэг таслалыг засна. Үг солихгүй."], split: ["Өгүүлбэр хуваах", "Урт өгүүлбэрийг холбоос үгийнх нь өмнө хуваана. Үг хэвээр."], dialog: ["Харилцан яриа", "Хашилттай болон зураастай яриаг дүрээр нь ялгаж, «Олон яригч» хуудсанд бэлдэнэ."], pron: ["Дуудлага", "Гадаад үг, товчлолыг хэрхэн уншихыг шалгаж, буруу бол толинд нэмнэ."] }, WORDS = m => ["story", "spell", "split"].includes(m);
  const box = h(`<div class="card" id="aibox"><div class="row"><div class="seg wrap" role="group" aria-label="Туслахын горим">${Object.entries(MODES).map(([k, [l]]) => `<button data-mode="${k}" aria-pressed="${k === "emo"}">${l}</button>`).join("")}</div><span class="sp"></span><button class="icon-btn" data-x aria-label="Туслахыг хаах">${I("x", 16)}</button></div>
    <p class="small muted" data-desc style="margin:12px 0"></p>
    <div class="row wrap"><label class="small muted row" data-only="emo">Түвшин <select data-int style="width:auto">${["Байгалийн", "Илэрхий", "Жүжигчилсэн"].map(x => `<option ${x === LS("aiIntensity", "Байгалийн") ? "selected" : ""}>${x}</option>`).join("")}</select></label><label class="small muted row" data-only="story">Хэв маяг <select data-style style="width:auto">${["Түүх өгүүлэх", "Мэдээ, тайлбар", "Хүүхдийн үлгэр", "Товч, цэгцтэй"].map(x => `<option>${x}</option>`).join("")}</select></label>
      ${local?.installed ? `<button class="btn sm primary" data-local>${I("spark", 14)} Энэ компьютер дээр</button>` : ""}<button class="btn sm ${local?.installed ? "" : "primary"}" data-copy>Заавар хуулах</button><a class="btn sm" data-gpt href="https://chatgpt.com/" target="_blank" rel="noopener noreferrer">ChatGPT нээх</a><button class="btn sm ghost" data-rule>Энгийн дүрмээр</button></div>
    <div data-paste><label class="f" for="aiIn">Туслахын хариулт. ChatGPT ашигласан бол хариуг нь энд буулгана</label><textarea rows="3" data-in id="aiIn"></textarea></div>
    <div data-res class="small" role="status" style="margin-top:8px"></div><div data-side></div><div data-list class="aichg"></div>
    <div class="row" data-foot hidden style="margin-top:12px"><button class="btn sm" data-all>Бүгдийг сонгох</button><button class="btn sm" data-none>Бүгдийг болих</button><button class="btn sm" data-rej>Сонгосныг татгалзах</button><span class="sp"></span><button class="btn sm primary" data-apply>Сонгосныг хэрэглэх</button></div></div>`);
  ($("#aislot") || ed.parentElement).append(box);
  let mode = "emo", diff = null; const Q = s => $(s, box);
  const promptFor = () => ({ emo: () => `Чи Монгол хэлний аудио найруулагч. Доорх бичвэрийн ҮГ, ТОО, НЭР, ЦЭГ ТЭМДЭГИЙГ ӨӨРЧЛӨХГҮЙГЭЭР зөвхөн өнгө аясын тэмдэглэгээ оруул.
Зөвхөн дараахыг дөрвөлжин хаалтад ашигла: ${supported.map(t => "[" + t + "]").join(", ")}
Илэрхийллийн түвшин: ${Q("[data-int]").value}. Хэт олон бүү хэрэглэ.
Хариултаа ЗӨВХӨН JSON-оор өг: {"tagged_text": "..."}`, read: () => `Чи Монгол хэлний редактор. Доорх бичвэрийг чангаар уншихад тохиромжтой болго.
ЗӨВХӨН цэг тэмдэг, зай, мөр шилжилт өөрчилж болно; уншлагын завсар хэрэгтэй бол [богино завсарлага] эсвэл [завсарлах] оруулж болно.
ҮГ, ТОО, НЭР, холбоосыг огт өөрчлөхгүй, үг нэмэхгүй, хасахгүй.
Хариултаа ЗӨВХӨН JSON-оор өг: {"text": "..."}`, story: () => `Чи Монгол хэлний туршлагатай найруулагч. Доорх бичвэрийг чангаар уншихад илүү сонирхолтой, ойлгомжтой болгож найруул. Хэв маяг: ${Q("[data-style]").value}.
Дүрэм: утга, үйл явдал, дараалал, хүний нэр, газрын нэр, тоо, огноог яг хэвээр үлдээ. Шинэ баримт бүү зохио. Урт нь эхийнхээс 20 хувиас илүү зөрөхгүй. Богино, амьд өгүүлбэр ашигла.
Хариултаа ЗӨВХӨН JSON-оор өг: {"text": "..."}`, spell: () => `Чи Монгол кирилл бичгийн зөв бичих дүрмийн хянагч. Доорх бичвэрийн зөвхөн үсгийн алдаа, цэг таслал, зайг зас.
Үг солихгүй, нэмэхгүй, хасахгүй. Нэр, тоо, холбоос, дөрвөлжин хаалттай тэмдэглэгээг хөндөхгүй.
Хариултаа ЗӨВХӨН JSON-оор өг: {"text": "..."}` })[mode]() + `

Бичвэр:
"""${ed.value}"""`;
  const parseResp = txt => { let t = txt.trim(); try { const j = JSON.parse(t.replace(/^```(json)?\s*|\s*```$/g, "")); t = j.tagged_text ?? j.text ?? t; } catch { } return String(t).trim(); };
  const ctx = (b, f, t, a) => `<span>${esc(b)}${f ? `<del>${esc(f)}</del>` : ""}${t ? `<ins>${esc(t)}</ins>` : ""}${esc(a)}</span>`;
  const tagsOf = s => [...s.matchAll(/\[([^\[\]\n]{1,40})\]/g)].map(m => m[1]).filter(x => !supported.includes(x.toLowerCase()) && !/^(laughter|sigh)$/.test(x));
  const render = () => {
    const t = parseResp(Q("[data-in]").value), res = Q("[data-res]"), list = Q("[data-list]"), sideBox = Q("[data-side]"); diff = null; list.innerHTML = res.innerHTML = sideBox.innerHTML = ""; Q("[data-foot]").hidden = true; if (!t) return;
    let items;
    if (WORDS(mode)) { const d = wordDiff(ed.value.trim(), t); if (!d) return void (res.innerHTML = `<span style="color:var(--err)">Бичвэр хэт урт байна. Хэсэгчлэн найруулна уу.</span>`); diff = { d, story: true }; if (d.hunks.length) { const at = (T, a, b, cls) => { let o = "", k = 0; for (const x of d.hunks) { o += esc(T.slice(k, x[a]).join("")) + (x[b] > x[a] ? `<${cls}>${esc(T.slice(x[a], x[b]).join(""))}</${cls}>` : ""); k = x[b]; } return o + esc(T.slice(k).join("")); }; sideBox.innerHTML = `<div class="cmp two"><div><div class="small dim">Таны бичвэр</div><pre>${at(d.A, "a", "a2", "del")}</pre></div><div><div class="small dim">Санал</div><pre>${at(d.B, "b", "b2", "ins")}</pre></div></div>`; } items = d.hunks.map((x, i) => { const bad = tagsOf(x.to); return { i, html: ctx(x.before, x.from, x.to, x.after), warn: x.risk ? `${x.risk} өөрчлөгдсөн` : bad.length ? "дэмжигдээгүй тэмдэглэгээ: " + bad.join(", ") : "" }; }); }
    else { diff = diffSeps(ed.value, t); if (!diff.ok) return void (res.innerHTML = `<span style="color:var(--err)">${diff.at + 1}-р үг өөрчлөгдсөн байна: «${esc(diff.expected ?? "байхгүй")}» нь «${esc(diff.got ?? "байхгүй")}» болжээ. ChatGPT-ээс үгийг өөрчлөхгүй дахин хийхийг хүснэ үү, эсвэл «Найруулга» горимыг ашиглана уу.</span>`); items = diff.changes.map(x => { const bad = tagsOf(x.to); return { i: x.i, html: ctx(x.before.slice(-14), x.from.trim() ? x.from : "", x.to.trim() ? x.to : "␣", x.after.slice(0, 14)), warn: bad.length ? "дэмжигдээгүй тэмдэглэгээ: " + bad.join(", ") : "" }; }); }
    const risky = items.filter(x => x.warn).length; res.textContent = !items.length ? "Өөрчлөлт алга." : `${WORDS(mode) ? "" : "Үг, тоо, нэр хэвээрээ. "}${items.length} засвар${risky ? `, үүнээс ${risky} нь анхаарал шаардана` : ""}`;
    list.innerHTML = items.map(x => `<label><input type="checkbox" data-c="${x.i}" ${x.warn ? "" : "checked"}>${x.html}${x.warn ? `<em>${esc(x.warn)}</em>` : ""}</label>`).join(""); Q("[data-foot]").hidden = !items.length;
  };
  const setMode = m => { mode = m; $$("[data-mode]", box).forEach(x => x.setAttribute("aria-pressed", x.dataset.mode === m)); $$("[data-only]", box).forEach(x => x.hidden = x.dataset.only !== m); Q("[data-desc]").textContent = MODES[m][1]; Q("[data-rule]").hidden = !["emo", "read"].includes(m); const own = ["split", "dialog", "pron"].includes(m); Q("[data-copy]").hidden = Q("[data-gpt]").hidden = Q("[data-paste]").hidden = own; if (Q("[data-local]")) Q("[data-local]").hidden = own; Q("[data-in]").value = ""; render(); if (own) ownMode(m); };
  async function ownMode(m) {
    const text = ed.value, res = Q("[data-res]"); if (!text.trim()) return void (res.textContent = "Эхлээд бичвэрээ бичнэ үү"); if (text.length > 6000) return void (res.textContent = "Нэг удаад 6000 хүртэл тэмдэгт. Хэсэгчлэн ажиллуулна уу");
    try {
      if (m === "pron") { const r = await api("/api/pronunciation", { method: "POST", body: { mode: "read", text } }); if (mode !== m) return; res.textContent = r.words.length ? "" : "Шалгах гадаад үг, товчлол алга."; Q("[data-side]").innerHTML = r.words.map((w, i) => `<div class="row wrap pr"><b style="flex:0 1 150px;overflow-wrap:anywhere">${esc(w.word)}</b><input type="text" data-w="${i}" value="${esc(w.reads)}" aria-label="${esc(w.word)} гэдгийг унших нь" style="flex:1 1 160px"><span class="small ${w.sure ? "dim" : "muted"}">${w.sure ? "Толь, дүрмээр" : "Таамаг"}</span><button class="btn sm" data-ad="${i}">Тольд нэмэх</button></div>`).join(""); $$("[data-ad]", box).forEach(b => b.onclick = async () => { const w = r.words[+b.dataset.ad], say = $(`[data-w="${b.dataset.ad}"]`, box).value.trim(); if (!say) return; try { await api("/api/dictionary" + (S.project ? "?project_id=" + S.project : ""), { method: "POST", body: { word: w.word, say } }); b.textContent = "Нэмсэн"; b.disabled = true; schedulePrep(); } catch (e) { toast(e.message, true); } }); return; }
      const r = await api("/api/assist", { method: "POST", body: { mode: m, text } }); if (mode !== m) return;
      if (m === "split") { Q("[data-in]").value = r.text; return render(); }
      res.textContent = r.spoken_lines ? `${r.speakers.length} яригч, ${r.spoken_lines} яриа олдлоо. Нэрийг нь дараагийн хуудсанд засаж болно.` : "Хашилттай эсвэл зураастай яриа олдсонгүй."; if (r.spoken_lines) { Q("[data-side]").innerHTML = `<pre class="dlg">${esc(r.text)}</pre><button class="btn sm primary" data-mk>Олон яригч хуудсанд нээх</button>`; Q("[data-mk]").onclick = () => { const o = LS("dialogue", {}), us = usable(); SS("dialogue", { ...o, script: r.text, lastId: null, speakers: r.speakers.map((n, i) => ({ name: n, voice_id: i ? us[(i * 7) % us.length]?.id : S.voiceId, speed: .92, volume_db: 0, pause_ms: 400 })) }); go("multi"); }; }
    } catch (e) { res.innerHTML = `<span style="color:var(--err)">${esc(e.message)}</span>`; }
  }
  setMode("emo");
  $$("[data-mode]", box).forEach(b => b.onclick = () => setMode(b.dataset.mode)); Q("[data-int]").onchange = e => SS("aiIntensity", e.target.value); Q("[data-x]").onclick = () => box.remove(); Q("[data-in]").oninput = render;
  Q("[data-copy]").onclick = () => ed.value.trim() ? navigator.clipboard.writeText(promptFor()).then(() => toast("Заавар хуулагдлаа. ChatGPT-д буулгаарай"), () => toast("Хуулж чадсангүй", true)) : toast("Эхлээд бичвэрээ бичнэ үү", true);
  if (Q("[data-local]")) Q("[data-local]").onclick = async e => {
    const text = ed.value, b = e.currentTarget, old = b.innerHTML; if (!text.trim()) return toast("Эхлээд бичвэрээ бичнэ үү", true); if (text.length > 6000) return toast("Локал туслах 6000 хүртэл тэмдэгт авна. Хэсэгчлэн өгнө үү", true);
    b.disabled = true; b.textContent = "Бодож байна…"; Q("[data-in]").value = ""; render(); Q("[data-res]").textContent = "Эхний удаад загвар ачаалахад 1 минут хүртэл болно.";
    try { const r = await api("/api/assist", { method: "POST", body: { mode, text, tags: supported, level: Q("[data-int]").value, style: Q("[data-style]").value } }); if (!box.isConnected) return; if (ed.value !== text) return toast("Бичвэр өөрчлөгдсөн тул хариуг хэрэглэсэнгүй", true); Q("[data-in]").value = r.text; render(); if (r.kept) Q("[data-res]").append(` ${r.kept} хэсэгт нэр, тоо алдагдсан тул саналыг нь хэрэглээгүй.`); if (WORDS(mode)) Q("[data-res]").append(" Локал загварын Монгол найруулга алдаатай байж болно. Засвар бүрийг уншаарай."); }
    catch (x) { Q("[data-res]").innerHTML = `<span style="color:var(--err)">${esc(x.message)}</span>`; } finally { b.disabled = false; b.innerHTML = old; } };
  Q("[data-all]").onclick = () => $$("[data-c]", box).forEach(c => c.checked = true); Q("[data-none]").onclick = () => $$("[data-c]", box).forEach(c => c.checked = false);
  Q("[data-rej]").onclick = () => { const c = $$("[data-c]:checked", box); if (!c.length) return toast("Засвар сонгоогүй байна", true); c.forEach(x => { x.checked = false; x.closest("label").remove(); }); };
  Q("[data-rule]").onclick = () => { Q("[data-in]").value = mode === "read" ? readingRules(ed.value) : ed.value.split(/\n\s*\n/).map(p => p.replace(/([.!?…])\s+(?=[—–-]|")/g, "$1 [богино завсарлага] ").replace(/(…)\s/g, "$1 [богино завсарлага] ")).join("\n\n[завсарлах]\n\n"); render(); };
  Q("[data-apply]").onclick = () => { if (!diff) return; const sel = new Set($$("[data-c]:checked", box).map(c => +c.dataset.c)); if (!sel.size) return toast("Засвар сонгоогүй байна", true); S.setText(diff.story ? applyHunks(diff.d, sel) : rebuild(diff.a, diff.b, sel)); toast(`${sel.size} засвар хийлээ. Буцаах бол Ctrl+Z`); Q("[data-in]").value = ""; render(); };
}

// ---------------------------------------------------------------- history page
async function historyPage() {
  setRight(null);
  $("#page").innerHTML = `<div class="lhead"><h2>Үүсгэлтийн түүх</h2><span class="sp"></span><button class="btn" id="hfold">${I("folder", 16)} Фолдер нээх</button><button class="btn" id="hexp">Жагсаалт татах</button></div>
    <div class="filters"><input type="search" id="hq" placeholder="Нэр, бичвэрээр хайх" aria-label="Түүхээс хайх"><select id="hs" aria-label="Төлөв"><option value="">Бүх төлөв</option><option value="done">Бэлэн</option><option value="failed">Алдаа гарсан</option><option value="paused">Түр зогссон</option><option value="cancelled">Цуцалсан</option></select>
      <select id="hp" aria-label="Төсөл"><option value="">Бүх төсөл</option>${(S.projects || []).map(p => `<option value="${p.id}">${esc(p.name)}</option>`).join("")}</select><select id="ho" aria-label="Эрэмбэ"><option value="new">Шинэ нь эхэндээ</option><option value="old">Хуучин нь эхэндээ</option><option value="long">Урт нь эхэндээ</option><option value="name">Нэрээр</option></select></div>
    <div class="row" id="hsel" style="margin-bottom:12px" hidden><span class="small muted" id="hn" role="status"></span><button class="btn sm" id="hmove">Төсөлд шилжүүлэх</button><button class="btn sm" id="hdel" style="color:var(--err)">Устгах</button></div>
    <div id="hplayer"></div><div class="scroll-x"><table class="t"><thead><tr><th style="width:32px"><input type="checkbox" id="hall" aria-label="Бүгдийг сонгох"></th><th style="width:44px"></th><th>Нэр</th><th>Хугацаа</th><th>Огноо</th><th></th></tr></thead><tbody id="hb"></tbody></table></div>`;
  let rows = []; const picked = () => $$("input[data-id]:checked").map(x => x.dataset.id), sel = () => { const n = picked().length; $("#hsel").hidden = !n; $("#hn").textContent = `${n} сонгосон`; };
  const render = async () => {
    rows = await api(`/api/history?limit=500&q=${encodeURIComponent($("#hq").value)}&status=${$("#hs").value}&project_id=${$("#hp").value}`); if (!$("#hb")) return;
    rows.sort({ new: (a, b) => b.created - a.created, old: (a, b) => a.created - b.created, long: (a, b) => (b.duration_s || 0) - (a.duration_s || 0), name: (a, b) => (a.name || "").localeCompare(b.name || "", "mn", { numeric: true }) }[$("#ho").value]);
    $("#hb").innerHTML = rows.map(g => `<tr><td><input type="checkbox" data-id="${g.id}" aria-label="${esc(g.name)} сонгох"></td><td>${g.audio_url ? `<button class="icon-btn" data-play="${g.id}" aria-label="Сонсох">${I("play", 18)}</button>` : ""}</td>
      <td style="min-width:220px;max-width:520px"><div style="font-weight:550">${esc(g.name)}</div><div class="small dim" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${g.status === "done" ? esc(g.original_text) : `<span style="color:var(--${g.status === "failed" ? "err" : "warn"})">${statusMn(g.status)}</span>${g.error ? " " + esc(g.error) : ""}`}</div></td>
      <td class="small" style="white-space:nowrap">${g.duration_s ? fmtT(g.duration_s) : ""}</td><td class="small dim" style="white-space:nowrap">${new Date(g.created * 1000).toLocaleString("sv").slice(0, 16)}</td>
      <td class="row">${["failed", "paused", "cancelled"].includes(g.status) ? `<button class="btn sm" data-retry="${g.id}">Үргэлжлүүлэх</button>` : ""}<button class="btn sm ghost" data-reuse="${g.id}">Студид нээх</button></td></tr>`).join("") || `<tr><td colspan="6"><div class="empty">${$("#hq").value || $("#hs").value ? "Тохирох аудио олдсонгүй." : "Үүсгэсэн аудио энд хадгалагдана."}</div></td></tr>`; sel();
    $$("[data-play]").forEach(b => b.onclick = async () => { const g = await api("/api/jobs/" + b.dataset.play), box = $("#hplayer"); box.firstChild?._audio?.pause(); const c = h(`<div class="card" style="margin-bottom:20px"></div>`), p = player(g, { onclose: () => box.innerHTML = "", onchange: render }); c.append(p); c._audio = p._audio; box.innerHTML = ""; box.append(c); p._audio.play(); $("#page").scrollTo({ top: 0, behavior: "smooth" }); });
    $$("[data-reuse]").forEach(b => b.onclick = () => { const g = rows.find(x => x.id === b.dataset.reuse), k = Object.keys(DEFAULTS); if (LS("draft") && LS("draft") !== g.original_text && !confirm("Студи дэх одоогийн бичвэр солигдоно. Үргэлжлүүлэх үү?")) return; SS("draft", g.original_text); if (g.voice_id) SS("voiceId", S.voiceId = g.voice_id); for (const [a, v] of Object.entries(g.settings)) if (k.includes(a)) S.settings[a] = v; SS("settings", S.settings); go("studio"); });
    $$("[data-retry]").forEach(b => b.onclick = async () => { b.disabled = true; await api(`/api/jobs/${b.dataset.retry}/retry`, { method: "POST", body: {} }); S.activeJobs.add(b.dataset.retry); SS("activeJobs", [...S.activeJobs]); toast("Дараалалд орлоо"); render(); }); $$("input[data-id]").forEach(x => x.onchange = sel);
  };
  let t; $("#hq").oninput = () => { clearTimeout(t); t = setTimeout(render, 200); }; $("#hs").onchange = $("#hp").onchange = $("#ho").onchange = render; $("#hall").onchange = e => { $$("input[data-id]").forEach(x => x.checked = e.target.checked); sel(); };
  $("#hdel").onclick = async () => { const ids = picked(); if (!confirm(`${ids.length} аудиог устгах уу? Буцаах боломжгүй.`)) return; const r = await api("/api/history/delete", { method: "POST", body: { ids } }); toast(`${r.deleted} аудио устгалаа`); render(); };
  $("#hmove").onclick = () => { const ps = S.projects || []; if (!ps.length) return toast("Эхлээд төсөл үүсгэнэ үү", true); const m = openPop($("#hmove"), ps.map(p => `<button data-p="${p.id}">${I("folder", 16)} ${esc(p.name)}</button>`).join(""), "menu"); if (m) $$("[data-p]", m).forEach(b => b.onclick = async () => { const ids = picked(); for (const id of ids) await api("/api/history/" + id, { method: "PATCH", body: { project_id: b.dataset.p } }); toast(`${ids.length} аудиог шилжүүллээ`); render(); }); };
  $("#hexp").onclick = () => { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([JSON.stringify(rows, null, 2)], { type: "application/json" })); a.download = "history.json"; a.click(); }; $("#hfold").onclick = () => api("/api/open-folder", { method: "POST" }).catch(e => toast(e.message, true)); render();
}

// ---------------------------------------------------------------- clone page
function clonePage() {
  setRight(null); let rec = null, wav = null, url = null, micName = "";
  $("#page").innerHTML = `<div style="max-width:760px"><h2>Хоолой хувилах</h2><p class="muted">5–15 секундийн цэвэр бичлэг хангалттай. Бичлэг энэ компьютероос гарахгүй.</p>
    <h3>1. Бичлэг</h3><div class="card"><div class="row wrap"><button class="btn primary" id="crec">${I("mic", 16)} Бичлэг эхлэх</button><label class="btn">${I("upload", 16)} Файл сонгох<input type="file" id="cf" accept=".wav,.mp3,.flac,.m4a,.ogg,.webm" hidden></label><span class="sp"></span><label class="row small muted">Микрофон <select id="cdev" style="width:auto;max-width:220px"><option value="">Анхдагч</option></select></label></div>
      <div class="meter" style="max-width:none;margin:16px 0 8px"><i id="cm"></i></div><div class="small muted" id="cst" role="status">Нам гүм өрөөнд, ердийн ярианы хэмнэлээр уншаарай.</div><audio id="cau" controls style="width:100%;margin-top:12px" hidden></audio><label class="row small" style="margin-top:12px"><input type="checkbox" id="cdn"> Тогтмол чимээг багасгах (сэнс, шуугиан)</label></div>
    <h3>2. Бичлэгт хэлсэн үг</h3><textarea id="ct" rows="3" aria-label="Бичлэгт хэлсэн үг">Сайн байна уу. Би өнөөдөр өөрийн хоолойг бичиж байна. Гадаа нар гарч, салхи намдсан сайхан өдөр байна.</textarea><p class="help">Дээрх бичвэрийг уншиж болно. Өөр зүйл хэлсэн бол яг хэлснээрээ засна уу.</p>
    <h3>3. Мэдээлэл</h3><div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(220px,1fr))"><div><label class="f" for="cn" style="margin-top:0">Хоолойн нэр</label><input type="text" id="cn" maxlength="80" placeholder="Миний хоолой"></div><div><label class="f" for="cg" style="margin-top:0">Хүйс</label><select id="cg"><option value="">Заахгүй</option><option value="эрэгтэй">Эрэгтэй</option><option value="эмэгтэй">Эмэгтэй</option></select></div></div>
    <fieldset style="border:0;padding:0;margin:20px 0 0"><legend class="small muted" style="margin-bottom:8px">Хэний хоолой вэ?</legend><label class="row"><input type="radio" name="cons" value="own"> Миний өөрийн хоолой</label><label class="row" style="margin-top:8px"><input type="radio" name="cons" value="owner_permission"> Эзэн нь надад бичгээр зөвшөөрсөн</label></fieldset>
    <button class="btn primary" id="cgo" style="margin-top:24px">Хоолой хадгалах</button><div id="cres" style="margin-top:20px"></div></div>`;
  const use = (blob, msg) => { wav = blob; if (url) URL.revokeObjectURL(url); url = URL.createObjectURL(blob); $("#cau").src = url; $("#cau").hidden = false; $("#cst").textContent = msg; };
  const stopAll = () => { rec?.close(); rec = null; };
  $("#cdev").onchange = stopAll; $("#cf").onchange = e => { const f = e.target.files[0]; if (f) use(f, f.name); };
  $("#crec").onclick = async () => {
    const b = $("#crec"); if (rec?.on) { clearInterval(rec.t); const w = rec.stop(), s = (w.size - 44) / 2 / rec.ctx.sampleRate; b.innerHTML = `${I("mic", 16)} Дахин бичих`; b.classList.remove("live"); return use(w, `${s.toFixed(1)} секунд бичлээ${rec.peak > .985 ? ". Дуу хэт чанга байсан тул холдож дахин бичээрэй" : rec.peak < .05 ? ". Дуу хэт сул байна, ойртож дахин бичээрэй" : s < 4 ? ". Арай урт бичвэл сайн" : ". Сонсоод үзээрэй"}`); }
    try { if (!rec) { const r = new PcmRecorder(); await r.open($("#cdev").value); rec = r; micName = r.stream.getAudioTracks()[0]?.label || ""; r.level = m => { const i = $("#cm"); if (!i) return r.close(); i.style.width = Math.min(100, m * 100) + "%"; i.className = m > .98 ? "clip" : m > .7 ? "hot" : ""; if (r.on) r.peak = Math.max(r.peak || 0, m); }; const ds = (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === "audioinput"), v = $("#cdev").value; $("#cdev").innerHTML = `<option value="">Анхдагч</option>` + ds.map(d => `<option value="${esc(d.deviceId)}" ${d.deviceId === v ? "selected" : ""}>${esc(d.label)}</option>`).join(""); }
      PV.stop(); $("#cau").pause(); rec.peak = 0; rec.start(); const t0 = Date.now(); rec.t = setInterval(() => { if (!$("#cst")) return stopAll(); const s = (Date.now() - t0) / 1000; $("#cst").textContent = `Бичиж байна, ${s.toFixed(0)} сек`; if (s > 20) $("#crec").click(); }, 250); b.innerHTML = "Зогсоох"; b.classList.add("live");
    } catch (e) { stopAll(); toast(e.name === "NotAllowedError" ? "Микрофон ашиглах зөвшөөрөл өгөөгүй байна" : e.name === "NotFoundError" ? "Микрофон олдсонгүй" : e.message, true); }
  };
  $("#cgo").onclick = async () => {
    const cons = $("input[name=cons]:checked")?.value; if (!wav) return toast("Эхлээд бичлэг хийх эсвэл файл сонгоно уу", true); if (!$("#ct").value.trim()) return toast("Бичлэгт хэлсэн үгээ бичнэ үү", true); if (!cons) return toast("Хэний хоолой болохыг сонгоно уу", true);
    const fd = new FormData(), src = wav instanceof File ? "" : FAKE_MIC.test(micName) ? "simulated" : "microphone"; fd.append("file", wav instanceof File ? wav : new File([wav], "recording.wav")); const b = $("#cgo"); b.disabled = true; b.textContent = "Шалгаж байна…";
    try {
      const { voice: v, inspection: i } = await api("/api/voices/clone?" + new URLSearchParams({ name_mn: $("#cn").value, ref_text: $("#ct").value, consent: cons, gender: $("#cg").value, denoise: $("#cdn").checked, source: src }), { method: "POST", body: fd }); stopAll(); S.voiceId = v.id; SS("voiceId", v.id);
      $("#cres").innerHTML = `<div class="card"><b>${esc(v.name_mn)} хадгалагдлаа</b><p class="small muted">${i.duration_s} секунд, чимээний зай ${i.snr_estimate_db} dB</p>${i.warnings.length ? `<div class="warnbox" style="margin-top:12px">${i.warnings.map(esc).join("<br>")}</div>` : ""}<div class="row wrap" style="margin-top:16px"><button class="btn primary" id="cuse">Студид ашиглах</button><button class="btn" id="ccons">Гурван өгүүлбэрээр турших</button><span class="small muted" id="cconsr" role="status"></span></div><div class="samples" id="csam" style="margin-top:12px"></div></div>`;
      $("#cuse").onclick = () => go("studio"); $("#ccons").onclick = async e => { e.currentTarget.disabled = true; await api(`/api/voices/${v.id}/consistency`, { method: "POST" }); const poll = async () => { const r = await api(`/api/voices/${v.id}/consistency`); if (!$("#cconsr")) return; const fail = r.items.find(x => x.status === "failed"); $("#cconsr").textContent = fail ? fail.error : r.consistent === undefined ? "Уншуулж байна…" : r.consistent ? "Таны хоолойтой төстэй гарсан. Сонсоод баталгаажуулаарай" : "Хоолой тогтворгүй гарлаа. Илүү цэвэр бичлэгээр дахин оролдоно уу"; if (r.consistent === undefined && !fail) return setTimeout(poll, 1500); $("#csam").innerHTML = r.items.filter(x => x.audio_url).map((x, k) => `<div>${playBtn()}<span>${k + 1}-р өгүүлбэр</span></div>`).join(""); $$("#csam [data-pv]").forEach((b, k) => b.onclick = () => { PV.toggle(r.items[k].audio_url, b); if (src === "microphone") api("/api/checks/clone", { method: "PUT", body: { data: { heard: true } } }).catch(() => { }); }); }; poll(); };
    } catch (e) { toast(e.message, true); } finally { b.disabled = false; b.textContent = "Хоолой хадгалах"; }
  };
}

// ---------------------------------------------------------------- design page
function designPage() {
  setRight(null); const sel = (id, l, o, d) => `<div><label class="f" for="${id}" style="margin-top:0">${l}</label><select id="${id}">${o.map(([v, t]) => `<option value="${v}" ${v === d ? "selected" : ""}>${t}</option>`).join("")}</select></div>`;
  $("#page").innerHTML = `<div style="max-width:760px"><h2>Хоолой бүтээх</h2><p class="muted">Бодит хүнийх биш, шинэ синтетик хоолой гаргана. Загвар зөвхөн доорх шинжүүдийг ойлгодог.</p>
    <div id="dbox"></div><div class="card" style="margin-top:20px"><div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(180px,1fr))">${sel("dg", "Хүйс", [["male", "Эрэгтэй"], ["female", "Эмэгтэй"]], "female")}${sel("da", "Нас", [["child", "Хүүхэд"], ["teenager", "Өсвөр"], ["young adult", "Залуу"], ["middle-aged", "Дунд"], ["elderly", "Ахмад"]], "young adult")}${sel("dp", "Дууны өндөр", [["very low pitch", "Маш нам"], ["low pitch", "Нам"], ["moderate pitch", "Дунд"], ["high pitch", "Өндөр"], ["very high pitch", "Маш өндөр"]], "moderate pitch")}</div>
      <label class="row" style="margin-top:16px"><input type="checkbox" id="dw"> Шивнэж ярих</label><label class="f" for="dt">Туршилтын өгүүлбэр</label><textarea id="dt" rows="2" maxlength="500">Сайн байна уу. Би танд өнөөдрийн хамгийн сонирхолтой түүхийг ярьж өгье.</textarea>
      <div class="row wrap" style="margin-top:16px"><span class="small muted" id="dnl">Хувилбар</span><div class="seg" role="group" aria-labelledby="dnl">${[1, 2, 3, 4].map(n => `<button data-n="${n}" aria-pressed="${n === 2}">${n}</button>`).join("")}</div><span class="sp"></span><button class="btn primary" id="dgo">Хоолой бүтээх</button></div></div>
    <p class="help">Дуу өндөр хослолууд Монголоор уншихдаа заримдаа эвдэрдэг. Эвдэрсэн гаралтыг программ илрүүлж, өөрөөр дахин оролдоно.</p><div id="djobs" style="margin-top:20px"></div></div>`;
  describeBox($("#dbox"), a => { for (const x of a) for (const id of ["#dg", "#da", "#dp"]) if ([...$(id).options].some(o => o.value === x)) $(id).value = x; if (!a.some(x => x.includes("pitch"))) $("#dp").value = "moderate pitch"; $("#dw").checked = a.includes("whisper"); });
  let n = 2; $$("[data-n]", $("#page")).forEach(b => b.onclick = () => { n = +b.dataset.n; $$("[data-n]", $("#page")).forEach(x => x.setAttribute("aria-pressed", x === b)); });
  $("#dgo").onclick = async () => { try { const r = await api("/api/voices/design", { method: "POST", body: { instruct: [$("#dg").value, $("#da").value, $("#dp").value, $("#dw").checked ? "whisper" : ""].filter(Boolean).join(", "), text: $("#dt").value, variants: n } }); poll(r.ids); } catch (e) { toast(e.message, true); } };
  async function poll(ids) {
    const js = await Promise.all(ids.map(id => api("/api/jobs/" + id))); if (!$("#djobs")) return; const busy = js.some(j => ["queued", "running"].includes(j.status)); PV.stop();
    $("#djobs").innerHTML = `<div class="grid">${js.map((j, i) => `<div class="card row"><b style="flex:1">${i + 1}-р хувилбар</b>${j.audio_url ? `<button class="btn sm" data-p="${j.audio_url}">${I("play", 16)} Сонсох</button><button class="btn sm primary" data-save="${j.id}">Санд хадгалах</button>` : `<span class="small muted">${j.error ? esc(j.error) : statusMn(j.status)}</span>`}</div>`).join("")}</div>`;
    $$("[data-p]").forEach(b => b.onclick = () => PV.toggle(b.dataset.p, b)); $$("[data-save]").forEach(b => b.onclick = async () => { const nm = prompt("Хоолойн нэр"); if (!nm?.trim()) return; await api("/api/voices/from-generation", { method: "POST", body: { generation_id: b.dataset.save, name_mn: nm.trim() } }); b.disabled = true; b.textContent = "Хадгалсан"; toast(`${nm} санд нэмэгдлээ. «Шалгаагүй» хэсэгт байна`); }); if (busy) setTimeout(() => poll(ids), 1500);
  }
}

// ---------------------------------------------------------------- projects, dict, models, device, settings, help, dev
async function projectsPage() {
  setRight(null); await loadVoices(); const ps = await api("/api/projects?include_archived=true"), go2 = f => async e => { try { await f(e); } catch (x) { toast(x.message, true); } }, again = async m => { await loadProjects(); if (m) toast(m); projectsPage(); };
  $("#page").innerHTML = `<div class="lhead"><h2>Миний төслүүд</h2><span class="sp"></span><label class="btn">${I("upload", 16)} Багц оруулах<input type="file" id="pimp" accept=".zip" hidden></label></div>
    <form class="row wrap" id="pf" style="max-width:680px;margin-bottom:24px"><input type="text" id="pn" placeholder="Шинэ төслийн нэр" aria-label="Шинэ төслийн нэр" maxlength="120" style="flex:1 1 200px"><select id="ptpl" aria-label="Төслийн загвар" style="flex:0 1 190px"><option value="">Загваргүй</option>${Object.keys(PRESETS).map(k => `<option>${k}</option>`).join("")}</select><button class="btn primary">Төсөл үүсгэх</button></form>
    ${ps.length ? `<div class="vgrid">${ps.map(p => { const s = JSON.parse(p.settings || "{}"), v = voice(s.voice_id); return `<div class="card" data-id="${p.id}" style="${p.archived ? "opacity:.6" : ""}"><div class="row"><b style="flex:1;font-size:16px;overflow:hidden;text-overflow:ellipsis">${esc(p.name)}</b><button class="icon-btn" data-m aria-label="${esc(p.name)} төслийн үйлдэл">${I("more", 18)}</button></div><p class="small muted" style="margin:4px 0 16px">${p.generations} аудио${p.archived ? ", архивласан" : ""}${v ? `. Хоолой: ${esc(v.name_mn)}` : ""}</p><button class="btn sm ${p.id === S.project ? "on" : ""}" data-open>${p.id === S.project ? "Идэвхтэй" : "Идэвхжүүлэх"}</button></div>`; }).join("")}</div>` : `<div class="empty">Төсөл нь аудио, дуудлагын толь, хоолойн тохиргоог нэг дор хадгална. Эхний төслөө үүсгээрэй.</div>`}`;
  $("#pf").onsubmit = go2(async e => { e.preventDefault(); const n = $("#pn").value.trim(); if (!n) return $("#pn").focus(); const p = await api("/api/projects", { method: "POST", body: { name: n } }), t = $("#ptpl").value; if (t) { await api(`/api/projects/${p.id}/defaults`, { method: "PUT", body: { settings: { voice_id: S.voiceId, num_step: 32, ...PRESETS[t], preset: t } } }); Object.assign(S.settings, { num_step: 32 }, PRESETS[t], { preset: t }); SS("settings", S.settings); } S.project = p.id; SS("project", p.id); await again("Төсөл үүсгэлээ"); });
  $("#pimp").onchange = go2(async e => { const r = await fetch("/api/projects/import", { method: "POST", body: e.target.files[0] }), j = await r.json(); if (!r.ok) throw new Error(j.detail); await again(`${j.name}: ${j.generations} аудио орууллаа${j.missing_audio ? `, ${j.missing_audio} нь файлгүй` : ""}`); });
  $$("[data-id]", $("#page")).forEach(c => { const p = ps.find(x => x.id === c.dataset.id);
    $("[data-open]", c).onclick = () => { S.project = p.id; SS("project", p.id); $("#projectSel").value = p.id; const s = JSON.parse(p.settings || "{}"); if (s.voice_id && voice(s.voice_id)) SS("voiceId", S.voiceId = s.voice_id); delete s.voice_id; Object.assign(S.settings, s); SS("settings", S.settings); toast(`${p.name} идэвхтэй боллоо`); projectsPage(); };
    $("[data-m]", c).onclick = e => { const m = openPop(e.currentTarget, `<button data-a="def">${I("gear", 16)} Одоогийн хоолой, тохиргоог хадгалах</button><button data-a="ren">${I("edit", 16)} Нэр солих</button><a data-r="dict" href="#dict">${I("book", 16)} Дуудлагын толь</a><button data-a="dup">${I("copy", 16)} Хуулбар үүсгэх</button><a href="/api/projects/${p.id}/bundle">${I("dl", 16)} Багцалж татах</a><button data-a="chk">${I("check", 16)} Аудио файлуудыг шалгах</button><button data-a="arc">${I("box", 16)} ${p.archived ? "Архиваас гаргах" : "Архивлах"}</button><button data-a="del" class="danger">${I("trash", 16)} Устгах</button>`, "menu"); if (!m) return;
      const A = { def: async () => { const k = ["speed", "num_step", "guidance_scale", "pace_cps", "sentence_pause_ms", "paragraph_pause_ms", "volume_db", "format", "preset"]; await api(`/api/projects/${p.id}/defaults`, { method: "PUT", body: { settings: { voice_id: S.voiceId, ...Object.fromEntries(k.map(x => [x, S.settings[x]])) } } }); await again("Төслийн тохиргоог хадгаллаа"); }, ren: async () => { const n = prompt("Төслийн нэр", p.name); if (n?.trim()) { await api("/api/projects/" + p.id, { method: "PATCH", body: { name: n.trim() } }); await again(); } }, dup: async () => { await api(`/api/projects/${p.id}/duplicate`, { method: "POST" }); await again("Хуулбар үүслээ"); }, chk: async () => { const r = await api(`/api/projects/${p.id}/check`); toast(r.missing.length ? `${r.missing.length} аудионы файл алга: ${r.missing.slice(0, 3).map(x => x.name).join(", ")}` : `${r.audio} аудио бүгд байна`, !!r.missing.length); }, arc: async () => { await api("/api/projects/" + p.id, { method: "PATCH", body: { archived: !p.archived } }); await again(); },
        del: async () => { if (!confirm(`${p.name} төслийг устгах уу?`)) return; const a = p.generations > 0 && confirm(`${p.generations} аудиог нь мөн устгах уу?\n\nOK: аудиог устгана, буцаах боломжгүй\nCancel: аудио түүхэнд үлдэнэ`); await api(`/api/projects/${p.id}?delete_audio=${a}`, { method: "DELETE" }); await again("Төслийг устгалаа"); } }; $$("[data-a]", m).forEach(b => b.onclick = go2(A[b.dataset.a])); $("[data-r]", m).addEventListener("click", () => { S.project = p.id; SS("project", p.id); $("#projectSel").value = p.id; }); }; });
}
async function dictPage() {
  setRight(null);
  const pid = S.project;
  const rows = await api("/api/dictionary" + (pid ? "?project_id=" + pid : ""));
  $("#page").innerHTML = `<div style="max-width:860px"><h2>Дуудлагын толь</h2><p class="muted">${pid ? "Энэ бол идэвхтэй төслийн толь. Ерөнхий тольноос түрүүлж үйлчилнэ." : "Энэ бол бүх төсөлд үйлчлэх ерөнхий толь. Төслийн толийг дээд мөрөөс төслөө сонгож нээнэ."} Таны бичвэр өөрчлөгдөхгүй.</p>
  <div class="row" style="margin-bottom:10px"><input type="text" id="dw" placeholder="Sung Jin-Woo" aria-label="Бичигдэх хэлбэр" maxlength="100"><input type="text" id="ds" placeholder="Сон Жин Ү" aria-label="Уншигдах хэлбэр" maxlength="200"><button class="btn primary" id="dadd">Нэмэх</button></div>
  <div class="row" style="margin-bottom:10px"><label class="btn sm">${I("upload", 12)} CSV, JSON оруулах<input type="file" id="dimp" accept=".csv,.json" hidden></label>
  <a class="btn sm" href="/api/dictionary/export?fmt=csv${pid ? "&project_id=" + pid : ""}">CSV татах</a><a class="btn sm" href="/api/dictionary/export?fmt=json${pid ? "&project_id=" + pid : ""}">JSON татах</a></div>
  <div class="scroll-x"><table class="t"><thead><tr><th>Үг</th><th>Дуудлага</th><th>Тэмдэглэл</th><th></th></tr></thead><tbody>${rows.map(r => `<tr><td>${esc(r.word)}</td><td>${esc(r.say)}</td><td class="small dim">${esc(r.note)}</td><td><button class="icon-btn" data-del="${esc(r.word)}">${I("trash", 14)}</button></td></tr>`).join("") || `<tr><td colspan="4" class="empty">Толь хоосон байна. Буруу уншсан үгээ дээр нэмээрэй.</td></tr>`}</tbody></table></div></div>`;
  const q = pid ? "?project_id=" + pid : "";
  $("#dadd").onclick = async () => { try { await api("/api/dictionary" + q, { method: "POST", body: { word: $("#dw").value, say: $("#ds").value } }); dictPage(); } catch (e) { toast(e.message, true); } };
  $$("[data-del]").forEach(b => b.onclick = async () => { await api("/api/dictionary/" + encodeURIComponent(b.dataset.del) + q, { method: "DELETE" }); dictPage(); });
  $("#dimp").onchange = async e => { const fd = new FormData(); fd.append("file", e.target.files[0]); try { const r = await api("/api/dictionary/import" + q, { method: "POST", body: fd }); toast(`${r.imported} үг орууллаа`); dictPage(); } catch (er) { toast(er.message, true); } };
}
async function modelsPage() {
  setRight(null); const ms = await api("/api/models"), ROLE = { "TTS": "Яриа үүсгэх", "LLM": "Интернэтгүй туслах", "ASR / QA": "Яриа таних", "TTS (quantized)": "Яриа үүсгэх, хөнгөн хувилбар", "ASR cross-check (CER)": "Монгол дуудлага шалгах, хадмал тааруулах" };
  const role = m => ROLE[m.role] || (/speaker/i.test(m.role) ? "Хоолой ялгах" : /LoRA/.test(m.role) ? "Нэмэлт хоолой" : m.role), has = m => m.installed || /^installed/.test(m.status), card = m => `<div class="card"><div class="row"><b style="flex:1;overflow-wrap:anywhere">${esc(m.id.split("/")[1])}</b><span class="small" style="color:var(--${has(m) ? "ok" : "t2"})">${has(m) ? "Суусан" : "Суугаагүй"}</span></div>
    <p class="small muted" style="margin:4px 0 12px">${esc(role(m))}</p><dl class="kv"><dt>Хэмжээ</dt><dd>${m.size_gb} GB</dd><dt>Лиценз</dt><dd>${esc(m.license)}</dd><dt>Арилжаанд</dt><dd>${m.commercial_use === "review" ? "Шалгах шаардлагатай" : m.commercial_use ? "Болно" : "Болохгүй"}</dd></dl>
    <div class="row wrap" style="margin-top:14px">${m.installed && m.path_key ? `<button class="btn sm" data-vf="${m.path_key}">Файлыг шалгах</button>` : ""}<a class="btn sm ghost" href="${esc(m.source)}" target="_blank" rel="noopener noreferrer">Эх сурвалж</a></div><div class="small muted" role="status" style="margin-top:8px"></div></div>`;
  $("#page").innerHTML = `<h2>Загварын удирдлага</h2><p class="muted">Загвар таны зөвшөөрөлгүй татагдахгүй. Тасарсан таталт зогссон газраасаа үргэлжилнэ, файл бүрийг SHA-256-аар шалгана.</p>
    <div class="card" style="margin:20px 0"><div class="row wrap"><div style="flex:1;min-width:220px"><b>Яриа үүсгэх загварыг турших</b><p class="small muted" style="margin:4px 0 0">Нэг өгүүлбэр уншуулж, энэ компьютерын бодит хурдыг хэмжинэ.</p></div><label class="row small muted">Алхам <select id="mst" style="width:auto"><option>32</option><option>16</option><option>8</option></select></label><button class="btn primary" id="mt">Турших</button><button class="btn" id="mu">Санах ойг чөлөөлөх</button></div><div id="mr" role="status" style="margin-top:12px"></div></div>
    <h3>Нэмэлт загварууд</h3><div id="dls"></div><h3>Суусан</h3><div class="vgrid">${ms.filter(has).map(card).join("")}</div><h3>Суугаагүй</h3><div class="vgrid">${ms.filter(m => !has(m)).map(card).join("")}</div>`;
  downloadsBox($("#dls")).catch(e => toast(e.message, true));
  const wait = async (name, on) => { for (;;) { const t = await api("/api/models/task?name=" + encodeURIComponent(name)); if (t.status !== "running") return t; on(t); await new Promise(r => setTimeout(r, 700)); if (!$("#mr")) return null; } };
  $("#mt").onclick = async e => { const b = e.currentTarget; b.disabled = true; try { await api("/api/models/selftest?num_step=" + $("#mst").value, { method: "POST" }); const t = await wait("selftest", t => $("#mr").textContent = t.progress ? "Уншуулж байна…" : "Загварыг ачаалж байна…"); if (!t) return; if (t.error) throw new Error(t.error); const r = t.result; $("#mr").innerHTML = `<b style="color:var(--${r.ok ? "ok" : "err"})">${r.ok ? "Хэвийн ажиллаж байна" : "Гаралт эвдэрсэн: " + esc(r.reason)}</b><p class="small muted" style="margin:4px 0 0">${r.audio_s} секундийн яриаг ${r.render_s} секундэд үүсгэлээ (1 секунд ярианд ${r.rtf} секунд). ${r.device === "cuda" ? "GPU" : "CPU"}, ${r.dtype}${r.peak_vram_gb ? `, оргил ${r.peak_vram_gb} GB` : ""}${r.load_s ? `, ачаалахад ${r.load_s} секунд` : ""}.</p>`; pollStatus(); } catch (x) { toast(x.message, true); $("#mr").textContent = ""; } finally { b.disabled = false; } };
  $("#mu").onclick = async () => { try { await api("/api/engine/unload", { method: "POST" }); toast("Санах ойг чөлөөллөө"); pollStatus(); } catch (e) { toast(e.message, true); } };
  $$("[data-vf]").forEach(b => b.onclick = async () => { const out = b.closest(".card").lastElementChild; b.disabled = true; try { await api("/api/models/verify?key=" + b.dataset.vf, { method: "POST" }); const t = await wait("verify:" + b.dataset.vf, t => out.textContent = `Шалгаж байна, ${Math.round(t.progress * 100)}%`); if (!t) return; if (t.error) throw new Error(t.error); out.textContent = t.result.ok ? `${t.result.files.length} файл бүрэн бүтэн, SHA-256 таарлаа` : t.result.ok === null ? "Харьцуулах утга олдсонгүй" : "Гэмтсэн файл: " + t.result.files.filter(f => !f.ok).map(f => f.file).join(", "); } catch (x) { toast(x.message, true); } finally { b.disabled = false; } });
}
async function devicePage() {
  setRight(null); const [hw, c, s32, s16] = await Promise.all([api("/api/hardware"), api("/api/compute"), api("/api/speed?num_step=32"), api("/api/speed?num_step=16")]), g = hw.gpu, gb = x => (x / 1024).toFixed(1);
  const bar = (l, v, m, t) => `<div style="margin-bottom:18px"><div class="row"><span style="flex:1">${l}</span><span class="small muted">${t}</span></div><div class="prog" style="margin-top:8px"><i style="width:${Math.min(100, v / m * 100)}%"></i></div></div>`;
  $("#page").innerHTML = `<div style="max-width:760px"><h2>Төхөөрөмж</h2><p class="muted">${g ? esc(g.name) : "NVIDIA GPU олдсонгүй. Яриаг CPU дээр үүсгэнэ."}</p>
    <div class="card" style="margin-top:20px">${g ? bar("GPU санах ой", g.vram_used_mb || 0, g.vram_total_mb || 1, g.vram_used_mb == null ? "Мэдээлэл алга" : `${gb(g.vram_used_mb)} / ${gb(g.vram_total_mb)} GB`) + bar("GPU ачаалал", g.util, 100, g.util == null ? "Мэдээлэл алга" : `${g.util}%`) : ""}${hw.ram_total_gb ? bar("Санах ой", hw.ram_used_gb, hw.ram_total_gb, `${hw.ram_used_gb} / ${hw.ram_total_gb} GB`) + bar("Процессор", hw.cpu_percent, 100, hw.cpu_percent + "%") : ""}<div class="row"><span style="flex:1">Дискний сул зай</span><span class="small muted">${hw.disk_free_gb ?? "?"} GB</span></div></div>
    <div id="gpub"></div><h3>Юун дээр үүсгэх вэ?</h3><div class="card"><div class="seg" role="group" aria-label="Төхөөрөмж">${[["", "Автомат"], ["cuda", "GPU"], ["cpu", "CPU"]].map(([k, l]) => `<button data-dev="${k}" aria-pressed="${c.device === k}" ${k === "cuda" && !g ? "disabled" : ""}>${l}</button>`).join("")}</div><p class="help" style="margin-top:12px">Автомат нь GPU-д 3 GB сул зай байвал GPU, эс бөгөөс CPU сонгоно. Санах ой дүүрвэл ажлыг хэсэгчлэн, эцэст нь CPU дээр үргэлжлүүлнэ. CPU олон дахин удаан.</p><label class="row" style="margin-top:16px"><input type="checkbox" id="lowm" ${c.low_memory ? "checked" : ""}> GPU-ийн санах ой хэмнэх</label><p class="help">Дууг сэргээх хэсгийг CPU руу шилжүүлнэ. 0.25 GB хэмнэж, 1.5 дахин удаан болно. GPU бараг дүүрсэн үед л хэрэгтэй.</p>
      ${c.active !== c.device ? `<div class="warnbox" style="margin-top:12px">${esc(c.notice?.text || "Одоо CPU дээр ажиллаж байна.")} Дахин сонгож буцаана уу.</div>` : ""}<label class="f" for="idl">Ашиглаагүй үед санах ойг чөлөөлөх</label><select id="idl" style="max-width:240px">${[5, 15, 30, 60].concat([5, 15, 30, 60].includes(c.idle_unload_min) ? [] : [c.idle_unload_min]).map(m => `<option value="${m}" ${m === c.idle_unload_min ? "selected" : ""}>${m} минутын дараа</option>`).join("")}</select></div>
    <h3>Энэ компьютер дээр хэмжсэн хурд</h3><div class="card">${s32.rtf ? `<p>1 минут яриа үүсгэхэд дээд чанараар ${fmtT(s32.rtf * 60)}, хурдан горимоор ${fmtT(s16.rtf * 60)} орчим болно.</p><p class="help">Сүүлийн ${s32.samples} ажлын дундаж.</p>` : `<p class="muted">Хэдэн аудио үүсгэсний дараа бодит хурд энд гарна.</p>`}</div></div>`;
  gpuBox($("#gpub")).catch(e => toast(e.message, true));
  const save = async p => { try { Object.assign(c, await api("/api/compute", { method: "PUT", body: { device: c.device, idle_unload_min: c.idle_unload_min, low_memory: !!c.low_memory, ...p } })); toast("Хадгаллаа"); devicePage(); } catch (e) { toast(e.message, true); } };
  $$("[data-dev]").forEach(b => b.onclick = () => save({ device: b.dataset.dev })); $("#idl").onchange = e => save({ idle_unload_min: +e.target.value }); $("#lowm").onchange = e => save({ low_memory: e.target.checked });
}
async function settingsPage() {
  setRight(null); await loadVoices(); const th = LS("theme", "dark");
  $("#page").innerHTML = `<div class="secs"><h2>Тохиргоо</h2><h3>Харагдац</h3><div class="seg" role="group" aria-label="Өнгөний горим">${[["dark", "Бараан"], ["light", "Цайвар"], ["system", "Системийн"]].map(([k, l]) => `<button data-th="${k}" aria-pressed="${th === k}">${l}</button>`).join("")}</div>
    <h3>Хэл</h3><div class="seg" role="group" aria-label="Хэл"><button data-lang="mn" aria-pressed="${LANG === "mn"}">Монгол</button><button data-lang="en" aria-pressed="${LANG === "en"}">English</button></div>
    <h3>Зориулалт</h3><div style="max-width:320px">${modeSeg()}</div><p class="help">Арилжааны горимд зөвхөн хоолой, загвар, өгөгдлийн лиценз нь зөвшөөрсөн хоолой харагдана.</p><div id="prf"></div>
    <h3>Анхдагч сонголт</h3><div class="card"><label class="f" for="dv" style="margin-top:0">Хоолой</label><select id="dv">${usable().filter(v => v.voice_role === "identity" || v.kind === "cloned" || v.id === S.voiceId).map(v => `<option value="${v.id}" ${v.id === S.voiceId ? "selected" : ""}>${esc(v.name_mn)}</option>`).join("")}</select><label class="f" for="df">Татах формат</label><select id="df">${["wav", "mp3", "flac"].map(f => `<option value="${f}" ${S.settings.format === f ? "selected" : ""}>${f.toUpperCase()}</option>`).join("")}</select><label class="row" style="margin-top:20px"><input type="checkbox" id="dap" ${LS("autoplay", false) ? "checked" : ""}> Яриа бэлэн болмогц шууд тоглуулах</label></div>
    <h3>Файлууд</h3><div class="card"><p>Аудио, хоолой, түүх бүгд энэ компьютер дээр хадгалагдана.</p><div class="row wrap" style="margin-top:12px"><button class="btn" data-fo="outputs">Аудионы фолдер</button><button class="btn" data-fo="exports">Экспортын фолдер</button></div><p class="help" style="margin-top:12px">Бүхнийг нөөцлөх бол Backup-Studio.ps1, сэргээх бол Restore-Studio.ps1 файлыг ажиллуулна.</p></div>
    <h3>Нууцлал</h3><div class="card"><p>Программ зөвхөн энэ компьютерт хариулна. Бичвэр, хоолой, аудиог хаашаа ч илгээхгүй, хэрэглээний мэдээлэл цуглуулахгүй.</p></div>
    <h3>Сэргээх</h3><button class="btn" id="rp">Харагдацын тохиргоог анхдагч болгох</button><p class="help">Аудио, хоолой, төсөлд нөлөөлөхгүй. Студи дэх ноорог арилна.</p></div>`;
  sections($(".secs")); prefsBox($("#prf")).catch(e => toast(e.message, true)); bindMode($("#page")); $$("[data-th]").forEach(b => b.onclick = () => { SS("theme", b.dataset.th); applyTheme(); $$("[data-th]").forEach(x => x.setAttribute("aria-pressed", x === b)); }); $$("[data-lang]").forEach(b => b.onclick = () => { SS("lang", b.dataset.lang); location.reload(); }); $("#dv").onchange = e => { S.voiceId = e.target.value; SS("voiceId", S.voiceId); toast("Хадгаллаа"); }; $("#df").onchange = e => { S.settings.format = e.target.value; SS("settings", S.settings); toast("Хадгаллаа"); }; $("#dap").onchange = e => SS("autoplay", e.target.checked);
  $$("[data-fo]").forEach(b => b.onclick = () => api("/api/open-folder?which=" + b.dataset.fo, { method: "POST" }).catch(e => toast(e.message, true)));
  $("#rp").onclick = () => { if (confirm("Харагдацын тохиргоо, студийн ноорог арилна. Үргэлжлүүлэх үү?")) { Object.keys(localStorage).filter(k => k.startsWith("mvs.")).forEach(k => localStorage.removeItem(k)); location.reload(); } };
}
function helpPage() {
  setRight(null); const k = (a, b) => `<tr><td style="white-space:nowrap">${a.split("+").map(x => `<span class="kbd">${x}</span>`).join(" ")}</td><td>${b}</td></tr>`;
  $("#page").innerHTML = `<div class="secs"><h2>Тусламж</h2><h3>Эхлэх</h3><p>Хоолойн студид бичвэрээ бичээд, доод мөрөөс хоолой сонгож, «Яриа үүсгэх» дарна. Эхний удаад загвар ачаалахад 25 секунд орчим болно.</p>
    <h3>Товчлол</h3><div class="scroll-x"><table class="t"><tbody>${k("Ctrl+Enter", "Яриа үүсгэх")}${k("Ctrl+K", "Өнгө аяс оруулах")}${k("Ctrl+F", "Бичвэрээс хайж солих")}${k("Ctrl+Z", "Буцаах")}${k("Ctrl+Y", "Дахих")}${k("F9", "Бүтэн дэлгэцээр бичих")}${k("Space", "Аудио тоглуулах, зогсоох")}${k("←+→", "Аудиог 5 секундээр гүйлгэх")}</tbody></table></div>
    <h3>Өнгө аяс яагаад цөөхөн ажилладаг вэ?</h3><p>OmniVoice загвар шивнээ, инээд, санаа алдахыг л жинхэнэ утгаар нь гаргадаг. Уур, гуниг зэргийг удирдах боломж байхгүй тул тэдгээр тэмдэглэгээг уншихгүй алгасаж, танд анхааруулна. Өөрийн нэмсэн хоолойд бол тэр өнгөөр ярьсан бичлэгээ хавсаргаж ажиллуулж болно.</p>
    <h3>Нэр, гадаад үгийг буруу уншвал</h3><p>«Дуудлагын толь» хэсэгт үгийг сонсогдох ёстойгоор нь бичиж нэмнэ. Таны эх бичвэр өөрчлөгдөхгүй.</p>
    <h3>YouTube-д ашиглаж болох уу?</h3><p>Одоогоор эрх нь бүрэн баталгаажсан хоолой алга. «Монгол яригч» хоолойн загвар нээлттэй лицензтэй, гэхдээ ямар бичлэгээр сургаснаа зохиогч нь албан ёсоор зарлаагүй. Тохиргооны «Арилжааны эрх» хэсгээс уншаад өөрөө шийднэ. Бусад хоолой OmniVoice-оор ярьдаг тул болохгүй.</p>
    <h3>Удаан байвал</h3><p>«Нарийвчилсан тохиргоо» дотор боловсруулалтын алхмыг 16 болговол хоёр дахин хурдасна.</p></div>`;
  sections($(".secs"));
}
function devPage() {
  setRight(null);
  $("#page").innerHTML = `<div style="max-width:760px"><h2>Хөгжүүлэгчдэд</h2><p class="muted">Өөрийн программаас яриа үүсгэх бол энэ хаягийг ашиглана: <code>http://127.0.0.1:${location.port}</code>. Нэвтрэлт шаарддаггүй тул сүлжээнд бүү нээгээрэй.</p>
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
  <p class="muted small">Файл бүр тусдаа аудио болно. Нэг бичвэрийг хуваах бол хэсгүүдийн хооронд --- гэсэн мөр тавина. Давхардсан ажлыг алгасна.</p>
  <div class="card"><div class="row wrap"><label class="btn sm">${I("upload", 12)} Файлууд нэмэх<input type="file" id="bf" multiple accept=".txt,.docx,.srt" hidden></label>
  <select id="bv" style="width:auto;max-width:240px" aria-label="Хоолой">${usable().map(v => `<option value="${v.id}" ${v.id === S.voiceId ? "selected" : ""}>${esc(v.name_mn)}</option>`).join("")}</select>
  <label class="small muted row">Алхам <input type="number" id="bs" value="${S.settings.num_step}" min="8" max="48" style="width:64px"></label></div>
  <textarea id="bt" rows="8" style="margin-top:8px" placeholder="Нэгдүгээр хэсэг...\n---\nХоёрдугаар хэсэг..."></textarea>
  <div class="row" style="margin-top:8px"><button class="btn primary" id="bgo">Дараалалд нэмэх</button><button class="btn" id="bsch">${I("clock", 16)} Дараа үүсгэх</button><span id="bcount" class="small dim"></span></div></div>
  <div id="bsc"></div><h3>Дараалал</h3><div class="row" style="margin-bottom:8px"><button class="btn sm" id="qp" aria-label="Дарааллыг зогсоох, үргэлжлүүлэх"></button><span class="small dim" id="qinfo"></span></div><div class="scroll-x"><table class="t"><thead><tr><th>Нэр</th><th>Төлөв</th><th>Явц</th><th></th></tr></thead><tbody id="qb"></tbody></table></div></div>`;
  let files = [];
  $("#bf").onchange = async e => {
    for (const f of e.target.files) { const fd = new FormData(); fd.append("file", f); try { const r = await api("/api/import/text", { method: "POST", body: fd }); files.push({ name: f.name.replace(/\.\w+$/, ""), text: r.text }); } catch (er) { toast(`${f.name}: ${er.message}`, true); } }
    $("#bcount").textContent = `${files.length} файл бэлэн`; e.target.value = "";
  };
  $("#bsch").onclick = () => scheduleDialog(w => add(w)); $("#bgo").onclick = () => add({});
  const add = async when => {
    const parts = $("#bt").value.split(/^\s*---\s*$/m).map(s => s.trim()).filter(Boolean).map((t, i) => ({ name: `Хэсэг ${i + 1}`, text: t }));
    const items = [...files, ...parts]; if (!items.length) return toast("Бичвэр алга", true);
    try { const r = await api("/api/batch", { method: "POST", body: { items, voice_id: $("#bv").value, project_id: S.project || null, num_step: +$("#bs").value, speed: +S.settings.speed, pace_cps: +S.settings.pace_cps || 0, ...when } });
      toast(`${r.ids.length} ажил нэмэгдлээ${r.skipped_duplicates ? `, ${r.skipped_duplicates} давхардал алгаслаа` : ""}`); files = []; $("#bcount").textContent = ""; poll(); } catch (e) { toast(e.message, true); }
  };
  async function poll() {
    if (!$("#qb")) return;
    const q = await api("/api/queue"); if (!$("#qb")) return;  // the user left while it was loading
    $("#qp").textContent = q.paused ? "Дарааллыг үргэлжлүүлэх" : "Дарааллыг түр зогсоох";
    $("#qp").onclick = async () => { await api("/api/queue", { method: "POST", body: { paused: !q.paused } }); poll(); };
    scheduleRows($("#bsc"), q, poll); const hold = Object.values(q.line.holds)[0], tot = q.jobs.reduce((a, j) => a + (["queued", "running"].includes(j.status) && j.left ? j.left.mid_s : 0), 0);
    $("#qinfo").textContent = q.paused ? "Одоогийн хэсэг дуусаад зогсоно" : hold || `${q.jobs.length} ажил${tot ? `, нийт ${span(tot, tot)} орчим` : ""}${q.line.owner && q.line.owner !== "speech" ? `. ${q.line.owner_text}` : ""}`;
    $("#qb").innerHTML = q.jobs.map(j => `<tr><td>${esc(j.name)}</td><td class="small">${statusMn(j.status)}${j.left ? `<div class="dim">${leftText(j.left)}</div>` : ""}</td><td style="width:200px"><div class="prog"><i style="width:${j.progress * 100}%"></i></div></td>
      <td class="row">${["queued", "running"].includes(j.status) ? `<button class="btn sm" data-c="${j.id}">Цуцлах</button>` : `<button class="btn sm" data-r="${j.id}">Дахин оролдох</button>`}</td></tr>`).join("") || `<tr><td colspan="4" class="empty">Дараалал хоосон</td></tr>`;
    $$("[data-c]", $("#qb")).forEach(b => b.onclick = async () => { await api(`/api/jobs/${b.dataset.c}/cancel`, { method: "POST" }); poll(); });
    $$("[data-r]", $("#qb")).forEach(b => b.onclick = async () => { await api(`/api/jobs/${b.dataset.r}/retry`, { method: "POST", body: {} }); poll(); });
    clearTimeout(poll.t); poll.t = setTimeout(poll, 2000);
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
      <div class="row wrap" style="margin-top:12px"><label class="row small">Уусгах, сек <input type="number" id="ecf" value="0" step="0.1" min="0" max="3" style="width:80px"></label><label class="row small">Завсар, мс <input type="number" id="egp" value="300" step="50" min="0" max="5000" style="width:90px"></label><button class="btn" id="emg">Нэгтгэх</button></div></div><div id="mxb"></div></div>`;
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
  mixBox($("#mxb"), hs); await load();
}

// ---------------------------------------------------------------- listening lab
const LABSET = { eval20: "20 өгүүлбэрийн шалгалт", voice_pack: "Хоолойн багц", bench: "Хурдны туршилт", eval_v2: "Шинэ өгүүлбэрийн шалгалт" };
async function labPage() {
  setRight(null);
  const sets = await api("/api/lab/sets");
  const set = LS("labSet", "eval20");
  $("#page").innerHTML = `<div style="max-width:1200px"><h2>Сонсголын лаборатори</h2>
  <p class="muted small">Автомат шалгалт чихийг орлохгүй. Сонсоод үнэлбэл аль хоолой, тохиргоо хамгийн сайн болох нь тодорно. Үнэлгээ энэ компьютерт хадгалагдана.</p>
  <div class="row" style="margin-bottom:10px"><select id="lset" style="width:auto" aria-label="Аудионы багц">${sets.map(s => `<option value="${s.id}" ${s.id === set ? "selected" : ""}>${esc(LABSET[s.id] || s.id)} (${s.count})</option>`).join("")}</select>
  <div class="tabs" style="border:0"><button data-m="quick" class="on">Хурдан үнэлгээ</button><button data-m="sum">Хураангуй</button><button data-m="ab">Нууц харьцуулалт</button><button data-m="grid">Бүх клип</button></div></div>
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
  $("#lab").innerHTML = `<div class="scroll-x"><table class="t"><thead><tr><th>Хоолой</th><th>Клип</th><th title="Монгол хэлний таних загвар, илүү найдвартай">Алдаа (Монгол)</th><th title="Whisper, тоо ба товчлолыг задалсан">Алдаа (Whisper)</th><th title="Whisper, задлаагүй">Whisper түүхий</th><th>RTF</th><th>Байгалийн</th><th>Дуудлага</th><th>Хэмнэл</th><th>Өнгө аяс</th><th>Харьцуулалтад ялсан</th><th></th></tr></thead><tbody>
  ${rows.map(r => { const v = vs.find(x => x.id === r.voice); return `<tr><td><b>${esc(r.name_mn)}</b><div class="small dim">${esc(r.voice)}</div></td><td>${r.clips}</td><td><b>${pct(r.cer2_norm)}</b></td><td>${pct(r.cer_norm)}</td><td class="dim">${pct(r.cer_raw)}</td><td>${num(r.rtf)}</td>
    <td>${num(r.naturalness)}</td><td>${num(r.pronunciation)}</td><td>${num(r.rhythm)}</td><td>${num(r.emotion)}</td><td>${r.ab_games ? pct(r.ab_winrate) + ` <span class="dim small">(${r.ab_games})</span>` : "—"}</td>
    <td>${v ? `<button class="icon-btn" data-fav="${v.id}" title="Дуртай хоолой" style="${v.favorite ? "color:var(--ac)" : ""}">${I("star", 14)}</button>` : ""}</td></tr>`; }).join("") || `<tr><td colspan="12" class="empty">Өгөгдөл алга</td></tr>`}</tbody></table></div>
  <p class="small dim" style="margin-top:8px">Алдааны хувьд яриа таних загварын өөрийн алдаа орсон. Whisper Монгол хэлэнд сул тул Монгол загварыг гол үзүүлэлт болгосон. Байгалийн сонсогдох эсэхийг зөвхөн таны сонсгол шийднэ. Үнэлгээний тоо: ${rows.reduce((a, r) => a + r.ratings, 0)}.</p>`;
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
      ${group[0].normalized && group[0].normalized !== group[0].text ? `<div class="small muted">Normalize: ${esc(group[0].normalized)}</div>` : ""}<div class="scroll-x"><table class="t"></table></div></div>`);
    for (const it of group) {
      const tr = h(`<tr><td style="width:150px"><button class="icon-btn">${I("play", 14)}</button> <span class="small">${esc(it.voice.replace(/^d_/, ""))}</span></td>
        <td class="small"><div>Монгол ASR: <i>${esc(it.asr2_text ?? "хэмжээгүй")}</i> <b>${pct(it.cer2_norm)}</b></div><div class="dim">Whisper: <i>${esc(it.asr_text ?? "—")}</i> norm ${pct(it.cer_norm)} · raw ${pct(it.cer)}</div><div class="dim"> ${it.duration_s}с · gen ${it.gen_s}с · RTF ${it.rtf}</div></td><td class="rt"></td></tr>`);
      $("button", tr).onclick = () => playUrl(it.url);
      $(".rt", tr).append(rateWidget(it, set));
      $("table", card).append(tr);
    }
    $("#lab").append(card);
  }
  if (!items.length) $("#lab").innerHTML = `<div class="empty">Аудио алга</div>`;
}
async function labAB(set) {
  const items = await api("/api/lab/items?set=" + set);
  const byIdx = {}; items.forEach(i => (byIdx[i.idx] = byIdx[i.idx] || []).push(i));
  const idxs = Object.keys(byIdx).filter(k => byIdx[k].length >= 2);
  if (!idxs.length) { $("#lab").innerHTML = `<div class="empty">Харьцуулах аудио хүрэлцэхгүй байна</div>`; return; }
  const k = idxs[Math.floor(Math.random() * idxs.length)], g = byIdx[k];
  const sh = [...g].sort(() => Math.random() - .5), A = sh[0], B = sh[1];
  $("#lab").innerHTML = `<div class="card" style="max-width:680px"><div class="small dim">Аль нь илүү вэ? Хоолойн нэрийг нуусан.</div><p><b>${esc(A.text)}</b></p>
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
  const vopts = sel => S.voices.filter(v => usable().includes(v) || v.id === sel).map(v => `<option value="${v.id}" ${v.id === sel ? "selected" : ""}>${esc(v.name_mn)}</option>`).join("");
  $("#page").innerHTML = `<div style="max-width:1180px"><h2>Олон яригч</h2>
  <p class="muted small">Мөр бүрийг «Нэр: бичвэр» хэлбэрээр бичнэ. Нэргүй мөр өмнөх яригчид хамаарна. Нэг яригчийг дахин үүсгэхэд бусдынх өөрчлөгдөхгүй.</p>
  <div class="scroll-x"><table class="t" id="spk"><thead><tr><th>#</th><th>Яригч</th><th>Хоолой</th><th>Хурд</th><th>Өнгө аяс</th><th>Түвшин dB</th><th>Дараах завсар мс</th><th></th></tr></thead><tbody></tbody></table></div>
  <div class="row" style="margin:8px 0 14px"><button class="btn sm" id="addSp">+ Яригч нэмэх</button></div>
  <textarea class="editor" id="script" aria-label="Харилцан яриа" style="min-height:220px">${esc(st.script)}</textarea>
  <div class="row" style="margin-top:10px"><button class="btn primary" id="dGo">${I("play", 14)} Харилцан яриа үүсгэх</button><span class="small dim" id="dInfo"></span></div>
  <div id="dJob" style="margin-top:12px"></div></div>`;
  S.tags = S.tags || await api("/api/tags"); const tones = id => { const v = voice(id), k = engId(v); return [...(k === "omnivoice" && voice(id)?.kind === "designed" ? ["шивнэх"] : []), ...(v?.emotions || [])]; }; // only tones this voice can really speak
  const renderSp = () => {
    $("#spk tbody").innerHTML = st.speakers.map((s, i) => `<tr data-i="${i}"><td class="dim">${i + 1}</td>
      <td><input type="text" data-f="name" aria-label="Яригч" value="${esc(s.name)}" maxlength="60" style="width:130px"></td>
      <td><select data-f="voice_id" aria-label="Хоолой" style="min-width:170px">${vopts(s.voice_id)}</select></td>
      <td><input type="number" data-f="speed" aria-label="Хурд" value="${s.speed}" min="0.6" max="1.5" step="0.05" style="width:70px"></td>
      <td><select data-f="tone" aria-label="Өнгө аяс" style="min-width:120px"><option value="">Ердийн</option>${tones(s.voice_id).map(t => `<option ${s.tone === t ? "selected" : ""}>${esc(t)}</option>`).join("")}</select></td>
      <td><input type="number" data-f="volume_db" aria-label="Түвшин dB" value="${s.volume_db}" min="-20" max="6" step="0.5" style="width:70px"></td>
      <td><input type="number" data-f="pause_ms" aria-label="Дараах завсар мс" value="${s.pause_ms}" min="0" max="5000" step="50" style="width:80px"></td>
      <td class="row" style="gap:0"><button class="icon-btn" data-a="pv" title="Хоолой сонсох">${I("play", 12)}</button><button class="icon-btn" data-a="up" title="Дээш">↑</button><button class="icon-btn" data-a="dn" title="Доош">↓</button>
      <button class="icon-btn" data-a="dup" title="Хувилах">${I("copy", 12)}</button><button class="icon-btn" data-a="rm" title="Хасах">${I("trash", 12)}</button></td></tr>`).join("");
    $$("#spk [data-f]").forEach(inp => inp.onchange = () => { const i = +inp.closest("tr").dataset.i, f = inp.dataset.f; st.speakers[i][f] = ["name", "voice_id", "tone"].includes(f) ? inp.value : +inp.value; if (f === "voice_id") { st.speakers[i].tone = ""; renderSp(); } save(); });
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
  $("#addSp").onclick = () => { st.speakers.push({ name: "Яригч " + (st.speakers.length + 1), voice_id: usable()[st.speakers.length % usable().length]?.id, speed: 0.9, volume_db: 0, pause_ms: 400 }); save(); renderSp(); };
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
    if (unknown.length && !confirm(`Жагсаалтад алга: ${unknown.join(", ")}. Эдгээр мөр өмнөх яригчид хамаарна. Үргэлжлүүлэх үү?`)) return;
    const speakers = Object.fromEntries(st.speakers.map(s => [s.name, { voice_id: s.voice_id, speed: s.speed, volume_db: s.volume_db, pause_ms: s.pause_ms, tone: s.tone || "" }]));
    try {
      const r = await api("/api/dialogue", { method: "POST", body: { lines, speakers, project_id: S.project || null, name: "Харилцан яриа", num_step: +S.settings.num_step, quality: modeOf(S.settings), retakes: +(S.settings.retakes ?? 1), master: S.settings.master || "", commercial: !!S.settings.commercial } });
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
      ${j.status === "done" ? `<h3>Яригч тус бүрийн аудио</h3><div class="scroll-x"><table class="t">${spk.map(sp => { const tr = j.tracks.find(t => t.speaker === sp); return `<tr><td>${esc(sp)}</td><td class="small dim">${j.chunks.filter(c => c.speaker === sp).length} хэсэг</td>
        <td class="row">${tr ? `<button class="btn sm" data-p="${tr.url}">${I("play", 12)}</button><a class="btn sm" href="${tr.url}?download=1">Track WAV</a>` : ""}<button class="btn sm" data-regen="${esc(sp)}">Зөвхөн энэ яригчийг дахин үүсгэх</button></td></tr>`; }).join("")}</table></div>` : ""}</div>`;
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
  models: modelsPage, multi: multiPage, ab: abPage, lab: labPage, toon: toonPage, batch: batchPage, editor: editorPage, device: devicePage, settings: settingsPage, help: helpPage, dev: devPage, subs: subsPage, train: trainPage, dub: dubPage, timeline: timelinePage, quality: qualityPage, checks: checksPage };

// ---------------------------------------------------------------- theme, layout, start
function applyTheme() {
  const t = LS("theme", "dark"), eff = t === "system" ? (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark") : t;
  document.documentElement.dataset.theme = eff; $("#themeBtn").innerHTML = I(eff === "dark" ? "sun" : "moon", 18);
}
matchMedia("(prefers-color-scheme: light)").addEventListener("change", applyTheme);
matchMedia("(prefers-color-scheme: light)").addEventListener("change", applyTheme);
$("#modePill").onclick = () => go("settings"); modePill();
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
