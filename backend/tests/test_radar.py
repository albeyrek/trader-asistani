import pandas as pd

from scanner import radar


def _raw() -> pd.DataFrame:
    base = {"close": 100.0, "entry_low": 98.0, "entry_high": 101.0, "stop": 92.0, "atr": 2.0, "dv": 1e8}
    rows = [
        {**base, "date": pd.Timestamp("2026-12-18"), "yf": "AAA", "symbol": "AAA", "dip": True, "risk_pct": 0.08},
        {**base, "date": pd.Timestamp("2026-12-19"), "yf": "BBB", "symbol": "BBB", "dip": True, "stop": 96.0, "risk_pct": 0.04},
        {**base, "date": pd.Timestamp("2026-12-19"), "yf": "CCC", "symbol": "CCC", "dip": False, "risk_pct": 0.05},  # dipten değil
        {**base, "date": pd.Timestamp("2026-11-01"), "yf": "DDD", "symbol": "DDD", "dip": True, "risk_pct": 0.05},  # eski sinyal
    ]
    return pd.DataFrame(rows)


def test_radar_satirlari():
    last = {"AAA": 99.0, "BBB": 105.0, "CCC": 100.0, "DDD": 100.0}
    out = radar.to_rows(_raw(), last, {"AAA": "A Şirketi"}, pd.Timestamp("2026-12-17"))
    assert [x["symbol"] for x in out] == ["BBB", "AAA"]  # stop uzaklığı küçük olan önce; dipten olmayan ve eski sinyal yok
    a = next(x for x in out if x["symbol"] == "AAA")
    assert a["status"] == "bölgede" and a["name"] == "A Şirketi" and a["rr"] == 3.0
    assert a["target"] == round(101.0 + 3 * (101.0 - 92.0), 4)  # hedef = giriş üst sınırı + 3 x risk
    assert next(x for x in out if x["symbol"] == "BBB")["status"] == "bölgenin üstünde"


def test_stop_altina_inenler_elenir():
    out = radar.to_rows(_raw(), {"AAA": 90.0, "BBB": 105.0}, {}, pd.Timestamp("2026-12-17"))
    assert [x["symbol"] for x in out] == ["BBB"]
    assert radar.to_rows(pd.DataFrame(), {}, {}, pd.Timestamp("2026-12-17")) == []
