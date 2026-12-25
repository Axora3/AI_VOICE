import pytest

from mn_layer import normalize, number_to_words, ordinal


@pytest.mark.parametrize("n,card,attr", [
    (0, "тэг", "тэг"),
    (1, "нэг", "нэг"),
    (5, "тав", "таван"),
    (10, "арав", "арван"),
    (15, "арван тав", "арван таван"),
    (20, "хорь", "хорин"),
    (50, "тавь", "тавин"),
    (99, "ерэн ес", "ерэн есөн"),
    (100, "зуу", "зуун"),
    (115, "зуун арван тав", "зуун арван таван"),
    (300, "гурван зуу", "гурван зуун"),
    (1000, "мянга", "мянган"),
    (1500, "мянга таван зуу", "мянга таван зуун"),
    (2026, "хоёр мянга хорин зургаа", "хоёр мянга хорин зургаан"),
    (15000, "арван таван мянга", "арван таван мянган"),
    (1_000_000, "нэг сая", "нэг сая"),
    (2_500_000, "хоёр сая таван зуун мянга", "хоёр сая таван зуун мянган"),
])
def test_numbers(n, card, attr):
    assert number_to_words(n) == card
    assert number_to_words(n, attributive=True) == attr


@pytest.mark.parametrize("n,exp", [(1, "нэгдүгээр"), (2, "хоёрдугаар"), (12, "арван хоёрдугаар"),
                                   (20, "хорьдугаар"), (3, "гуравдугаар"), (9, "есдүгээр")])
def test_ordinal(n, exp):
    assert ordinal(n) == exp


@pytest.mark.parametrize("src,exp", [
    ("15,000₮", "арван таван мянган төгрөг"),
    ("50%", "тавин хувь"),
    ("2026 он", "хоёр мянга хорин зургаан он"),
    ("Facebook", "Фэйсбүүк"),
    ("AI", "эй ай"),
    ("$100", "зуун доллар"),
    ("5 кг", "таван килограмм"),
    ("60 км/ц", "цагт жаран километр"),
    ("14:30", "арван дөрвөн цаг гучин минут"),
    ("09:00", "есөн цаг"),
    ("3.5", "гурван бүхэл аравны тав"),
    ("3-р анги", "гуравдугаар анги"),
    ("XX зуун", "хорьдугаар зуун"),
    ("АНУ", "Америкийн Нэгдсэн Улс"),
    ("Ном, дэвтэр г.м.", "Ном, дэвтэр гэх мэт"),
    ("Тэр 7 настай.", "Тэр долоон настай."),
    ("Би 7.", "Би долоо."),
    ("37 нь медаль авсан", "гучин долоо нь медаль авсан"),
    ("37 тамирчин", "гучин долоон тамирчин"),
    ("09:00 цагт", "есөн цагт"),
    ("GPU болон CPU", "жи пи ю болон си пи ю"),
    ("Facebook-ээр хуваалцав", "Фэйсбүүкээр хуваалцав"),
    ("УИХ-д айлчилжээ", "Улсын Их Хуралд айлчилжээ"),
    ("Шинэ manhwa recap видео", "Шинэ манхва рикап видео"),
    ("Like, subscribe дарна уу", "лайк, сабскрайб дарна уу"),
    ("Батболдын нэр Цэцэгмаа", "Батболдын нэр Цэцэгмаа"),
    ("Хэм -18°C хүрнэ", "Хэм хасах арван найман градус хүрнэ"),
    ("10-15 хүн", "арав, арван таван хүн"),
    ("2027.03.15-нд 10:30 цагт", "хоёр мянга хорин долоон оны гурван сарын арван таванд арван цаг гучин минутад"),
])
def test_normalize(src, exp):
    assert normalize(src).text == exp


def test_date():
    assert normalize("2026.12.24").text == "хоёр мянга хорин зургаан оны арван хоёр сарын хорин дөрөв"


def test_phone():
    assert normalize("99112233").text == "ерэн ес, арван нэг, хорин хоёр, гучин гурав"


def test_original_untouched_and_changes_logged():
    src = "Үнэ нь 15,000₮, хямдрал 50%."
    r = normalize(src)
    assert r.original == src
    assert r.text == "Үнэ нь арван таван мянган төгрөг, хямдрал тавин хувь."
    assert {c.rule for c in r.changes} >= {"currency", "percent"}


def test_unknown_latin_kept_and_warned():
    r = normalize("Энэ Zorgo гэдэг үг.")
    assert "Zorgo" in r.text
    assert any("Zorgo" in w for w in r.warnings)


def test_user_override_ai():
    assert normalize("AI", acronyms={"AI": "хиймэл оюун"}).text == "хиймэл оюун"


def test_lookalike_and_mixed_script():
    # Latin 'o' inside a Cyrillic word
    assert normalize("сoнин").text == "сонин"
    assert normalize("Ɵдөр").text == "Өдөр"


def test_no_meaning_change_plain_text():
    src = "Сайн байна уу? Өнөөдөр цаг агаар их сайхан байна."
    r = normalize(src)
    assert r.text == src and not r.changes


# Pronunciation V2. Expected readings are written from how the word is said in Mongolian speech,
# not copied from the implementation's output.
@pytest.mark.parametrize("src,exp", [
    ("YouTube дээр", "Юутүүб дээр"),
    ("youtube-ийн суваг", "Юутүүбийн суваг"),
    ("Google-ээс", "Гүүглээс"),
    ("ChatGPT болон Claude", "Чат жи пи ти болон Клод"),
    ("NVIDIA-гийн карт", "Энвидиагийн карт"),
    ("Discord, GitHub, Linux", "Дискорд, Гитхаб, Линукс"),
    ("Sung Jin-Woo босов", "Сон Жин Ү босов"),
    ("Solo Leveling", "соло левелинг"),
    ("Elon Musk Tokyo-д ирэв", "Илон Маск Токиод ирэв"),
    ("KFC-д уулзъя", "кэй эф сид уулзъя"),
    ("password", "пассворд"),
    ("Wi-Fi", "вайфай"),
])
def test_foreign_v2(src, exp):
    assert normalize(src).text == exp


def test_dictionary_file_is_clean():
    import re

    from mn_layer.normalize import FOREIGN_CATEGORIES, FOREIGN_WORDS
    assert len(FOREIGN_WORDS) == sum(len(c) for c in FOREIGN_CATEGORIES.values()), "same word in two categories"
    for w, say in FOREIGN_WORDS.items():
        assert w == w.lower() and re.fullmatch(r"[А-Яа-яЁёӨөҮү ]+", say), (w, say)

@pytest.mark.parametrize("src,exp", [
    ("НҮБ-ын хурал", "Нэгдсэн Үндэстний Байгууллагын хурал"),
    ("УИХ-ын гишүүн", "Улсын Их Хурлын гишүүн"),
    ("АНУ-д", "Америкийн Нэгдсэн Улсад"),
    ("ХХК-ийн захирал", "хязгаарлагдмал хариуцлагатай компанийн захирал"),
    ("МУИС-ийн багш", "Монгол Улсын Их Сургуулийн багш"),
    ("14:45-д", "арван дөрвөн цаг дөчин таван минутад"),
    ("5 км-ийн зам", "таван километрийн зам"),
    ("20%-ийн хямдрал", "хорин хувийн хямдрал"),
    ("Seoul руу", "Сөүл рүү"),
    ("info@mongol.mn", "инфо эт монгол цэг эм эн"),
    ("www.news.mn.", "ньюс цэг эм эн."),
    ("https://shop.mn/sale?id=5", "шоп цэг эм эн налуу зураас сале"),
])
def test_suffix_and_address(src, exp):
    assert normalize(src).text == exp
