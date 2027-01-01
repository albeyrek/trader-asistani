"""Kasada para bitmişken yapılan çok küçük alımlar yer tutmasın: sanal portföy daha iyi çalışır mı?

python -m scanner.kucukalimlab        (bulutta: .github/workflows/analyst.yml, modül "kucukalimlab")

Bu dosya 1 Ocak 2027'de, hiçbir seçeneğin sonucu görülmeden yazıldı; seçenekler ve şart sonuçtan sonra değiştirilmez.
Neden? ABD sanal portföyü 16 Kasım 2026'da kasada 17 dolar varken 1 adet EVC (10 dolar) aldı; bu alım 10 yerden birini dört hafta tuttu ve
sonraki alımları değiştirdi. Başlangıç parası %1 oynatılınca iki aylık getiri %-0,43 ile %+0,42 arasında geziyor.
Kural (paper.simulate min_fill): planlanan adet, risk ve en büyük pozisyon sınırından çıkar. Kasadaki para ya da hissenin hacmi yüzünden bunun
verilen payından azı alınabiliyorsa alım yapılmaz; emir, yer yokmuş gibi ömrü (5 iş günü) bitene dek bekler. Aday listesi ve öneriler değişmez.
Seçenekler: simdiki (0) | m50: en az %50 (asıl) | komşular m25: en az %25, m75: en az %75.
Düzen: canlı sıralama (liverank.live_order), canlı portföy ayarları; 20 eşli tekrar (modelportfoylab.perturb: hisselerin %10'u çıkarılır, başlangıç
0-25 hafta kaydırılır). Tekrar 0 (oynatılmamış veri) yalnızca bilgidir. Piyasalar ayrı ayrı karara bağlanır.
  ETKİSİZ:  tekrar 0'da şimdiki düzenin alımlarının %5'inden azı planın yarısının altında. Kural o piyasaya eklenmez.
  GEÇTİ (hepsi):
    1. m50, 20 tekrarın >= 14'ünde exitlab.better şartını sağlar: getiri/düşüş oranı en az %10 iyi ve yıllık getiri kaybı en çok 2 puan;
       ya da yıllık getiri en az 3 puan iyi ve oran kötüleşmiyor
    2. tekrarların ortancasında m50 yılların en az %60'ında şimdikinden iyi
    3. 2022 ve öncesi ile 2023 ve sonrasında birleşik getirinin ortanca farkı ayrı ayrı >= 0
    4. ortanca en büyük düşüş en çok 2 puan kötü
    5. komşuların ikisi de 20 tekrarın >= 14'ünde yıllık getiride şimdikinden iyi
  GEÇMEDİ:  diğer her durum.
Kararlılık (yalnızca bilgi, karara girmez): tekrar 0'da başlangıç parası %1 aşağı-yukarı 11 adımda oynatılınca yıllık getirinin en az/en çok değeri.
Geçerse yalnızca sanal portföye ve yayınlanan teste, kullanıcı onayıyla ayrı PR'da girer. ETKİSİZ ve GEÇMEDİ'de canlıda hiçbir şey değişmez.
"""
import json
import multiprocessing as mp
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import liverank, paper
from .config import DATA_DIR
from .drawdown import summary
from .exitlab import MIN_YEARS, better
from .modelportfoylab import NEED, REPEATS, fast_paper, halves, perturb

OUT_FILE = DATA_DIR / "model" / "kucukalimlab_test.json"
ARMS = {"simdiki": 0.0, "m25": 0.25, "m50": 0.50, "m75": 0.75}
MAIN, NEIGHBORS = "m50", ("m25", "m75")
SMALL, MIN_SMALL_SHARE = 0.5, 0.05       # "küçük alım": planın yarısının altı; bundan seyrekse kural etkisiz sayılır
JITTER = np.linspace(-0.01, 0.01, 11)    # kararlılık: başlangıç parası

_ctx: dict = {}  # süreçler arasında paylaşılan girdiler (fork)


def fill_stats(fills: list[tuple]) -> dict:
    """fills: (gün, hisse, planlanan, alınan, sınır) -> alım sayısı ve planın yarısının altında kalanlar (para / hacim yüzünden)."""
    small = [f for f in fills if f[3] < SMALL * f[2]]
    return {"buys": len(fills), "small": len(small), "small_cash": sum(f[4] == "para" for f in small),
            "small_share": round(len(small) / len(fills), 3) if fills else 0.0}


def decide(first: dict, pairs: list[dict]) -> dict:
    """first: tekrar 0; pairs: diğer tekrarlar. Her biri {"simdiki": özet, "m25": ..., "m50": ..., "m75": ...}."""
    diff = lambda k: np.array([p[k]["cagr"] - p["simdiki"]["cagr"] for p in pairs])  # noqa: E731

    def years(p: dict) -> float:
        a, b = p[MAIN]["years"], p["simdiki"]["years"]
        both = [y for y in a if y in b]
        return sum(a[y] > b[y] for y in both) / max(len(both), 1)

    wins = sum(bool(better(p[MAIN], p["simdiki"])) for p in pairs)
    yrs = float(np.median([years(p) for p in pairs]))
    half = np.median([np.subtract(halves(p[MAIN]["years"]), halves(p["simdiki"]["years"])) for p in pairs], axis=0)
    dd = float(np.median([p[MAIN]["max_dd"] - p["simdiki"]["max_dd"] for p in pairs]))
    near = {k: int((diff(k) > 0).sum()) for k in NEIGHBORS}
    checks = {"sart>=14": wins >= NEED, "yillar>=%60": yrs >= MIN_YEARS, "iki_donem": bool((half >= 0).all()), "dusus": dd >= -2.0,
              "komsular>=14": all(n >= NEED for n in near.values())}
    rare = first["simdiki"]["small_share"] < MIN_SMALL_SHARE
    return {"verdict": "ETKİSİZ" if rare else "GEÇTİ" if all(checks.values()) else "GEÇMEDİ", "checks": checks,
            "small_share": first["simdiki"]["small_share"], "better_repeats": wins, "median_years_better": round(yrs, 2),
            "median_half_diff": [round(float(x), 1) for x in half], "median_dd_diff": round(dd, 2),
            "cagr_wins": {k: int((diff(k) > 0).sum()) for k in ARMS if k != "simdiki"},
            "median_cagr_diff": {k: round(float(np.median(diff(k))), 2) for k in ARMS if k != "simdiki"}}


def inputs_for(seed: int) -> dict[str, tuple[pd.DataFrame, str]]:
    """Tohum -> piyasa başına (sinyaller, başlangıç). Dört seçenek de aynı sinyalleri kullanır."""
    first, start = pd.Timestamp(paper.BACKTEST_START), {}

    def adjust(g: pd.DataFrame, market: str) -> pd.DataFrame:
        dropped, start[market] = perturb(g["yf_symbol"].unique().tolist(), seed, first)
        return _ctx["order"](g[~g["yf_symbol"].isin(dropped)], market)

    _, inputs = paper.backtest_signals(adjust=adjust)
    return {m: (inputs[m][0], start[m].date().isoformat()) for m in _ctx["markets"]}


def play(sig: pd.DataFrame, market: str, start: str, min_fill: float) -> dict:
    fills: list[tuple] = []
    res = paper.simulate(sig, _ctx["prices"], market, start=start, min_fill=min_fill, fills=fills, **_ctx["kw"][market])
    return {**summary(res), **fill_stats(fills), "exposure": res["exposure_pct"], "index_cagr": res["index_cagr_pct"],
            "index_max_dd": res["index_max_dd_pct"]}


def run_seed(seed: int) -> tuple[int, dict]:
    return seed, {m: {arm: play(sig, m, start, v) for arm, v in ARMS.items()} for m, (sig, start) in inputs_for(seed).items()}


def stability(job: tuple[str, str]) -> tuple[str, str, list[float]]:
    """Başlangıç parası biraz oynatılınca yıllık getiri (tekrar 0'ın sinyalleriyle)."""
    market, arm = job
    (sig, start), capital, out = _ctx["first"][market], paper.CAPITAL[market], []
    try:
        for j in JITTER:
            paper.CAPITAL[market] = capital * (1 + float(j))
            out.append(play(sig, market, start, ARMS[arm])["cagr"])
    finally:
        paper.CAPITAL[market] = capital
    return market, arm, out


def main() -> None:
    t0 = time.time()
    markets = tuple(sys.argv[1:]) or ("BIST", "US")
    prices = liverank.load_prices()
    fast_paper(prices)
    order, info = liverank.live_order(prices)
    smap = paper._sector_map()
    _ctx.update(prices=prices, order=order, markets=markets, kw={m: paper._sim_kwargs(m, smap) for m in markets})
    print(f"canlı sıralama: {info}  [{time.time() - t0:.0f} sn]", flush=True)
    _ctx["first"] = inputs_for(0)
    rows = dict([run_seed(0)])  # fiyat önbelleğini de doldurur; alt süreçler bunu paylaşır
    print(f"tekrar  0 bitti  [{time.time() - t0:.0f} sn]", flush=True)
    jobs = [(m, a) for m in markets for a in ARMS]
    if "fork" in mp.get_all_start_methods():
        with mp.get_context("fork").Pool(min(4, os.cpu_count() or 1)) as pool:
            for seed, row in pool.imap_unordered(run_seed, range(1, REPEATS + 1)):
                rows[seed] = row
                print(f"tekrar {seed:2} bitti  [{time.time() - t0:.0f} sn]", flush=True)
            stable = pool.map(stability, jobs, chunksize=1)
    else:
        rows.update(run_seed(s) for s in range(1, REPEATS + 1))
        stable = [stability(j) for j in jobs]

    out = {"generated_at": pd.Timestamp.now(tz="UTC").isoformat(), "arms": ARMS, "ranking": info, "markets": {}}
    for m in markets:
        pairs = [rows[s][m] for s in range(REPEATS + 1)]
        for s, p in enumerate(pairs):
            print(f"{m} tekrar {s:2}: " + "  ".join(f"{k} %{r['cagr']:.2f} / %{r['max_dd']:.1f} / {r['avg_r']}R ({r['small']}/{r['buys']} küçük)"
                                                   for k, r in p.items()) + f"  endeks %{p['simdiki']['index_cagr']:.1f}")
        for k in ARMS:
            med = lambda f, k=k: float(np.median([p[k][f] for p in pairs[1:]]))  # noqa: E731
            print(f"{m} {k}: ortanca yıllık %{med('cagr'):.1f}, düşüş %{med('max_dd'):.1f}, {med('buys'):.0f} alım, hissede %{med('exposure'):.0f}")
        spread = {a: [round(min(v), 2), round(max(v), 2)] for mm, a, v in stable if mm == m}
        print(f"{m} kararlılık (başlangıç parası ±%1; bilgi): {spread}")
        verdict = decide(pairs[0], pairs[1:])
        print(f"{m} KARAR: {verdict['verdict']} {json.dumps(verdict, ensure_ascii=False)}", flush=True)
        out["markets"][m] = {"variants": pairs[0], "repeats": pairs[1:], "stability": spread, "decision": verdict}
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    if os.environ.get("ANALYST_OUT"):
        (Path(os.environ["ANALYST_OUT"]) / OUT_FILE.name).write_text(OUT_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Bitti ({time.time() - t0:.0f} sn)")


if __name__ == "__main__":
    main()
