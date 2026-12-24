// node tests/js/test_ai_diff.mjs — unit tests for the "words never change" guard in frontend/app.js
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";

const src = readFileSync(new URL("../../frontend/app.js", import.meta.url), "utf8");
const start = src.indexOf("function splitSeps");
const end = src.indexOf("async function aiAssistant");
const { splitSeps, diffSeps, rebuild, readingRules } = new Function(src.slice(start, end) + "; return { splitSeps, diffSeps, rebuild, readingRules };")();

let n = 0;
const t = (name, fn) => { fn(); n++; console.log("PASS", name); };

const orig = "Тэр ирлээ. Чи хаана байна? 2026 онд 15,000₮.";
t("identical text has no changes", () => assert.equal(diffSeps(orig, orig).changes.length, 0));
t("tag insertion is a separator change", () => {
  const d = diffSeps(orig, "[тайван] Тэр ирлээ. [гайхсан] Чи хаана байна? 2026 онд 15,000₮.");
  assert.ok(d.ok); assert.equal(d.changes.length, 2);
});
t("changed word is rejected", () => {
  const d = diffSeps(orig, "Тэр ирсэн. Чи хаана байна? 2026 онд 15,000₮.");
  assert.equal(d.ok, false); assert.equal(d.expected, "ирлээ"); assert.equal(d.got, "ирсэн");
});
t("changed number is rejected", () => assert.equal(diffSeps(orig, "Тэр ирлээ. Чи хаана байна? 2025 онд 15,000₮.").ok, false));
t("dropped word is rejected", () => assert.equal(diffSeps(orig, "Тэр ирлээ. Чи байна? 2026 онд 15,000₮.").ok, false));
t("tag content letters are not treated as words", () => assert.ok(diffSeps("Сайн уу.", "[инээх] Сайн уу.").ok));
t("apply selected keeps unselected original", () => {
  const d = diffSeps(orig, "[тайван] Тэр ирлээ. [гайхсан] Чи хаана байна? 2026 онд 15,000₮.");
  const only2 = rebuild(d.a, d.b, new Set([d.changes[1].i]));
  assert.equal(only2, "Тэр ирлээ. [гайхсан] Чи хаана байна? 2026 онд 15,000₮.");
  assert.equal(rebuild(d.a, d.b, new Set()), orig);
});
t("reading rules only change separators", () => {
  const messy = "Тэр  ирлээ ,гэвч чи ирээгүй...  Тэгээд бид гэртээ харьсан";
  const out = readingRules(messy);
  assert.ok(diffSeps(messy, out).ok, out);
  assert.notEqual(out, messy);
  assert.ok(out.endsWith("."));
});
t("splitSeps round-trips", () => {
  const { words, seps } = splitSeps(orig);
  assert.equal(seps.length, words.length + 1);
  assert.equal(seps.map((s, i) => s + (words[i] ?? "")).join(""), orig);
});
console.log(`\n${n} passed`);
