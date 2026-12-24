import numpy as np
import pandas as pd

from scanner import pusulalab as p


def _s(values, start="2000-01-03"):
    return pd.Series(np.asarray(values, float), pd.bdate_range(start, periods=len(values)))


def test_bant_icinde_renk_surer():
    s = _s([100] * 10 + [110, 101, 100.5, 90, 95])
    c = p.compass(s, 10, 0.02)
    assert c.iloc[:9].isna().all() and c.iloc[10] == 1 and c.iloc[12] == 1  # ortalamaya yakınken yeşil sürer
    assert c.iloc[13] == 0


def test_gelecege_bakmaz_ve_iki_gun_sonra_uygulanir():
    rng = np.random.default_rng(0)
    s = _s(100 * np.exp(np.cumsum(rng.normal(0, 0.01, 800))))
    full = p.compass(s, 50, 0.01)
    assert full.iloc[:600].equals(p.compass(s.iloc[:600], 50, 0.01))
    color = pd.Series(0.0, s.index)
    color.iloc[100:] = 1.0
    follow, hold = p.curve(s, color, None)
    assert np.allclose(follow.iloc[:102], 1.0)  # renk 100. günde; ilk kazanç 102. günün getirisi
    assert np.isclose(follow.iloc[102], 1 + s.iloc[102] / s.iloc[101] - 1 - p.SWITCH_COST)


def test_kirmizida_nakit_faizi():
    s = _s([100.0] * 11)
    follow, _ = p.curve(s, pd.Series(0.0, s.index), pd.Series({pd.Timestamp("1999-01-01"): 36.5}))
    assert np.isclose(follow.iloc[-1], np.prod(1 + 0.001 * np.diff(s.index.to_numpy()).astype("timedelta64[D]").astype(int)))


def _m(p_cagr, p_dd, h_cagr, h_dd, gu=65.0, ru=55.0, gm=3.0, rm=0.0, t=2.5):
    v = {"pusula": {"cagr": p_cagr, "max_dd": p_dd}, "endeks": {"cagr": h_cagr, "max_dd": h_dd},
         "forward": {"green_mean": gm, "red_mean": rm, "green_up": gu, "red_up": ru, "t": t}}
    return {"eski": v, "yeni": v}


def test_kararlar():
    good = _m(9, -30, 9.5, -50)
    assert p.decide(good, {150: good, 250: good})["yon"]["pass"]
    assert not p.decide(_m(9, -40, 9.5, -50), {})["risk"]["pass"]  # düşüş yeterince küçülmedi
    assert not p.decide(_m(8, -30, 9.5, -50), {})["risk"]["pass"]  # getiri 1 puandan çok eksik
    assert not p.decide(good, {150: good, 250: _m(5, -30, 9.5, -50)})["risk"]["pass"]
    j = p.decide(_m(9, -30, 9.5, -50, gu=58.0), {150: good})
    assert j["risk"]["pass"] and not j["yon"]["pass"]  # riski azaltır ama yön söylemez
