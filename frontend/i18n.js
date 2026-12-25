"use strict";
// Mongolian is the source language. In English mode the page text is translated as it is added, using window.EN (i18n_en.js).
// Text typed by the user (inputs, textareas, [data-raw]) is never touched.
(() => {
  let lang = "mn"; try { lang = JSON.parse(localStorage.getItem("mvs.lang")) || "mn"; } catch { }
  window.LANG = lang; window.tr = s => s; if (lang !== "en") return;
  document.documentElement.lang = "en";
  const CY = /[\u0400-\u04FF]/, exact = new Map(), pats = [], cache = new Map(), esc = s => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), bare = s => s.split("{}").join("").length;
  for (const [k, v] of Object.entries(window.EN)) {
    exact.set(k, v); if (!k.includes("{}")) continue; pats.push([k, v]);
    if (k.startsWith("{} ") && v.startsWith("{} ")) { const a = k.slice(3), b = v.slice(3); if (a.includes("{}")) pats.push([a, b]); else if (!exact.has(a)) exact.set(a, b); } // a leading "{} " is usually an icon
  }
  const rx = pats.sort((a, b) => bare(b[0]) - bare(a[0])).map(([k, v]) => { let r = k.split("{}").map(esc).join("([\\s\\S]*?)"); if (/^\{\} (?!төслийн|сонгох|сонгогдлоо|хадгалагдлаа|санд|идэвхтэй|татах|Таны)/.test(k)) r = r.replace("([\\s\\S]*?)", "([\\d\\s.,:]*)"); return [new RegExp("^" + r + "$"), v]; }); // counts take numbers only, so user text is not half translated
  function core(s) {
    if (exact.has(s)) return exact.get(s); if (/^[АБВГ]$/.test(s)) return "ABCD"["АБВГ".indexOf(s)]; // voice variant letters
    const q = /^(.+) (\(\d+\))$/.exec(s); if (q && exact.has(q[1])) return exact.get(q[1]) + " " + q[2];
    for (const [r, v] of rx) { const m = r.exec(s); if (m) { let i = 1; return v.replace(/\{(\d?)\}/g, (_, n) => tr(m[n || i++] || "")); } }
    if (s.includes(", ")) { const p = s.split(", ").map(x => tr(x)); if (p.every(x => !CY.test(x))) return p.join(", "); }
    return s;
  }
  function tr(s) {
    if (!s || !CY.test(s)) return s; if (cache.has(s)) return cache.get(s);
    const a = /^\s*/.exec(s)[0], b = /\s*$/.exec(s)[0], out = a + core(s.trim().replace(/\s+/g, " ")) + b;
    if (cache.size > 5000) cache.clear(); cache.set(s, out); return out;
  }
  window.tr = tr;
  const ATTR = ["placeholder", "title", "aria-label"], SKIP = "textarea,script,style,[data-raw],[contenteditable]";
  function text(n) { if (CY.test(n.data) && !n.parentElement?.closest(SKIP)) { const t = tr(n.data); if (t !== n.data) n.data = t; } }
  function el(e) { for (const a of ATTR) { const v = e.getAttribute(a); if (v && CY.test(v)) { const t = tr(v); if (t !== v) e.setAttribute(a, t); } } }
  function walk(n) {
    if (n.nodeType === 3) return text(n); if (n.nodeType !== 1) return;
    el(n); const w = document.createTreeWalker(n, 5); let c; while ((c = w.nextNode())) c.nodeType === 3 ? text(c) : el(c);
  }
  new MutationObserver(ms => { for (const m of ms) m.type === "childList" ? m.addedNodes.forEach(walk) : m.type === "characterData" ? text(m.target) : el(m.target); })
    .observe(document.documentElement, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATTR });
  for (const f of ["confirm", "prompt", "alert"]) { const o = window[f].bind(window); window[f] = (m, d) => o(tr(String(m ?? "")), d); }
  document.addEventListener("DOMContentLoaded", () => walk(document.documentElement));
})();
