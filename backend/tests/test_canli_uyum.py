import json

import numpy as np
import pandas as pd

from scanner import health, liverank, paper

TABLE = [{"days": 20, "periods": 90, "quantiles": {"5": -4, "10": -3, "20": -2, "35": -1, "50": 0, "65": 1, "80": 3, "90": 6, "95": 9}},
         {"days": 40, "periods": 90, "quantiles": {"5": -6, "10": -4, "20": -2, "35": 0, "50": 2, "65": 4, "80": 8, "90": 14, "95": 20}}]


def test_yuzdelik_yas_ve_dilim_arasinda_ara_deger():
    assert health.percentile_of(2.0, 40, TABLE) == (50.0, 2.0)
    pct, median = health.percentile_of(-5.0, 30, TABLE)  # 30 gün: %5 dilimi -5
    assert pct == 5.0 and median == 1.0
    assert health.percentile_of(-50, 40, TABLE)[0] == 0 and health.percentile_of(50, 40, TABLE)[0] == 100
    assert health.percentile_of(1.0, 41, TABLE) is None and health.percentile_of(1.0, 10, TABLE) is None and health.percentile_of(1.0, 30, []) is None


def test_genc_portfoy_kapanan_ortalamasi_yuzunden_alarm_vermez_ama_gercekten_kotuyse_verir():
    score, rep = {"BIST": {"closed_rs": [-1.0] * 16 + [0.8] * 4}}, {"selected": {"BIST": {"avg_r": 0.56, "std_r": 2.3}}}
    assert health.drift(score, rep)["BIST"]["status"] == "alarm"  # eski ölçü
    d = health.drift(score, rep, {"BIST": {"days": 40, "return_pct": -2.0}}, {"BIST": TABLE})["BIST"]
    assert d["status"] == "ok" and d["percentile"] == 20.0 and d["method"] == "age" and "ortanca" in d["text"] and d["n"] == 20
    assert health.drift(score, rep, {"BIST": {"days": 40, "return_pct": -3.0}}, {"BIST": TABLE})["BIST"]["status"] == "watch"
    assert health.drift(score, rep, {"BIST": {"days": 40, "return_pct": -7.0}}, {"BIST": TABLE})["BIST"]["status"] == "alarm"
    assert health.drift(score, rep, {"BIST": {"days": 400, "return_pct": 5.0}}, {"BIST": TABLE})["BIST"]["status"] == "alarm"  # yaş dışında eski ölçü
    json.dumps(d)


def test_model_puani_olan_gunde_model_olmayanda_kural_siralar():
    g = pd.DataFrame({"yf_symbol": ["A", "B", "C", "A", "B"], "date": pd.to_datetime(["2020-01-03"] * 3 + ["2018-01-05"] * 2), "quality": [90.0, 50.0, 70.0, 10.0, 20.0]})
    s = pd.DataFrame({"yf_symbol": ["A", "B"], "date": pd.to_datetime(["2020-01-03"] * 2), "pred": [0.1, 0.3]})
    out = liverank.apply_scores(g, s)
    day = out[out["date"] == "2020-01-03"].sort_values("quality", ascending=False)["yf_symbol"].tolist()
    assert day == ["B", "A", "C"]  # puansız aday kural puanı yüksek olsa da sona
    assert out[out["date"] == "2018-01-05"]["quality"].tolist() == [10.0, 20.0] and "pred" not in out


def _prices(n=90, fx_end=2.0):
    d = pd.bdate_range("2025-01-06", periods=n)
    bar = lambda s, c: pd.DataFrame({"date": d, "yf_symbol": s, "open": c, "high": np.asarray(c) + 1, "low": np.asarray(c) - 1, "close": c, "volume": 1e7})  # noqa: E731
    flat = np.full(n, 100.0)
    return d, pd.concat([bar("AAA.IS", flat), bar(paper.MAIN_INDEX["BIST"], flat), bar(paper.USDTRY, np.linspace(1.0, fx_end, n))])


def _sig(dates):
    return pd.DataFrame([{"date": x, "symbol": "AAA", "yf": "AAA.IS", "entry_low": 1.0, "entry_high": 2.0, "stop": 0.5, "target1": 9.0, "atr": 1.0,
                          "exit_rule": None, "risk_scale": 1.0, "regime": ""} for x in dates])


def test_dolar_gorunumu_kur_artisini_dusurur_ve_bitis_tarihi():
    d, px = _prices()
    res = paper.simulate(_sig([d[0]]), px, "BIST", start="2025-01-06")
    usd = paper.usd_view(res, px)
    assert res["return_pct"] == 0 and usd["return_pct"] < -45 and usd["max_dd_pct"] < -45 and usd["cagr_pct"] is None
    assert paper.usd_view({**res, "currency": "USD"}, px) is None
    assert paper.simulate(_sig([d[0]]), px, "BIST", start="2025-01-06", end=str(d[30].date()))["end"] == str(d[30].date())


def test_genc_portfoy_tablosu_ve_onbellek_sonucu_degistirmez(monkeypatch):
    monkeypatch.setattr(paper, "YOUNG_MIN_PERIODS", 2)
    monkeypatch.setattr(paper, "YOUNG_DAYS", (10, 20))
    d, px = _prices()
    t = paper.young(_sig(d[::5]), px, "BIST", {})
    assert [r["days"] for r in t] == [10, 20] and all(v == 0 for r in t for v in r["quantiles"].values()) and t[0]["periods"] >= 2
    assert t[0]["positive_pct"] == 0.0
    sig, cache, first = _sig([d[10]]).assign(entry_low=99.0, entry_high=101.0, stop=95.0, target1=140.0), {}, str(d[10].date())  # ilk günlerde hacim ortalaması yok, alım olmaz
    a = paper.simulate(sig, px, "BIST", start=first)
    for _ in range(2):
        assert paper.simulate(sig, px, "BIST", start=first, bars_cache=cache) == a
    assert a["open_count"] + a["trades"] == 1 and paper.age_days(a, px) == len(d) - 11
