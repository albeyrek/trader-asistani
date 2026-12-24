import json

import numpy as np
import pandas as pd

from scanner import arena, paper


def _px(sym, closes, start="2025-06-02"):
    c = np.asarray(closes, float)
    d = pd.bdate_range(end="2027-01-29", periods=len(c))
    o = np.r_[c[0], c[:-1]]
    return pd.DataFrame({"date": d, "yf_symbol": sym, "open": o, "high": np.maximum(o, c) + 0.3, "low": np.minimum(o, c) - 0.3, "close": c, "volume": 1e7})


def _prices(n=420):
    wave = 100 + 8 * np.sin(2 * np.pi * np.arange(n) / 20)
    return pd.concat([_px("AAA.IS", wave), _px(paper.MAIN_INDEX["BIST"], np.linspace(100, 90, n)), _px(paper.MAIN_INDEX["US"], np.linspace(100, 110, n))], ignore_index=True)


HISTORY = [{"market": "BIST", "date": "2026-12-28", "risk_scale": 1.0,
            "candidates": [{"symbol": "AAA", "entry_low": 80, "entry_high": 120, "stop": 70, "target1": 200}]}]


def test_her_yaklasim_ayni_gun_baslar_ve_siralanir(monkeypatch):
    monkeypatch.setattr(paper, "_sector_map", lambda: None)
    out = arena.build(_prices(), HISTORY, {"BIST:AAA": "AAA.IS"})
    rows = {r["key"]: r for r in out["markets"]["BIST"]["rows"]}
    assert set(rows) == set(arena.NAMES) and "bekle" not in {r["key"] for r in out["markets"]["US"]["rows"]}
    assert rows["asil"]["official"]["open"] + rows["asil"]["official"]["closed"] == 1
    assert rows["bant"]["info"]["closed"] >= rows["bant"]["official"]["closed"] >= 1  # dalgalı hisse bant dibinden sinyal verir
    assert rows["bekle"]["official"]["return_pct"] > 1.5 and rows["endeks"]["official"]["return_pct"] < 0
    assert rows["donus"]["official"]["closed"] == 0 or rows["donus"]["official"]["avg_r"] is not None
    got = [r["official"]["return_pct"] for r in out["markets"]["BIST"]["rows"]]
    assert got == sorted(got, reverse=True)
    json.dumps(out)


def test_sinyalsiz_yaklasim_fonda_bekler(monkeypatch):
    monkeypatch.setattr(paper, "_sector_map", lambda: None)
    rows = {r["key"]: r for r in arena.build(_prices(), [], {})["markets"]["BIST"]["rows"]}
    assert rows["asil"]["official"]["return_pct"] == rows["bekle"]["official"]["return_pct"] and rows["asil"]["official"]["closed"] == 0


def test_one_cikma_sarti():
    r = lambda k, ret, n=50, avg=0.4: {"key": k, "official": {"return_pct": ret, "closed": n, "avg_r": avg}}  # noqa: E731
    base = [r("asil", 5), r("endeks", 8), r("bekle", 3)]
    assert arena.leader([*base, r("bant", 12)]) == "bant"
    assert arena.leader([*base, r("bant", 12, n=39)]) is None and arena.leader([*base, r("bant", 12, avg=0.2)]) is None
    assert arena.leader([*base, r("bant", 7)]) is None  # endeksi geçmedi
    assert arena.leader([*base, r("bant", 12), r("donus", 15)]) == "donus"
