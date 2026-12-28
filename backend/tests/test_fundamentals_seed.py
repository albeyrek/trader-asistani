import json

import numpy as np
import pandas as pd

from scanner import fundamentals, research


def _setup(tmp_path, monkeypatch, cache: dict | None, seed: dict | None):
    f, s = tmp_path / "fundamentals.json", tmp_path / "us_sectors.json"
    if cache is not None:
        f.write_text(json.dumps(cache), encoding="utf-8")
    if seed is not None:
        s.write_text(json.dumps(seed), encoding="utf-8")
    monkeypatch.setattr(fundamentals, "FUND_FILE", f)
    monkeypatch.setattr(fundamentals, "SEED_FILE", s)
    monkeypatch.setattr(fundamentals, "DATA_DIR", tmp_path)
    return f


def test_alinamayan_piyasanin_onceki_kayitlari_korunur(tmp_path, monkeypatch):
    f = _setup(tmp_path, monkeypatch, {"BIST:AAA": {"pe": 5}, "US:MSFT": {"sector": "Technology", "market_cap": 1.0}}, None)
    monkeypatch.setattr(fundamentals, "bist", lambda: {"BIST:AAA": {"pe": 6}, "BIST:BBB": {"pe": 7}})

    def boom():
        raise TimeoutError("Nasdaq")

    monkeypatch.setattr(fundamentals, "us", boom)
    monkeypatch.setattr(fundamentals, "us_yahoo", boom)
    out = fundamentals.build()
    assert out["BIST:AAA"]["pe"] == 6 and "BIST:BBB" in out  # BIST yenilendi
    assert out["US:MSFT"]["sector"] == "Technology"  # ABD alınamadı: eski kayıt silinmedi
    assert json.loads(f.read_text(encoding="utf-8")) == out


def test_basarili_piyasada_eski_kayit_kalmaz(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, {"US:OLD": {"sector": "Energy"}}, None)
    monkeypatch.setattr(fundamentals, "bist", lambda: {"BIST:AAA": {"pe": 6}})
    monkeypatch.setattr(fundamentals, "us", lambda: {"US:NEW": {"sector": "Finance"}})
    out = fundamentals.build()
    assert "US:OLD" not in out and "US:NEW" in out


def test_depodaki_sektor_listesi_eksikleri_tamamlar(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, {"BIST:AAA": {"pe": 5}, "US:AAPL": {"market_cap": 3.0, "sector": None}},
           {"US:AAPL": {"sector": "Technology", "industry": "Computers"}, "US:XOM": {"sector": "Energy"}})
    out = fundamentals.load()
    assert out["US:XOM"]["sector"] == "Energy"  # önbellekte yok: depodan
    assert out["US:AAPL"]["sector"] == "Technology" and out["US:AAPL"]["market_cap"] == 3.0  # sektör tamamlandı, değer korundu
    assert out["BIST:AAA"] == {"pe": 5}
    assert fundamentals.load() == out


def test_yoksa_bos_ve_cokmez(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, None, None)
    assert fundamentals.load() == {}


def test_usable_bos_ve_sabit_sutunu_eler_ve_gbm_cokmez():
    rng = np.random.default_rng(0)
    n = 600
    x = pd.DataFrame({"a": rng.normal(size=n), "bos": np.nan, "sabit": 1.0, "b": rng.normal(size=n)})
    y = x["a"] * 2 + rng.normal(size=n) * 0.1
    f = research.usable(x, list(x.columns))
    assert f == ["a", "b"]
    m = research._gbr().fit(x[f], y)  # tüm sütunlarla sklearn'in yeni sürümünde "window shape" hatası verirdi
    assert len(m.predict(x[f])) == n


def test_nasdaq_susunca_yahoo_buyukluk_verir_sektor_korunur(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, {"US:MSFT": {"sector": "Technology", "market_cap": None}}, None)

    def boom():
        raise TimeoutError("Nasdaq")

    monkeypatch.setattr(fundamentals, "bist", lambda: {"BIST:AAA": {"pe": 6}})
    monkeypatch.setattr(fundamentals, "us", boom)
    monkeypatch.setattr(fundamentals, "us_yahoo", lambda: {"US:MSFT": {"market_cap": 3.4e6, "pe": 24.0}, "US:KUCUK": {"market_cap": 120.0}})
    out = fundamentals.build()
    assert out["US:MSFT"] == {"sector": "Technology", "market_cap": 3.4e6, "pe": 24.0}
    assert any("Küçük ölçekli" in x for x in fundamentals.flags(out["US:KUCUK"], "US"))


def test_kopan_sayfa_yeniden_denenir(monkeypatch):
    import pytest
    import yfinance as yf
    from scanner import retry
    monkeypatch.setattr(retry.time, "sleep", lambda s: None)
    monkeypatch.setattr(fundamentals, "YAHOO_MIN", 300)
    calls = []

    def screen(q, size, offset, **_):
        calls.append(offset)
        if offset == 250 and calls.count(250) == 1:
            raise OSError("HTTP2 framing layer")
        return {"quotes": [{"symbol": f"S{offset + i}", "quoteType": "EQUITY", "marketCap": 5e8} for i in range(250 if offset < 500 else 10)]}

    monkeypatch.setattr(yf, "screen", screen)
    out = fundamentals.us_yahoo()
    assert calls == [0, 250, 250, 500] and len(out) == 510 and out["US:S0"]["market_cap"] == 500.0

    def down(*a, **k):
        raise OSError("kapalı")

    monkeypatch.setattr(yf, "screen", down)
    with pytest.raises(OSError):   # kalıcı arıza gizlenmez: build() not düşer, sağlık ekranı uyarır
        fundamentals.us_yahoo()
