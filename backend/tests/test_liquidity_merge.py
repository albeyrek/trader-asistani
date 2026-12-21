import pandas as pd

from scanner.liquidity import merge_liquidity


def _liq(market: str, syms: list[str], day: str) -> pd.DataFrame:
    return pd.DataFrame({"yf_symbol": syms, "market": market, "last_date": day, "liquid": True})


def test_tek_piyasa_guncellenince_digeri_korunur():
    old = pd.concat([_liq("BIST", ["A.IS"], "2026-12-18"), _liq("US", ["MSFT", "AAPL"], "2026-12-18")])
    out = merge_liquidity(old, _liq("BIST", ["A.IS", "B.IS"], "2026-12-21"), "BIST")
    assert sorted(out["yf_symbol"]) == ["A.IS", "AAPL", "B.IS", "MSFT"]
    assert out.loc[out["yf_symbol"] == "A.IS", "last_date"].iloc[0] == "2026-12-21"  # güncellenen piyasa yenisi


def test_tum_piyasalar_ya_da_eski_yoksa_yeni_aynen():
    new = _liq("US", ["MSFT"], "2026-12-21")
    assert merge_liquidity(None, new, "US").equals(new)
    assert merge_liquidity(_liq("BIST", ["A.IS"], "2026-12-18"), new, None).equals(new)
