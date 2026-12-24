from server.assistant import insert_marks, sentences

TEXT = "Тэр орой бороо орж байв. Залуу эр зогсов...\n\n«Чи хэн бэ?» гэж тэр асуулаа!"


def strip(t):
    import re
    return re.sub(r"\s+", " ", re.sub(r"\[[^\]]+\]", " ", t)).strip()


def test_marks_never_change_words():
    n = len(sentences(TEXT))
    out = insert_marks(TEXT, [(0, "завсарлах", True), (n - 1, "шивнэх", True), (1, "урт завсарлага", False)])
    assert out.startswith("[завсарлах] Тэр орой") and "[урт завсарлага]" in out
    assert strip(out) == strip(TEXT)


def test_marks_outside_the_text_are_ignored():
    assert insert_marks(TEXT, [(99, "шивнэх", True), (-1, "шивнэх", True)]) == TEXT


def test_sentences_cover_every_word():
    assert strip(" ".join(TEXT[a:b] for a, b in sentences(TEXT))) == strip(TEXT)
