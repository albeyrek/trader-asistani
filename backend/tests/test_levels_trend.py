import numpy as np
import pandas as pd

from scanner import levels


def _bars(n: int, seed: int, drift: float) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    x = 100 * np.exp(np.cumsum(rng.normal(drift, 0.015, n)))
    return pd.DataFrame({"date": pd.date_range("2024-01-01", periods=n, freq="B"), "open": x,
                         "high": x * (1 + abs(rng.normal(0, .01, n))), "low": x * (1 - abs(rng.normal(0, .01, n))),
                         "close": x, "volume": 1e6})


def test_trend_cizgisi_yonu_dogru():
    """Yükselen çizgi (dipler) yukarı, düşen çizgi (tepeler) aşağı eğimli olmalı; ters yönlü çizgi çizilmez."""
    for seed in range(60):
        lv = levels.analyze_levels(_bars(300, seed, (seed % 7 - 3) * 0.001), 260)
        for t in lv["trendlines"]:
            if t["kind"] == "support":
                assert t["slope_pct"] >= levels.TREND_MIN_SLOPE_PCT
            else:
                assert t["slope_pct"] <= -levels.TREND_MIN_SLOPE_PCT


def test_gunluk_haftalik_birlesir():
    daily = {"supports": [{"price": 100.0, "touches": 2, "dist_pct": -5.0, "last_date": "2026-01-02"}], "resistances": []}
    weekly = {"supports": [{"price": 100.5, "touches": 3, "dist_pct": -4.5, "last_date": "2026-01-09"},
                           {"price": 80.0, "touches": 2, "dist_pct": -24.0, "last_date": "2025-11-07"}], "resistances": []}
    out = levels.combine_levels(daily, weekly, close=105.0, atr=1.0)
    tfs = {lv["tf"] for lv in out["supports"]}
    assert out["supports"][0]["tf"] == "G+H" and out["supports"][0]["touches"] == 5
    assert out["supports"][1]["tf"] == "H" and tfs == {"G+H", "H"}
