from mn_layer.chunker import chunk_text, split_sentences


def test_split_sentences():
    assert split_sentences("Сайн уу? Би ирлээ. Чи хаана байна!") == ["Сайн уу?", "Би ирлээ.", "Чи хаана байна!"]


def test_chunks_respect_limit_and_keep_all_words():
    text = ("Эрт урьд цагт нэгэн өвгөн амьдардаг байжээ. " * 40).strip()
    chunks = chunk_text(text, max_chars=200)
    assert all(len(c.text) <= 200 for c in chunks)
    assert " ".join(c.text for c in chunks).split() == text.split()


def test_10k_chars():
    para = "Тэр орой хотын гудамжаар бороо асгарч, гэрлүүд нэг нэгээрээ унтарч эхлэв. "
    text = "\n\n".join([para * 10] * 14)  # ~10k chars
    assert len(text) > 10_000
    chunks = chunk_text(text, max_chars=300)
    assert len(chunks) > 30
    assert " ".join(c.text for c in chunks).split() == text.split()
    assert chunks[-1].pause_after_ms == 700


def test_long_sentence_without_punctuation_split_on_words():
    s = " ".join(["үг"] * 300)
    chunks = chunk_text(s, max_chars=100)
    assert all(len(c.text) <= 100 for c in chunks)
    assert sum(len(c.text.split()) for c in chunks) == 300


def test_chapter_detection():
    chunks = chunk_text("1 бүлэг\nЭхлэл.\n\n2 бүлэг\nТөгсгөл.")
    assert chunks[0].chapter == "1 бүлэг" and chunks[-1].chapter == "2 бүлэг"


def test_cache_key_stable():
    a = chunk_text("Сайн уу.")[0]
    b = chunk_text("Сайн уу.")[0]
    assert a.key == b.key
