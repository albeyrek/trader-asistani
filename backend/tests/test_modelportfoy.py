import numpy as np
import pandas as pd

from scanner import learn, modelportfoylab as mp, research


def test_oynatma_tohuma_bagli_ve_iki_duzende_ayni():
    syms, first = [f"S{i}" for i in range(100)], pd.Timestamp("2019-01-04")
    a, b = mp.perturb(syms, 3, first), mp.perturb(list(reversed(syms)), 3, first)
    assert a == b and len(a[0]) == 10 and first <= a[1] <= first + pd.Timedelta(weeks=25)
    assert mp.perturb(syms, 4, first)[0] != a[0] and mp.perturb(syms, 0, first) == (set(), first)


def _r(cagr, dd=-30.0, early=10.0, late=10.0, **k):
    return {"cagr": cagr, "max_dd": dd, "years": {"2020": early, "2024": late}, **k}


def test_bist_karari():
    keep = [{"model": _r(30, early=12, late=12), "kural": _r(25)}] * 14 + [{"model": _r(24), "kural": _r(25)}] * 6
    assert mp.decide_bist(keep)["verdict"] == "KALSIN"
    one_half = [{"model": _r(30, early=30, late=5), "kural": _r(25)}] * 20
    assert mp.decide_bist(one_half)["verdict"] == "BELİRSİZ"
    back = [{"model": _r(20), "kural": _r(25)}] * 14 + [{"model": _r(26), "kural": _r(25)}] * 6
    assert mp.decide_bist(back)["verdict"] == "KURALA DÖN"
    assert mp.decide_bist(back[1:])["verdict"] == "BELİRSİZ"


def test_abd_karari():
    bad = {"canli": _r(4, -50, index_cagr=12, index_max_dd=-34), "sade": _r(1)}
    good = {"canli": _r(14, -50, index_cagr=12, index_max_dd=-34), "sade": _r(1)}
    assert mp.decide_us([bad] * 14 + [good] * 6)["verdict"] == "DENEYSEL"
    j = mp.decide_us([bad] * 13 + [good] * 7)
    assert j["verdict"] == "İŞARET GEREKMEZ" and j["squeeze_wins"] == 20 and j["deeper_dd"] == 20


def test_model_puani_gelecekteki_sonuclardan_etkilenmez(monkeypatch):
    rng = np.random.default_rng(0)
    dates, syms = pd.date_range("2018-01-05", periods=130, freq="W-FRI"), [f"S{i}.IS" for i in range(40)]
    d = pd.DataFrame([(x, s) for x in dates for s in syms], columns=["date", "yf_symbol"])
    d[learn.FEATURES] = rng.normal(size=(len(d), len(learn.FEATURES)))
    d["market"], d["live"], d["y_dm"] = "BIST", True, d["rsi"] + rng.normal(size=len(d))
    secs = pd.DataFrame(rng.normal(size=(len(d), 5)), columns=research.SECTOR_FEATURES, index=pd.MultiIndex.from_frame(d[["date", "yf_symbol"]]))
    samples = d.drop(columns=["y_dm", "live"])
    monkeypatch.setattr(learn, "live_like", lambda s: pd.Series(True, index=s.index))
    full = d.join(secs, on=["date", "yf_symbol"])
    monkeypatch.setattr(research, "dataset", lambda *a: (full, 42))
    a = mp.walk_forward_scores(samples, None, secs, "base")
    cut = pd.Timestamp("2019-08-01")
    full = full.assign(y_dm=np.where(full["date"] > cut, -99.0, full["y_dm"]))
    b = mp.walk_forward_scores(samples, None, secs, "base")
    m = a.merge(b, on=["yf_symbol", "date"], suffixes=("_a", "_b"))
    early, late = m[m["date"] <= cut], m[m["date"] > cut + pd.Timedelta(weeks=34)]
    assert len(early) and np.allclose(early["pred_a"], early["pred_b"]) and not np.allclose(late["pred_a"], late["pred_b"])
    assert not a.duplicated(["yf_symbol", "date"]).any()
