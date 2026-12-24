// One headless Edge/Chrome with a throwaway profile for the UI tests. The microphone is SIMULATED: the browser plays a WAV into it.
import { spawn } from "node:child_process";
import { existsSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
export const sleep = ms => new Promise(r => setTimeout(r, ms));
export async function open(url, wav, { mic = "allow", w = 1440, h = 900 } = {}) {
  if (/:3910/.test(url)) throw new Error("use an isolated server");
  const exe = ["C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", "C:/Program Files/Microsoft/Edge/Application/msedge.exe", "C:/Program Files/Google/Chrome/Application/chrome.exe"].find(existsSync);
  const proc = spawn(exe, ["--headless=new", "--remote-debugging-port=0", "--no-first-run", "--disable-gpu", "--mute-audio", "--autoplay-policy=no-user-gesture-required", ...(mic === "allow" ? ["--use-fake-ui-for-media-stream"] : ["--deny-permission-prompts"]), "--use-fake-device-for-media-stream", ...(wav ? ["--use-file-for-fake-audio-capture=" + resolve(wav)] : []), "--user-data-dir=" + mkdtempSync(join(tmpdir(), "mvs_ui_")), "about:blank"], { stdio: ["ignore", "ignore", "pipe"] });
  const ws0 = await new Promise((ok, no) => { let b = ""; proc.stderr.on("data", d => { b += d; const m = /ws:\/\/[^\s]+/.exec(b); if (m) ok(m[0]); }); setTimeout(() => no(new Error("browser did not start")), 15000); });
  const T = await (await fetch(`http://127.0.0.1:${new URL(ws0).port}/json/new?about:blank`, { method: "PUT" })).json(), ws = new WebSocket(T.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
  let id = 0; const wait = new Map(), errors = [], dialogs = []; let answer = [true, ""];
  ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id) { const [ok, no] = wait.get(m.id); wait.delete(m.id); m.error ? no(new Error(m.error.message)) : ok(m.result); } else if (m.method === "Runtime.exceptionThrown") errors.push(m.params.exceptionDetails.exception?.description?.slice(0, 300)); else if (m.method === "Page.javascriptDialogOpening") { dialogs.push(m.params.message); send("Page.handleJavaScriptDialog", { accept: answer[0], promptText: answer[1] }); } };
  const send = (method, params = {}) => new Promise((ok, no) => { wait.set(++id, [ok, no]); ws.send(JSON.stringify({ id, method, params })); });
  const js = async x => { const r = await send("Runtime.evaluate", { expression: `(async()=>{${x}})()`, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description); return r.result.value; };
  const until = async (x, s = 15) => { for (let i = 0; i < s * 8; i++) { if (await js("return !!(" + x + ")").catch(() => false)) return true; await sleep(125); } return false; };
  const key = async (k, code = k, mod = 0) => { const vk = { Tab: 9, Enter: 13, Escape: 27, " ": 32 }[k]; for (const type of ["keyDown", "keyUp"]) await send("Input.dispatchKeyEvent", { type, key: k, code, modifiers: mod, windowsVirtualKeyCode: vk, ...(type === "keyDown" && (k === " " || k === "Enter") ? { text: k === " " ? " " : "\r" } : {}) }); };
  const click = async sel => { const p = await js(`const e=document.querySelector(${JSON.stringify(sel)}); if(!e) throw new Error('no ${sel.replace(/'/g, "")}'); e.scrollIntoView({block:'center'}); const b=e.getBoundingClientRect(); return [b.x+b.width/2,b.y+b.height/2]`); for (const type of ["mousePressed", "mouseReleased"]) await send("Input.dispatchMouseEvent", { type, x: p[0], y: p[1], button: "left", clickCount: 1 }); };
  const type = async (sel, text) => { await js(`const e=document.querySelector(${JSON.stringify(sel)}); e.focus(); e.select?.()`); await send("Input.insertText", { text }); };
  const shot = async f => writeFileSync(f, Buffer.from((await send("Page.captureScreenshot", { format: "jpeg", quality: 85 })).data, "base64"));
  await send("Runtime.enable"); await send("Page.enable"); await send("Emulation.setFocusEmulationEnabled", { enabled: true }); await send("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: false });
  return { send, js, until, key, click, type, shot, errors, dialogs, reply: (ok, t = "") => answer = [ok, t], goto: u => send("Page.navigate", { url: u }), reload: () => send("Page.reload"), close: () => proc.kill() };
}
