"""docs/requirements.tsv -> docs/V2_FEATURE_MATRIX.md. The tsv is the only place where a status is written."""
from collections import Counter, defaultdict
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"
CODE = {"V": "VERIFIED", "U": "IMPLEMENTED_UNVERIFIED", "P": "PARTIAL", "H": "BLOCKED_HARDWARE", "L": "BLOCKED_LICENSE", "D": "BLOCKED_DEPENDENCY", "B": "BLOCKED_USER_INPUT", "N": "NOT_IMPLEMENTED"}
R = ["Монгол яриа үүсгэх, offline", "Экспорт, тоглуулагч", "TXT, DOCX, SRT импорт", "Урт бичвэр", "Гэмтлээс сэргэх", "Яриа биш гаралтыг илрүүлэх", "Тоо, товчлол, гадаад үг унших", "Дуудлагын толь",
     "Өнгө аясын tag", "Хоолойн сан", "Ялгаатай хоолой, төстэй хувилбар", "30 / 100 / 300 хоолойн зорилт", "Хоолой хувилах", "Хоолой бүтээх", "Хоолой сургах", "Олон яригч", "Багцаар үүсгэх", "Аудио засварлагч",
     "Хадмал", "Сонсголын лаборатори, чанар", "AI туслах (ChatGPT)", "Локал LLM туслах", "Төслүүд", "Түүх", "TOON ARCHIVE", "Арилжааны хэрэглээ", "Дуу оруулга", "Загварын удирдлага", "OmniVoice GGUF",
     "Техник хангамж, CPU, санах ой", "Суулгах, асаах, нөөцлөх, тест, баримт", "Шинэчлэх", "Аюулгүй байдал", "Дизайн, хэл, тохиргоо", "Төлбөр, бүртгэл, telemetry байхгүй"]


def overall(st: list[str]) -> str:
    """The main requirement is VERIFIED only when every part of it is."""
    s = set(st)
    if s == {"V"}:
        return "V"
    if len(s) == 1:
        return st[0]
    return "P" if s & {"V", "P", "U"} else Counter(st).most_common(1)[0][0]


def load() -> dict[int, list[list[str]]]:
    g = defaultdict(list)
    for line in (DOCS / "requirements.tsv").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            r, req, st, ev, lim = (line.split("\t") + [""] * 5)[:5]
            assert st in CODE, line
            g[int(r)].append([req, st, ev, lim])
    return g


def main() -> None:
    g = load()
    assert sorted(g) == list(range(1, 36)), "every R-01..R-35 needs a row"
    subs, tops = Counter(x[1] for v in g.values() for x in v), {n: overall([x[1] for x in v]) for n, v in g.items()}
    tc = Counter(tops.values())
    out = ["# V2 FEATURE MATRIX", "", "Эх өгөгдөл: `docs/requirements.tsv`. Үүсгэгч: `scripts/feature_matrix.py`. Гараар засахгүй.", "",
           "`VERIFIED` нь функц ажилласныг шалгасан гэсэн үг. Хоолой сайхан сонсогдоно гэсэн үг биш, түүнийг та сонсож шийднэ.",
           "Үндсэн шаардлага зөвхөн бүх дэд хэсэг нь VERIFIED үед VERIFIED болно.", "", f"## Нийт: 35 үндсэн, {sum(subs.values())} дэд шаардлага", "", "| Төлөв | Үндсэн 35 | Дэд |", "|---|---|---|"]
    out += [f"| {CODE[c]} | {tc.get(c, 0)} | {subs.get(c, 0)} |" for c in CODE]
    out += ["", "## Үндсэн 35", "", "| ID | Шаардлага | Төлөв | Дэд VERIFIED |", "|---|---|---|---|"]
    out += [f"| R-{n:02d} | {R[n - 1]} | {CODE[tops[n]]} | {sum(x[1] == 'V' for x in g[n])} / {len(g[n])} |" for n in sorted(g)]
    out += ["", "## Дэд шаардлага", ""]
    for n in sorted(g):
        out += [f"### R-{n:02d} {R[n - 1]}", "", "| ID | Шаардлага | Төлөв | Нотолгоо | Хязгаарлалт |", "|---|---|---|---|---|"]
        out += [f"| R-{n:02d}.{i} | " + " | ".join([x[0], CODE[x[1]], x[2], x[3]]).replace("\n", " ") + " |" for i, x in enumerate(g[n], 1)] + [""]
    (DOCS / "V2_FEATURE_MATRIX.md").write_text("\n".join(out), encoding="utf-8", newline="\n")
    print("sub", sum(subs.values()), {CODE[k]: v for k, v in subs.items()})
    print("top", {CODE[k]: v for k, v in tc.items()})
    print("not verified:", ", ".join(f"R-{n:02d} {CODE[c]}" for n, c in sorted(tops.items()) if c != "V"))


if __name__ == "__main__":
    main()
