"""Olasılık kalibrasyonu: "kazanma olasılığı %X" dendiğinde gerçekleşen de %X mi? Sapma tutarlıysa düzeltme gerekir.

python -m scanner.kalibrasyonlab        (bulutta: .github/workflows/analyst.yml, modül "kalibrasyonlab")

Veri: canlıya benzer (live_like) sonucu belli örnekler; olasılık modeli canlıdaki ile aynı tür (model.json'daki clf_spec),
geçmişi görmeden kayan dilimlerle (learn.eval_clf) tahmin edilir. Her piyasa ayrı; test dönemi tarihe göre iki yarıya bölünür.
Dilimler: tahmin <0,15, 0,15-0,25, 0,25-0,35, 0,35-0,45, >=0,45.
Kabul (düzeltme gerekir): bir piyasada, dilimlerden en az biri için (en az 300 örnek) |tahmin - gerçekleşen| >= 5 puan,
bu sapma HER İKİ yarıda aynı yönde ve >= 5 puan; ve ilk yarıda öğrenilen dilim düzeltmesi (tahmini o dilimin gerçekleşen
oranıyla değiştirmek) ikinci yarıda Brier skorunu en az %1 iyileştirir. Hepsi sağlanmazsa düzeltme yok.
"""
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

from . import learn
from .config import DATA_DIR

OUT_FILE = DATA_DIR / "model" / "kalibrasyonlab_test.json"
BINS = [0, 0.15, 0.25, 0.35, 0.45, 1.0]
MIN_N, MIN_GAP, MIN_BRIER_GAIN = 300, 5.0, 0.01


def table(d: pd.DataFrame) -> list[dict]:
    out = []
    for iv, x in d.groupby(pd.cut(d["p"], BINS), observed=True):
        out.append({"from": float(iv.left), "to": float(iv.right), "n": int(len(x)),
                    "predicted": round(float(x["p"].mean()) * 100, 1), "actual": round(float(x["y"].mean()) * 100, 1)})
    return out


def brier(d: pd.DataFrame, p) -> float:
    return float(np.mean((np.asarray(p) - d["y"].to_numpy()) ** 2))


def main() -> None:
    meta = json.loads(learn.META_FILE.read_text(encoding="utf-8")) if learn.META_FILE.exists() else {}
    spec = meta.get("clf_spec", "logit")
    df = pd.read_parquet(learn.SAMPLES_FILE)
    data = learn.resolved(df)
    data = data[learn.live_like(data)]
    res = learn.eval_clf(data, spec)
    out = {"clf_spec": spec, "markets": {}}
    if not res.get("ok"):
        print("test yapılamadı: yeterli veri yok")
    else:
        oos = res["oos"]
        for market, g in oos.groupby("market"):
            g = g.sort_values("date")
            cut = g["date"].iloc[len(g) // 2]
            h1, h2 = g[g["date"] < cut], g[g["date"] >= cut]
            t1, t2 = table(h1), table(h2)
            fix = {(r["from"], r["to"]): r["actual"] / 100 for r in t1 if r["n"] >= MIN_N}
            p2 = h2["p"].copy()
            for (lo, hi), val in fix.items():
                p2[(h2["p"] > lo) & (h2["p"] <= hi)] = val
            gain = 1 - brier(h2, p2) / brier(h2, h2["p"])
            bad = []
            for a, b in zip(t1, t2):
                if a["from"] == b["from"] and min(a["n"], b["n"]) >= MIN_N:
                    g1, g2 = a["predicted"] - a["actual"], b["predicted"] - b["actual"]
                    if g1 * g2 > 0 and min(abs(g1), abs(g2)) >= MIN_GAP:
                        bad.append({"from": a["from"], "gap_h1": round(g1, 1), "gap_h2": round(g2, 1)})
            need = bool(bad and gain >= MIN_BRIER_GAIN)
            out["markets"][market] = {"cut": str(cut.date()), "h1": t1, "h2": t2, "bad_bins": bad,
                                      "brier_gain_h2": round(float(gain), 4), "correction_needed": need}
            print(market, "bölünme", cut.date(), "| tutarlı sapmalı dilimler", bad or "yok", "| Brier kazancı", round(gain * 100, 2), "% ->",
                  "DÜZELTME GEREKİR" if need else "düzeltme yok")
            print("  1. yarı:", t1)
            print("  2. yarı:", t2)
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    if os.environ.get("ANALYST_OUT"):
        (Path(os.environ["ANALYST_OUT"]) / OUT_FILE.name).write_text(OUT_FILE.read_text(encoding="utf-8"), encoding="utf-8")


if __name__ == "__main__":
    main()
