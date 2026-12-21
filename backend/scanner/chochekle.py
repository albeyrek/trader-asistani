"""CHoCH dönüş sinyallerini şimdiki stratejiye ek kurulum olarak eklemek (aynı portföy, aynı sermaye) kazancı artırır mı?

python -m scanner.chochekle        (bulutta: .github/workflows/analyst.yml, modül "chochekle")

21 Aralık chochlab testi tek başına stratejiyi onaylamadı (BIST dip_rr3: ort. R +0,42 ama yıllık %5,7; ABD: ort. R +0,18, yıllık %8,3).
Burada asıl soru: şimdiki strateji + CHoCH sinyalleri tek portföyde birlikte daha mı iyi? Taban = canlı düzen (ABD'de sıkışma öne alma açık,
eşit puanlılar sembole göre sıralı). CHoCH sinyalleri chochlab ile aynı tanım ve filtrelerle (günde en çok 5) üretilir.
Seçenekler (iki piyasa ayrı): ek_dip_rr3 (asıl: dipten CHoCH, hedef 3R), ek_dip_rr2 ve ek_dip_rr4 (komşular).
Kabul (abdlab ile aynı sıkı şart; ek_dip_rr3 için hepsi): yıllık getiri >= şimdikinden +3 puan; getiri/düşüş oranı yüksek; en büyük düşüş
en çok 2 puan kötü; yılların >= %60'ında şimdikinden iyi; iki yarıda da iyi; en iyi yıl çıkarılınca da iyi. Devreye alma: ek_dip_rr3
hepsini geçer VE ek_dip_rr2 ile ek_dip_rr4 ilk dört şartı geçer. Geçerse ayrı bir PR ve kullanıcı onayı ile canlıya eklenir.
"""
import json
import os
import time
from pathlib import Path

import pandas as pd

from . import chochlab, featlab, paper, squeeze
from . import history as hist
from .abdlab import base as tiebreak
from .abdlab import make as make_squeeze
from .abdlab import passes
from .config import DATA_DIR
from .drawdown import summary

OUT_FILE = DATA_DIR / "model" / "chochekle_test.json"
VARIANTS = {"ek_dip_rr3": 3.0, "ek_dip_rr2": 2.0, "ek_dip_rr4": 4.0}


def decide(rows: dict) -> dict:
    checks = {k: passes(r, rows["simdiki"]) for k, r in rows.items() if k != "simdiki"}
    for k, c in checks.items():
        rows[k]["checks"] = c
    ok = checks["ek_dip_rr3"]["all"] and checks["ek_dip_rr2"]["first4"] and checks["ek_dip_rr4"]["first4"]
    return {"chosen": "ek_dip_rr3" if ok else None, "passed": [k for k, c in checks.items() if c["all"]]}


def main() -> None:
    t0 = time.time()
    prices = hist.load_long()
    smap = paper._sector_map()
    us = prices[~prices["yf_symbol"].str.endswith(".IS")]
    sq = make_squeeze("e30")
    sq.cache = featlab.per_symbol(us, squeeze.feats, squeeze.FEATS)

    def base(g, m):
        g = tiebreak(g, m)
        return sq(g, prices) if m == "US" else g

    out = {"generated_at": pd.Timestamp.now(tz="UTC").isoformat(), "markets": {}}
    for market in ("BIST", "US"):
        _, inputs = paper.backtest_signals(adjust=base)
        main_sig = inputs[market][0]
        raw = chochlab.build(prices, market)
        kw = paper._sim_kwargs(market, smap)
        rows = {}
        for key, mult in {"simdiki": None, **VARIANTS}.items():
            sig = main_sig if mult is None else pd.concat([main_sig, chochlab.make_sig(raw, mult, True)], ignore_index=True)
            res = paper.simulate(sig, prices, market, start=paper.BACKTEST_START, **kw)
            rows[key] = summary(res)
            r = rows[key]
            print(f"{market} {key:11} yıllık %{r['cagr']:6.2f}  düşüş %{r['max_dd']:7.2f}  oran {r['ratio']}  işlem {r['trades']}  "
                  f"ort. {r['avg_r']}R", flush=True)
        dec = decide(rows)
        out["markets"][market] = {"variants": rows, **dec}
        print(pd.DataFrame({k: v["years"] for k, v in rows.items()}).to_string(), flush=True)
        for k, v in rows.items():
            if "checks" in v:
                print(market, k, v["checks"], flush=True)
        print(f"{market}: kabul edilen {dec['passed'] or 'yok'} -> seçilen {dec['chosen'] or 'değişiklik yok'}", flush=True)
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    if os.environ.get("ANALYST_OUT"):
        (Path(os.environ["ANALYST_OUT"]) / OUT_FILE.name).write_text(OUT_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Bitti ({time.time() - t0:.0f} sn)")


if __name__ == "__main__":
    main()
