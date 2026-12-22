import inspect

import numpy as np
import pandas as pd

from scanner import paper, yakinlab


def _sig(**k):
    base = {"date": pd.Timestamp("2025-01-06"), "symbol": "AAA", "yf": "AAA", "entry_low": 98.0, "entry_high": 102.0, "stop": 90.0,
            "target1": 130.0, "atr": 4.0, "exit_rule": None, "risk_scale": 1.0, "regime": ""}
    return pd.DataFrame([{**base, **k}])


def test_emir_stopa_yaklasir():
    n = yakinlab.nearer(_sig(), 0.5).iloc[0]
    assert n["entry_high"] == 95.0 and np.isclose(n["entry_low"], 90.5) and n["stop"] == 90.0 and n["target1"] == 130.0


def _px(sym, closes, lows=None):
    d = pd.bdate_range("2025-01-06", periods=len(closes))
    c = np.array(closes, float)
    lo = c - 1 if lows is None else np.array(lows, float)
    return pd.DataFrame({"date": d, "yf_symbol": sym, "open": c, "high": c + 1, "low": lo, "close": c, "volume": 1e7})


def test_geri_donen_ve_donmeyen_islemler_ayrilir():
    prices = pd.concat([_px("AAA", [100, 99, 94, 100]), _px("BBB", [100, 105, 110, 115])])
    sig = pd.concat([_sig(), _sig(symbol="BBB", yf="BBB")])
    closed = [{"symbol": "AAA", "entry_date": "2025-01-07", "r": -1.0}, {"symbol": "BBB", "entry_date": "2025-01-07", "r": 3.0}]
    out = yakinlab.returned(closed, sig, prices)
    assert out["dondu"] == {"n": 1, "avg_r": -1.0, "hit": 0.0} and out["donmedi"]["avg_r"] == 3.0


def test_bekleme_suresi_varsayilani_canliyla_ayni():
    assert inspect.signature(paper.simulate).parameters["entry_days"].default == paper.ENTRY_DAYS


def test_bekleme_suresi_uzayinca_gec_gelen_fiyat_yakalanir():
    closes = [100.0] * 8 + [94.0] + [100.0] * 10
    index = _px(paper.MAIN_INDEX["US"], [100.0] * len(closes))
    prices = pd.concat([_px("AAA", closes), index])
    sig = yakinlab.nearer(_sig(), 0.5)
    short = paper.simulate(sig, prices, "US", start="2025-01-06")
    long = paper.simulate(sig, prices, "US", start="2025-01-06", entry_days=10)
    assert not short["open"] and [p["symbol"] for p in long["open"]] == ["AAA"]


def _trend(n=320):
    up = np.linspace(50, 120, n)
    path = np.concatenate([up, np.linspace(120, 108, 8), [107.5, 107.9, 109.5]])
    d = pd.bdate_range("2023-01-02", periods=len(path))
    o = np.r_[path[0], path[:-1]]
    return pd.DataFrame({"date": d, "open": o, "high": np.maximum(o, path) + 0.4, "low": np.minimum(o, path) - 0.4, "close": path, "volume": 1e6})


def test_ara_dip_donusu_yakalanir_ve_stop_yakindir():
    b = _trend()
    s = yakinlab.pullback_signals(b, 3.0)
    assert s["date"].tolist()[-1] == b["date"].iloc[-1]
    x = s.iloc[-1]
    assert x["stop"] < b["low"].tail(5).min() and x["close"] - x["stop"] <= 1.75 * x["atr"] + 1e-9
    down = b.assign(**{k: 200 - b[k] for k in ("open", "close")}, high=200 - b["low"], low=200 - b["high"])
    assert yakinlab.pullback_signals(down, 3.0).empty  # ana trend aşağıyken sinyal yok


def test_ara_dip_gelecege_bakmaz():
    rng = np.random.default_rng(5)
    c = 100 * np.exp(np.cumsum(rng.normal(0.001, 0.02, 1500)))
    o = np.r_[c[0], c[:-1]]
    b = pd.DataFrame({"date": pd.bdate_range("2019-01-01", periods=1500), "open": o, "high": np.maximum(o, c) * 1.005,
                      "low": np.minimum(o, c) * 0.995, "close": c, "volume": 1e6})
    full, cut = yakinlab.pullback_signals(b, 2.0), yakinlab.pullback_signals(b.iloc[:1000], 2.0)
    past = full[full["date"] <= b["date"].iloc[999]]
    assert len(past) and past["date"].tolist() == cut["date"].tolist() and np.allclose(past["stop"], cut["stop"])
