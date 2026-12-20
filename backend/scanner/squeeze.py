"""Sıkışma özellikleri (sikismalab, abdlab ve canlı asistan aynı tanımı kullanır): yalnızca o güne kadarki veriyle."""
import pandas as pd

FEATS = ["atr_rank", "band_rank"]
ABD_LIMIT = 0.30      # abdlab testinde (20 Aralık 2026) seçilen eşik: ikisi de <= 0,30 ise "sıkışmış"


def feats(b: pd.DataFrame) -> pd.DataFrame:
    pc = b["close"].shift()
    tr = pd.concat([b["high"] - b["low"], (b["high"] - pc).abs(), (b["low"] - pc).abs()], axis=1).max(axis=1)
    natr = tr.rolling(14, min_periods=14).mean() / b["close"]
    band = (b["high"].rolling(20, min_periods=20).max() - b["low"].rolling(20, min_periods=20).min()) / b["close"]
    rank = lambda s: s.rolling(120, min_periods=100).rank(pct=True)  # noqa: E731
    return pd.DataFrame({"atr_rank": rank(natr), "band_rank": rank(band)})


def is_squeezed(daily: pd.DataFrame, limit: float = ABD_LIMIT) -> bool:
    """daily: tarih sıralı open/high/low/close/volume. Son günde ATR ve 20 günlük bant aralığı, son 120 günkü
    değerlere göre alt %limit diliminde mi? Veri yetmezse (en az ~134 gün) False (testte de eksik veri sıkışma sayılmadı)."""
    if len(daily) < 135:
        return False
    f = feats(daily.tail(300).reset_index(drop=True)).iloc[-1]
    return bool(f["atr_rank"] <= limit and f["band_rank"] <= limit)
