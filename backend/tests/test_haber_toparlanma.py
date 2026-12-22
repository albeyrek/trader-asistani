import numpy as np
import pandas as pd

from scanner import haberlab, toparlanmalab


def _kap():
    rows = [("2024-01-02 10:00", "Genel Kurul", "")] + [
        ("2025-03-03 19:00", "Payların Geri Alınmasına İlişkin Bildirim", "pay geri alım işlemleri"),
        ("2025-03-04 09:00", "Yeni İş İlişkisi", "yeni iş ilişkisi")]
    return pd.DataFrame([{"symbol": "AAA", "published": pd.Timestamp(p), "subject": s, "summary": m} for p, s, m in rows])


def test_haber_yalniz_ertesi_gun_gorunur():
    d = pd.DataFrame({"yf_symbol": ["AAA.IS", "AAA.IS", "AAA.IS", "ZZZ.IS"],
                      "date": pd.to_datetime(["2025-03-03", "2025-03-04", "2025-04-20", "2025-03-04"])})
    out = haberlab.attach(d, haberlab.label(_kap()))
    assert np.isnan(out.loc[0, "kap_n7"])  # yayın günü: son 365 günde başka haber yok, bugünkü sayılmaz
    assert out.loc[1, "kap_n7"] == 1 and out.loc[1, "kap_geri_alim"] == 1 and out.loc[1, "kap_yeni_is"] == 0
    assert out.loc[2, "kap_n7"] == 0 and out.loc[2, "kap_geri_alim"] == 0  # 28 günden eski
    assert np.isnan(out.loc[3, "kap_n7"])  # hiç haberi olmayan hisse


def _prices(path: np.ndarray) -> pd.DataFrame:
    dates = pd.bdate_range("2023-01-02", periods=len(path))
    return pd.DataFrame({"date": dates, "open": path, "high": path * 1.01, "low": path * 0.99, "close": path, "volume": 1e6})


def test_dusup_toparlanan_hisse_sinyal_verir_zirvedeki_vermez():
    fall = np.concatenate([np.full(150, 100.0), np.linspace(100, 50, 60), np.full(45, 52.0), np.linspace(52, 75, 25)])
    b = _prices(fall)
    index = pd.Series(100.0, index=b["date"])
    s = toparlanmalab.signals(b, index, 0.30)
    assert len(s) >= 1
    first = s.iloc[0]
    assert first["date"] > b["date"].iloc[255] and first["close"] <= 0.85 * 101 and first["stop"] < first["close"]
    assert first["entry_low"] < first["close"] < first["entry_high"]
    rising = _prices(np.linspace(50, 120, 300))
    assert toparlanmalab.signals(rising, pd.Series(100.0, index=rising["date"]), 0.30).empty


def test_sinyal_gelecege_bakmaz():
    rng = np.random.default_rng(3)
    path = 100 * np.exp(np.cumsum(rng.normal(0, 0.03, 900)))
    b = _prices(path)
    index = pd.Series(100.0, index=b["date"])
    full = toparlanmalab.signals(b, index, 0.25)
    cut = toparlanmalab.signals(b.iloc[:600], index, 0.25)
    past = full[full["date"] <= b["date"].iloc[599]]
    assert len(past) and past["date"].tolist() == cut["date"].tolist()
    assert np.allclose(past["stop"], cut["stop"])


def _row(avg_r, trades=200, cagr=12, ratio=0.9):
    return {"avg_r": avg_r, "trades": trades, "cagr": cagr, "ratio": ratio, "years": {str(y): 5.0 for y in range(2018, 2027)}}


def test_iki_basamakli_karar():
    j = toparlanmalab.judge({"d30": _row(0.4), "d25": _row(0.35), "d35": _row(0.36), "choch": _row(0.3)})
    assert j["strategy"]["pass"] and j["radar"]["pass"]
    j = toparlanmalab.judge({"d30": _row(0.32, cagr=5), "d25": _row(0.35), "d35": _row(0.36), "choch": _row(0.3)})
    assert not j["strategy"]["pass"] and not j["radar"]["pass"]
