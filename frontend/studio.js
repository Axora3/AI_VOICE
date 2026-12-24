/* MONGOL VOICE STUDIO — Subtitle, Voice Training, Dubbing, Quick Evaluation pages. Uses helpers from app.js. */
"use strict";

// ---------------------------------------------------------------- subtitle studio
async function subsPage() {
  setRight(null);
  const hs = (await api("/api/history?status=done&limit=300")).filter(g => g.engine !== "edit");
  const sel = hs.some(g => g.id === LS("subSel")) ? LS("subSel") : hs[0]?.id;
  $("#page").innerHTML = `<div class="wide"><h2>Хадмалын студи</h2>
    <p class="muted small">Үг бүрийн хугацааг бодит аудиотой нь тааруулж гаргана. Дараа нь мөр бүрийг гараар засаж болно.</p>
    ${hs.length ? `<div class="row wrap"><select id="sg" style="max-width:420px" aria-label="Аудио">${hs.map(g => `<option value="${g.id}" ${g.id === sel ? "selected" : ""}>${esc(g.name)} · ${g.duration_s}с</option>`).join("")}</select>
    <button class="btn primary" id="sal">Хугацаа тааруулах</button><span id="sst" class="small muted" role="status"></span></div><div id="sbody" style="margin-top:12px"></div>` : `<div class="empty">Бэлэн аудио алга. Эхлээд Хоолойн студид аудио үүсгэнэ үү.</div>`}</div>`;
  if (!hs.length) return;
  let audio = null, dirty = false;
  const id = () => $("#sg")?.value;
  const show = async () => {
    const my = id(); SS("subSel", my);
    const d = await api(`/api/history/${my}/align`);
    if (id() !== my) return;
    $("#sst").textContent = d.status === "running" ? "Тааруулж байна…" : d.status.startsWith("error") ? d.status : "";
    $("#sal").disabled = d.status === "running";
    if (d.status === "running") return setTimeout(show, 1500);
    if (d.status !== "done") { $("#sbody").innerHTML = `<div class="empty">Энэ аудионы хугацааг хараахан тааруулаагүй байна.</div>`; return; }
    const low = d.words.filter(w => w.p == null || w.p < 0.3).length;
    $("#sbody").innerHTML = `<audio controls id="sau" src="/api/history/${my}/audio" style="width:100%"></audio>
      <p class="small muted">${d.words.length} үг · ${d.cues.length} мөр${d.edited ? " · гараар зассан" : ""}${low ? ` · <span style="color:var(--warn)">${low} үгийн хугацаа эргэлзээтэй</span>` : ""}${d.failed_chunks ? ` · <span style="color:var(--err)">${d.failed_chunks} хэсэг таараагүй</span>` : ""}</p>
      <div class="words" id="sw">${d.words.map(w => `<span ${w.s != null ? `data-s="${w.s}" data-e="${w.e}"` : ""} class="${w.p == null || w.p < 0.3 ? "low" : ""}" title="${w.s != null ? `${w.s}–${w.e}с · итгэл ${w.p}` : "хугацаа тогтоогоогүй"}">${esc(w.w)}</span>`).join(" ")}</div>
      <div class="scroll-x"><table class="t" id="sc"><thead><tr><th style="width:40px"></th><th style="width:110px">Эхлэл (с)</th><th style="width:110px">Төгсгөл (с)</th><th>Бичвэр</th></tr></thead><tbody>
      ${d.cues.map((c, i) => `<tr><td><button class="icon-btn" data-p="${i}" aria-label="Мөрийг тоглуулах">${I("play", 12)}</button></td><td><input type="number" step="0.05" min="0" value="${c.start}" data-k="start" aria-label="Эхлэл"></td><td><input type="number" step="0.05" min="0" value="${c.end}" data-k="end" aria-label="Төгсгөл"></td><td><input type="text" value="${esc(c.text)}" data-k="text" maxlength="500" aria-label="Бичвэр"></td></tr>`).join("")}</tbody></table></div>
      <div class="row wrap" style="margin-top:10px"><button class="btn primary" id="ssv" disabled>Засварыг хадгалах</button>${["srt", "vtt", "json"].map(f => `<a class="btn" data-x href="/api/history/${my}/cues.${f}">${f.toUpperCase()}</a>`).join("")}</div>`;
    audio = $("#sau"); dirty = false; let stopAt = null;
    audio.ontimeupdate = () => { const t = audio.currentTime; $$("#sw [data-s]").forEach(w => w.classList.toggle("on", t >= +w.dataset.s && t < +w.dataset.e)); if (stopAt && t >= stopAt) { audio.pause(); stopAt = null; } };
    $$("#sw [data-s]").forEach(w => w.onclick = () => { stopAt = null; audio.currentTime = +w.dataset.s; audio.play(); });
    const rows = () => $$("#sc tbody tr").map(r => Object.fromEntries($$("[data-k]", r).map(i => [i.dataset.k, i.dataset.k === "text" ? i.value.trim() : +i.value])));
    $$("#sc [data-p]").forEach(b => b.onclick = () => { const c = rows()[+b.dataset.p]; audio.currentTime = c.start; stopAt = c.end; audio.play(); });
    $$("#sc input").forEach(i => i.oninput = () => { dirty = true; $("#ssv").disabled = false; });
    $("#ssv").onclick = async () => { try { await api(`/api/history/${my}/cues`, { method: "PUT", body: { cues: rows() } }); dirty = false; $("#ssv").disabled = true; toast("Хадгаллаа"); } catch (e) { toast(e.message, true); } };
    $$("[data-x]").forEach(a => a.onclick = e => { if (dirty) { e.preventDefault(); toast("Эхлээд засвараа хадгална уу", true); } });
  };
  $("#sg").onchange = show;
  $("#sal").onclick = async () => { if (dirty && !confirm("Хадгалаагүй засвар алдагдана. Үргэлжлүүлэх үү?")) return; try { await api(`/api/history/${id()}/align`, { method: "POST" }); show(); } catch (e) { toast(e.message, true); } };
  show().catch(e => toast(e.message, true));
}

// ---------------------------------------------------------------- PCM recorder (real 16-bit WAV, not webm)
class PcmRecorder {
  async open(deviceId) {
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: { deviceId: deviceId ? { exact: deviceId } : undefined, channelCount: 1, echoCancellation: false, noiseSuppression: false, autoGainControl: false, sampleRate: 48000 } });
    this.ctx = new AudioContext({ sampleRate: 48000 });
    const code = "registerProcessor('pcm', class extends AudioWorkletProcessor{process(i){if(i[0][0])this.port.postMessage(i[0][0].slice());return true}})";
    await this.ctx.audioWorklet.addModule(URL.createObjectURL(new Blob([code], { type: "text/javascript" })));
    const node = new AudioWorkletNode(this.ctx, "pcm");
    this.ctx.createMediaStreamSource(this.stream).connect(node); node.connect(this.ctx.destination);
    this.buf = []; this.on = false;
    node.port.onmessage = e => { let m = 0; for (const x of e.data) m = Math.max(m, Math.abs(x)); this.level?.(m); if (this.on) this.buf.push(e.data); };
  }
  start() { this.buf = []; this.on = true; }
  stop() { this.on = false; return PcmRecorder.wav(this.buf, this.ctx.sampleRate); }
  close() { this.stream?.getTracks().forEach(t => t.stop()); this.ctx?.close().catch(() => { }); }
  static wav(parts, sr) {
    const n = parts.reduce((a, p) => a + p.length, 0), v = new DataView(new ArrayBuffer(44 + n * 2)), s = (o, t) => [...t].forEach((c, i) => v.setUint8(o + i, c.charCodeAt(0)));
    s(0, "RIFF"); v.setUint32(4, 36 + n * 2, true); s(8, "WAVEfmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
    v.setUint32(24, sr, true); v.setUint32(28, sr * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); s(36, "data"); v.setUint32(40, n * 2, true);
    let o = 44; for (const p of parts) for (const x of p) { v.setInt16(o, Math.max(-1, Math.min(1, x)) * 32767, true); o += 2; }
    return new Blob([v.buffer], { type: "audio/wav" });
  }
}

// ---------------------------------------------------------------- voice training
async function trainPage() {
  setRight(null);
  let st = await api("/api/train/state");
  const rd = await api("/api/train/readiness");
  const next = () => st.sentences.find(s => !st.clips[s.idx] && !st.skipped.includes(s.idx))?.idx ?? 0;
  let i = next(), rec = null, busy = false;
  $("#page").innerHTML = `<div class="wide"><h2>Хоолой сургах</h2>
    <div class="card" id="tc" ${st.consent ? "hidden" : ""}><p style="margin-top:0">Бичлэг зөвхөн энэ компьютер дээр хадгалагдана.</p><label class="row"><input type="checkbox" id="tcon"> Энэ бол миний өөрийн хоолой, би үүнийг сургалтад ашиглахыг зөвшөөрч байна</label></div>
    <div id="tmain" ${st.consent ? "" : "hidden"}><div class="card rec"><div class="row small muted"><span id="tn"></span><span class="sp"></span><span id="tp"></span></div><div class="prog"><i id="tb"></i></div>
      <p class="say" id="tt"></p><div class="meter" aria-hidden="true"><i id="tm"></i></div><div id="tq" class="small" role="status"></div>
      <div class="row wrap" style="justify-content:center;margin-top:12px"><button class="btn" id="tprev">Өмнөх</button><button class="btn primary" id="trec">Бичих <span class="kbd">Space</span></button><button class="btn" id="tplay">Сонсох</button><button class="btn" id="tnext">Дараах</button><button class="btn ghost" id="tskip">Алгасах</button></div></div>
      <div class="row wrap" style="margin-top:10px"><label class="small muted row">Микрофон <select id="tdev" style="width:auto;max-width:320px"><option value="">Анхдагч</option></select></label><span class="sp"></span><button class="btn" id="tchk">Бичвэртэй тулгах</button><a class="btn" id="tex" href="/api/train/export">Бичлэгүүдийг татах (ZIP)</a></div></div>
    <h3>Энэ компьютер дээр сургах боломж</h3><div class="card">${rd.checks.map(c => `<div class="row small"><i class="dot ${c.ok ? "ok" : "err"}"></i>${esc(c.name)}<span class="muted">${esc(c.note)}</span></div>`).join("")}
      ${rd.can_train ? "" : `<p class="small" style="margin-bottom:0">${esc(rd.alternative)}</p>`}<div id="trun" style="margin-top:16px"></div></div></div>`;
  const drawRun = async () => {
    const { run: r } = await api("/api/train/run"), el = $("#trun"); if (!el) return; const live = r && ["loading", "training"].includes(r.status), ST = { loading: "Бэлтгэж байна", training: "Сургаж байна", done: "Дууссан", stopped: "Зогсоосон", failed: "Алдаа гарсан", interrupted: "Тасарсан" };
    const better = r?.best != null && r.val_before != null && r.best < r.val_before;
    el.innerHTML = `${r ? `<div class="row"><b>${ST[r.status]}</b><span class="sp"></span><span class="small muted">${r.step} / ${r.steps} алхам${live && r.eta_s ? `, ${fmtT(r.eta_s)} орчим үлдлээ` : ""}</span></div><div class="prog"><i style="width:${r.step / r.steps * 100}%"></i></div>${r.error ? `<div class="errbox">${esc(r.error)}</div>` : ""}${r.val_before != null ? `<p class="small muted">Шалгах бичлэгийн алдаа: эхэнд ${r.val_before}, хамгийн сайн ${r.best}. ${better ? "Багассан нь таны хоолойд ойртсон гэсэн үг." : live ? "" : "Багасаагүй тул энэ сургалт хоолойг сайжруулаагүй."}</p>` : ""}` : ""}
      <div class="row wrap">${live ? `<button class="btn" id="tstop">Зогсоох</button><span class="small muted">Сургалтын үед яриа үүсгэх ажил хүлээнэ.</span>` : `<button class="btn ${rd.can_train ? "primary" : ""}" id="tgo" ${rd.can_train ? "" : "disabled"}>${r ? "Шинээр сургах" : "Сургалт эхлүүлэх"}</button>${r?.resumable && r.status !== "done" ? `<button class="btn" id="tres">Үргэлжлүүлэх</button>` : ""}${r?.adapter && better ? `<button class="btn primary" id="tuse">Санд хадгалах</button>` : ""}`}</div>`;
    const act = f => async e => { e.currentTarget.disabled = true; try { await f(); } catch (x) { toast(x.message, true); } drawRun(); }, on = (id, f) => { const b = $(id); if (b) b.onclick = act(f); };
    on("#tgo", () => api("/api/train/run", { method: "POST" })); on("#tres", () => api("/api/train/run?resume=true", { method: "POST" })); on("#tstop", () => api("/api/train/run/stop", { method: "POST" }));
    on("#tuse", async () => { const v = await api("/api/train/run/voice", { method: "POST" }); await loadVoices(); setVoice(v.id); toast("Сургасан хоолой санд орлоо. Студид сонгогдсон."); });
    if (live) setTimeout(drawRun, 3000);
  }; drawRun().catch(() => { });
  const alive = () => !!$("#tmain");
  const draw = () => {
    const s = st.sentences[i], c = st.clips[i];
    $("#tn").textContent = `${i + 1} / ${st.sentences.length} · ${s.category}`; $("#tp").textContent = `${st.usable} ашиглах боломжтой · ${st.usable_minutes} минут`;
    $("#tb").style.width = st.recorded / st.sentences.length * 100 + "%"; $("#tt").textContent = s.text;
    $("#tplay").disabled = !c || rec?.on; $("#tprev").disabled = i === 0 || rec?.on; $("#tnext").disabled = i === st.sentences.length - 1 || rec?.on; $("#tskip").disabled = !!c || rec?.on;
    $("#trec").innerHTML = rec?.on ? `Зогсоох <span class="kbd">Space</span>` : `${c ? "Дахин бичих" : "Бичих"} <span class="kbd">Space</span>`; $("#trec").classList.toggle("live", !!rec?.on);
    $("#tq").innerHTML = c ? `<span style="color:var(--${c.ok ? "ok" : "err"})">${c.ok ? "Сайн бичигдлээ" : "Дахин бичнэ үү"}</span> · ${c.duration_s}с${c.notes.length ? " · " + c.notes.map(esc).join(", ") : ""}` : "&nbsp;";
    $("#tex").classList.toggle("off", !st.usable);
  };
  const toggle = async () => {
    if (busy) return; busy = true;
    try {
      if (!rec) {
        const r = new PcmRecorder(); await r.open($("#tdev").value); rec = r;
        r.level = m => { const b = $("#tm"); if (!b) { r.close(); return; } b.style.width = Math.min(100, m * 100) + "%"; b.className = m > 0.98 ? "clip" : m > 0.7 ? "hot" : ""; };
        const ds = (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === "audioinput"), cur = $("#tdev").value;
        $("#tdev").innerHTML = `<option value="">Анхдагч</option>` + ds.map(d => `<option value="${esc(d.deviceId)}" ${d.deviceId === cur ? "selected" : ""}>${esc(d.label)}</option>`).join("");
      }
      if (!rec.on) { _pv?.pause(); rec.start(); draw(); } else {
        const wav = rec.stop(), at = i; draw();
        const r = await fetch(`/api/train/clips/${at}`, { method: "PUT", body: wav, headers: { "Content-Type": "audio/wav" } });
        const j = await r.json(); if (!r.ok) throw new Error(j.detail); st = await api("/api/train/state"); if (alive()) draw();
      }
    } catch (e) { if (rec && !rec.on) { rec.close(); rec = null; } toast(e.name === "NotAllowedError" ? "Микрофоны зөвшөөрөл өгөөгүй байна" : e.name === "NotFoundError" ? "Микрофон олдсонгүй" : e.message, true); if (alive()) draw(); } finally { busy = false; }
  };
  $("#tcon").onchange = async e => { if (e.target.checked) { await api("/api/train/consent", { method: "POST" }); st.consent = true; $("#tc").hidden = true; $("#tmain").hidden = false; } };
  $("#trec").onclick = e => { e.currentTarget.blur(); toggle(); }; $("#tplay").onclick = () => playUrl(`/api/train/clips/${i}?t=${st.clips[i].at}`);
  $("#tprev").onclick = () => { i--; draw(); }; $("#tnext").onclick = () => { i++; draw(); };
  $("#tskip").onclick = async () => { await api(`/api/train/skip/${i}`, { method: "POST" }); st.skipped.push(i); i = next(); draw(); };
  $("#tchk").onclick = async e => { const b = e.currentTarget, old = b.textContent; b.disabled = true; b.textContent = "Тулгаж байна…"; try { const r = await api("/api/train/check", { method: "POST" }); st = await api("/api/train/state"); if (alive()) draw(); toast(r.checked ? `${r.checked} бичлэг шалгалаа. ${r.suspicious} нь бичвэрээсээ зөрж байна${r.left ? `, ${r.left} үлдлээ` : ""}` : "Шалгах шинэ бичлэг алга"); } catch (x) { toast(x.message, true); } b.disabled = false; b.textContent = old; };
  $("#tdev").onchange = () => { rec?.close(); rec = null; }; $("#tex").onclick = e => { if (!st.usable) { e.preventDefault(); toast("Ашиглах боломжтой бичлэг алга", true); } };
  const key = e => { if (!alive()) { removeEventListener("keydown", key, true); rec?.close(); return; } if (e.code !== "Space" || e.repeat || !st.consent || e.target.matches("input,select,textarea,a")) return; e.preventDefault(); e.stopPropagation(); toggle(); };
  addEventListener("keydown", key, true); draw();
}

// ---------------------------------------------------------------- dubbing
async function dubPage() {
  setRight(null); await loadVoices();
  const list = await api("/api/dub"), cur = list.some(p => p.id === LS("dubSel")) ? LS("dubSel") : null;
  if (cur) return dubProject(cur);
  $("#page").innerHTML = `<div class="wide"><h2>Дуу оруулгын студи</h2><p class="muted small">Видеог Монгол хоолойтой болгоно. Орчуулгыг та өөрөө оруулж, шалгана. Эх видео өөрчлөгдөхгүй.</p>
    <div class="row"><label class="btn primary">${I("upload", 14)} Видео нээх<input type="file" id="dv" accept=".mp4,.mkv,.mov,.webm,.avi" hidden></label><span id="dst" class="small muted" role="status"></span></div>
    ${list.length ? `<div class="scroll-x"><table class="t" style="margin-top:14px"><thead><tr><th>Төсөл</th><th>Хугацаа</th><th>Хэсэг</th><th></th></tr></thead><tbody>${list.map(p => `<tr><td><button class="link" data-o="${p.id}">${esc(p.name)}</button></td><td>${fmtT(p.duration)}</td><td>${p.segments}</td><td><button class="icon-btn" data-d="${p.id}" aria-label="Устгах">${I("trash", 14)}</button></td></tr>`).join("")}</tbody></table></div>` : `<div class="empty">Төсөл алга. Видео нээж эхлээрэй.</div>`}</div>`;
  $("#dv").onchange = async e => {
    const f = e.target.files[0]; if (!f) return; $("#dst").textContent = "Видеог бэлдэж байна…";
    try { const r = await fetch("/api/dub/upload?filename=" + encodeURIComponent(f.name), { method: "POST", body: f }); const j = await r.json(); if (!r.ok) throw new Error(j.detail); SS("dubSel", j.id); dubPage(); } catch (er) { $("#dst").textContent = ""; toast(er.message, true); }
  };
  $$("[data-o]").forEach(b => b.onclick = () => { SS("dubSel", b.dataset.o); dubPage(); });
  $$("[data-d]").forEach(b => b.onclick = async () => { if (confirm("Энэ төсөл болон программ доторх видеоны хуулбарыг устгах уу? Таны эх файл хэвээр үлдэнэ.")) { await api("/api/dub/" + b.dataset.d, { method: "DELETE" }); dubPage(); } });
}
async function dubProject(id) {
  let p = await api("/api/dub/" + id), dirty = false;
  const spk = () => [...new Set(p.segments.map(s => s.speaker))];
  const collect = () => { $$("#ds tbody tr").forEach((r, i) => $$("[data-k]", r).forEach(x => p.segments[i][x.dataset.k] = x.type === "number" ? +x.value : x.value.trim() || (x.dataset.k === "speaker" ? "Яригч 1" : ""))); $$("[data-v]").forEach(x => p.voices[x.dataset.v] = x.value); p.background = +$("#dbg").value; };
  const save = async () => { collect(); const v = Object.fromEntries(spk().map(s => [s, p.voices[s] || S.voiceId])); p = { ...p, ...await api("/api/dub/" + id, { method: "PUT", body: { name: p.name, segments: p.segments, voices: v, background: p.background } }) }; dirty = false; };
  const draw = () => {
    const done = p.job_state?.status === "done", over = (p.fit || []).filter(f => f.overflow_s > 0);
    const step = !p.segments.length ? 1 : !p.segments.some(s => s.text) ? 2 : !done ? 3 : !p.ready ? 4 : 5;
    $("#page").innerHTML = `<div class="wide"><div class="row"><button class="btn sm" id="dback">Бүх төсөл</button><h2 style="margin:0">${esc(p.name)}</h2></div>
      <ol class="steps">${["Бичвэр таних", "Орчуулга", "Дуу үүсгэх", "Нийлүүлэх", "Экспорт"].map((x, k) => `<li class="${k + 1 < step ? "ok" : k + 1 === step ? "on" : ""}">${x}</li>`).join("")}</ol>
      <video controls id="dvid" src="/api/dub/${id}/file/${p.ready ? "video" : "source"}?v=${p.ready ? p.job : ""}"></video>
      ${p.error ? `<div class="errbox">${esc(p.error)}</div>` : ""}<div id="dbusy" class="small muted" role="status"></div>
      <div class="row wrap" style="margin:10px 0"><button class="btn" id="dtr" ${p.has_audio ? "" : "disabled"}>Яриаг таних</button><label class="btn">Эх хадмал (SRT)<input type="file" data-srt="0" accept=".srt" hidden></label><label class="btn">Орчуулга (SRT)<input type="file" data-srt="1" accept=".srt" hidden></label><span class="sp"></span>
        <button class="btn ${step === 3 ? "primary" : ""}" id="dg" ${p.segments.some(s => s.text) ? "" : "disabled"}>Дуу үүсгэх</button><button class="btn ${step === 4 ? "primary" : ""}" id="dm" ${done ? "" : "disabled"}>Видеотой нийлүүлэх</button>${p.ready ? `<a class="btn primary" download href="/api/dub/${id}/file/video">Видео татах</a><a class="btn" download href="/api/dub/${id}/file/track">Дуу татах</a>` : ""}</div>
      ${over.length ? `<div class="warnbox">${over.length} хэсэг ${"1.35×"} хурдасгасан ч багтаагүй: ${over.slice(0, 6).map(f => `#${f.segment + 1} (+${f.overflow_s}с)`).join(", ")}. Орчуулгыг богиносгох эсвэл хугацааг нь уртасгана уу.</div>` : ""}
      ${p.segments.length ? `<div class="row wrap">${spk().map(s => `<label class="small muted row">${esc(s)} <select data-v="${esc(s)}" style="width:auto;max-width:220px">${S.voices.map(v => `<option value="${v.id}" ${v.id === (p.voices[s] || S.voiceId) ? "selected" : ""}>${esc(v.name_mn)}</option>`).join("")}</select></label>`).join("")}<label class="small muted row">Эх дууны түвшин <input type="range" id="dbg" min="0" max="1" step="0.05" value="${p.background}" style="width:120px"></label></div>
      <div class="scroll-x"><table class="t" id="ds"><thead><tr><th>#</th><th style="width:90px">Эхлэл</th><th style="width:90px">Төгсгөл</th><th style="width:120px">Яригч</th><th>Эх яриа</th><th>Монгол</th></tr></thead><tbody>${p.segments.map((s, k) => `<tr><td><button class="link" data-seek="${s.start}">${k + 1}</button></td><td><input type="number" step="0.1" min="0" data-k="start" value="${s.start}" aria-label="Эхлэл"></td><td><input type="number" step="0.1" min="0" data-k="end" value="${s.end}" aria-label="Төгсгөл"></td><td><input type="text" data-k="speaker" value="${esc(s.speaker)}" maxlength="60" aria-label="Яригч"></td><td class="small muted">${esc(s.source)}</td><td><textarea rows="2" data-k="text" maxlength="2000" aria-label="Монгол орчуулга">${esc(s.text)}</textarea></td></tr>`).join("")}</tbody></table></div><button class="btn" id="dsv" style="margin-top:10px">Хадгалах</button>` : `<input type="hidden" id="dbg" value="${p.background}"><div class="empty">Яриаг таниулах эсвэл SRT файл оруулна уу.</div>`}</div>`;
    $("#dback").onclick = () => { if (dirty && !confirm("Хадгалаагүй засвар алдагдана. Гарах уу?")) return; SS("dubSel", null); dubPage(); };
    $$("#ds [data-k],[data-v],#dbg").forEach(x => x.oninput = () => dirty = true);
    $$("#ds [data-k=speaker]").forEach(x => x.onchange = () => { collect(); draw(); dirty = true; });
    $$("[data-seek]").forEach(b => b.onclick = () => { $("#dvid").currentTime = +b.dataset.seek; $("#dvid").play(); });
    const act = f => async () => { try { await f(); } catch (e) { toast(e.message, true); } };
    if ($("#dsv")) $("#dsv").onclick = act(async () => { await save(); toast("Хадгаллаа"); poll(); });
    $("#dtr").onclick = act(async () => { if (p.segments.length && !confirm("Одоогийн хэсгүүд солигдоно. Үргэлжлүүлэх үү?")) return; await api(`/api/dub/${id}/transcribe`, { method: "POST" }); poll(); });
    $$("[data-srt]").forEach(x => x.onchange = act(async () => { if (dirty) await save(); p = { ...p, ...await api(`/api/dub/${id}/srt`, { method: "POST", body: { srt: await x.files[0].text(), as_translation: x.dataset.srt === "1" } }) }; poll(); }));
    $("#dg").onclick = act(async () => { await save(); await api(`/api/dub/${id}/generate?num_step=${+S.settings.num_step || 32}`, { method: "POST" }); poll(); });
    $("#dm").onclick = act(async () => { if (dirty) await save(); await api(`/api/dub/${id}/mix`, { method: "POST" }); poll(); });
  };
  const poll = async () => {
    if (S.route !== "dub" || LS("dubSel") !== id) return;
    p = await api("/api/dub/" + id); const j = p.job_state, run = p.busy || ["queued", "running"].includes(j?.status);
    if (!run || !$("#dbusy")) draw();
    if (run) { $("#dbusy").textContent = p.busy === "transcribe" ? "Яриаг таньж байна. CPU дээр ажилладаг тул урт видеонд удна…" : p.busy === "mix" ? "Видеотой нийлүүлж байна…" : `Дуу үүсгэж байна: ${Math.round(j.progress * 100)}%`; $$("#dtr,#dg,#dm,#dsv").forEach(b => b.disabled = true); setTimeout(poll, 1500); }
    else if (j?.status === "failed") toast(j.error, true);
  };
  draw(); poll();
}

// ---------------------------------------------------------------- quick evaluation (12-20 clips)
const QUICK_Q = [["naturalness", "Байгалийн сонсогдож байна"], ["pronunciation", "Дуудлага зөв"], ["rhythm", "Хэмнэл тохиромжтой"], ["emotion", "Өнгө аяс бичвэртэй таарч байна"], ["human", "Хүн шиг сонсогдож байна (1 = робот)"], ["reuse", "Дахин ашиглах хүсэлтэй"]];
async function labQuick() {
  const items = await api("/api/lab/quick"); let k = items.findIndex(x => !x.rating); if (k < 0) k = 0;
  if (!items.length) { $("#lab").innerHTML = `<div class="empty">Үнэлгээний аудио алга</div>`; return; }
  const draw = play => {
    const it = items[k], r = it.rating || {}, n = items.filter(x => x.rating).length;
    $("#lab").innerHTML = `<div class="card quick" id="qk"><div class="row small muted"><span>${k + 1} / ${items.length} · ${esc(it.why)}</span><span class="sp"></span><span>${n} үнэлсэн</span></div><div class="prog"><i style="width:${n / items.length * 100}%"></i></div>
      <p class="say">${esc(it.text)}</p><div class="row" style="justify-content:center"><button class="btn primary" id="qp">${I("play", 14)} Сонсох <span class="kbd">Space</span></button></div>
      <div class="qs">${QUICK_Q.map(([q, l]) => `<div class="q" role="radiogroup" aria-label="${l}"><span>${l}</span>${[1, 2, 3, 4, 5].map(v => `<button class="${r[q] === v ? "on" : ""}" data-q="${q}" data-n="${v}" role="radio" aria-checked="${r[q] === v}">${v}</button>`).join("")}</div>`).join("")}</div>
      <div class="row" style="justify-content:space-between"><button class="btn" id="qb" ${k ? "" : "disabled"}>Өмнөх</button><span class="small dim">1–5 товчоор дараагийн асуултад хариулна</span><button class="btn" id="qn" ${k < items.length - 1 ? "" : "disabled"}>Дараах</button></div></div>`;
    const go = d => { k = Math.max(0, Math.min(items.length - 1, k + d)); draw(true); };
    $("#qp").onclick = () => playUrl(it.url); $("#qb").onclick = () => go(-1); $("#qn").onclick = () => go(1);
    $$("[data-q]").forEach(b => b.onclick = () => rate(b.dataset.q, +b.dataset.n)); if (play) playUrl(it.url);
  };
  const rate = async (q, v) => { const it = items[k]; it.rating = { ...(it.rating || {}), [q]: v }; draw(); try { await api("/api/lab/rate", { method: "POST", body: { set: it.set, file: it.file, voice: it.voice, ...Object.fromEntries(QUICK_Q.map(([x]) => [x, it.rating[x] ?? null])) } }); if (items.every(x => QUICK_Q.every(([y]) => x.rating?.[y]))) toast("Бүгдийг үнэлж дууслаа. Баярлалаа!"); } catch (e) { toast(e.message, true); } };
  const key = e => {
    if (!$("#qk")) { removeEventListener("keydown", key, true); return; } if (e.target.matches("input,select,textarea")) return;
    if (/^[1-5]$/.test(e.key)) { const q = QUICK_Q.find(([x]) => !items[k].rating?.[x]); if (q) rate(q[0], +e.key); } else if (e.code === "Space") $("#qp").click(); else if (e.key === "ArrowRight") $("#qn").click(); else if (e.key === "ArrowLeft") $("#qb").click(); else return;
    e.preventDefault(); e.stopPropagation();
  };
  addEventListener("keydown", key, true); draw();
}
