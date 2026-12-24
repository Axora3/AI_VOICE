from server.textools import dialogue, keeps, protected, split_long, undo_misspellings


def test_protected_things_are_recognised():
    p = protected("Өчигдөр Бат 15,000₮ төлж, 2026-12-25-нд www биш https://a.mn/x руу орж YouTube үзэв. [шивнэх] НҮБ мэдэгдэв.")
    for k in ("Бат", "https://a.mn/x", "YouTube", "[шивнэх]", "НҮБ"):
        assert p[k], k
    assert any("15,000" in k for k in p) and any("2026-12-25" in k for k in p)


def test_changed_number_name_link_or_tag_is_refused():
    o = "Тэгээд Тэмүүлэн 247 хүнтэй YouTube дээр ярив. [шивнэх] За."
    assert keeps(o, "Дараа нь Тэмүүлэнгийн 247 хүн YouTube дээр ярилцав. [шивнэх] За.")
    for bad in ("Тэгээд Тэмүүжин 247 хүнтэй YouTube дээр ярив. [шивнэх] За.", "Тэгээд Тэмүүлэн 274 хүнтэй YouTube дээр ярив. [шивнэх] За.",
                "Тэгээд Тэмүүлэн 247 хүнтэй Ютүүб дээр ярив. [шивнэх] За.", "Тэгээд Тэмүүлэн 247 хүнтэй YouTube дээр ярив. За.", "Тэгээд Тэмүүлэн 247 хүнтэй 3 удаа YouTube дээр ярив. [шивнэх] За."):
        assert not keeps(o, bad), bad


def test_model_slips_are_undone_but_new_words_stay():
    assert undo_misspellings("Залуу дэлгүүрийн өмнө зогсов.", "Залуу эр дэлгүүрийн өмнө зогсоов.") == "Залуу эр дэлгүүрийн өмнө зогсов."
    assert undo_misspellings("Тэр явлаа.", "Тэр алхлаа.") == "Тэр алхлаа."


def test_long_sentence_is_split_without_losing_words():
    s = "Тэр орой хотын гудамжаар удаан алхсаны эцэст гэртээ ирж хаалгаа нээсэн боловч дотор нь хэн ч байсангүй, харин ширээн дээр нэгэн танихгүй захидал, хажууд нь унтарсан лаа үлдсэн байлаа."
    r = split_long(s)
    assert "байсангүй. Харин" in r and [w.lower().strip(",.") for w in r.split()] == [w.lower().strip(",.") for w in s.split()]
    assert split_long("Богино, харин ойлгомжтой.") == "Богино, харин ойлгомжтой."


def test_dialogue_finds_named_and_unnamed_speakers():
    d = dialogue("Өвгөн эргэж харав. «Чи хэн бэ?» гэж Бат асуулаа. Тэр «Нууц ном» гэдэг номыг барьж байв.\n— Би Сараа.\n— За, ор.")
    assert d["text"].split("\n") == ["Өгүүлэгч: Өвгөн эргэж харав.", "Бат: Чи хэн бэ?", "Өгүүлэгч: гэж Бат асуулаа. Тэр «Нууц ном» гэдэг номыг барьж байв.", "Дүр 1: Би Сараа.", "Дүр 2: За, ор."]
