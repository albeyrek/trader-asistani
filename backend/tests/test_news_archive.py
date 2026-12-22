import pandas as pd

from scanner import news


def _items(titles, source="Google Haberler (X)"):
    return pd.DataFrame({"market": "BIST", "symbol": "AAA", "source": source, "title": titles, "sentiment": 0.1,
                         "published": pd.Timestamp("2026-12-20", tz="UTC"), "summary": "", "url": ""})


def test_arsiv_birikir_ve_ilk_gorulme_ani_korunur(tmp_path, monkeypatch):
    monkeypatch.setattr(news, "ARCHIVE_FILE", tmp_path / "a.parquet")
    d1, d2 = pd.Timestamp("2026-12-21", tz="UTC"), pd.Timestamp("2026-12-22", tz="UTC")
    assert news.archive(pd.concat([_items(["a", "b"]), _items(["kap"], "KAP")]), d1) == 2  # KAP ayrı arşivde
    assert news.archive(_items(["b", "c"]), d2) == 3
    out = pd.read_parquet(news.ARCHIVE_FILE).set_index("title")
    assert out.loc["b", "seen"] == d1 and out.loc["c", "seen"] == d2
