"""The SYNTHETIC film script of the V2.5 tests: 12 characters, 102 lines, invented for this project. No name, line or time comes from the user's film.
Usage: v25_fixture.py -> eval/v25/synthetic_film.txt (by time) and synthetic_film_both.txt (by time, then the same lines again by character)"""
from pathlib import Path

GIVEN = [(12400, 16000, "МИЛА", "(хөөрсөн)", "Өвөө, нааш ир дээ!\nЗавины сэлүүр хоёулаа алга болчихож!"), (17200, 18600, "САРА", "(зөөлөн)", "Санаа зоволтгүй ээ."), (21800, 25600, "ЭМЭЭ", "(эелдэг)", "Гадаа цас ороод эхэлчихлээ.\nЦонхоо хаах уу?"),
         (61200, 65400, "МАКС", "(дотоод бодол, баярласан)", "Энэ гүүр хэр удаан тэсэх бол!\nГэхдээ үзэмж нь гайхалтай!"), (70000, 71000, "НОРА", "(хүйтэн, тушаасан)", "Дэнлүүг унтраа."), (80200, 82600, "НОРА", "(?) (шахсан)", "Зураг энд байсан.\nХэн авсан юм бол?")]
CAST = {"САРА": "зөөлөн|тайван|гуйсан|", "МИЛА": "хөөрсөн|уйлсан|баярласан|шивнэсэн", "МАКС": "дотоод бодол, баярласан|шоолсон||цочсон", "АХЛАГЧ": "сүрлэг|тушаасан|ууртай|", "ХӨТӨЧ ЭР": "хүндэтгэсэн||сандарсан", "ОСКАР": "ёжилсон|уурлаж|", "СОФИЯ": "хүйтэн|шоолсон|тайван", "НОРА": "тушаасан|сүрдүүлсэн|маш ууртай", "ТОМАС": "|амьсгаадсан|хашгирсан", "ХӨГШИН БАГШ": "сүрлэг|дуулж байна|", "ЭМЭЭ": "эелдэг|гунигтай|энхрийлсэн", "ХУДАЛДААЧИН": "|дэлгэцийн гаднаас"}
SAY = ["Хаалгаа түгж, хэнийг ч бүү оруул.", "Би чамд итгэж байна.", "Энэ захиаг хэн авчирсан юм бэ?", "Одоо болно.", "Тэднийг өглөө болтол хүлээ.", "Уучлаарай, би мэдээгүй ээ.", "Салхи хүчтэй байна, цонхоо хаа.", "Чи үнэхээр ингэж бодож байна уу?", "Тийм ээ, эзэнтэн.", "Миний охин хаана байна?", "Гал тогоонд хэн нэгэн байна.", "Бүгд нам гүм болцгоо!", "Энэ бол сүүлийн боломж.", "Би буцаж ирнэ, амлаж байна.", "Түүний нэрийг дахиж битгий дуудаарай.", "Хоол бэлэн боллоо."]
OUT = Path(__file__).resolve().parents[1] / "eval" / "v25"
t = lambda v: f"{v // 60000:02}:{v // 1000 % 60:02}.{v % 1000 // 100}"


def lines():
    out, at, names, k = list(GIVEN), 90000, list(CAST), 0
    while len(out) < 102:
        n = names[k % 12]
        e = CAST[n].split("|")
        text = SAY[(k * 7) % len(SAY)]
        dur = max(700, round(len(text) * 78 / 100) * 100) if k % 17 else 700  # some are far too short, as in real scripts
        out.append((at, at + dur, n, f"({e[k // 12 % len(e)]})" if e[k // 12 % len(e)] else "", text))
        at += dur + (400 if k % 5 else 2600)
        k += 1
    return out


if __name__ == "__main__":
    L = lines()
    block = lambda x: f"[{t(x[0])} - {t(x[1])}] {x[2]}{' ' + x[3] if x[3] else ''}\n{x[4]}"
    by = "\n\n".join(block(x) for x in L)
    OUT.mkdir(exist_ok=True, parents=True)
    (OUT / "synthetic_film.txt").write_text("# ЗОХИОМОЛ ТУРШИЛТЫН СКРИПТ\n\nPART 00\n\nСЦЕН 1. Гал тогоо\n\n" + by + "\n", encoding="utf-8", newline="\n")
    chars = "\n\n".join(f"=== {n} ===\n\n" + "\n\n".join(f"[{t(x[0])} - {t(x[1])}] {x[3]}\n{x[4]}" for x in L if x[2] == n) for n in CAST)
    (OUT / "synthetic_film_both.txt").write_text("# ЦАГИЙН ДАРААЛЛААР\n\n" + by + "\n\n# ДҮРЭЭР\n\n" + chars + "\n", encoding="utf-8", newline="\n")
    print(len(L), "lines,", len({x[2] for x in L}), "characters,", t(L[-1][1]))
