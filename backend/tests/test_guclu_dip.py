import numpy as np
import pandas as pd

from scanner import gucludiplab as g


def _wide(n=200, k=10):
    d = pd.bdate_range("2024-01-01", periods=n)
    parts = [pd.DataFrame({"date": d, "yf_symbol": f"S{i}", "close": 100 * (1 + 0.0005 * i) ** np.arange(n)}) for i in range(k)]
    return pd.concat(parts, ignore_index=True)


def test_guc_yuzdeligi_ve_son_21_gun_sayilmaz():
    px = _wide()
    p = g.strength(px, "US")
    last = p.iloc[-1]
    assert last["S9"] == 100 and last["S0"] == 10 and p.iloc[100].isna().all()  # 126 gün geçmiş yoksa güç yok
    crash = px.copy()
    recent = crash["date"] > crash["date"].unique()[-21]
    crash.loc[recent & (crash["yf_symbol"] == "S9"), "close"] *= 0.5  # son geri çekilme gücü değiştirmez
    assert g.strength(crash, "US").iloc[-1]["S9"] == 100


def _raw():
    d = pd.Timestamp("2025-03-03")
    return pd.DataFrame([{"date": d, "symbol": f"S{i}", "yf": f"S{i}", "entry_low": 95.0, "entry_high": 101.0, "stop": 91.0, "atr": 2.0,
                          "guc": 60.0 + 5 * i} for i in range(8)])  # 60 ... 95


def test_her_gun_en_guclu_bes_ve_esik():
    scale = pd.Series([0.5], index=[pd.Timestamp("2025-02-28")])
    s = g.to_signals(_raw(), 70, lambda d: None, scale, {"S7": "ADI"})
    assert s["yf"].tolist() == ["S7", "S6", "S5", "S4", "S3"] and s["symbol"].iloc[0] == "ADI"  # stop uzaklığına değil güce göre
    assert g.to_signals(_raw(), 90, lambda d: None, scale, {})["yf"].tolist() == ["S7", "S6"]
    assert (s["risk_scale"] == 0.5).all() and (s["target1"] == 131.0).all()
    before = g.to_signals(_raw(), 90, lambda d: None, pd.Series([0.5], index=[pd.Timestamp("2025-04-01")]), {})
    assert (before["risk_scale"] == 1.0).all()  # sonraki rejim bugüne taşınmaz
    assert g.to_signals(_raw(), 99, lambda d: None, scale, {}).empty


def test_guc_eslesmesi_bulunamayinca_bos():
    power = pd.DataFrame({"S1": [80.0]}, index=[pd.Timestamp("2025-03-03")])
    assert g.add_strength(_raw(), power)["guc"].notna().sum() == 1


def test_zirveye_uzaklik_dilimleri():
    d = pd.DataFrame({"dist_high": [0.5, -1.0, -5.0, -15.0, -40.0], "r_rule": [1.0, 0.0, 2.0, -1.0, -1.0]})
    out = g.by_distance(d)
    assert [x["zirveden"] for x in out] == ["%0-3", "%3-10", "%10-20", "%20+"] and out[0]["n"] == 2 and out[0]["ort_R"] == 0.5


def _r(cagr, dd=-30.0, e=10.0, l=10.0, r=0.3, n=300):  # noqa: E741
    return {"cagr": cagr, "max_dd": dd, "years": {"2020": e, "2024": l}, "avg_r": r, "trades": n}


def test_kararlar():
    good = {"simdiki": _r(20), **{f"{a}_{k}": _r(25, dd=-20, e=12, l=12) for a in ("tek", "karma") for k in g.LEVELS}}
    bad = {**good, "karma_g80": _r(18)}
    assert g.versus([good] * 14 + [bad] * 6, "karma_g80", ("karma_g70", "karma_g90"))["pass"]
    assert not g.versus([good] * 13 + [bad] * 7, "karma_g80", ("karma_g70", "karma_g90"))["checks"]["kazanan>=14"]
    lone = {**good, "karma_g90": _r(10)}
    assert not g.versus([lone] * 20, "karma_g80", ("karma_g70", "karma_g90"))["pass"]  # komşu tutmazsa geçmez
    assert g.judge_radar([good] * 20)["pass"]
    assert not g.judge_radar([{**good, "tek_g80": _r(25, dd=-28)}] * 20)["pass"]
