import numpy as np
import pandas as pd

from scanner import learn, research
from scanner import uyumlab as u


def _level(**growth):
    idx = pd.date_range("2024-01-05", periods=60, freq="W-FRI")
    base = {k: 0.0 for k in u.SLEEVES}
    return pd.DataFrame({k: np.cumprod(1 + np.broadcast_to(growth.get(k, base[k]), 60)) for k in u.SLEEVES}, idx)


def test_calisan_kola_gecer_ve_masraf_oder():
    v, picks = u.adapt(_level(bant=0.02, asil=-0.01), 60, "en_iyi")
    assert picks.iloc[0] == "asil" and picks.iloc[-1] == "bant" and (picks != picks.shift()).sum() == 2
    first = picks[picks == "bant"].index[0]
    assert first.month != (first - pd.Timedelta(weeks=1)).month  # yalnız ay başında
    i = picks.index.get_loc(first)
    assert np.isclose(v.iloc[i] / v.iloc[i - 1], (1 - u.SWITCH_COST) * 1.02)


def test_form_kurali_kotu_giderken_bekler_ve_gelecege_bakmaz():
    g = np.r_[np.full(30, 0.01), np.full(30, -0.03)]
    level = _level(asil=g, bekle=0.004)
    v, picks = u.adapt(level, 40, "form")
    assert picks.iloc[-1] == "bekle" and set(picks) == {"asil", "bekle"}
    changed = level.copy()
    changed.iloc[45:] *= 3
    v2, p2 = u.adapt(changed, 40, "form")
    assert picks.iloc[:45].equals(p2.iloc[:45]) and np.allclose(v.iloc[:45], v2.iloc[:45])


def test_unutan_model_son_rejimi_ogrenir_ve_gelecekten_etkilenmez():
    rng = np.random.default_rng(0)
    dates, syms = pd.date_range("2019-01-04", periods=200, freq="W-FRI"), [f"S{i}" for i in range(25)]
    d = pd.DataFrame([(x, s) for x in dates for s in syms], columns=["date", "yf_symbol"])
    cols = list(dict.fromkeys(research.features_of("sector")))
    d[cols] = rng.normal(size=(len(d), len(cols)))
    sign = np.where(d["date"] < dates[100], 1.0, -1.0)  # ilişki ortada tersine döner
    d["y_dm"], d["live"] = d[learn.FEATURES[1]] * sign + rng.normal(size=len(d)) * 0.1, True
    corr = lambda h: (lambda o: o[o["date"] > dates[170]][["pred", "y_dm"]].corr().iloc[0, 1])(u.forgetful(d, 42, h))  # noqa: E731
    assert corr(26) > 0.9 and corr(26) > corr(None) + 0.05
    a = u.forgetful(d, 42, 52)
    b = u.forgetful(d.assign(y_dm=np.where(d["date"] > dates[150], 99.0, d["y_dm"])), 42, 52)
    early = a["date"] <= dates[150]
    assert np.allclose(a.loc[early, "pred"], b.loc[early, "pred"])


def _s(c, dd, son=0.0):
    half = {"cagr": c, "max_dd": dd}
    return {"cagr": c, "max_dd": dd, "once": half, "sonra": half, "son": son}


def test_karar():
    row = lambda c, dd, son: {"asil": _s(40, -30, -15), **{f"form_{n}": _s(c, dd, son) for n in u.LOOKBACKS}}  # noqa: E731
    assert u.decide_adapt([row(45, -29, -5)] * 20, "form")["pass"]          # kazanç yolu
    assert u.decide_adapt([row(39.5, -20, -5)] * 20, "form")["pass"]        # tutarlılık yolu
    assert not u.decide_adapt([row(41, -28, -5)] * 20, "form")["pass"]      # ikisi de değil
    assert not u.decide_adapt([row(45, -29, -20)] * 20, "form")["checks"]["haziran_sonrasi"]
