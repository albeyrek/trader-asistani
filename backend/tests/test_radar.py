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


def test_tarama_alanlari():
    import numpy as np
    raw = pd.DataFrame([
        {"yf": "AAA", "date": pd.Timestamp("2026-12-16"), "stop": 92.0, "dip": True},
        {"yf": "BBB", "date": pd.Timestamp("2026-12-17"), "stop": 120.0, "dip": False},   # kapanış stopun altında: boş
        {"yf": "OLD", "date": pd.Timestamp("2026-06-01"), "stop": 10.0, "dip": True},     # çok eski: boş
    ])
    scan = pd.DataFrame({"yf_symbol": ["AAA", "BBB", "OLD", "ZZZ"], "market": "US", "close": [100.0, 100.0, 50.0, 10.0]})
    prices = pd.DataFrame({"yf_symbol": ["AAA"], "date": [pd.Timestamp("2026-12-18")], "close": [100.0]})
    out = radar.scan_columns(raw, scan, prices).set_index("yf_symbol")
    assert out.loc["AAA", "choch_days"] == 2 and out.loc["AAA", "choch_dip"] == 1.0 and out.loc["AAA", "choch_risk_pct"] == 8.0
    assert np.isnan(out.loc["BBB", "choch_days"]) and np.isnan(out.loc["OLD", "choch_days"]) and np.isnan(out.loc["ZZZ", "choch_days"])
