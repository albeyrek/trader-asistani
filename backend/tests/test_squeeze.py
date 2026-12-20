import numpy as np
import pandas as pd

from scanner import squeeze


def _bars(n: int, calm_tail: bool) -> pd.DataFrame:
    rng = np.random.default_rng(1)
    close = 100 + np.cumsum(rng.normal(0, 1.5, n))
    width = np.full(n, 3.0)
    if calm_tail:
        width[-30:] = 0.3
        close[-30:] = close[-31]  # son 30 gün sakin
    return pd.DataFrame({"open": close, "high": close + width / 2, "low": close - width / 2, "close": close,
                         "volume": np.full(n, 1000.0)})


def test_sakin_son_gunler_sikismis_sayilir():
    assert squeeze.is_squeezed(_bars(300, calm_tail=True))


def test_veri_yetmezse_sikismis_sayilmaz():
    assert squeeze.is_squeezed(_bars(100, calm_tail=True)) is False  # veri yetmezse sayılmaz


def test_ozellikler_gelecegi_gormez():
    b = _bars(300, calm_tail=True)
    full = squeeze.feats(b)
    cut = squeeze.feats(b.iloc[:250])
    pd.testing.assert_series_equal(full["atr_rank"].iloc[:250], cut["atr_rank"], check_names=False)
