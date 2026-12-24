// Real clicks and keys in the installed Edge/Chrome (headless, throwaway profile). The microphone is SIMULATED: the browser plays a WAV into it.
// node scripts/ui_e2e.mjs <isolated server url> <16-bit mono WAV for the fake microphone>
import { spawn } from "node:child_process";
import { existsSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
const [url, wav] = process.argv.slice(2); if (/:3910/.test(url)) throw new Error("use an isolated server");
const exe = ["C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", "C:/Program Files/Microsoft/Edge/Application/msedge.exe", "C:/Program Files/Google/Chrome/Application/chrome.exe"].find(existsSync);
const proc = spawn(exe, ["--headless=new", "--remote-debugging-port=0", "--no-first-run", "--disable-gpu", "--mute-audio", "--autoplay-policy=no-user-gesture-required", "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", "--use-file-for-fake-audio-capture=" + resolve(wav), "--user-data-dir=" + mkdtempSync(join(tmpdir(), "mvs_e2e_")), "about:blank"], { stdio: ["ignore", "ignore", "pipe"] });
const ws0 = await new Promise((ok, no) => { let b = ""; proc.stderr.on("data", d => { b += d; const m = /ws:\/\/[^\s]+/.exec(b); if (m) ok(m[0]); }); setTimeout(() => no(new Error("browser did not start")), 15000); });
const sleep = ms => new Promise(r => setTimeout(r, ms)), port = new URL(ws0).port, T = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json(), ws = new WebSocket(T.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let id = 0; const wait = new Map(), errors = []; ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id) { const [ok, no] = wait.get(m.id); wait.delete(m.id); m.error ? no(new Error(m.error.message)) : ok(m.result); } else if (m.method === "Runtime.exceptionThrown") errors.push(m.params.exceptionDetails.exception?.description?.slice(0, 200)); };
const send = (method, params = {}) => new Promise((ok, no) => { wait.set(++id, [ok, no]); ws.send(JSON.stringify({ id, method, params })); });
const js = async x => { const r = await send("Runtime.evaluate", { expression: `(async()=>{${x}})()`, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description); return r.result.value; };
const until = async (x, s = 15) => { for (let i = 0; i < s * 5; i++) { if (await js("return !!(" + x + ")").catch(() => false)) return true; await sleep(200); } return false; };
const key = async (k, code = k, mod = 0, vk = { Tab: 9, Enter: 13, Escape: 27, " ": 32 }[k]) => { for (const type of ["keyDown", "keyUp"]) await send("Input.dispatchKeyEvent", { type, key: k, code, modifiers: mod, windowsVirtualKeyCode: vk, ...(type === "keyDown" && (k === " " || k === "Enter") ? { text: k === " " ? " " : "\r" } : {}) }); };
let bad = 0; const check = (n, ok, d) => { console.log(ok ? "PASS" : "FAIL", n, ok ? "" : JSON.stringify(d)?.slice(0, 300) ?? ""); if (!ok) bad++; };
try {
  await send("Runtime.enable"); await send("Page.enable"); await send("Page.bringToFront"); await send("Emulation.setFocusEmulationEnabled", { enabled: true }); await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false }); await send("Browser.grantPermissions", { origin: url, permissions: ["clipboardReadWrite", "clipboardSanitizedWrite", "audioCapture"] }).catch(() => { });
  await send("Page.navigate", { url: url + "/#studio" }); await until("document.querySelector('#ed')");
  // clipboard
  await js("S.setText('Би 2026 онд ирсэн.'); await new Promise(r=>setTimeout(r,900))"); const before = await js("return (await prepNow()).normalized");
  const copied = async sel => { await js("document.querySelector('#moreB').click()"); await sleep(200); await js(`document.querySelector('${sel}').click()`); await sleep(300); return js("return navigator.clipboard.readText()"); };
  const a = await copied(".pop [data-a=copy]"), b = await copied(".pop [data-a=copyn]"); check("original and reading version are copied to the clipboard", a === "Би 2026 онд ирсэн." && b === before && b !== a, [a, b, before]);
  // panel resize by dragging
  const w0 = await js("return document.querySelector('#right').offsetWidth"), r = await js("const b=document.querySelector('#resizer').getBoundingClientRect(); return [b.x+b.width/2, b.y+300]");
  await send("Input.dispatchMouseEvent", { type: "mousePressed", x: r[0], y: r[1], button: "left", clickCount: 1 }); for (let i = 1; i <= 8; i++) await send("Input.dispatchMouseEvent", { type: "mouseMoved", x: r[0] - i * 8, y: r[1], button: "left", buttons: 1 }); await send("Input.dispatchMouseEvent", { type: "mouseReleased", x: r[0] - 64, y: r[1], button: "left" });
  const w1 = await js("return document.querySelector('#right').offsetWidth"); await send("Page.reload"); await until("document.querySelector('#rv')"); const w2 = await js("return document.querySelector('#right').offsetWidth"); check("settings panel is resized by dragging and stays so", Math.abs(w1 - w0 - 64) <= 4 && w2 === w1, [w0, w1, w2]);
  // every page by keyboard only
  const pages = await js("return Object.keys(TITLES)"), probs = [];
  for (const p of pages) {
    await js(`go('${p}')`); await until("!document.querySelector('.loading')", 6); await sleep(250); await js("document.querySelector('#page').focus()"); const want = await js("return [...document.querySelectorAll('#page button,#page a[href],#page input:not([type=hidden]),#page select,#page textarea')].filter(e=>e.offsetParent&&!e.disabled&&e.tabIndex>=0).filter((e,i,a)=>e.type!=='radio'||a.findIndex(x=>x.type==='radio'&&x.name===e.name)===i).slice(0,25).length"); let seen = 0, invisible = 0;
    await js("window.__s=new Set(); 1"); for (let i = 0; i < Math.min(want, 25); i++) { await key("Tab"); const s = await js("const e=document.activeElement; if(!e||e===document.body) return 'none'; const c=getComputedStyle(e), n=!window.__s.has(e); window.__s.add(e); return [n, c.outlineStyle!=='none'&&parseFloat(c.outlineWidth)>0 || c.boxShadow!=='none' || e.matches('[type=checkbox],[type=radio],[type=file],[type=range]') || c.borderColor!=='']"); if (s === "none") break; if (s[0]) seen++; if (!s[1]) invisible++; }
    if (seen < Math.min(want, 25) || invisible) probs.push([p, want, seen, invisible]);
  } check(`keyboard: Tab reaches the controls of all ${pages.length} pages with a visible focus`, !probs.length, probs);
  await js("go('voices')"); await until("document.querySelector('.vcard .nm')"); await js("document.querySelector('.vcard .nm').focus()"); await key("Enter"); const open = await until("document.querySelector('dialog.drawer[open]')", 3); await key("Escape"); await sleep(300); check("keyboard: Enter opens voice details, Escape closes them", open && await js("return !document.querySelector('dialog.drawer')"));
  // recorder with the simulated microphone
  await js("await api('/api/train/consent',{method:'POST'}); SS('trStep',0); go('train')"); await until("document.querySelector('#topen')"); await js("document.querySelector('#topen').click()"); check("simulated microphone opens and the level moves", await until("/кГц|kHz/.test(document.querySelector('#ts').textContent)") && await until("parseFloat(document.querySelector('#tm').style.width)>5", 12));
  await js("document.querySelector('[data-step=\"1\"]').click()"); await until("document.querySelector('#tn')"); await js("document.querySelector('#tn').click()"); check("noise check gives a measured verdict", await until("/dB/.test(document.querySelector('#ts').textContent)", 14), await js("return document.querySelector('#ts')?.textContent"));
  await js("document.querySelector('[data-step=\"3\"]').click()"); await until("document.querySelector('.rec .say')"); await js("document.activeElement.blur()"); await key(" ", "Space"); const live = await until("document.querySelector('[data-k=r].live')", 5); await sleep(5200); await key(" ", "Space"); const saved = await until("!document.querySelector('[data-k=r].live,[data-k=r]:disabled')", 25); await sleep(1500);
  const st = await js("return await api('/api/train/state')"), c = Object.values(st.clips)[0]; check("Space records, stops and saves a 48 kHz clip with measured quality", live && saved && c && c.sample_rate === 48000 && c.duration_s > 3 && c.speech_s > 0.5, [live, saved, c]);
  await js("SS('trStep',0); go('clone')"); await until("document.querySelector('#crec')"); await js("document.querySelector('#crec').click()"); await sleep(5500); await js("document.querySelector('#crec').click()"); check("clone page records from the simulated microphone", await until("!document.querySelector('#cau').hidden", 5), await js("return document.querySelector('#cst').textContent"));
  check("no script errors", !errors.length, [...new Set(errors)]);
} finally { proc.kill(); }
console.log(bad ? `FAILED: ${bad}` : "all passed"); process.exit(bad ? 1 : 0);
