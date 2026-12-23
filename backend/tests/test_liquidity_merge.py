import pandas as pd

from scanner.liquidity import merge_liquidity


def _liq(market: str, syms: list[str], day: str) -> pd.DataFrame:
    return pd.DataFrame({"yf_symbol": syms, "market": market, "last_date": day, "liquid": True})


def test_tek_piyasa_guncellenince_digeri_korunur():
    old = pd.concat([_liq("BIST", ["A.IS"], "2026-12-18"), _liq("US", ["MSFT", "AAPL"], "2026-12-18")])
    out = merge_liquidity(old, _liq("BIST", ["A.IS", "B.IS"], "2026-12-21"), "BIST")
    assert sorted(out["yf_symbol"]) == ["A.IS", "AAPL", "B.IS", "MSFT"]
    assert out.loc[out["yf_symbol"] == "A.IS", "last_date"].iloc[0] == pd.Timestamp("2026-12-21")  # güncellenen piyasa yenisi


def test_tum_piyasalar_ya_da_eski_yoksa_yeni_aynen():
    new = _liq("US", ["MSFT"], "2026-12-21")
    assert merge_liquidity(None, new, "US").equals(new)
    assert merge_liquidity(_liq("BIST", ["A.IS"], "2026-12-18"), new, None).equals(new)


def test_dosyaya_yazilip_okunan_eski_satirlarla_tarama_calisir(tmp_path, monkeypatch):
    """Gerçek akış: eski dosya CSV'den metin tarihle okunur, yeni piyasa Timestamp ile eklenir, dosya yazılır, tarama okur."""
    from scanner import scan
    f = tmp_path / "liquidity.csv"
    old = _liq("US", ["MSFT"], "2026-12-22").assign(last_date=pd.Timestamp("2026-12-22"))
    old.to_csv(f, index=False)
    new = _liq("BIST", ["A.IS"], "").assign(last_date=pd.Timestamp("2026-12-23"))
    monkeypatch.setattr(scan, "DATA_DIR", tmp_path)
    monkeypatch.setattr(scan, "load_universe", lambda: pd.DataFrame({"yf_symbol": ["A.IS", "MSFT"]}))
    merge_liquidity(pd.read_csv(f, keep_default_na=False), new, "BIST").to_csv(f, index=False)
    assert list(scan.scan_universe("BIST").index) == ["A.IS"] and list(scan.scan_universe("US").index) == ["MSFT"]
    # düzeltmeden önce yazılmış karışık biçimli dosya da okunur
    f.write_text("yf_symbol,market,last_date,liquid\nMSFT,US,2026-12-22,True\nA.IS,BIST,2026-12-23 00:00:00,True\n", encoding="utf-8")
    assert list(scan.scan_universe("BIST").index) == ["A.IS"]
