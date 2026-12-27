"""ABD: yöneticisi kendi parasıyla hisse almış adayı öne almak işe yarıyor mu?

python -m scanner.yoneticilab                 (önce scanner.insiders verisi gerekir)
python -m scanner.yoneticilab 0 1 2 3 4 5     (yalnızca bu tekrarlar; parçalar aynı anda çalışabilir)
python -m scanner.yoneticilab birlestir       (parçalardan karar)

Bu dosya SEC verisi hiç indirilmeden, 27 Aralık 2026'da yazıldı; seçenekler ve şart sonuçtan sonra değiştirilmez.
Neden? Bugüne kadarki 40 deney aynı fiyat verisini farklı biçimde kullandı. Bu, fiyatta olmayan ayrı bir bilgidir. BIST'te benzeri (KAP yönetici pay
alımı) olay olarak tutarlıydı ama asıl listeye eklenince geçmemişti; o yüzden beklenti yüksek tutulmamalı.
Tanım: adayın gününden önceki N takvim gününde SEC'e bildirilmiş (insiders.py) yönetici/üye alımlarının toplamı >= MIN_VALUE.
Seçenekler (canlı kurallar ve portföy düzeni aynen; "canli" bugünkü sıkışma öncelikli düzen):
  al90 (asıl): son 90 günde alım varsa aday en öne alınır (sonra sıkışanlar, sonra diğerleri); komşular al60 ve al120.
  sahte (kontrol): al90'ın işaretleri aynı gün içinde adaylar arasında karıştırılır: sayı ve zaman aynı, bilgi yok.
Kontrol neden var? Kod uydurma alımlarla denenirken (SEC verisi yokken) rastgele bir işaret düşüşü %-41'den %-21'e indirdi, aynı
işaretin karıştırılmışı ise %-46'ya çıkardı: tek çalıştırma şanstır. Gerçek alım, tekrarlarda karıştırılmışını da yenmek zorunda.
Düzen: 20 eşli tekrar (modelportfoylab.perturb: hisselerin %10'u çıkarılır, başlangıç kaydırılır); tekrar 0 yalnızca bilgidir.
KABUL (hepsi): al90 yıllık getiride 20 tekrarın >= 14'ünde canlıdan iyi; ortanca fark >= +3 puan; getiri/düşüş oranı >= 14 tekrarda yüksek; ortanca
düşüş en çok 2 puan kötü; 2022 ve öncesi ile 2023 ve sonrasında ortanca fark >= 0; komşuların ikisi de >= 14 tekrarda iyi; al90 >= 14 tekrarda "sahte"den iyi ve ortanca farkları >= +2 puan; tekrar 0'da listeye giren
alımlı aday sayısı >= MIN_PICKS (azsa sonuç "YETERSİZ VERİ").
Geçse bile canlıya kendiliğinden girmez: ayrı PR, kullanıcı onayı ve SEC'ten düzenli veri alma kararı gerekir.
Bilinen yanlılık: fiyat verisi bugün yaşayan hisselerden oluşur; yöneticisi alım yapıp batan şirketler yoktur. Bu, sonucu OLDUĞUNDAN İYİ gösterir;
bu yüzden sınırda bir geçiş yeterli kanıt sayılmaz. Borsa kodu değişen şirketlerin eski bildirimleri eşleşmeyebilir.
"""
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import featlab, insiders, paper, squeeze
from . import history as hist
from .abdlab import base as tiebreak
from .abdlab import make as make_squeeze
from .config import DATA_DIR
from .drawdown import summary
from .modelportfoylab import NEED, REPEATS, fast_paper, halves, perturb

OUT_FILE = DATA_DIR / "model" / "yoneticilab_test.json"
WINDOWS = {"al90": 90, "al60": 60, "al120": 120}
MIN_VALUE, MIN_PICKS = 50_000, 300  # dolar; listeye giren alımlı aday


def decide(pairs: list[dict], n_picks: int) -> dict:
    """pairs: tekrar başına {"canli": özet, "al90": ..., "al60": ..., "al120": ..., "sahte": ...}."""
    diff = lambda k: np.array([p[k]["cagr"] - p["canli"]["cagr"] for p in pairs])  # noqa: E731
    ratio = lambda r: r["cagr"] / max(abs(r["max_dd"]), 0.1)  # noqa: E731
    real = diff("al90") - diff("sahte")
    half = np.median([np.subtract(halves(p["al90"]["years"]), halves(p["canli"]["years"])) for p in pairs], axis=0)
    checks = {
        "kazanan>=14": int((diff("al90") > 0).sum()) >= NEED,
        "ortanca>=+3": float(np.median(diff("al90"))) >= 3.0,
        "oran>=14": sum(ratio(p["al90"]) > ratio(p["canli"]) for p in pairs) >= NEED,
        "dusus": float(np.median([p["al90"]["max_dd"] - p["canli"]["max_dd"] for p in pairs])) >= -2.0,
        "iki_donem": bool((half >= 0).all()),
        "komsular>=14": all(int((diff(k) > 0).sum()) >= NEED for k in ("al60", "al120")),
        "sahteden_iyi>=14": int((real > 0).sum()) >= NEED,
        "sahteden_ortanca>=+2": float(np.median(real)) >= 2.0,
    }
    verdict = "YETERSİZ VERİ" if n_picks < MIN_PICKS else "GEÇTİ" if all(checks.values()) else "GEÇMEDİ"
    return {"verdict": verdict, "checks": checks, "picks": n_picks, "median_half_diff": [round(float(x), 1) for x in half],
            "wins": {k: int((diff(k) > 0).sum()) for k in (*WINDOWS, "sahte")},
            "median_diff": {k: round(float(np.median(diff(k))), 2) for k in (*WINDOWS, "sahte")}, "median_vs_fake": round(float(np.median(real)), 2)}


def shuffle_within_day(hit: np.ndarray, dates: pd.Series, seed: int) -> np.ndarray:
    """İşaretleri aynı günün adayları arasında karıştırır (gün başına işaret sayısı değişmez)."""
    rng, out = np.random.default_rng(1000 + seed), np.zeros(len(hit), dtype=bool)
    for idx in pd.Series(np.arange(len(hit))).groupby(dates.to_numpy()).indices.values():
        out[idx] = rng.permutation(hit[idx])
    return out


def finish(pairs: dict[int, dict], n_picks: int) -> None:
    if sorted(pairs) != list(range(REPEATS + 1)):
        raise SystemExit(f"eksik tekrar var, karar verilmez: {sorted(pairs)}")
    rows = [pairs[i] for i in range(REPEATS + 1)]
    out = {"generated_at": pd.Timestamp.now(tz="UTC").isoformat(), "variants": rows[0], "repeats": rows[1:], "decision": decide(rows[1:], n_picks)}
    print("KARAR:", json.dumps(out["decision"], ensure_ascii=False))
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    if os.environ.get("ANALYST_OUT"):
        (Path(os.environ["ANALYST_OUT"]) / OUT_FILE.name).write_text(OUT_FILE.read_text(encoding="utf-8"), encoding="utf-8")


def merge() -> None:
    parts = [json.loads(f.read_text(encoding="utf-8")) for f in OUT_FILE.parent.glob("yoneticilab_parca_*.json")]
    finish({int(k): v for p in parts for k, v in p["pairs"].items()}, max(p["picks"] for p in parts))


def main() -> None:
    if sys.argv[1:] == ["birlestir"]:
        return merge()
    seeds = [int(a) for a in sys.argv[1:]] or list(range(REPEATS + 1))
    t0 = time.time()
    buys, prices = pd.read_parquet(insiders.OUT_FILE), hist.load_long()
    fast_paper(prices)
    sq = make_squeeze("e30")
    sq.cache = featlab.per_symbol(prices[~prices["yf_symbol"].str.endswith(".IS")], squeeze.feats, squeeze.FEATS)
    first, kw = pd.Timestamp(paper.BACKTEST_START), paper._sim_kwargs("US", paper._sector_map())
    flags: dict[str, pd.Series] = {}
    pairs, n_picks = {}, 0
    for seed in seeds:
        pair = {}
        for arm in ("canli", *WINDOWS, "sahte"):
            info = {}

            def adjust(g, m, arm=arm, seed=seed, info=info):
                if m != "US":
                    return g.iloc[:0]
                if arm in WINDOWS and arm not in flags:  # tekrar 0'da bütün adaylar için bir kez hesaplanır
                    flags[arm] = insiders.bought(buys, g, WINDOWS[arm])["value"] >= MIN_VALUE
                dropped, info["start"] = perturb(g["yf_symbol"].unique().tolist(), seed, first)
                hit = np.zeros(len(g), dtype=bool) if arm == "canli" else flags["al90" if arm == "sahte" else arm].reindex(g.index).fillna(False).to_numpy()
                if arm == "sahte":
                    hit = shuffle_within_day(hit, g["date"], seed)
                info["hit"] = {(s, d) for s, d, x in zip(g["yf_symbol"], g["date"], hit) if x}
                g = g.assign(_hit=hit)
                g = sq(tiebreak(g[~g["yf_symbol"].isin(dropped)], m), prices)
                return g.assign(quality=g["quality"] + 2 * featlab.BOOST * g["_hit"]).drop(columns="_hit")

            _, inputs = paper.backtest_signals(adjust=adjust)
            sig = inputs["US"][0]
            if seed == 0 and arm == "al90":
                n_picks = sum((s, d) in info["hit"] for s, d in zip(sig["yf"], sig["date"]))
            res = paper.simulate(sig, prices, "US", start=info["start"].date().isoformat(), **kw)
            pair[arm] = {**summary(res), "index_cagr": res["index_cagr_pct"], "index_max_dd": res["index_max_dd_pct"]}
        pairs[seed] = pair
        print(f"tekrar {seed:2}: " + "  ".join(f"{k} %{r['cagr']:.2f} / %{r['max_dd']:.1f}" for k, r in pair.items())
              + f"  endeks %{pair['canli']['index_cagr']:.1f}  [{time.time() - t0:.0f} sn]", flush=True)
    if len(seeds) == REPEATS + 1:
        return finish(pairs, n_picks)
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    (OUT_FILE.parent / f"yoneticilab_parca_{seeds[0]}.json").write_text(json.dumps({"pairs": pairs, "picks": n_picks}, default=float), encoding="utf-8")


if __name__ == "__main__":
    main()
