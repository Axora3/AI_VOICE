import pytest

from mn_layer.dictionary import PronunciationDictionary, merged


def test_apply_whole_word_case_insensitive():
    d = PronunciationDictionary()
    d.set("Sung Jin-Woo", "Сон Жин Ү")
    out, applied = d.apply("Тэгээд sung jin-woo босов.")
    assert out == "Тэгээд Сон Жин Ү босов." and applied


def test_project_overrides_global():
    g, p = PronunciationDictionary(), PronunciationDictionary()
    g.set("AI", "эй ай")
    p.set("AI", "хиймэл оюун")
    assert merged(g, p).apply("AI")[0] == "хиймэл оюун"


def test_roundtrip_json_csv(tmp_path):
    d = PronunciationDictionary(tmp_path / "dict.json")
    d.set("Solo Leveling", "Соло Левелинг", note="manhwa")
    d.save()
    d2 = PronunciationDictionary(tmp_path / "dict.json")
    assert d2.apply("Solo Leveling")[0] == "Соло Левелинг"
    d3 = PronunciationDictionary()
    assert d3.load_csv(d2.dump_csv()) == 1
    assert d3.delete("Solo Leveling")


def test_rejects_empty():
    with pytest.raises(ValueError):
        PronunciationDictionary().set("", "x")
