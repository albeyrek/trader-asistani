"""Deneysel iki liste (asıl öneri listesinden ayrı): dönüş radarı (CHoCH) ve BIST uzun vade (52 hafta zirvesi liderleri).

python -m scanner.radar   -> data/radar.json (bulut dışa aktarımı export.py bunu her gün yazar)

3) Bant dibi (yalnızca BIST): yönsüz salınan hissenin 40 günlük bandının dibinden dönüşü (scanner/bantlab.py d25). Şartı
   geçti ama test döneminden sonra (13 Haziran - 30 Ekim 2026) 71 işlemde ort. -0,46R kaybetti: uygulamada GÖSTERİLMEZ, radar.json'da izlenir.
Hiçbiri asistanın asıl adaylarını, riskini ya da sıralamasını değiştirmez; ayrı ve "deneysel" etiketli listelerdir.
1) Dönüş radarı: düşen yapı (alçalan tepe ve dip) bozulup kapanış son alçalan tepeyi ilk kez aştığında (CHoCH), son dip 120 günlük dibe
   yakınsa (dipten dönüş) aday listelenir (scanner/chochlab.py ile aynı tanım). Plan: giriş bölgesi, stop = dibin altı, hedef 3R.
   2018'den beri testte tek başına: BIST ort. +0,42R (256 işlem), ABD +0,18R (679 işlem); önceden yazılan "strateji olarak ekle" şartını
   geçmedi (düşük işlem sayısı, yıllık getiri %5,7 / %8,3), bu yüzden yalnızca radar olarak gösterilir.
2) BIST uzun vade: aylık yeniden dengelenen, 52 hafta zirvesine en yakın 20 hisse (endeks 200 günlük ortalamanın üstündeyken).
   2018'den beri testte XU100'e göre yıllık %36,7 (endeks %28,4) ama en büyük düşüş %-38 (endeks %-25,5) ve maliyet 2 katında üstünlük
   kayboldu; şartı geçmedi. Bugünden itibaren ileriye dönük (canlı) test başlar: FORWARD_START.
"""
import json

import numpy as np
import pandas as pd

from . import bantlab, bistuzunlab, chochlab, paper
from . import us_strategy as us
from .config import DATA_DIR

OUT_FILE = DATA_DIR / "radar.json"
SESSIONS = 5           # son kaç işlem gününde CHoCH olmuş adaylar
TOP = 15               # piyasa başına en çok kaç aday (stop uzaklığı en küçük olanlar)
SCAN_MAX_DAYS = 30     # tarama listesinde bu kadar günden eski CHoCH gösterilmez
TARGET_R = 3.0
FORWARD_START = "2026-12-22"
BAND_START = "2026-12-24"  # bant dibi listesinin ileriye dönük izlemesi bu günden sonraki sinyallerle
BAND_TEST = {"avg_r": 0.43, "trades": 698, "cagr_pct": 12.0, "max_dd_pct": -23.2}  # 20 tekrarın ortancası, Temmuz 2019 - Haziran 2026
LT_NAME = "hi52_20_trend"
TEST_NOTE = {"BIST": {"avg_r": 0.42, "trades": 256}, "US": {"avg_r": 0.18, "trades": 679}}


def to_rows(raw: pd.DataFrame, last_close: dict[str, float], names: dict[str, str], cutoff: pd.Timestamp, top: int = TOP) -> list[dict]:
    """chochlab sinyallerinden (yalnız dipten) bugünün radarı: son SESSIONS günde oluşan, hâlâ stopun üstünde olan adaylar."""
    if raw is None or raw.empty:
        return []
    r = raw[raw["dip"] & (raw["date"] >= cutoff)]
    rows = []
    for x in r.itertuples():
        last = last_close.get(x.yf)
        if last is None or not np.isfinite(last) or last <= x.stop:
            continue
        risk = x.entry_high - x.stop
        status = "bölgede" if x.entry_low <= last <= x.entry_high else "bölgenin üstünde" if last > x.entry_high else "bölgenin altında"
        rows.append({
            "symbol": x.symbol, "yf": x.yf, "name": names.get(x.yf, x.symbol), "signal_date": pd.Timestamp(x.date).date().isoformat(),
            "entry_low": round(float(x.entry_low), 4), "entry_high": round(float(x.entry_high), 4), "stop": round(float(x.stop), 4),
            "target": round(float(x.entry_high + TARGET_R * risk), 4), "rr": TARGET_R, "last": round(float(last), 4),
            "risk_pct": round(float((x.close - x.stop) / x.close * 100), 1), "status": status,
        })
    rows.sort(key=lambda d: (d["risk_pct"], d["symbol"]))
    return rows[:top]


def all_signals(prices: pd.DataFrame) -> pd.DataFrame:
    """İki piyasanın bütün CHoCH sinyalleri (chochlab ile aynı tanım ve likidite süzgeci); export tek sefer hesaplayıp paylaşır."""
    parts = [chochlab.build(prices, m) for m in ("BIST", "US")]
    parts = [p for p in parts if len(p)]
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def scan_columns(raw: pd.DataFrame, scan: pd.DataFrame, prices: pd.DataFrame) -> pd.DataFrame:
    """Tarama listesine (filtreler ekranı) dönüş alanları: choch_days (son CHoCH'tan beri işlem günü), choch_dip (1: dipten dönüş),
    choch_risk_pct (bugünkü kapanıştan dönüş planının stopuna uzaklık %; stopun altındaysa boş). Son SCAN_MAX_DAYS günden eskisi boş."""
    out = scan.copy()
    for col in ("choch_days", "choch_dip", "choch_risk_pct"):
        out[col] = np.nan
    if raw is None or raw.empty:
        return out
    last = raw.sort_values("date").groupby("yf").tail(1).set_index("yf")
    end = {m: prices[prices["yf_symbol"].str.endswith(".IS") == (m == "BIST")]["date"].max() for m in ("BIST", "US")}
    for i, r in zip(out.index, out.itertuples()):
        s = last.loc[r.yf_symbol] if r.yf_symbol in last.index else None
        if s is None:
            continue
        days = int(np.busday_count(pd.Timestamp(s["date"]).date(), pd.Timestamp(end[r.market]).date()))
        if days > SCAN_MAX_DAYS or not r.close > s["stop"]:
            continue
        out.loc[i, ["choch_days", "choch_dip", "choch_risk_pct"]] = [days, 1.0 if bool(s["dip"]) else 0.0,
                                                                      round(float((r.close - s["stop"]) / r.close * 100), 1)]
    return out


def reversal(prices: pd.DataFrame, scan: pd.DataFrame, market: str, raw: pd.DataFrame | None = None) -> dict:
    raw = chochlab.build(prices, market) if raw is None else raw[raw["yf"].str.endswith(".IS") == (market == "BIST")]
    px = prices[prices["yf_symbol"].str.endswith(".IS")] if market == "BIST" else prices[~prices["yf_symbol"].str.endswith(".IS")]
    last_date = px["date"].max()
    days = np.sort(px["date"].unique())
    cutoff = pd.Timestamp(days[-SESSIONS]) if len(days) >= SESSIONS else pd.Timestamp(days[0])
    last_close = px.sort_values("date").groupby("yf_symbol")["close"].last().to_dict()
    names = {r.yf_symbol: r.name for r in scan[scan["market"] == market].itertuples()}
    return {"date": pd.Timestamp(last_date).date().isoformat(), "test": TEST_NOTE[market], "items": to_rows(raw, last_close, names, cutoff)}


def band_rows(raw: pd.DataFrame, last_close: dict[str, float], names: dict[str, str], cutoff: pd.Timestamp, top: int = TOP) -> list[dict]:
    """Son sinyallerden bugün hâlâ geçerli olanlar: stopun üstünde ve hedefin altında; ödül/riski yüksek olan önce."""
    rows = []
    for x in raw[raw["date"] >= cutoff].itertuples():
        last = last_close.get(x.yf)
        if last is None or not np.isfinite(last) or not x.stop < last < x.target:
            continue
        status = "bölgede" if x.entry_low <= last <= x.entry_high else "bölgenin üstünde" if last > x.entry_high else "bölgenin altında"
        rows.append({"symbol": x.symbol, "yf": x.yf, "name": names.get(x.yf, x.symbol), "signal_date": pd.Timestamp(x.date).date().isoformat(),
                     "entry_low": round(float(x.entry_low), 4), "entry_high": round(float(x.entry_high), 4), "stop": round(float(x.stop), 4),
                     "target": round(float(x.target), 4), "rr": round(float(x.rr), 1), "last": round(float(last), 4),
                     "risk_pct": round(float((x.close - x.stop) / x.close * 100), 1), "status": status})
    rows.sort(key=lambda r: (-r["rr"], r["symbol"]))
    return rows[:top]


def band_bottom(prices: pd.DataFrame, scan: pd.DataFrame) -> dict:
    """BIST bant dibi listesi ve BAND_START'tan sonraki sinyallerin sanal portföyü (testteki kurallarla)."""
    raw = bantlab.build(prices, "BIST")["d25"]
    px = prices[prices["yf_symbol"].str.endswith(".IS")]
    days, last_close = np.sort(px["date"].unique()), px.sort_values("date").groupby("yf_symbol")["close"].last().to_dict()
    names = {r.yf_symbol: r.name for r in scan[scan["market"] == "BIST"].itertuples()}
    new, forward = raw[raw["date"] >= pd.Timestamp(BAND_START)], None
    if len(new):
        sig = bantlab.to_signals(new, pd.Series(1.0, index=[pd.Timestamp(BAND_START)]))
        res = paper.simulate(sig, prices, "BIST", start=BAND_START, **paper._sim_kwargs("BIST", paper._sector_map()))
        if res:
            forward = {"start": BAND_START, "end": res["end"], "signals": int(len(new)), "closed": res["trades"], "open": res["open_count"], "avg_r": res["avg_r"],
                       "return_pct": res["return_pct"], "index_return_pct": res["index_return_pct"]}
    return {"date": pd.Timestamp(days[-1]).date().isoformat(), "test": BAND_TEST, "items": band_rows(raw, last_close, names, pd.Timestamp(days[-min(SESSIONS, len(days))])),
            "forward": forward}


def bist_longterm(prices: pd.DataFrame, scan: pd.DataFrame) -> dict:
    close, dv, idx = bistuzunlab.panels(prices)
    sig = us.signals(close, dv, idx)
    c = close.ffill(limit=5)
    eligible = (c >= bistuzunlab.MIN_PRICE) & (dv.rolling(20, min_periods=10).mean() >= bistuzunlab.MIN_TURNOVER) & sig["mom"].notna()
    t = close.index[-1]
    in_market = bool(sig["trend"].asof(t))
    names = {r.yf_symbol: (r.symbol, r.name) for r in scan[scan["market"] == "BIST"].itertuples()}
    sc = sig["hi52"].loc[t][eligible.loc[t]].dropna().nlargest(20)
    holdings = [{"symbol": names.get(y, (y.removesuffix(".IS"), y))[0], "name": names.get(y, (y, y))[1], "to_high_pct": round(float(v) * 100 - 100, 1),
                 "mom_pct": round(float(sig["mom"].loc[t, y]) * 100, 1) if pd.notna(sig["mom"].loc[t, y]) else None}
                for y, v in sc.items()] if in_market else []
    return {"strategy": LT_NAME, "date": t.date().isoformat(), "in_market": in_market, "index_close": round(float(idx.iloc[-1]), 2),
            "index_ma200": round(float(idx.rolling(200).mean().iloc[-1]), 2), "holdings": holdings,
            "forward": _forward(close, dv, idx, sig, eligible, names)}


def _forward(close, dv, idx, sig, eligible, names) -> dict | None:
    """Canlı test: FORWARD_START'ta ve her ay sonunda yeniden dengeleme (us_strategy.forward ile aynı mantık), BIST maliyeti."""
    c = close.ffill(limit=5)
    start = close.index[close.index >= pd.Timestamp(FORWARD_START)]
    if not len(start):
        return None
    reb = [start[0]] + [d for d in us.month_ends(close.index) if d > start[0]]
    if reb[-1] != close.index[-1]:
        reb.append(close.index[-1])
    eq, ix, prev, hold = 1.0, 1.0, set(), []
    curve = [[reb[0].date().isoformat(), 1.0, 1.0]]
    for t0, t1 in zip(reb[:-1], reb[1:]):
        in_market = bool(sig["trend"].asof(t0))
        hold = list(sig["hi52"].loc[t0][eligible.loc[t0]].dropna().nlargest(20).index) if in_market else []
        turnover = len(set(hold) ^ prev) / max(len(set(hold) | prev), 1) if hold or prev else 0.0
        r = float((c.loc[t1, hold] / c.loc[t0, hold] - 1).fillna(0).mean()) - turnover * 2 * bistuzunlab.COST if hold else 0.0
        eq *= 1 + r
        ix *= float(idx.asof(t1) / idx.asof(t0))
        curve.append([t1.date().isoformat(), round(eq, 4), round(ix, 4)])
        prev = set(hold)
    return {"start": reb[0].date().isoformat(), "end": reb[-1].date().isoformat(), "return_pct": round((eq - 1) * 100, 2),
            "index_return_pct": round((ix - 1) * 100, 2), "curve": curve}


def build(prices: pd.DataFrame, scan: pd.DataFrame, raw: pd.DataFrame | None = None) -> dict:
    out = {"generated_at": pd.Timestamp.now(tz="UTC").isoformat(), "reversal": {}, "bist_longterm": None, "bist_band": None}
    for market in ("BIST", "US"):
        try:
            out["reversal"][market] = reversal(prices, scan, market, raw)
        except Exception as exc:  # bir piyasanın hatası diğerini ve ana dışa aktarmayı durdurmasın
            print(f"  ! dönüş radarı {market}: {exc!r}")
    try:
        out["bist_longterm"] = bist_longterm(prices, scan)
    except Exception as exc:
        print(f"  ! BIST uzun vade: {exc!r}")
    try:
        out["bist_band"] = band_bottom(prices, scan)
    except Exception as exc:
        print(f"  ! BIST bant dibi: {exc!r}")
    return out


def main() -> None:
    from . import prices as px
    scan = pd.read_parquet(DATA_DIR / "scan_results.parquet")
    out = build(px.load_prices(), scan)
    OUT_FILE.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print({m: len(v["items"]) for m, v in out["reversal"].items()}, "uzun vade:", (out["bist_longterm"] or {}).get("in_market"))


if __name__ == "__main__":
    main()
