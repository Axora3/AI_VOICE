"use strict";
// Reading failed recordings again, one or all of them, without leaving the page. Shared by the "Өгүүлбэрүүд" and "Бичлэг шалгах" steps of train.js.
// Recording starts only from Space or the button: opening the window or moving to the next sentence never records by itself.
const CHECKS = { speech: "Яриа байгаа эсэх", silence: "Чимээгүй хэсэг", noise: "Орчны чимээ", hum: "50 Гц-ийн дүнгэнээ", clipping: "Дуу тасралт", volume: "Дууны түвшин", words: "Үг дутуу эсэх", sentence: "Өгүүлбэр таарах эсэх", duplicate: "Давхардал" };
const CHECK_ST = { ok: "Тэнцсэн", warn: "Та сонсоно уу", err: "Тэнцээгүй", none: "Хэмжээгүй" };
const checkList = t => `<ul class="chk">${t.checks.map(c => `<li class="${c.state}"><span>${CHECKS[c.id]}</span><b>${CHECK_ST[c.state]}</b>${c.words ? `<small data-raw>${c.words.map(esc).join(", ")}</small>` : ""}</li>`).join("")}</ul>`;
const takeState = t => t.approved_at && t.selected ? t.fit ? ["ok", "Баталсан"] : ["err", "Баталсан ч чанарт тэнцээгүй"] : t.broken ? ["err", "Файл эвдэрсэн"] : t.approved_by === "cancelled" ? ["t2", "Болиулсан"] : !t.fit ? ["err", "Дахин бичнэ үү"] : t.approved_by === "asr" ? ["warn", "Өөр сонсогдсон, та шийднэ үү"] : t.approved_by === "rejected" ? ["err", "Татгалзсан"] : t.approved_at ? ["t2", "Өмнөх"] : ["warn", "Сонсоод батална уу"];
// the reading a sentence is judged by: a doubtful newer one waits for the user, otherwise the one that counts, otherwise the latest
const shownTake = x => x.takes.findLast(t => t.approved_by === "asr") || x.takes.find(t => t.selected) || x.takes.findLast(t => t.approved_by !== "cancelled") || x.takes.at(-1);
const takeWhy = t => { const w = t.checks.find(c => c.id === "words")?.words; return t.broken ? esc(t.broken) : t.approved_by === "asr" ? `${w ? `Энэ үг сонсогдсонгүй: <span data-raw>${w.map(esc).join(", ")}</span>. ` : ""}Ингэж сонсогдсон: <span data-raw>${esc(t.heard || "…")}</span>` : t.notes.map(esc).join(". ") || (t.approved_by === "rejected" ? "Та татгалзсан" : "Батлаагүй"); };
const micOptions = async sel => { const ds = (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === "audioinput" && d.label), cur = LS("mic", ""); sel.innerHTML = `<option value="">Анхдагч микрофон</option>` + ds.map(d => `<option value="${esc(d.deviceId)}" ${d.deviceId === cur ? "selected" : ""}>${esc(d.label)}</option>`).join(""); };
const takeVerify = id => api(`/api/train/takes/${id}/verify`, { method: "POST", bg: 1 });

// rows: sentences as /api/train/items gives them. Resolves to the number of sentences that got a good new reading.
function retakeDialog(rows, { q, plan }) {
  const many = rows.length > 1, had = !!tmic, limit = plan.retry_limit;
  let k = 0, st = "idle", count = 0, fresh = [], cur = null, tries = 0, unsent = null, msg = "", bars = [], auto = 0, orig = null, turn = 0, stopAt = 0;
  const x = () => rows[k], passed = () => !!cur && cur.fit && cur.selected && !!cur.approved_at, full = () => limit > 0 && tries >= limit && !passed();
  const d = ask("Дахин унших", `${many ? `<div class="small muted" id="rtn" role="status" style="margin-top:6px"></div><div class="prog" style="margin-top:8px"><i id="rtb"></i></div>` : ""}<p class="say" id="rts" data-raw></p><div class="warnbox small" id="rtw"></div>
    <div class="row wrap" style="margin-top:14px"><select id="rtd" aria-label="Микрофон" style="flex:1 1 220px;width:auto;min-width:0"><option value="">Анхдагч микрофон</option></select><button class="btn sm" id="rto">Микрофон нээх</button></div>
    <canvas class="wave" id="rtv" style="margin-top:14px" aria-hidden="true"></canvas><div class="meter" style="max-width:none;margin:8px 0 0" role="img" aria-label="Микрофоны түвшин"><i id="rtm"></i></div>
    <div id="rtq" role="status" aria-live="polite"></div><div class="row" style="justify-content:center"><button class="btn primary" id="rtr" autofocus></button><button class="btn" id="rtl">Шинийг сонсох</button></div><div id="rtc"></div>
    <div class="row wrap" id="rtf"><button class="btn ghost" id="rtx">Болих</button><span class="sp"></span>${many ? `<button class="btn" id="rtk">Дараагийнх руу</button>` : ""}<button class="btn primary" id="rty">Хадгалах</button></div>`, "wide-d retake");
  const $d = s => $(s, d), alive = () => d.isConnected && d.open;

  const paint = () => {
    const c = $d("#rtv"); if (!c) return; const r = devicePixelRatio, w = c.width = c.clientWidth * r, H = c.height = c.clientHeight * r, g = c.getContext("2d"), css = getComputedStyle(document.documentElement), step = 4 * r, n = Math.floor(w / step), v = bars.slice(-n); g.fillStyle = css.getPropertyValue(st === "rec" ? "--ac" : "--t3") || "#888";
    v.forEach((m, i) => { const b = Math.max(2 * r, m * H * .95); g.fillRect((n - v.length + i) * step, (H - b) / 2, step * .55, b); });
  };
  const openHere = async () => { const m = await openMic("#rtm"), base = m.level; let top = 0, i = 0; m.level = v => { base(v); top = Math.max(top, v); if (++i % 12 === 0) { bars.push(top); if (bars.length > 600) bars.shift(); top = 0; paint(); } }; micOptions($d("#rtd")).catch(() => { }); $d("#rto").hidden = true; return m; };

  function draw() {
    if (!alive()) return; const t = cur, no = full(), busy = st === "save" || st === "check", rb = $d("#rtr");
    if (many) { $d("#rtn").textContent = `Дахин унших ${k + 1}/${rows.length}`; $d("#rtb").style.width = k / rows.length * 100 + "%"; }
    rb.className = `btn ${st === "rec" ? "live" : passed() ? "" : "primary"}`; rb.disabled = busy || no || !!unsent; rb.innerHTML = `${st === "rec" ? "Зогсоох" : st === "count" ? "Тооллыг болих" : fresh.length ? "Дахин бичих" : "Бичих"} <span class="kbd">Space</span>`;
    const say = msg ? ["err", msg] : st === "count" ? ["", ""] : st === "rec" ? ["ac", "Бичиж байна. Уншаад Space дарна уу"] : st === "save" ? ["t2", "Хадгалж байна…"] : st === "check" ? ["t2", "Дууны чанар хэмжсэн. Бичвэртэй тулгаж байна…"] : !t ? ["t2", `Бэлэн болмогц Space дарна уу. ${plan.countdown || 3} тоолоод бичиж эхэлнэ`]
      : passed() ? ["ok", many && plan.auto_next && k < rows.length - 1 ? "Тэнцлээ. Дараагийн өгүүлбэр рүү шилжинэ" : "Тэнцлээ. Энэ бичлэг сонгогдсон"] : t.fit ? ["warn", t.approved_by === "asr" ? "Яриа танигч өөрөөр сонссон. Танигч ч алддаг тул өөрөө сонсоод, зөв бол хадгална уу" : "Сонсоод, болж байвал хадгална уу"] : ["err", "Тэнцээгүй. Дахин уншаарай"];
    $d("#rtq").innerHTML = st === "count" ? `<b class="cnt">${count}</b>` : `<span style="color:var(--${say[0]})">${say[1]}</span>${no && st === "idle" ? `<br><span class="muted small">${limit} удаа уншлаа. Өгүүлбэр жагсаалтад үлдэнэ, дараа дахин уншиж болно</span>` : ""}${unsent ? ` <button class="btn sm" id="rtu">Дахин илгээх</button>` : ""}`;
    if ($d("#rtu")) $d("#rtu").onclick = () => send(unsent);
    $d("#rtc").innerHTML = t && !busy ? `${passed() ? "" : `<p class="small">${takeWhy(t)}</p>`}${checkList(t)}` : "";
    $d("#rtl").hidden = !t || st !== "idle"; $d("#rtx").disabled = st === "save"; $d("#rty").disabled = st !== "idle" || !t || !passed() && !t.fit && plan.hold_bad; if (many) $d("#rtk").disabled = st !== "idle"; $d("#rtd").disabled = st !== "idle"; paint();
  }
  function load() {
    const o = shownTake(x()); orig = x().takes.find(t => t.selected && t.approved_at)?.id || null; clearTimeout(auto); st = "idle"; fresh = []; cur = null; tries = 0; msg = ""; bars = []; PV.stop();
    $d("#rts").textContent = x().text; $d("#rtw").innerHTML = `<div class="row wrap"><span style="flex:1 1 240px">${takeWhy(o)}</span>${o.broken ? "" : `<button class="btn sm" id="rtp">Өмнөхийг сонсох</button>`}</div>`; if ($d("#rtp")) $d("#rtp").onclick = e => { clearTimeout(auto); playUrl(o.url, e.currentTarget); e.currentTarget.blur(); }; draw();
  }
  const fail = e => { st = "idle"; msg = micError(e) + (e.name === "NotAllowedError" ? ". Хаягийн мөрний зүүн талын тэмдэг дээр дарж микрофоныг зөвшөөрөөд дахин оролдоно уу" : ". Залгуурыг шалгаад дахин оролдоно уу"); closeMic(); if ($d("#rto")) $d("#rto").hidden = false; draw(); };
  async function send(u) {
    st = "save"; msg = ""; draw(); let t;
    try { const r = await fetch(`/api/train/takes/${u.id}?${q}&sid=${u.sid}&text=${encodeURIComponent(u.text)}`, { method: "PUT", body: u.wav, headers: { "Content-Type": "audio/wav" } }); t = await r.json(); if (!r.ok) { unsent = null; throw new Error(t.detail); } }
    catch (e) { st = "idle"; if (e instanceof TypeError) { unsent = u; msg = "Бичлэг хадгалагдаагүй байна. Сервертэй холбогдсоны дараа дахин илгээнэ үү. Энэ цонхыг бүү хаагаарай."; } else msg = esc(e.message); return draw(); }
    unsent = null; fresh.push(t.id); cur = t; if (tmic && !FAKE_MIC.test(tmic.label || "fake")) api("/api/checks/record", { method: "PUT", body: { data: { retake: true, space: u.space || undefined, device: tmic.label } } }).catch(() => { });
    if (plan.check && t.fit) { st = "check"; draw(); try { t = await takeVerify(t.id); } catch { toast("Бичвэртэй тулгаж чадсангүй. Өөрөө сонсоод шийднэ үү", true); } if (!alive()) return; cur = t; }
    st = "idle"; if (!passed()) tries++; draw();
    if (passed() && many && plan.auto_next && k < rows.length - 1) auto = setTimeout(next, 1800);
  }
  async function stop(space) {
    clearTimeout(stopAt); const m = tmic, w = m.stop(); st = "idle"; if (w.size < 44 + m.ctx.sampleRate) { msg = "Хэт богино байна. Дахин уншина уу"; return draw(); }
    await send({ id: crypto.randomUUID().replaceAll("-", ""), sid: x().sid, text: x().text, wav: w, space });
  }
  async function toggle(space) {
    if (st === "count") { turn++; st = "idle"; return draw(); } if (st === "rec") return stop(space); if (st !== "idle" || full() || unsent) return;
    clearTimeout(auto); PV.stop(); msg = ""; const my = ++turn; st = "count"; count = plan.countdown || 3; draw(); // counted before the microphone is asked for, so that a second Space cancels everything
    try {
      const m = await openHere(); if (my !== turn || !alive()) { if (!alive() && !had) closeMic(); return; }
      for (; count > 0; count--) { draw(); await new Promise(r => setTimeout(r, 1000)); if (my !== turn || !alive()) return; }
      cur = null; bars = []; m.start(); m.seen = 0; st = "rec"; draw(); setTimeout(() => { if (st === "rec" && my === turn && m.seen < .003) { $d("#rtq").innerHTML = `<span style="color:var(--err)">Микрофоноос дуу ирэхгүй байна. Windows-ийн дууны тохиргоо, сонгосон микрофоноо шалгана уу</span>`; } }, 1500);
      stopAt = setTimeout(() => { if (st === "rec" && my === turn) stop(space); }, 30000); // a forgotten recording
    } catch (e) { if (my === turn && alive()) fail(e); }
  }
  function next() { clearTimeout(auto); if (!alive()) return; if (passed()) done.add(x().sid); if (k < rows.length - 1) { k++; load(); $d("#rtr").focus(); } else d.close(); }
  async function save() { clearTimeout(auto); try { if (!passed()) { cur = await api(`/api/train/takes/${cur.id}/decide?good=true`, { method: "POST" }); } done.add(x().sid); next(); } catch (e) { toast(e.message, true); } }
  async function undo() { // everything read in this window for this sentence stops counting; the sound stays in the history
    clearTimeout(auto); turn++; if (st === "rec") tmic?.stop(); st = "idle"; for (const id of fresh) await api(`/api/train/takes/${id}/withdraw${orig ? "?back=" + orig : ""}`, { method: "POST" }).catch(e => toast(e.message, true)); fresh = []; cur = null;
  }
  const done = new Set();
  const quit = async keep => { if (st === "save") return; if (unsent && !confirm("Сүүлийн бичлэг хадгалагдаагүй байна. Хаах уу?")) return; if (!(keep && passed())) await undo(); d.close(); };
  $d("[data-x]").onclick = () => quit(true); d.addEventListener("cancel", e => { e.preventDefault(); quit(true); }); $d("#rtx").onclick = () => quit(false); $d("#rty").onclick = save; if (many) $d("#rtk").onclick = next;
  $d("#rtr").onclick = e => { e.currentTarget.blur(); toggle(); }; $d("#rtl").onclick = e => { clearTimeout(auto); playUrl(cur.url, e.currentTarget); e.currentTarget.blur(); };
  $d("#rto").onclick = () => { msg = ""; openHere().then(draw, fail); }; $d("#rtd").onchange = e => { SS("mic", e.target.value); closeMic(); msg = ""; openHere().then(draw, fail); };
  const key = e => { if (e.code !== "Space" || e.target.matches?.("select,input,textarea,button:not(#rtr)")) return; e.preventDefault(); e.stopPropagation(); if (!e.repeat) toggle(true); };
  const gone = () => { turn++; clearTimeout(stopAt); st = "idle"; msg = "Микрофон салсан. Дутуу уншсаныг хадгалаагүй. Залгаад дахин оролдоно уу"; if ($d("#rto")) $d("#rto").hidden = false; draw(); }, leave = e => { if (unsent || st === "rec") e.preventDefault(); };
  addEventListener("keydown", key, true); document.addEventListener("miclost", gone); addEventListener("beforeunload", leave);
  load(); if (tmic) openHere().then(draw, fail);
  return new Promise(ok => d.addEventListener("close", () => { turn++; clearTimeout(auto); clearTimeout(stopAt); if (st === "rec") tmic?.stop(); if (passed()) done.add(x().sid); removeEventListener("keydown", key, true); document.removeEventListener("miclost", gone); removeEventListener("beforeunload", leave); if (!had) closeMic(); ok(done.size); }));
}

// The retake settings, stored with the person's plan on the server. put(change) saves and returns the new plan.
function retakePrefs(el, plan, put) {
  const box = [["check", "Бичлэг бүрийг автоматаар шалгах", "Унтраавал дууны чанарыг хэмжсээр байна, харин бичвэртэй тулгахгүй"], ["offer", "Алдаа гарвал дахин уншихыг санал болгох"], ["hold_bad", "Чанаргүй бичлэгийг сургалтад оруулахгүй", "Унтраавал таны өөрөө баталсан чанаргүй бичлэг ч сургалтад орно"], ["auto_next", "Тэнцсэн үед дараагийн өгүүлбэр рүү шилжих"], ["retry_end", "Алдаатай өгүүлбэрийг төгсгөлд дахин унших"]];
  const draw = () => {
    el.innerHTML = `<div class="prefs">${box.map(([k, l, t]) => `<div class="row"><label class="row"><input type="checkbox" data-pk="${k}" ${plan[k] ? "checked" : ""}> ${l}</label>${t ? tip(t) : ""}</div>`).join("")}<div class="row"><label class="row"><input type="checkbox" checked disabled> Өмнөх бичлэгийн хувилбаруудыг хадгалах</label>${tip("Үргэлж асаалттай. Студи таны бичлэгийг өөрөө хэзээ ч устгахгүй")}</div></div>
      <div class="lab" style="margin-top:16px">Хэзээ дахин унших</div><div class="seg wrap" role="group" aria-label="Хэзээ дахин унших">${[["now", "Шууд"], ["end", "Бүгдийг дуусгаад"], ["manual", "Гараар шийднэ"]].map(([v, l]) => `<button data-pm="${v}" aria-pressed="${plan.retry_mode === v}">${l}</button>`).join("")}</div>
      <div class="lab" style="margin-top:14px">Нэг өгүүлбэрийг хэдэн удаа дахин унших</div><div class="seg wrap" role="group" aria-label="Нэг өгүүлбэрийг хэдэн удаа дахин унших">${[[1, "1 удаа"], [2, "2 удаа"], [3, "3 удаа"], [0, "Хязгааргүй"]].map(([v, l]) => `<button data-pl="${v}" aria-pressed="${plan.retry_limit === v}">${l}</button>`).join("")}</div>
      <p class="help">Бичлэг хэзээ ч өөрөө эхлэхгүй. Та Space эсвэл «Бичих» дарснаар л эхэлнэ.</p>`;
    const set = async c => { try { plan = await put(c); } catch (e) { toast(e.message, true); } if (el.isConnected) draw(); };
    $$("[data-pk]", el).forEach(b => b.onchange = () => set({ [b.dataset.pk]: b.checked })); $$("[data-pm]", el).forEach(b => b.onclick = () => set({ retry_mode: b.dataset.pm })); $$("[data-pl]", el).forEach(b => b.onclick = () => set({ retry_limit: +b.dataset.pl }));
  }; draw();
}
