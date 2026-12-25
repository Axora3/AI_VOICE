"""docs/requirements_v25.tsv -> docs/V25_FEATURE_MATRIX.md. Refuses to write while a result is still open, a file does not exist or a status is unknown."""
import re
import sys
from collections import Counter

from feature_matrix import CODE, DOCS

ROOT, rows = DOCS.parent, []
for l in (DOCS / "requirements_v25.tsv").read_text(encoding="utf-8").splitlines():
    if l and not l.startswith("#"):
        c = (l.rstrip("\n").split("\t") + [""] * 7)[:7]
        if "@" in l:
            sys.exit(f"still open: {l}")
        if c[2] not in CODE:
            sys.exit(f"status? {l}")
        for f in re.findall(r"[\w./-]+\.(?:py|js|mjs|sh|ps1|tsv|md)\b", c[3]):
            if not ((ROOT / f).exists() or (DOCS / f).exists()):
                sys.exit(f"no such file: {f}")
        rows.append(c)
n, e = Counter(r[2] for r in rows), lambda s: s.replace("|", "/")
o = ["# V25 FEATURE MATRIX", "", "Эх өгөгдөл: [`requirements_v25.tsv`](requirements_v25.tsv). Үүсгэгч: `scripts/feature_matrix_v25.py`. Дугаар нь даалгаврын бүлгийг заана.", "",
     "`VERIFIED` нь ажилласныг тестээр нотолсон гэсэн үг. Сайхан сонсогдоно гэсэн үг биш, түүнийг зөвхөн та шийднэ.", "", "| Төлөв | Тоо |", "|---|---|"]
o += [f"| {CODE[k]} | {n[k]} |" for k in CODE if n[k] or k in "VPUBDN"] + [f"| **Нийт** | **{len(rows)}** |", "", "| ID | Шаардлага | Төлөв | Файл | Тест | Үр дүн | Үлдсэн |", "|---|---|---|---|---|---|---|"]
o += [f"| {r[0]} | {e(r[1])} | {CODE[r[2]]} | {e(r[3])} | {e(r[4])} | {e(r[5])} | {e(r[6])} |" for r in rows]
(DOCS / "V25_FEATURE_MATRIX.md").write_text("\n".join(o) + "\n", encoding="utf-8", newline="\n")
print({CODE[k]: v for k, v in n.items()})
