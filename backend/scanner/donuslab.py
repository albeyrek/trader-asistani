"""Dipten dönüş (CHoCH) kalitesi: hangi ek şart dönüşleri daha sağlam yapar?

python -m scanner.donuslab        (bulutta: .github/workflows/analyst.yml, modül "donuslab")

Taban: chochlab dip_rr3 (dipten CHoCH, hedef 3R, 40 gün, günde en çok 5 sinyal, canlı portföy düzeni, tek başına). Aynı sinyaller ek bir
şartla süzülür (özellikler sinyal gününe kadar):
  hacim15 (asıl) tetik günü hacmi önceki 20 günün ortalamasının >= 1,5 katı;   hacim20 (komşu) >= 2,0 kat
  dar8    (asıl) stopa uzaklık (risk) <= %8;                                    dar5    (komşu) <= %5
  zayif   (bilgi) sinyal günü endeks 200 günlük ortalamanın ALTINDA (zayıf piyasada dönüş);   guclu (bilgi) endeks üstünde
Kabul (hacim ve dar aileleri için ayrı; asıl seçenek hepsini, komşu ilk iki şartı geçmeli): tabana göre ort. R >= +0,10; en az 120 işlem;
yıllık getiri tabandan düşük değil; yılların >= %60'ı pozitif; iki yarıda da (2018-2022, 2023-2026) birleşik getiri pozitif.
Komşu: ort. R >= tabana göre +0,05 ve en az 100 işlem. zayif/guclu yalnızca bilgi (karar için kullanılmaz).
Geçen ek şart, radar ve "Dipten dönüş" filtresinde "kaliteli dönüş" işareti olarak (listeden eleme yapmadan) gösterilir.
Her iki piyasa ayrı değerlendirilir.
"""
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import chochlab, paper
from . import history as hist
from .config import DATA_DIR
from .drawdown import summary

OUT_FILE = DATA_DIR / "model" / "donuslab_test.json"
FAMILIES = {"hacim": ("hacim15", "hacim20"), "dar": ("dar8", "dar5")}
MIN_TRADES, MIN_TRADES_NB = 120, 100


def compound(years: dict, keep) -> float:
    v = [x for y, x in years.items() if keep(y)]
    return float(np.prod([1 + x / 100 for x in v]) - 1) if v else float("nan")


def variant_sets(raw: pd.DataFrame, idx: pd.Series) -> dict[str, pd.DataFrame]:
    ma = idx.rolling(200, min_periods=150).mean()
    weak = (idx < ma).reindex(raw["date"].unique(), method="ffill")
    w = raw["date"].map(weak).fillna(False).astype(bool)
    return {"taban": raw, "hacim15": raw[raw["vr"] >= 1.5], "hacim20": raw[raw["vr"] >= 2.0], "dar8": raw[raw["risk_pct"] <= 0.08],
            "dar5": raw[raw["risk_pct"] <= 0.05], "zayif": raw[w], "guclu": raw[~w]}


def judge(rows: dict) -> dict:
    base = rows["taban"]
    out = {}
    for fam, (main, nb) in FAMILIES.items():
        r, n = rows.get(main), rows.get(nb)
        if not r or not n:
            out[fam] = {"pass": False, "checks": {}}
            continue
        ys = r["years"]
        checks = {
            "ort_R>=taban+0.10": (r["avg_r"] or -9) >= (base["avg_r"] or 0) + 0.10,
            "islem>=120": r["trades"] >= MIN_TRADES,
            "yillik>=taban": r["cagr"] >= base["cagr"],
            "yillarin_%60_pozitif": sum(v > 0 for v in ys.values()) / max(len(ys), 1) >= 0.6,
            "iki_yarida_pozitif": compound(ys, lambda y: y <= "2022") > 0 and compound(ys, lambda y: y > "2022") > 0,
            "komsu_ort_R>=taban+0.05": (n["avg_r"] or -9) >= (base["avg_r"] or 0) + 0.05 and n["trades"] >= MIN_TRADES_NB,
        }
        checks = {k: bool(v) for k, v in checks.items()}
        out[fam] = {"main": main, "checks": checks, "pass": all(checks.values())}
    return out


def main() -> None:
    t0 = time.time()
    prices = hist.load_long()
    smap = paper._sector_map()
    out = {"generated_at": pd.Timestamp.now(tz="UTC").isoformat(), "markets": {}}
    for market in ("BIST", "US"):
        raw = chochlab.build(prices, market)
        raw = raw[raw["dip"]]
        idx = prices[prices["yf_symbol"] == paper.MAIN_INDEX[market]].set_index("date")["close"].sort_index()
        kw = paper._sim_kwargs(market, smap)
        rows = {}
        for key, sub in variant_sets(raw, idx).items():
            sig = chochlab.make_sig(sub, 3.0, False)  # raw zaten dipten; make_sig'in dip süzgeci tekrar uygulanmaz
            if sig.empty:
                continue
            res = paper.simulate(sig, prices, market, start=paper.BACKTEST_START, **kw)
            rows[key] = summary(res)
            r = rows[key]
            print(f"{market} {key:8} sinyal {len(sub):5}  yıllık %{r['cagr']:6.2f}  düşüş %{r['max_dd']:7.2f}  işlem {r['trades']:4}  "
                  f"ort. {r['avg_r']}R", flush=True)
        j = judge(rows) if "taban" in rows else {}
        out["markets"][market] = {"variants": rows, "judge": j}
        print(f"{market}: " + ", ".join(f"{k}: {'GEÇTİ' if v['pass'] else 'GEÇMEDİ'} {v['checks']}" for k, v in j.items()), flush=True)
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    if os.environ.get("ANALYST_OUT"):
        (Path(os.environ["ANALYST_OUT"]) / OUT_FILE.name).write_text(OUT_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Bitti ({time.time() - t0:.0f} sn)")


if __name__ == "__main__":
    main()
