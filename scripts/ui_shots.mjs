// Screenshots and layout checks of every page with the installed Edge/Chrome (headless, throwaway profile, no download).
// node scripts/ui_shots.mjs <isolated server url> <output folder> [0|1|2]   (one third of the sizes; run the three at once)   -> *.jpg + report.json, exit 1 if any page has a layout problem or error
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
const [url, out, part] = process.argv.slice(2); if (/:3910/.test(url)) throw new Error("use an isolated server");
const exe = ["C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", "C:/Program Files/Microsoft/Edge/Application/msedge.exe", "C:/Program Files/Google/Chrome/Application/chrome.exe"].find(existsSync);
mkdirSync(out, { recursive: true });
const proc = spawn(exe, ["--headless=new", "--remote-debugging-port=0", "--no-first-run", "--disable-gpu", "--mute-audio", "--user-data-dir=" + mkdtempSync(join(tmpdir(), "mvs_shots_")), "about:blank"], { stdio: ["ignore", "ignore", "pipe"] });
const ws0 = await new Promise((ok, no) => { let b = ""; proc.stderr.on("data", d => { b += d; const m = /ws:\/\/[^\s]+/.exec(b); if (m) ok(m[0]); }); setTimeout(() => no(new Error("browser did not start")), 15000); });
const port = new URL(ws0).port, sleep = ms => new Promise(r => setTimeout(r, ms));
async function tab() {
  const t = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json(), ws = new WebSocket(t.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
  let id = 0; const wait = new Map(), errors = []; ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id) { const [ok, no] = wait.get(m.id); wait.delete(m.id); m.error ? no(new Error(m.error.message)) : ok(m.result); } else if (m.method === "Runtime.exceptionThrown") errors.push(m.params.exceptionDetails.exception?.description?.slice(0, 200) || m.params.exceptionDetails.text); };
  const send = (method, params = {}) => new Promise((ok, no) => { wait.set(++id, [ok, no]); ws.send(JSON.stringify({ id, method, params })); }); await send("Runtime.enable"); await send("Page.enable");
  const js = async x => { const r = await send("Runtime.evaluate", { expression: x, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
  return { send, js, errors };
}
const CHECK = `(() => { const W = innerWidth, p = document.querySelector('#page'), bad = [];
  if (document.documentElement.scrollWidth > W + 1) bad.push('page wider than screen'); if (p.scrollWidth > p.clientWidth + 2) bad.push('content overflows by ' + (p.scrollWidth - p.clientWidth));
  const R = document.querySelector('#rightInner'); if (R && R.clientWidth && R.scrollWidth > R.clientWidth + 1) bad.push('settings panel overflows by ' + (R.scrollWidth - R.clientWidth));
  for (const e of document.querySelectorAll('button,a.btn,input,select,textarea')) { const b = e.getBoundingClientRect(); if (!b.width || getComputedStyle(e).visibility === 'hidden' || e.closest('.scroll-x,.tabs,#side,[hidden]')) continue; const n = e.id || e.textContent.trim().slice(0, 20) || e.className;
    if (b.right > W + 1 || b.left < -1) bad.push('off screen: ' + n); if (e.tagName === 'BUTTON' && !e.textContent.trim() && !e.getAttribute('aria-label') && !e.title) bad.push('no name: ' + n);
    if (e.matches('.btn') && e.scrollWidth > e.clientWidth + 2) bad.push('clipped: ' + n); if (e.matches('input:not([type=hidden]),select,textarea') && !e.labels?.length && !e.getAttribute('aria-label') && !e.placeholder) bad.push('no label: ' + n); }
  if (document.querySelector('.loading')) bad.push('still loading'); return [...new Set(bad)]; })()`;
const SIZES = [[1920, 1080], [1600, 900], [1536, 864], [1440, 900], [1366, 768], [1280, 720], [1024, 768], [768, 1024], [390, 844]], report = [];
const ready = async t => { for (let i = 0; i < 80; i++) { await sleep(150); try { if (await t.js("!window.__old && document.readyState === 'complete' && typeof TITLES === 'object' && !!document.querySelector('#page > *:not(.loading)')")) return sleep(250); } catch { } } throw new Error("page did not load"); };
async function run(jobs) {
  const t = await tab();
  for (const { w, h, theme, lang, shots } of jobs) {
    await t.send("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: w < 768 });
    await t.send("Page.navigate", { url: url + "/?" + w + theme + lang + "#studio" }); await ready(t);
    await t.js(`localStorage.clear(); localStorage.setItem('mvs.theme', '"${theme}"'); localStorage.setItem('mvs.lang', '"${lang}"'); localStorage.setItem('mvs.draft', JSON.stringify('Тэр орой хотын гудамжаар бороо асгарч байлаа. Залуу эр хуучин номын дэлгүүрийн өмнө зогсоод удаан бодлогоширов.\\n\\n[шивнэх] Тэр номыг олох ёстой...\\n\\n2026 онд 15,000₮-өөр зарагдсан YouTube бичлэгийн тухай түүх эндээс эхэлнэ.')); 1`);
    await t.js("window.__old = 1"); await t.send("Page.reload"); await ready(t);
    const t0 = Date.now(), slow = []; for (const r of await t.js("Object.keys(TITLES)")) { const t1 = Date.now();
      await t.js(`go('${r}')`); for (let i = 0; i < 30; i++) { await sleep(120); if (!await t.js("!!document.querySelector('.loading')")) break; } await sleep(180);
      const bad = await t.js(CHECK), name = `${r}_${w}x${h}${theme === "light" ? "_light" : ""}${lang === "en" ? "_en" : ""}.jpg`; report.push({ page: r, w, h, theme, lang, problems: bad }); if (Date.now() - t1 > 2500) slow.push(`${r} ${Date.now() - t1} ms`);
      if (shots === true || shots?.includes(r)) writeFileSync(join(out, name), Buffer.from((await t.send("Page.captureScreenshot", { format: "jpeg", quality: 82 })).data, "base64"));
    }
    console.log(`${w}x${h} ${theme} ${lang}: ${((Date.now() - t0) / 1000).toFixed(0)} s`, slow.join(", "));
  }
  if (t.errors.length) report.push({ page: "script errors", problems: [...new Set(t.errors)] });
}
const J = (i, theme = "dark", lang = "mn", shots = ["studio", "voices"]) => ({ w: SIZES[i][0], h: SIZES[i][1], theme, lang, shots });
try {
  const GROUPS = [[J(1, "dark", "mn", true), J(0), J(2)], [J(8, "dark", "mn", true), J(3), J(4), J(1, "dark", "en", ["studio", "voices", "train"])], [J(5), J(6), J(7), J(1, "light", "mn", ["studio", "voices", "editor", "settings", "timeline", "train", "quality"])]];
  await Promise.all((part ? [GROUPS[+part]] : GROUPS).map(run));
} finally { proc.kill(); }
writeFileSync(join(out, `report${part ?? ""}.json`), JSON.stringify(report, null, 1)); const bad = report.filter(r => r.problems.length);
for (const r of bad) console.log(r.page, r.w ? `${r.w}x${r.h} ${r.theme} ${r.lang}` : "", r.problems.slice(0, 5).join("; "));
console.log(`${report.length} page checks, ${bad.length} with problems`); process.exit(bad.length ? 1 : 0);
