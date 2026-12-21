"""BIST uzun vade: aylık yeniden dengelenen momentum / zirveye yakınlık portföyleri endeksi (XU100) geçiyor mu?

python -m scanner.bistuzunlab        (bulutta: .github/workflows/analyst.yml, modül "bistuzunlab")

ABD'de aynı yöntem (us_strategy: aylık yeniden dengeleme, 12-1 ay momentum, endeks 200 günlük ortalama trend filtresi) endeksi geçemedi.
Burada aynı strateji ailesi BIST'te denenir (aynı kod; BIST evreni: fiyat >= 1 TL, 20 günlük ortalama işlem hacmi >= 5 milyon TL, işlem maliyeti
tek yön %0,25; endeks XU100). Zamanlama: ay sonu kapanışı sinyal, ertesi gün değil aynı kapanış (us_strategy ile aynı varsayım).
Asıl aday: mom_20_trend (12-1 ay momentum, en güçlü 20 hisse + endeks trend filtresi); komşular mom_10_trend ve mom_50_trend;
ikinci aile: hi52_20_trend (52 hafta zirvesine en yakın 20 hisse + trend filtresi).
Kabul (aday için hepsi; fark endeks fonu XU100'e göre, nominal TL): yıllık getiri >= endeksten +3 puan; Sharpe >= endeksin Sharpe'ı + 0,1;
en büyük düşüş endeksten en çok 5 puan kötü; yılların >= %60'ında endeksi geçiyor; iki yarıda da (2018-2022, 2023-2026) endeksten iyi;
maliyet 2 katında da yıllık getiri endeksten +3 puan iyi. Ailenin komşusu da yıllık +3 puan şartını geçmeli.
Geçerse BIST için uzun vadeli liste uygulamaya eklenebilir (ayrı PR); geçmezse uzun vade için BIST'te endeks önerilir.
"""
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import history as hist
from . import us_strategy as us
from .config import DATA_DIR

OUT_FILE = DATA_DIR / "model" / "bistuzunlab_test.json"
INDEX = "XU100.IS"
MIN_PRICE, MIN_TURNOVER = 1.0, 5e6
COST = 0.0025
NAMES = ["mom_20_trend", "mom_10_trend", "mom_50_trend", "hi52_20_trend", "mom_20", "index_trend", "index"]
FAMILIES = {"momentum": ("mom_20_trend", "mom_10_trend", "mom_50_trend"), "zirve": ("hi52_20_trend", None, None)}


def panels(prices: pd.DataFrame):
    bist = prices[prices["yf_symbol"].str.endswith(".IS") & ~prices["yf_symbol"].isin(["XU100.IS", "XU030.IS"])]
    close = bist.pivot(index="date", columns="yf_symbol", values="close").sort_index()
    dv = bist.assign(dv=bist["close"] * bist["volume"]).pivot(index="date", columns="yf_symbol", values="dv").sort_index()
    idx = prices[prices["yf_symbol"] == INDEX].set_index("date")["close"].sort_index()
    return close, dv, idx


def run_all(prices: pd.DataFrame, cost: float) -> dict:
    close, dv, idx = panels(prices)
    sig = us.signals(close, dv, idx)
    c = close.ffill(limit=5)
    sig["eligible"] = (c >= MIN_PRICE) & (dv.rolling(20, min_periods=10).mean() >= MIN_TURNOVER) & sig["mom"].notna()
    old = us.COST
    us.COST = cost
    try:
        out = {}
        for name in NAMES:
            desc, score, n, trend = us.STRATEGIES[name]
            out[name] = {"desc": desc, **us.stats(us.backtest(close, sig, idx, score, n, trend))}
    finally:
        us.COST = old
    return out


def compound(by_year: dict, keep) -> float:
    return float(np.prod([1 + v["p"] / 100 for y, v in by_year.items() if keep(int(y))]) - 1)


def passes(res: dict, cost2: dict, name: str) -> dict:
    r, ix = res[name], res["index"]
    c2 = cost2[name]
    yrs = r["by_year"]
    beat = sum(yrs[y]["p"] > yrs[y]["i"] for y in yrs) / max(len(yrs), 1)
    halves = all(
        (np.prod([1 + yrs[y]["p"] / 100 for y in yrs if keep(int(y))]) > np.prod([1 + yrs[y]["i"] / 100 for y in yrs if keep(int(y))]))
        for keep in (lambda y: y <= 2022, lambda y: y > 2022))
    checks = {
        "yillik_+3": r["cagr"] - ix["cagr"] >= 3.0,
        "sharpe_+0.1": (r["sharpe"] or -9) >= (ix["sharpe"] or 0) + 0.1,
        "dusus_en_cok_5_kotu": r["max_dd"] - ix["max_dd"] >= -5.0,
        "yillarin_%60": beat >= 0.6,
        "iki_yari": bool(halves),
        "maliyet2x_yillik_+3": c2["cagr"] - ix["cagr"] >= 3.0,
    }
    checks = {k: bool(v) for k, v in checks.items()}
    return {"checks": checks, "all": all(checks.values()), "cagr_gap": round(r["cagr"] - ix["cagr"], 2)}


def main() -> None:
    t0 = time.time()
    prices = hist.load_long()
    res = run_all(prices, COST)
    cost2 = run_all(prices, COST * 2)
    for k, r in res.items():
        print(f"{k:14} yıllık %{r['cagr']:6.2f} (endeks %{res['index']['cagr']:.2f})  düşüş %{r['max_dd']:6.1f}  Sharpe {r['sharpe']}  "
              f"yılları geçme {r['beat_years']}/{r['years']}  [{time.time() - t0:.0f} sn]", flush=True)
    verdict = {}
    for fam, (main_name, nb1, nb2) in FAMILIES.items():
        p = passes(res, cost2, main_name)
        nbs = [passes(res, cost2, n)["checks"]["yillik_+3"] for n in (nb1, nb2) if n]
        ok = p["all"] and (not nbs or any(nbs))
        verdict[fam] = {"main": main_name, **p, "neighbor_cagr_ok": nbs, "adopt": bool(ok)}
        print(f"{fam}: {p['checks']} komşu yıllık +3: {nbs} -> {'GEÇTİ' if ok else 'GEÇMEDİ'}", flush=True)
    for y in sorted(res["index"]["by_year"], key=int):
        print(y, {k: res[k]["by_year"].get(y, {}).get("p") for k in ("mom_20_trend", "hi52_20_trend", "index")})
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    slim = {k: {kk: vv for kk, vv in v.items() if kk != "curve"} for k, v in res.items()}
    OUT_FILE.write_text(json.dumps({"results": slim, "verdict": verdict}, ensure_ascii=False, indent=1), encoding="utf-8")
    if os.environ.get("ANALYST_OUT"):
        (Path(os.environ["ANALYST_OUT"]) / OUT_FILE.name).write_text(OUT_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Bitti ({time.time() - t0:.0f} sn)")


if __name__ == "__main__":
    main()
