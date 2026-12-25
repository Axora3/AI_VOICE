// Lists every Mongolian UI string in frontend/*.js and index.html as a template ("{} ажил явж байна").
// node scripts/i18n_extract.mjs [--missing]   --missing: only strings without an English entry in frontend/i18n_en.js; exit 1 if any
import { readFileSync, existsSync } from "node:fs";
const dir = new URL("../frontend/", import.meta.url), CY = /[А-Яа-яЁёӨөҮү]/, found = new Map();
const add = (s, f) => { s = s.replace(/&nbsp;/g, " ").replace(/\s+/g, " ").trim(); if (CY.test(s) && !found.has(s)) found.set(s, f); };
function html(t, f) { // text nodes and visible attributes
  for (const m of t.matchAll(/(?:placeholder|title|aria-label|label)="([^"]*)"/g)) add(m[1], f);
  for (const p of t.replace(/<[^<>]*>/g, "\u0001").split("\u0001")) add(p, f);
}
function scan(src, f) {
  let i = 0; const out = [];
  function str(q) { let s = ""; i++; while (i < src.length && src[i] !== q) { if (src[i] === "\\") { s += src[i + 1] === "n" ? " " : src[i + 1]; i += 2; } else s += src[i++]; } i++; return s; }
  function tpl() { let s = ""; i++; while (src[i] !== "`") { if (src[i] === "\\") { s += src[i + 1]; i += 2; } else if (src[i] === "$" && src[i + 1] === "{") { i += 2; code("}"); s += "{}"; } else s += src[i++]; } i++; return s; }
  function code(end) { // walks code until the matching close brace
    let d = 0, prev = "";
    while (i < src.length) {
      const c = src[i];
      if (end && c === "}" && d === 0) { i++; return; }
      if (c === "{") d++; if (c === "}") d--;
      if (c === '"' || c === "'") { out.push(str(c)); prev = "x"; continue; }
      if (c === "`") { out.push(tpl()); prev = "x"; continue; }
      if (c === "/" && src[i + 1] === "/") { while (i < src.length && src[i] !== "\n") i++; continue; }
      if (c === "/" && src[i + 1] === "*") { i = src.indexOf("*/", i) + 2; continue; }
      if (c === "/" && (/[=(,:[!&|?{};>\n]|^$/.test(prev) || /\breturn\s*$/.test(src.slice(Math.max(0, i - 8), i)))) { i++; let cls = false; while (src[i] !== "/" || cls) { if (src[i] === "\\") i++; else if (src[i] === "[") cls = true; else if (src[i] === "]") cls = false; i++; } i++; while (/[a-z]/.test(src[i])) i++; prev = "x"; continue; }
      if (!/\s/.test(c)) prev = c; i++;
    }
  }
  code(null); out.forEach(s => html(s, f));
}
for (const f of ["core.js", "studio.js", "retake.js", "train.js", "v22.js", "v23.js", "v24.js", "cinema.js", "app.js"]) scan(readFileSync(new URL(f, dir), "utf8"), f);
html(readFileSync(new URL("index.html", dir), "utf8").replace(/<script[\s\S]*?<\/script>/g, ""), "index.html");
const SKIP = [/^Чи Монгол хэлний/, /^Илэрхийллийн түвшин:/, /^Дүрэм: утга/, /^Бичвэр: """/, /^\$1 /, /^\[завсарлах\]$/, /^Сайн байна уу/, /^Чи энд юу хийж/, /^curl /, /^Сон Жин Ү$/, /^Тэмүүлэн$/, /^Өвгөн$/, /^Өгүүлэгч: Тэр/]; // ChatGPT prompts and sample texts stay Mongolian
let list = [...found].filter(([s]) => !SKIP.some(r => r.test(s)));
if (process.argv.includes("--missing")) { const w = {}; if (existsSync(new URL("i18n_en.js", dir))) new Function("window", readFileSync(new URL("i18n_en.js", dir), "utf8"))(w); list = list.filter(([s]) => !(s in (w.EN || {}))); }
let last = ""; for (const [s, f] of list) { if (f !== last) console.log("## " + (last = f)); console.log(s); }
console.error(list.length + " strings"); if (process.argv.includes("--missing") && list.length) process.exitCode = 1;
