"""Pronunciation V2 on sentences never used while writing the rules. The expected spoken form is written by hand, so the
normalizer is judged against a person's reading, not against itself.
  text    compare V1 (git ref) and V2 normalizer output with the expected form (no model)
  render  speak V1 and V2 forms with the same voice and seed; score with asr_crosscheck.py afterwards
Usage: pron_v2_eval.py text|render [--v1 <git ref>]"""
import argparse
import importlib
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))
OUT = ROOT / "samples" / "eval_v2"
SETS = {"A": [  # category, written, expected reading (several readings separated by |)
    ("brand", "Би Instagram дээр зураг оруулсан.", "Би инстаграм дээр зураг оруулсан."),
    ("brand", "Тэр Netflix-ээр кино үзэж байна.", "Тэр нетфликсээр кино үзэж байна."),
    ("brand", "Манай дэлгүүр Facebook хуудастай.", "Манай дэлгүүр фэйсбүүк хуудастай."),
    ("brand", "Google-ээс хайгаад олоорой.", "Гүүглээс хайгаад олоорой."),
    ("brand", "YouTube-д шинэ бичлэг тавилаа.", "Юутүүбд шинэ бичлэг тавилаа."),
    ("tech", "Компьютерын RAM дүүрсэн байна.", "Компьютерын рам дүүрсэн байна."),
    ("tech", "Wi-Fi нууц үгээ хэлээч.", "Вай фай нууц үгээ хэлээч."),
    ("tech", "USB кабелиа мартчихжээ.", "Ю эс би кабелиа мартчихжээ."),
    ("acronym", "НҮБ-ын хуралд оролцов.", "Эн ү бэгийн хуралд оролцов.|Нэгдсэн үндэстний байгууллагын хуралд оролцов."),
    ("acronym", "АНУ-ын ерөнхийлөгч айлчиллаа.", "А эн угийн ерөнхийлөгч айлчиллаа.|Америкийн нэгдсэн улсын ерөнхийлөгч айлчиллаа."),
    ("name", "Naruto бол миний дуртай аниме.", "Наруто бол миний дуртай аниме."),
    ("name", "Tokyo хотод бороо орж байна.", "Токио хотод бороо орж байна."),
    ("name", "Michael өчигдөр Seoul руу нисэв.", "Майкл өчигдөр сөүл рүү нисэв."),
    ("number", "Нийт 247 хүн бүртгүүлжээ.", "Нийт хоёр зуун дөчин долоон хүн бүртгүүлжээ."),
    ("number", "Үнэ нь 38,500₮ болжээ.", "Үнэ нь гучин найман мянга таван зуун төгрөг болжээ."),
    ("number", "Борлуулалт 12.5% өссөн.", "Борлуулалт арван хоёр аравны таван хувь өссөн.|Борлуулалт арван хоёр бүхэл аравны таван хувь өссөн."),
    ("number", "Хурд нь 90 км/ц байв.", "Хурд нь цагт ерэн километр байв."),
    ("time", "Хурал 14:45-д эхэлнэ.", "Хурал арван дөрвөн цаг дөчин таван минутад эхэлнэ."),
    ("time", "Бид 7:20 цагт уулзъя.", "Бид долоон цаг хорин минутад уулзъя."),
    ("date", "2019 оны 11-р сарын 23-нд төрсөн.", "Хоёр мянга арван есөн оны арван нэгдүгээр сарын хорин гуравнд төрсөн."),
    ("ordinal", "Тэр 3-р байранд орсон.", "Тэр гуравдугаар байранд орсон."),
    ("contact", "Бидэнтэй info@mongol.mn хаягаар холбогдоно уу.", "Бидэнтэй инфо эт монгол цэг эм эн хаягаар холбогдоно уу."),
    ("contact", "Дэлгэрэнгүйг www.news.mn сайтаас үзнэ үү.", "Дэлгэрэнгүйг дабл ю дабл ю дабл ю цэг ньюс цэг эм эн сайтаас үзнэ үү.|Дэлгэрэнгүйг ньюс цэг эм эн сайтаас үзнэ үү."),
    ("question", "Чи маргааш хэдэн цагт ирэх вэ?", "Чи маргааш хэдэн цагт ирэх вэ?"),
], "B": [  # written after the fixes that set A led to; never used to change a rule
    ("brand", "Би WhatsApp-аар бичлээ.", "Би ватсапаар бичлээ."),
    ("brand", "Spotify-аас дуу сонсож байна.", "Спотифайгаас дуу сонсож байна."),
    ("brand", "Тэр TikTok бичлэг хийдэг.", "Тэр тикток бичлэг хийдэг."),
    ("tech", "PDF-ийг имэйлээр явуулаарай.", "Пи ди эфийг имэйлээр явуулаарай."),
    ("tech", "Шинэ laptop авмаар байна.", "Шинэ лаптоп авмаар байна."),
    ("acronym", "ОХУ-аас ирсэн зочид.", "Оросын холбооны улсаас ирсэн зочид."),
    ("acronym", "ШУТИС-д элсэн орлоо.", "Шинжлэх ухаан технологийн их сургуульд элсэн орлоо."),
    ("acronym", "ЗГ-ын хуралдаан боллоо.", "Засгийн газрын хуралдаан боллоо."),
    ("name", "Paris бол Францын нийслэл.", "Парис бол Францын нийслэл."),
    ("name", "Goku маш хүчтэй.", "Гоку маш хүчтэй."),
    ("name", "Би London руу явна.", "Би Лондон руу явна."),
    ("number", "Тэр 1,250 ном уншжээ.", "Тэр мянга хоёр зуун тавин ном уншжээ.|Тэр нэг мянга хоёр зуун тавин ном уншжээ."),
    ("number", "Хүү нь 1.8%-иар буурлаа.", "Хүү нь нэг аравны найман хувиар буурлаа.|Хүү нь нэг бүхэл аравны найман хувиар буурлаа."),
    ("number", "Хүйтэн нь -25°C хүрэв.", "Хүйтэн нь хасах хорин таван градус хүрэв."),
    ("time", "Галт тэрэг 21:05-аас хөдөлнө.", "Галт тэрэг хорин нэгэн цаг таван минутаас хөдөлнө.|Галт тэрэг хорин нэг цаг таван минутаас хөдөлнө."),
    ("date", "2030.06.15-нд нээнэ.", "Хоёр мянга гучин оны зургаан сарын арван тавнд нээнэ.|Хоёр мянга гучин оны зургаадугаар сарын арван тавнд нээнэ."),
    ("contact", "Бидний сайт ikon.mn шүү.", "Бидний сайт икон цэг эм эн шүү."),
    ("contact", "Захидлаа bat.erdene@gmail.com руу явуул.", "Захидлаа бат цэг эрдэнэ эт жимэйл цэг ком руу явуул."),
]}
SENTS: list = []


def v1_normalize(ref: str):
    d = Path(tempfile.mkdtemp(prefix="mvs_v1_"))
    (d / "mn_layer").mkdir()
    for f in subprocess.run(["git", "ls-tree", "--name-only", ref, "mn_layer/"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split():
        (d / f).write_bytes(subprocess.run(["git", "show", f"{ref}:{f}"], cwd=ROOT, capture_output=True, check=True).stdout)
    for k in [k for k in sys.modules if k.startswith("mn_layer")]:
        del sys.modules[k]
    sys.path.insert(0, str(d))
    try:
        fn = importlib.import_module("mn_layer").normalize
        out = [fn(s[1]) for s in SENTS]
    finally:
        sys.path.remove(str(d))
        for k in [k for k in sys.modules if k.startswith("mn_layer")]:
            del sys.modules[k]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["text", "render"])
    ap.add_argument("--set", default="B", choices=["A", "B"])
    ap.add_argument("--v1", default="ed08a71")
    a = ap.parse_args()
    SENTS.extend(SETS[a.set])
    sys.stdout.reconfigure(encoding="utf-8")
    from fair_cer import clean, lev
    v1 = v1_normalize(a.v1)
    v2 = [importlib.import_module("mn_layer").normalize(s[1]) for s in SENTS]
    v1, v2 = [[getattr(x, "text", x) for x in v] for v in (v1, v2)]
    err = lambda refs, h: min(lev(clean(x), clean(h)) / len(clean(x)) for x in refs.split("|"))  # noqa: E731
    e1, e2 = [err(s[2], x) for s, x in zip(SENTS, v1)], [err(s[2], x) for s, x in zip(SENTS, v2)]
    if a.stage == "text":
        for s, x, y, p, q in zip(SENTS, v1, v2, e1, e2):
            print(f"{s[0]:9} {p:.0%} -> {q:.0%}  V2: {y}" + ("" if q == 0 else f"   | expected: {s[2]}"))
        print(f"mean text error V1 {sum(e1) / len(e1):.1%}  V2 {sum(e2) / len(e2):.1%}; exact V1 {sum(x == 0 for x in e1)}/{len(e1)} V2 {sum(x == 0 for x in e2)}/{len(e2)}")
        return 0
    import soundfile as sf
    from server.config import load_config
    cfg = load_config()
    sys.path.append(str(Path(cfg["voicestudio_root"]) / "project"))
    from server.engine import OmniVoiceEngine
    OUT.mkdir(parents=True, exist_ok=True)
    ref = ROOT / "samples" / "voice_bank"
    bank = json.loads((ref / "bank.json").read_text(encoding="utf-8"))
    b = min((x for x in bank if x.get("role") == "identity" and x.get("cer2_norm") is not None), key=lambda x: x["cer2_norm"])
    from voice_bank import REF_MN
    e, items, t = OmniVoiceEngine(cfg["omnivoice_model_dir"]), [], time.time()
    for i, (s, x, y) in enumerate(zip(SENTS, v1, v2)):
        for tag, txt in (("v1", x), ("v2", y)):
            if tag == "v2" and txt == x:
                items.append(dict(items[-1], version="v2"))
                continue
            f = f"{a.set}{i:02d}_{tag}.wav"
            sf.write(str(OUT / f), e.synthesize(txt, ref_audio=str(ref / f"{b['id']}__a.wav"), ref_text=REF_MN, seed=900 + i, num_step=16, speed=0.9), 24000)
            items.append({"id": f"{a.set}{i:02d}_{tag}", "file": f, "category": s[0], "version": tag, "written": s[1], "said": txt, "text": min(s[2].split("|"), key=lambda q: lev(clean(q), clean(txt))), "voice": b["id"]})
        (OUT / f"manifest_{a.set}.json").write_text(json.dumps({"voice": b["id"], "steps": 16, "items": items}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"rendered {len(items)} in {time.time() - t:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
