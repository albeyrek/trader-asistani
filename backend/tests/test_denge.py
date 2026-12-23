import numpy as np
import pandas as pd

from scanner import dengelab as d


def test_haftalik_deger_gelecekten_dolmaz():
    s = pd.Series([1.0, 2.0], index=pd.to_datetime(["2024-01-03", "2024-01-15"]))
    w = d.weekly(s, pd.date_range("2024-01-05", periods=3, freq="W-FRI"))
    assert w.tolist() == [1.0, 1.0, 2.0]


def test_uc_ayda_bir_dengeleme_ve_masraf():
    idx = pd.to_datetime(["2024-03-22", "2024-03-29", "2024-04-05"])
    r = pd.DataFrame({"a": [0.0, 1.0, 0.0], "b": [0.0, 0.0, 0.0]}, idx)
    free = d.blend(r, {"a": 0.5, "b": 0.5}, cost=0.0)
    assert np.allclose(free, [1.0, 1.5, 1.5])
    paid = d.blend(r, {"a": 0.5, "b": 0.5}, cost=0.01)  # 0,25 satılır, 0,25 alınır
    assert np.isclose(paid.iloc[-1], 1.5 - 0.5 * 0.01)
    same_quarter = d.blend(r.set_axis(pd.to_datetime(["2024-02-02", "2024-02-09", "2024-03-01"])), {"a": 0.5, "b": 0.5}, cost=0.01)
    assert np.isclose(same_quarter.iloc[-1], 1.5)


def test_ozet_yil_ve_dusus():
    v = pd.Series([1.0, 1.2, 0.9, 1.8], index=pd.to_datetime(["2023-01-06", "2023-12-29", "2024-06-28", "2025-01-03"]))
    s = d.stats(v)
    assert s["max_dd"] == -25.0 and s["worst_year"] == -25.0 and s["neg_years"] == 1 and s["years"]["2025"] == 100.0


def _row(good: bool, strategy_adds: bool = True):
    x = lambda c, dd, s, w: {"cagr": c, "max_dd": dd, "sharpe": s, "worst_year": w}  # noqa: E731
    k = x(12, -25, 0.9, -12) if good else x(9, -35, 0.6, -25)
    return {"endeks": x(12, -29, 0.7, -20), "k25": k, "k15": k, "k35": k, "k25_endeks": x(10, -30, 0.5 if strategy_adds else 1.2, -22),
            "farklar": {"once": 0.1, "sonra": 0.1, "en_iyi_yilsiz": 0.05}}


def test_karar():
    assert d.decide([_row(True)] * 14 + [_row(False)] * 6)["pass"]
    assert not d.decide([_row(True)] * 13 + [_row(False)] * 7)["checks"]["sharpe>=14"]
    only_index_diversifies = d.decide([_row(True, strategy_adds=False)] * 20)
    assert not only_index_diversifies["pass"] and not only_index_diversifies["checks"]["strateji_katkisi>=14"]


def test_en_iyi_yil_cikarilinca():
    idx = pd.date_range("2022-01-07", "2024-12-27", freq="W-FRI")
    rng = np.random.default_rng(1)
    base = pd.Series(rng.normal(0.002, 0.02, len(idx)), idx)
    lucky = base + np.where(idx.year == 2023, 0.02, -0.001)  # üstünlük tek yıldan
    cols = {"endeks": base, "k25": lucky, "k15": lucky, "k35": lucky, "k25_endeks": base}
    out = d.compare(pd.DataFrame({k: (1 + r).cumprod() for k, r in cols.items()}))
    assert out["farklar"]["en_iyi_yil"] == 2023 and out["farklar"]["en_iyi_yilsiz"] < 0 < out["farklar"]["sonra"]
