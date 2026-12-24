from mn_layer.tags import CATALOG, CATEGORIES, capability_matrix, parse_tagged


def test_catalog_size_and_categories():
    assert len(CATALOG) >= 120
    assert {e["category"] for e in CATALOG.values()} == set(CATEGORIES)


def test_tags_never_spoken():
    r = parse_tagged("[тайван] Сайн уу. [ууртай] Яв! [ямар нэг tag] За.")
    spoken = " ".join(s.text for s in r.segments)
    assert "[" not in spoken
    assert len(r.warnings) == 3


def test_native_laughter_token_passthrough():
    r = parse_tagged("Тийм үү [инээх] за за.")
    assert r.segments[0].text == "Тийм үү [laughter] за за."


def test_pause_creates_silence_segment():
    r = parse_tagged("Нэг. [завсарлах] Хоёр.")
    assert [s.text for s in r.segments] == ["Нэг.", "Хоёр."]
    assert r.segments[1].silence_before_ms == 600


def test_speed_and_whisper():
    r = parse_tagged("[удаан ярих] Аажуухан. [шивнэх] Нууц.")
    assert [(s.text, s.speed, s.instruct) for s in r.segments] == [
        ("Аажуухан.", 0.85, []),
        ("Нууц.", 0.85, ["whisper"]),
    ]


def test_matrix_has_honest_unsupported():
    m = capability_matrix()
    assert m["unsupported"] > 0 and m["reference"] > 0 and m["native"] < 20
