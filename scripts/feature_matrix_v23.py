"""docs/requirements*.tsv -> docs/V23_FEATURE_MATRIX.md. V2.2's statuses are read from Git (dab05ec), so no earlier shortfall can disappear."""
import subprocess
from collections import Counter

from feature_matrix import CODE, DOCS, R, overall

BASE = "dab05ec"
old = lambda f: subprocess.run(["git", "show", f"{BASE}:docs/{f}"], capture_output=True, cwd=DOCS.parent, check=True).stdout.decode("utf-8")
new = lambda f: (DOCS / f).read_text(encoding="utf-8")


def rows(t):
    n, out = Counter(), {}
    for l in t.splitlines():
        if l and not l.startswith("#"):
            a, req, st, ev, lim = (l.split("\t") + [""] * 5)[:5]
            if a.isdigit():
                n[a] += 1
                a = f"R-{int(a):02d}.{n[a]}"
            out[a] = (req, st, ev, lim)
    return out


A0, A1 = rows(old("requirements.tsv")), rows(new("requirements.tsv"))
B0, B1 = rows(old("requirements_v22.tsv")), rows(new("requirements_v22.tsv"))
C = rows(new("requirements_v23.tsv"))
assert list(A0) == list(A1) and list(B0) == list(B1) and [A0[k][0] for k in A0] == [A1[k][0] for k in A1] and [B0[k][0] for k in B0] == [B1[k][0] for k in B1], "an old requirement was removed or reworded"
P0, P1 = A0 | B0, A1 | B1
open19 = [k for k in P0 if P0[k][1] != "V"]
assert len(P0) == 241 and len(open19) == 19, (len(P0), len(open19))
back = [k for k in P0 if P0[k][1] == "V" and P1[k][1] != "V"]
cnt = lambda p: Counter(x[1] for x in p.values())
c0, c1, cc = cnt(P0), cnt(P1), cnt(C)
top = lambda A: {i: overall([v[1] for k, v in A.items() if k.startswith(f"R-{i:02d}.")]) for i in range(1, 36)}
t0, t1 = top(A0), top(A1)
esc = lambda s: s.replace("|", "/")
o = ["# V23 FEATURE MATRIX", "", "Эх өгөгдөл: `requirements.tsv` (220), `requirements_v22.tsv` (21), `requirements_v23.tsv` (шинэ). Үүсгэгч: `scripts/feature_matrix_v23.py`. V2.2-ын төлөвийг Git-ийн `dab05ec`-ээс уншдаг.", "",
     "`VERIFIED` нь функц ажилласныг хэлнэ. Хоолой сайхан сонсогдоно гэсэн үг биш, түүнийг зөвхөн та сонсож шийднэ.", "", "| Төлөв | Хуучин 241, V2.2 | Хуучин 241, V2.3 | V2.3-ын шинэ |", "|---|---|---|---|"]
o += [f"| {CODE[k]} | {c0[k]} | {c1[k]} | {cc[k]} |" for k in CODE]
o += [f"| **Нийт** | **{len(P0)}** | **{len(P1)}** | **{len(C)}** |", "", f"Буцаж муудсан хуучин шаардлага: **{len(back)}**{' (' + ', '.join(back) + ')' if back else ''}.", "", "## Үлдсэн 19 шаардлага", "", "| ID | Шаардлага | V2.2 | V2.3 | Нотолгоо | Үлдсэн |", "|---|---|---|---|---|---|"]
o += [f"| {k} | {esc(P1[k][0])} | {CODE[P0[k][1]]} | **{CODE[P1[k][1]]}** | {esc(P1[k][2])} | {esc(P1[k][3])} |" for k in open19]
o += ["", "## V2.3-ын шинэ шаардлага", "", "| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаар |", "|---|---|---|---|---|"]
o += [f"| {k} | {esc(v[0])} | {CODE[v[1]]} | {esc(v[2])} | {esc(v[3])} |" for k, v in C.items()]
o += ["", "## Үндсэн 35", "", "| ID | Шаардлага | V2.2 | V2.3 |", "|---|---|---|---|"] + [f"| R-{i:02d} | {R[i - 1]} | {CODE[t0[i]]} | {CODE[t1[i]]} |" for i in t0]
o += ["", "## Өөрчлөлтгүй VERIFIED", "", "V2.2-ын VERIFIED мөр бүрийн нотолгоо [V2_FEATURE_MATRIX.md](V2_FEATURE_MATRIX.md), [V22_FEATURE_MATRIX.md](V22_FEATURE_MATRIX.md)-д хэвээр. V2.3 дээр дахин ажиллуулсан тестүүд: [V23_REPORT.md](V23_REPORT.md)."]
(DOCS / "V23_FEATURE_MATRIX.md").write_text("\n".join(o) + "\n", encoding="utf-8", newline="\n")
print("old 241: V", c0["V"], "->", c1["V"], "| new", dict(cc), "| back", back)
