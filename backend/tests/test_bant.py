import numpy as np
import pandas as pd

from scanner import bantlab as b
from scanner import paper, radar


def _bars(close):
    c = np.asarray(close, float)
    o = np.r_[c[0], c[:-1]]
    return pd.DataFrame({"date": pd.bdate_range("2023-01-02", periods=len(c)), "open": o, "high": np.maximum(o, c) + 0.3, "low": np.minimum(o, c) - 0.3, "close": c, "volume": 1e6})


def _wave(n=300, tail=0):
    """100 çevresinde 20 günlük dalga; tail: son dalganın kaçıncı gününde bitsin."""
    return 100 + 8 * np.sin(2 * np.pi * np.arange(n + tail) / 20)


def test_salinan_tepede_ile_trendli_tepede_ayrilir():
    wave = b.band(_bars(_wave(300, 6))).iloc[-1]  # dalganın tepesi
    trend = b.band(_bars(np.linspace(50, 120, 300))).iloc[-1]
    assert wave["konum"] > 0.9 and wave["verim"] < 0.15 and trend["konum"] > 0.9 and trend["verim"] > 0.95
    d = pd.DataFrame([wave, trend])
    assert b.swinging_top(d, 0.75).tolist() == [True, False]


def test_bant_dibinden_donuste_sinyal_ve_plan():
    bars = _bars(_wave(300, 17))
    s = b.bottom_signals(bars, 0.25)
    assert len(s) >= 3
    x = s.iloc[-1]
    assert x["stop"] < x["entry_low"] < x["close"] < x["entry_high"] < x["target"] and x["rr"] >= 1.5 and x["close"] < 100
    assert b.bottom_signals(_bars(np.linspace(120, 50, 300)), 0.25).empty  # düşen hisse salınan sayılmaz
    full, cut = b.bottom_signals(bars, 0.25), b.bottom_signals(bars.iloc[:280], 0.25)
    assert full[full["date"] <= bars["date"].iloc[279]]["date"].tolist() == cut["date"].tolist()  # geleceğe bakmaz


def _r(c, dd=-30.0, late=10.0, r=0.3, n=300):
    return {"cagr": c, "max_dd": dd, "years": {"2020": 10.0, "2024": late}, "avg_r": r, "trades": n}


def _cands(gap):
    dates = pd.to_datetime(["2024-01-05"] * 40)
    top = np.arange(40) < 10
    return pd.DataFrame({"date": dates, "verim": np.where(top, 0.05, 0.5), "konum": 0.9, "r_rule": np.where(top, 0.5 + gap, 0.5)})


def test_eleme_karari_dogrulama_donemini_de_ister():
    good = {"simdiki": _r(20), "e75": _r(22, late=12), "e70": _r(21), "e80": _r(21)}
    assert b.decide_drop([good] * 20, _cands(-0.3))["pass"]
    assert not b.decide_drop([good] * 20, _cands(0.0))["checks"]["2023+_elenen_kotu"]
    assert not b.decide_drop([{**good, "e75": _r(22, late=8)}] * 20, _cands(-0.3))["checks"]["2023+_portfoy"]
    assert not b.decide_drop([{**good, "e80": _r(19)}] * 20, _cands(-0.3))["checks"]["komsular>=14"]


def test_bant_dibi_karari_ve_gruplar():
    p = {"d25": _r(10, -20), "d20": _r(9, -20), "d30": _r(9, -20)}
    assert b.decide_bottom([p] * 20)["pass"] and not b.decide_bottom([{**p, "d25": _r(10, -28)}] * 20)["pass"]
    g = {(x["dönem"][:4], x["tür"]): x["n"] for x in b.groups(_cands(-0.3))}
    assert g == {("2023", "salınan-tepede"): 10, ("2023", "trendli-tepede"): 30}


def test_kart_bilgisi():
    x = b.last_band(_bars(_wave(300, 6)))
    assert x["swinging"] and x["pos_pct"] > 90 and x["low"] < 93 and x["high"] > 107
    assert b.last_band(_bars(np.linspace(50, 120, 300)))["swinging"] is False and b.last_band(_bars([1.0] * 20)) is None


def test_bant_dibi_listesi_ve_ileri_izleme(monkeypatch):
    bars = _bars(_wave(300, 17)).assign(volume=1e7)
    s = b.bottom_signals(bars, 0.25)
    end = s["date"].iloc[-1]
    bars = bars[bars["date"] <= end]
    prices = pd.concat([bars.assign(yf_symbol="AAA.IS"), bars.assign(yf_symbol=paper.MAIN_INDEX["BIST"])], ignore_index=True)
    monkeypatch.setattr(radar, "BAND_START", str((s["date"].iloc[-2] - pd.Timedelta(days=1)).date()))
    monkeypatch.setattr(paper, "_sector_map", lambda: None)
    scan = pd.DataFrame({"market": ["BIST"], "yf_symbol": ["AAA.IS"], "name": ["A Şirketi"]})
    out = radar.band_bottom(prices, scan)
    assert [x["symbol"] for x in out["items"]] == ["AAA"] and out["items"][0]["name"] == "A Şirketi" and out["items"][0]["signal_date"] == str(end.date())
    i = out["items"][0]
    assert i["stop"] < i["last"] < i["target"] and out["forward"]["signals"] == 2 and out["forward"]["closed"] + out["forward"]["open"] >= 1


def test_hedefe_ulasan_ya_da_stopun_altina_inen_listede_kalmaz():
    raw = pd.DataFrame([{"date": pd.Timestamp("2026-12-24"), "yf": f"S{k}", "symbol": f"S{k}", "close": 100.0, "entry_low": 98.0, "entry_high": 101.0, "stop": 95.0,
                         "target": 112.0, "rr": 1.8} for k in range(3)])
    out = radar.band_rows(raw, {"S0": 100.0, "S1": 113.0, "S2": 94.0}, {}, pd.Timestamp("2026-12-20"))
    assert [x["symbol"] for x in out] == ["S0"] and out[0]["status"] == "bölgede"
