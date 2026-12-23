"""Likidite filtresi: düşük hacimli ve kuruş hisseleri eler (teknik sinyaller bunlarda güvenilmez)."""
import pandas as pd

from .config import MIN_AVG_TURNOVER, MIN_PRICE


def merge_liquidity(old: pd.DataFrame | None, new: pd.DataFrame, market: str | None) -> pd.DataFrame:
    """Tek piyasa güncellenince (15:45 UTC BIST taraması) diğer piyasanın önceki likidite satırları korunur; yoksa liquidity.csv
    yalnızca o piyasayı içerir ve bu dosyayı kullanan işler (haftalık öğrenme, analist deneyleri) diğer piyasayı hiç görmez."""
    if market is None or old is None or old.empty or "market" not in old.columns:
        return new
    out = pd.concat([old[old["market"] != market], new], ignore_index=True)
    # Eski satırlar CSV'den metin, yeniler tarih olarak gelir; tek biçim olmazsa dosya "2026-12-22" ve "2026-12-23 00:00:00"
    # karışık yazılır, tarama tarihi okuyamaz ve durur (22-23 Aralık 2026 akşam BIST taramaları böyle düştü)
    out["last_date"] = pd.to_datetime(out["last_date"], format="mixed")
    return out


def liquidity_table(prices: pd.DataFrame, universe: pd.DataFrame, window: int = 20) -> pd.DataFrame:
    recent = prices.sort_values("date").groupby("yf_symbol").tail(window).copy()
    recent["turnover"] = recent["close"] * recent["volume"]
    stats = recent.groupby("yf_symbol").agg(
        last_date=("date", "max"),
        last_close=("close", "last"),
        avg_turnover=("turnover", "mean"),
        bars=("close", "size"),
    ).reset_index()
    stats = stats.merge(universe[["yf_symbol", "market", "symbol", "name", "sector"]], on="yf_symbol")
    min_turn = stats["market"].map(MIN_AVG_TURNOVER)
    min_price = stats["market"].map(MIN_PRICE)
    stats["liquid"] = (stats["avg_turnover"] >= min_turn) & (stats["last_close"] >= min_price) & (stats["bars"] >= window)
    return stats
